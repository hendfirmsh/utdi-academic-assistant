"""Deadline Intelligence: classify urgency, sort deadlines, and summarize."""
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, joinedload

from core.config import settings
from core.database.models import Assignment, AssignmentStatus


def _get_local_timezone():
    try:
        return ZoneInfo(settings.APP_TIMEZONE or "Asia/Jakarta")
    except Exception:
        # Asia/Jakarta has no DST; fixed UTC+7 is a safe fallback.
        return timezone(timedelta(hours=7), "WIB")


def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """Normalize naive SQLite datetimes as UTC and return aware UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _status_value(status) -> str:
    return getattr(status, "value", str(status))


def _description_preview(description: Optional[str], length: int = 180) -> Optional[str]:
    cleaned = " ".join((description or "").split())
    if not cleaned:
        return None
    if len(cleaned) <= length:
        return cleaned
    return cleaned[: length - 3].rstrip() + "..."


class DeadlineIntelligenceService:
    def __init__(self, db: Session):
        self.db = db
        self.local_tz = _get_local_timezone()
        self.tz_name = getattr(self.local_tz, "key", None) or settings.APP_TIMEZONE or "Asia/Jakarta"

    def compute_info(
        self,
        assignment: Assignment,
        now: Optional[datetime] = None,
    ) -> dict:
        current = as_utc(now) or datetime.now(timezone.utc)
        deadline_utc = as_utc(assignment.deadline)
        status = _status_value(assignment.status)
        is_completed = status == AssignmentStatus.COMPLETED.value

        hours_remaining: Optional[float] = None
        is_overdue = False
        if deadline_utc is not None:
            delta = deadline_utc - current
            hours_remaining = round(delta.total_seconds() / 3600.0, 2)
            if is_completed:
                urgency = "completed"
                suggested_priority = "low"
            else:
                is_overdue = delta.total_seconds() < 0
                if is_overdue:
                    urgency = "overdue"
                    suggested_priority = "critical"
                else:
                    local_deadline = deadline_utc.astimezone(self.local_tz)
                    local_now = current.astimezone(self.local_tz)
                    if local_deadline.date() == local_now.date():
                        urgency = "due_today"
                    elif delta <= timedelta(days=3):
                        urgency = "due_soon"
                    elif delta <= timedelta(days=7):
                        urgency = "upcoming"
                    else:
                        urgency = "later"
                    if urgency == "due_today" or delta <= timedelta(hours=24):
                        suggested_priority = "critical"
                    elif delta <= timedelta(days=3):
                        suggested_priority = "high"
                    elif delta <= timedelta(days=7):
                        suggested_priority = "medium"
                    else:
                        suggested_priority = "low"
        else:
            urgency = "completed" if is_completed else "no_deadline"
            suggested_priority = "low" if is_completed else "normal"

        return {
            "deadline": deadline_utc,
            "status": status,
            "priority": assignment.priority or "normal",
            "suggested_priority": suggested_priority,
            "urgency": urgency,
            "is_overdue": is_overdue,
            "hours_remaining": hours_remaining,
        }

    def to_item(
        self,
        assignment: Assignment,
        now: Optional[datetime] = None,
    ) -> dict:
        info = self.compute_info(assignment, now=now)
        course = assignment.course
        return {
            "assignment_id": assignment.id,
            "title": assignment.title,
            "course_id": assignment.course_id,
            "course_code": course.course_code if course else "",
            "course_name": course.course_name if course else "",
            "description_preview": _description_preview(assignment.description),
            **info,
        }

    @staticmethod
    def _sort_key(item: dict) -> tuple:
        deadline = item.get("deadline")
        deadline_missing = deadline is None
        max_dt = datetime.max.replace(tzinfo=timezone.utc)
        return (
            item.get("status") == AssignmentStatus.COMPLETED.value,
            deadline_missing,
            deadline or max_dt,
            item.get("assignment_id", 0),
        )

    def get_deadlines(
        self,
        *,
        include_completed: bool = False,
        course_id: Optional[int] = None,
        horizon_days: Optional[int] = None,
        limit: int = 50,
        now: Optional[datetime] = None,
    ) -> dict:
        current = as_utc(now) or datetime.now(timezone.utc)
        query = self.db.query(Assignment).options(joinedload(Assignment.course))
        if course_id is not None:
            query = query.filter(Assignment.course_id == course_id)
        if not include_completed:
            query = query.filter(Assignment.status != AssignmentStatus.COMPLETED)
        assignments = query.all()

        items = [self.to_item(assignment, now=current) for assignment in assignments]
        if horizon_days is not None:
            horizon = current + timedelta(days=horizon_days)
            items = [
                item
                for item in items
                if item["deadline"] is not None and item["deadline"] <= horizon
            ]
        items.sort(key=self._sort_key)
        total = len(items)
        return {
            "generated_at": current,
            "timezone": self.tz_name,
            "total": total,
            "items": items[:limit],
        }

    def get_summary(self, now: Optional[datetime] = None) -> dict:
        current = as_utc(now) or datetime.now(timezone.utc)
        assignments = (
            self.db.query(Assignment)
            .options(joinedload(Assignment.course))
            .all()
        )
        items = [self.to_item(assignment, now=current) for assignment in assignments]

        completed = [item for item in items if item["urgency"] == "completed"]
        active = [item for item in items if item["urgency"] != "completed"]

        def count_urgency(urgency: str) -> int:
            return sum(1 for item in active if item["urgency"] == urgency)

        due_within_24h = 0
        due_within_7d = 0
        for item in active:
            deadline = item["deadline"]
            if deadline is None:
                continue
            delta = deadline - current
            if timedelta(0) <= delta <= timedelta(hours=24):
                due_within_24h += 1
            if timedelta(0) <= delta <= timedelta(days=7):
                due_within_7d += 1

        upcoming_items = sorted(
            (
                item
                for item in active
                if item["deadline"] is not None and item["deadline"] >= current
            ),
            key=self._sort_key,
        )
        return {
            "generated_at": current,
            "timezone": self.tz_name,
            "total_assignments": len(items),
            "active_assignments": len(active),
            "completed_assignments": len(completed),
            "overdue": count_urgency("overdue"),
            "due_today": count_urgency("due_today"),
            "due_soon": count_urgency("due_soon"),
            "upcoming": count_urgency("upcoming"),
            "later": count_urgency("later"),
            "no_deadline": count_urgency("no_deadline"),
            "due_within_24h": due_within_24h,
            "due_within_7d": due_within_7d,
            "next_deadline": upcoming_items[0] if upcoming_items else None,
        }
