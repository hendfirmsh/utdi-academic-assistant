"""Monitoring service for sync history and summary."""
from sqlalchemy.orm import Session
from core.database.models import SyncHistory, SyncStatus
from core.logging_manager import logger


class MonitoringService:
    def __init__(self, db: Session):
        self.db = db

    def get_history(self, skip: int = 0, limit: int = 50):
        return self.db.query(SyncHistory).order_by(SyncHistory.started_at.desc()).offset(skip).limit(limit).all()

    def create_sync(self, sync_type: str = "full"):
        from core.database.models import SyncType
        sync = SyncHistory(sync_type=sync_type, status=SyncStatus.RUNNING)
        self.db.add(sync)
        self.db.commit()
        self.db.refresh(sync)
        logger.info(f"Sync started: {sync.id}")
        return sync

    def complete_sync(self, sync_id: int, records_processed: int = 0, status: str = "completed", error_message: str = None):
        sync = self.db.query(SyncHistory).filter(SyncHistory.id == sync_id).first()
        if sync:
            from datetime import datetime, timezone
            sync.completed_at = datetime.now(timezone.utc)
            sync.status = status
            sync.records_processed = records_processed
            sync.error_message = error_message
            self.db.commit()
            logger.info(f"Sync completed: {sync_id}")

    def get_summary(self, db: Session):
        from core.database.models import Course, Assignment, Submission
        courses = db.query(Course).count()
        assignments = db.query(Assignment).count()
        submissions = db.query(Submission).count()
        return {
            "total_courses": courses,
            "total_assignments": assignments,
            "total_submissions": submissions,
        }