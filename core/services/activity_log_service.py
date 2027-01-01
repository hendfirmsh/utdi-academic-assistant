"""Activity log service."""
from sqlalchemy.orm import Session
from core.database.models import ActivityLog
from core.logging_manager import logger


class ActivityLogService:
    def __init__(self, db: Session):
        self.db = db

    def log(self, action: str, module: str, description: str = None, status: str = "success"):
        entry = ActivityLog(action=action, module=module, description=description, status=status)
        self.db.add(entry)
        self.db.commit()
        logger.info(f"[{module}] {action}: {description}")

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).offset(skip).limit(limit).all()