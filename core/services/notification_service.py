"""Console deadline notifications (preview + dispatch) on top of Deadline Intelligence."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from core.logging_manager import logger
from core.security import SecurityManager
from core.services.activity_log_service import ActivityLogService
from core.services.deadline_service import DeadlineIntelligenceService, as_utc


class NotificationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


URGENCY_LABELS = {
    "overdue": "TERLAMBAT",
    "due_today": "HARI INI",
    "due_soon": "SEGERA",
    "upcoming": "AKAN DATANG",
    "later": "NANTI",
    "no_deadline": "TANPA DEADLINE",
}


def _format_duration(hours: float) -> str:
    absolute = abs(hours)
    if absolute < 1:
        return f"{int(round(absolute * 60))} menit"
    if absolute < 48:
        return f"{int(round(absolute))} jam"
    return f"{absolute / 24:.1f} hari"


class NotificationService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _build_message(item: dict, local_tz) -> str:
        urgency = item["urgency"]
        label = URGENCY_LABELS.get(urgency, urgency.upper())
        title = " ".join((item.get("title") or "").split())[:255]
        course_code = item.get("course_code") or ""
        deadline = item.get("deadline")
        deadline_text = (
            deadline.astimezone(local_tz).strftime("%d-%m-%Y %H:%M WIB")
            if deadline is not None
            else "tanpa deadline"
        )
        hours = item.get("hours_remaining")
        suffix = ""
        if hours is not None:
            state = "terlambat" if hours < 0 else "sisa"
            suffix = f" ({state} {_format_duration(hours)})"
        message = f"[{label}] {title} — {course_code} — deadline {deadline_text}{suffix}"
        return SecurityManager.sanitize_log(message)[:500]

    def build_deadlines(
        self,
        *,
        horizon_days: int = 7,
        include_overdue: bool = True,
        now: Optional[datetime] = None,
    ) -> dict:
        if horizon_days < 1 or horizon_days > 365:
            raise NotificationError(
                "horizon_days must be between 1 and 365", status_code=422
            )
        current = as_utc(now) or datetime.now(timezone.utc)
        deadline_service = DeadlineIntelligenceService(self.db)
        data = deadline_service.get_deadlines(
            include_completed=False, limit=1000, now=current
        )
        horizon = current + timedelta(days=horizon_days)
        notifications: list[dict] = []
        for item in data["items"]:
            urgency = item["urgency"]
            if urgency == "no_deadline":
                continue
            if urgency == "overdue":
                if not include_overdue:
                    continue
            else:
                deadline = item.get("deadline")
                if deadline is None or deadline > horizon:
                    continue
            notifications.append(
                {
                    "assignment_id": item["assignment_id"],
                    "title": item["title"],
                    "course_code": item["course_code"],
                    "course_name": item["course_name"],
                    "deadline": item["deadline"],
                    "urgency": urgency,
                    "suggested_priority": item["suggested_priority"],
                    "message": self._build_message(item, deadline_service.local_tz),
                }
            )
        return {
            "generated_at": current,
            "timezone": deadline_service.tz_name,
            "horizon_days": horizon_days,
            "total": len(notifications),
            "notifications": notifications,
        }

    def dispatch(
        self,
        *,
        horizon_days: int = 7,
        include_overdue: bool = True,
        dry_run: bool = False,
        now: Optional[datetime] = None,
    ) -> dict:
        result = self.build_deadlines(
            horizon_days=horizon_days,
            include_overdue=include_overdue,
            now=now,
        )
        notifications = result["notifications"]
        dispatched = 0
        if not dry_run:
            for notification in notifications:
                safe_message = SecurityManager.sanitize_log(notification["message"])
                logger.info(f"[NotificationManager] {safe_message}")
                dispatched += 1
            if dispatched:
                ActivityLogService(self.db).log(
                    "notify_deadline",
                    "NotificationManager",
                    f"Dispatched {dispatched} deadline notifications via console "
                    f"(horizon {horizon_days} days)",
                )
        return {
            **result,
            "channel": "console",
            "dry_run": dry_run,
            "dispatched_count": dispatched,
        }
