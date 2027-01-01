"""SQLAlchemy ORM models for UTDI Academic Assistant."""
import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean, Column, Integer, String, Text, DateTime, ForeignKey, Enum as SQLEnum,
    Index, UniqueConstraint
)
from sqlalchemy.orm import relationship
from core.database.db import Base


def utc_now():
    return datetime.now(timezone.utc)


class AssignmentStatus(str, enum.Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"


class SubmissionStatus(str, enum.Enum):
    NOT_SUBMITTED = "not_submitted"
    SUBMITTED = "submitted"
    VERIFIED = "verified"
    FAILED = "failed"


class MaterialType(str, enum.Enum):
    PDF = "pdf"
    DOCX = "docx"
    SLIDES = "slides"
    LINK = "link"
    OTHER = "other"


class SyncType(str, enum.Enum):
    FULL = "full"
    INCREMENTAL = "incremental"
    MANUAL = "manual"


class SyncStatus(str, enum.Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    course_code = Column(String(50), unique=True, nullable=False, index=True)
    course_name = Column(String(255), nullable=False)
    lecturer = Column(String(255), nullable=True)
    semester = Column(String(20), nullable=True)
    academic_year = Column(String(20), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    assignments = relationship("Assignment", back_populates="course", cascade="all, delete-orphan")
    materials = relationship("Material", back_populates="course", cascade="all, delete-orphan")


class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    assignment_url = Column(String(500), nullable=True)
    created_at_source = Column(DateTime(timezone=True), nullable=True)
    deadline = Column(DateTime(timezone=True), nullable=True, index=True)
    status = Column(SQLEnum(AssignmentStatus), default=AssignmentStatus.NOT_STARTED, nullable=False)
    priority = Column(String(20), default="normal", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    last_synced_at = Column(DateTime(timezone=True), nullable=True)

    course = relationship("Course", back_populates="assignments")
    submissions = relationship("Submission", back_populates="assignment", cascade="all, delete-orphan")
    generated_files = relationship("GeneratedFile", back_populates="assignment", cascade="all, delete-orphan")
    analysis = relationship(
        "AssignmentAnalysis",
        back_populates="assignment",
        uselist=False,
        cascade="all, delete-orphan",
    )
    checklist_items = relationship(
        "ChecklistItem",
        back_populates="assignment",
        cascade="all, delete-orphan",
        order_by="ChecklistItem.order_index",
    )

    __table_args__ = (
        UniqueConstraint("course_id", "title", name="uq_course_assignment_title"),
        Index("ix_assignments_course_deadline", "course_id", "deadline"),
    )


class AssignmentAnalysis(Base):
    __tablename__ = "assignment_analyses"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(
        Integer,
        ForeignKey("assignments.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    summary = Column(Text, nullable=False)
    key_points = Column(Text, nullable=True)  # JSON-encoded list of strings
    provider = Column(String(50), nullable=False, default="local")
    model = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    assignment = relationship("Assignment", back_populates="analysis")


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(
        Integer,
        ForeignKey("assignments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text = Column(String(500), nullable=False)
    completed = Column(Boolean, default=False, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)
    source = Column(String(20), default="heuristic", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    assignment = relationship("Assignment", back_populates="checklist_items")

    __table_args__ = (
        Index("ix_checklist_assignment_order", "assignment_id", "order_index"),
    )


class Submission(Base):
    __tablename__ = "submissions"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    submission_status = Column(SQLEnum(SubmissionStatus), default=SubmissionStatus.NOT_SUBMITTED, nullable=False)
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    submitted_file = Column(String(500), nullable=True)
    submission_url = Column(String(500), nullable=True)
    verification_status = Column(String(50), default="unverified", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    assignment = relationship("Assignment", back_populates="submissions")


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    material_type = Column(SQLEnum(MaterialType), default=MaterialType.OTHER, nullable=False)
    source_url = Column(String(500), nullable=True)
    local_file_path = Column(String(500), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    course = relationship("Course", back_populates="materials")


class SyncHistory(Base):
    __tablename__ = "sync_history"

    id = Column(Integer, primary_key=True, index=True)
    sync_type = Column(SQLEnum(SyncType), default=SyncType.FULL, nullable=False)
    started_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(SQLEnum(SyncStatus), default=SyncStatus.RUNNING, nullable=False)
    records_processed = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)


class GeneratedFile(Base):
    __tablename__ = "generated_files"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_type = Column(String(50), nullable=True)
    generation_status = Column(String(50), default="pending", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    assignment = relationship("Assignment", back_populates="generated_files")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    action = Column(String(100), nullable=False)
    module = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="success", nullable=False)
    timestamp = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
