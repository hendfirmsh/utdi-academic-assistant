"""Read-only Academic Monitor: scrape courses/assignments/materials into SQLite.

Safety rules:
- Only navigates to known Moodle read-only URLs (dashboard, course view,
  assign view). Never clicks submit/logout or fills forms.
- Never logs cookies, sesskeys, passwords, or personal data.
- Requires an already running and authenticated browser session.
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from browser.authentication import AuthStatus
from browser.moodle_parser import (
    AssignmentPage,
    CourseActivity,
    CourseLink,
    CoursePage,
    derive_assignment_status,
    parse_assignment_page,
    parse_course_page,
    parse_dashboard_courses,
)
from core.database.models import (
    Assignment,
    Course,
    Material,
    MaterialType,
    SyncStatus,
    SyncType,
    utc_now,
)
from core.logging_manager import logger
from core.security import SecurityManager
from core.services.activity_log_service import ActivityLogService
from core.services.monitoring_service import MonitoringService

DASHBOARD_URL = "https://elearning.utdi.ac.id/my/"


class MonitorError(Exception):
    """User-facing monitor error with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class AcademicMonitor:
    def __init__(self, browser_manager, auth_manager=None):
        self.browser_manager = browser_manager
        self.auth_manager = auth_manager

    async def _ensure_ready(self):
        if not self.browser_manager.is_running():
            raise MonitorError(
                "Browser is not running. Start authentication and log in first.",
                status_code=409,
            )
        if self.auth_manager is not None:
            status = await self.auth_manager.check_authentication()
            if status != AuthStatus.AUTHENTICATED:
                raise MonitorError(
                    f"Not authenticated (status: {status.value}). Complete manual login first.",
                    status_code=409,
                )
        page = self.browser_manager.get_page()
        if page is None or page.is_closed():
            raise MonitorError("Browser page is not available.", status_code=409)
        return page

    async def _fetch_html(self, page, url: str) -> str:
        await page.goto(
            url,
            wait_until="domcontentloaded",
            timeout=self.browser_manager.timeout,
        )
        return await page.content()

    @staticmethod
    def _upsert_course(db: Session, link: CourseLink, page: CoursePage) -> Course:
        code = f"MOODLE-{link.course_id}"
        name = (page.course_name or link.name or code)[:255]
        course = db.query(Course).filter(Course.course_code == code).first()
        if course:
            if course.course_name != name:
                course.course_name = name
                db.commit()
                db.refresh(course)
            return course
        course = Course(course_code=code, course_name=name)
        db.add(course)
        db.commit()
        db.refresh(course)
        return course

    @staticmethod
    def _upsert_material(db: Session, course: Course, activity: CourseActivity) -> None:
        existing = (
            db.query(Material)
            .filter(
                Material.course_id == course.id,
                Material.source_url == activity.url,
            )
            .first()
        )
        material_type = activity.material_type or MaterialType.OTHER
        if existing:
            changed = False
            if existing.title != activity.title:
                existing.title = activity.title[:255]
                changed = True
            if existing.material_type != material_type:
                existing.material_type = material_type
                changed = True
            if changed:
                db.commit()
            return
        material = Material(
            course_id=course.id,
            title=activity.title[:255],
            material_type=material_type,
            source_url=activity.url[:500],
        )
        db.add(material)
        db.commit()

    @staticmethod
    def _upsert_assignment(
        db: Session,
        course: Course,
        activity: CourseActivity,
        details: AssignmentPage,
        now: datetime,
    ) -> Assignment:
        title = (details.title or activity.title or f"Assignment {activity.mod_id}")[:255]
        existing = (
            db.query(Assignment)
            .filter(Assignment.course_id == course.id, Assignment.title == title)
            .first()
        )
        if existing:
            # Preserve user-managed status/priority; only refresh source metadata.
            existing.description = details.description
            existing.assignment_url = activity.url[:500]
            existing.created_at_source = details.opened_at
            existing.deadline = details.deadline
            existing.last_synced_at = now
            db.commit()
            db.refresh(existing)
            return existing

        status = derive_assignment_status(
            details.deadline, details.submission_status, now=now
        )
        assignment = Assignment(
            course_id=course.id,
            title=title,
            description=details.description,
            assignment_url=activity.url[:500],
            created_at_source=details.opened_at,
            deadline=details.deadline,
            status=status,
            priority="normal",
            last_synced_at=now,
        )
        db.add(assignment)
        db.commit()
        db.refresh(assignment)
        return assignment

    async def sync(
        self,
        db: Session,
        max_courses: Optional[int] = None,
        max_assignments_per_course: Optional[int] = None,
        include_materials: bool = True,
        sync_type: str = "manual",
        now: Optional[datetime] = None,
    ) -> dict:
        try:
            sync_type_enum = sync_type if isinstance(sync_type, SyncType) else SyncType(sync_type)
        except ValueError:
            allowed = ", ".join(member.value for member in SyncType)
            raise MonitorError(
                f"Invalid sync_type. Allowed values: {allowed}", status_code=422
            )

        page = await self._ensure_ready()
        current_time = now or utc_now()
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)

        monitoring = MonitoringService(db)
        sync_record = monitoring.create_sync(sync_type_enum)
        sync_id = sync_record.id

        courses_synced = 0
        assignments_synced = 0
        materials_synced = 0
        errors: list[str] = []

        try:
            dashboard_html = await self._fetch_html(page, DASHBOARD_URL)
            course_links = parse_dashboard_courses(dashboard_html)
            if max_courses is not None:
                course_links = course_links[:max_courses]
            if not course_links:
                raise MonitorError(
                    "No courses found on dashboard. Session may have expired or the page structure changed.",
                    status_code=409,
                )

            for link in course_links:
                try:
                    course_html = await self._fetch_html(page, link.url)
                    course_page = parse_course_page(course_html, link.url)
                    course = self._upsert_course(db, link, course_page)
                    courses_synced += 1

                    if include_materials:
                        for activity in course_page.activities:
                            if activity.mod_type not in ("resource", "url"):
                                continue
                            try:
                                self._upsert_material(db, course, activity)
                                materials_synced += 1
                            except Exception as exc:
                                db.rollback()
                                errors.append(
                                    f"course {link.course_id} material {activity.mod_id}: "
                                    f"{SecurityManager.sanitize_log(str(exc))}"
                                )

                    assignment_activities = [
                        activity
                        for activity in course_page.activities
                        if activity.mod_type == "assign"
                    ]
                    if max_assignments_per_course is not None:
                        assignment_activities = assignment_activities[
                            :max_assignments_per_course
                        ]

                    for activity in assignment_activities:
                        try:
                            assignment_html = await self._fetch_html(page, activity.url)
                            details = parse_assignment_page(
                                assignment_html,
                                activity.url,
                                fallback_title=activity.title,
                            )
                            self._upsert_assignment(
                                db, course, activity, details, current_time
                            )
                            assignments_synced += 1
                        except IntegrityError:
                            db.rollback()
                            errors.append(
                                f"course {link.course_id} assignment {activity.mod_id}: "
                                "duplicate assignment title"
                            )
                        except Exception as exc:
                            db.rollback()
                            errors.append(
                                f"course {link.course_id} assignment {activity.mod_id}: "
                                f"{SecurityManager.sanitize_log(str(exc))}"
                            )
                except Exception as exc:
                    db.rollback()
                    errors.append(
                        f"course {link.course_id}: "
                        f"{SecurityManager.sanitize_log(str(exc))}"
                    )

            # Leave the browser on a harmless read-only page.
            try:
                await self._fetch_html(page, DASHBOARD_URL)
            except Exception:
                pass

            records_processed = courses_synced + assignments_synced + materials_synced
            status = (
                SyncStatus.COMPLETED.value
                if (courses_synced > 0 or not errors)
                else SyncStatus.FAILED.value
            )
            error_message = "; ".join(errors)[:2000] if errors else None
            monitoring.complete_sync(
                sync_id,
                records_processed=records_processed,
                status=status,
                error_message=error_message,
            )
            ActivityLogService(db).log(
                "sync",
                "AcademicMonitor",
                f"Sync {sync_id}: {courses_synced} courses, "
                f"{assignments_synced} assignments, {materials_synced} materials, "
                f"{len(errors)} errors",
                status="error" if status == SyncStatus.FAILED.value else "success",
            )
            return {
                "sync_id": sync_id,
                "status": status,
                "courses_synced": courses_synced,
                "assignments_synced": assignments_synced,
                "materials_synced": materials_synced,
                "records_processed": records_processed,
                "errors": errors,
            }
        except MonitorError as exc:
            db.rollback()
            self._fail_sync(db, monitoring, sync_id, str(exc))
            raise
        except Exception as exc:
            db.rollback()
            safe_error = SecurityManager.sanitize_log(str(exc))
            self._fail_sync(db, monitoring, sync_id, safe_error)
            raise MonitorError(f"Sync failed: {safe_error}", status_code=502)

    @staticmethod
    def _fail_sync(db: Session, monitoring: MonitoringService, sync_id: int, message: str) -> None:
        try:
            monitoring.complete_sync(
                sync_id,
                records_processed=0,
                status=SyncStatus.FAILED.value,
                error_message=message[:2000],
            )
            ActivityLogService(db).log(
                "sync",
                "AcademicMonitor",
                f"Sync {sync_id} failed: {message[:500]}",
                status="error",
            )
        except Exception:
            logger.exception("Failed to record monitor sync failure")
