"""Material service for business logic."""
from sqlalchemy.orm import Session
from core.database.models import Material
from core.logging_manager import logger


class MaterialService:
    def __init__(self, db: Session):
        self.db = db

    def get_all(self, skip: int = 0, limit: int = 100):
        return self.db.query(Material).offset(skip).limit(limit).all()

    def create(self, data: dict):
        material = Material(**data)
        self.db.add(material)
        self.db.commit()
        self.db.refresh(material)
        logger.info(f"Material created: {material.title}")
        return material