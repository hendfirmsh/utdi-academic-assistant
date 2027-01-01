"""Course service for business logic."""
from sqlalchemy.orm import Session
from core.database.models import Course
from core.logging_manager import logger


class CourseService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(Course).offset(skip).limit(limit).all()

    def get_by_id(self, course_id: int):
        return self.db.query(Course).filter(Course.id == course_id).first()

    def get_by_code(self, course_code: str):
        return self.db.query(Course).filter(Course.course_code == course_code).first()

    def create(self, data: dict):
        course = Course(**data)
        self.db.add(course)
        self.db.commit()
        self.db.refresh(course)
        logger.info(f"Course created: {course.course_code}")
        return course

    def delete(self, course_id: int):
        course = self.get_by_id(course_id)
        if course:
            self.db.delete(course)
            self.db.commit()
            logger.info(f"Course deleted: {course_id}")
            return True
        return False