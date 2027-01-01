"""Daily and weekly academic reports derived from Deadline Intelligence."""
from datetime import datetime, time, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from core.services.deadline_service import DeadlineIntelligenceService, as_utc


class ReportService:
    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _local_midnight_utc(local_date, local_tz) -> datetime:
        return datetime.combine(local_date, time.min, tzinfo=local_tz).astimezone(
            timezone.utc
        )

    @staticmethod
    def _deadline_text(deadline: Optional[datetime], local_tz) -> str:
        if deadline is None:
            return "tanpa deadline"
        return deadline.astimezone(local_tz).strftime("%d-%m-%Y %H:%M WIB")

    def _build_report(
        self,
        *,
        report_type: str,
        title: str,
        current: datetime,
        period_start: datetime,
        period_end: datetime,
        deadline_service: DeadlineIntelligenceService,
        summary: dict,
        items: list[dict],
    ) -> dict:
        local_tz = deadline_service.local_tz
        lines = [
            f"{title}",
            f"Periode: {self._deadline_text(period_start, local_tz)} s/d "
            f"{self._deadline_text(period_end, local_tz)}",
            f"Aktif: {summary['active_assignments']} tugas | "
            f"Selesai: {summary['completed_assignments']} tugas",
            f"Overdue: {summary['overdue']} | Hari ini: {summary['due_today']} | "
            f"Segera: {summary['due_soon']} | Akan datang: {summary['upcoming']} | "
            f"Nanti: {summary['later']} | Tanpa deadline: {summary['no_deadline']}",
        ]
        if items:
            lines.append("Daftar tugas:")
            for item in items[:20]:
                lines.append(
                    f"- [{item['urgency']}] {item['title']} "
                    f"({item['course_code']}) — deadline "
                    f"{self._deadline_text(item['deadline'], local_tz)}"
                )
        else:
            lines.append("Tidak ada tugas yang perlu dikumpulkan dalam periode ini.")
        return {
            "report_type": report_type,
            "generated_at": current,
            "period_start": period_start,
            "period_end": period_end,
            "timezone": deadline_service.tz_name,
            "summary": summary,
            "items": items,
            "text": "\n".join(lines)[:4000],
        }

    def daily_report(self, now: Optional[datetime] = None) -> dict:
        current = as_utc(now) or datetime.now(timezone.utc)
        service = DeadlineIntelligenceService(self.db)
        local_now = current.astimezone(service.local_tz)
        period_start = self._local_midnight_utc(local_now.date(), service.local_tz)
        period_end = period_start + timedelta(days=1)
        summary = service.get_summary(now=current)
        all_items = service.get_deadlines(
            include_completed=False, limit=1000, now=current
        )["items"]
        items = [
            item
            for item in all_items
            if item["urgency"] in ("overdue", "due_today")
        ]
        return self._build_report(
            report_type="daily",
            title=f"Laporan Harian Akademik — {local_now.strftime('%d-%m-%Y')} (WIB)",
            current=current,
            period_start=period_start,
            period_end=period_end,
            deadline_service=service,
            summary=summary,
            items=items,
        )

    def weekly_report(self, now: Optional[datetime] = None) -> dict:
        current = as_utc(now) or datetime.now(timezone.utc)
        service = DeadlineIntelligenceService(self.db)
        local_now = current.astimezone(service.local_tz)
        period_start = self._local_midnight_utc(local_now.date(), service.local_tz)
        period_end = period_start + timedelta(days=7)
        summary = service.get_summary(now=current)
        all_items = service.get_deadlines(
            include_completed=False, limit=1000, now=current
        )["items"]
        items = [
            item
            for item in all_items
            if item["urgency"] == "overdue"
            or (item["deadline"] is not None and item["deadline"] <= period_end)
        ]
        return self._build_report(
            report_type="weekly",
            title=f"Laporan Mingguan Akademik — mulai {local_now.strftime('%d-%m-%Y')} (WIB)",
            current=current,
            period_start=period_start,
            period_end=period_end,
            deadline_service=service,
            summary=summary,
            items=items,
        )
