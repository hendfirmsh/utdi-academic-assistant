"""Assignment service for business logic."""
from sqlalchemy.orm import Session
from core.database.models import Assignment, AssignmentStatus
from core.logging_manager import logger


class AssignmentService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, skip: int = 0, limit: int = 100, course_id: int = None, status: str = None):
        q = self.db.query(Assignment)
        if course_id:
            q = q.filter(Assignment.course_id == course_id)
        if status:
            q = q.filter(Assignment.status == status)
        return q.offset(skip).limit(limit).all()

    def get_by_id(self, assignment_id: int):
        return self.db.query(Assignment).filter(Assignment.id == assignment_id).first()

    def create(self, data: dict):
        assignment = Assignment(**data)
        self.db.add(assignment)
        self.db.commit()
        self.db.refresh(assignment)
        logger.info(f"Assignment created: {assignment.title}")
        return assignment

    def update(self, assignment_id: int, data: dict):
        assignment = self.get_by_id(assignment_id)
        if not assignment:
            return None
        for key, value in data.items():
            setattr(assignment, key, value)
        self.db.commit()
        self.db.refresh(assignment)
        logger.info(f"Assignment updated: {assignment_id}")
        return assignment

    def delete(self, assignment_id: int):
        assignment = self.get_by_id(assignment_id)
        if assignment:
            self.db.delete(assignment)
            self.db.commit()
            logger.info(f"Assignment deleted: {assignment_id}")
            return True
        return False