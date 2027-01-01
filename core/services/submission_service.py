"""Submission service for business logic."""
from sqlalchemy.orm import Session
from core.database.models import Submission, SubmissionStatus
from core.logging_manager import logger


class SubmissionService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(Submission).offset(skip).limit(limit).all()

    def get_by_id(self, submission_id: int):
        return self.db.query(Submission).filter(Submission.id == submission_id).first()

    def create(self, data: dict):
        submission = Submission(**data)
        self.db.add(submission)
        self.db.commit()
        self.db.refresh(submission)
        logger.info(f"Submission created: {submission.id}")
        return submission