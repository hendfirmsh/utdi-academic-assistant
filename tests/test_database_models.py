"""Database model registration and CRUD service tests (isolated temp DB)."""
MODEL_TABLES = {
    "courses",
    "assignments",
    "assignment_analyses",
    "checklist_items",
    "submissions",
    "materials",
    "sync_history",
    "generated_files",
    "activity_logs",
}

MODEL_CLASSES = (
    "Course", "Assignment", "AssignmentAnalysis", "ChecklistItem",
    "Submission", "Material", "SyncHistory", "GeneratedFile", "ActivityLog",
)


def test_all_models_registered_on_base_metadata():
    from core.database.db import Base
    from core.database import models

    assert MODEL_TABLES <= set(Base.metadata.tables.keys())
    for name in MODEL_CLASSES:
        cls = getattr(models, name)
        assert issubclass(cls, Base)
        assert hasattr(cls, "__table__")


def test_init_db_creates_tables():
    from sqlalchemy import inspect
    from core.database.db import init_db, engine

    init_db()
    tables = set(inspect(engine).get_table_names())
    assert MODEL_TABLES <= tables


def test_service_crud(db_session):
    from core.database.models import AssignmentStatus
    from core.services.course_service import CourseService
    from core.services.assignment_service import AssignmentService
    from core.services.submission_service import SubmissionService
    from core.services.material_service import MaterialService
    from core.services.monitoring_service import MonitoringService
    from core.services.activity_log_service import ActivityLogService

    courses = CourseService(db_session)
    course = courses.create({
        "course_code": "IF101",
        "course_name": "Pemrograman",
        "lecturer": "Dosen",
    })
    assert course.id is not None
    assert courses.get_by_code("IF101").course_name == "Pemrograman"

    assignments = AssignmentService(db_session)
    assignment = assignments.create({
        "course_id": course.id,
        "title": "Tugas 1",
        "status": "not_started",
        "priority": "normal",
    })
    assert assignment.id is not None
    assert assignments.get_all(course_id=course.id)[0].title == "Tugas 1"
    assert assignments.get_all(status="not_started")[0].id == assignment.id

    updated = assignments.update(assignment.id, {"status": "in_progress"})
    assert getattr(updated.status, "value", updated.status) == "in_progress"
    assert updated.status == AssignmentStatus.IN_PROGRESS

    submissions = SubmissionService(db_session)
    submission = submissions.create({
        "assignment_id": assignment.id,
        "submission_status": "not_submitted",
    })
    assert submission.id is not None
    assert submissions.get_by_id(submission.id).assignment_id == assignment.id

    materials = MaterialService(db_session)
    material = materials.create({
        "course_id": course.id,
        "title": "Slide 1",
        "material_type": "pdf",
    })
    assert material.id is not None
    assert [m.title for m in materials.get_all()] == ["Slide 1"]

    monitoring = MonitoringService(db_session)
    sync = monitoring.create_sync("full")
    monitoring.complete_sync(sync.id, records_processed=2)
    summary = monitoring.get_summary(db_session)
    assert summary == {
        "total_courses": 1,
        "total_assignments": 1,
        "total_submissions": 1,
    }
    assert monitoring.get_history()[0].records_processed == 2

    ActivityLogService(db_session).log("test", "TestModule", "hello")
    logs = ActivityLogService(db_session).get_all()
    assert logs[0].action == "test"

    assert courses.delete(course.id) is True
    assert courses.get_by_id(course.id) is None


def test_foreign_key_constraint_enforced(temp_engine):
    import pytest
    from sqlalchemy.exc import IntegrityError
    from core.database.models import Assignment

    _engine, Session = temp_engine
    session = Session()
    try:
        session.add(Assignment(
            course_id=9999,
            title="Orphan",
            status="not_started",
            priority="normal",
        ))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    finally:
        session.close()
