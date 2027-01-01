"""API v1 routes for UTDI Academic Assistant."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from typing import Optional
from core.database.db import get_db
from core.database.models import AssignmentStatus, SubmissionStatus, MaterialType
from core.schemas import (
    CourseCreate, CourseResponse,
    AssignmentCreate, AssignmentUpdate, AssignmentResponse,
    SubmissionCreate, SubmissionResponse,
    MaterialCreate, MaterialResponse,
    SyncHistoryResponse, ActivityLogResponse,
    HealthResponse, SystemInfoResponse,
)
from core.services.course_service import CourseService
from core.services.assignment_service import AssignmentService
from core.services.submission_service import SubmissionService
from core.services.material_service import MaterialService
from core.services.monitoring_service import MonitoringService
from core.services.activity_log_service import ActivityLogService
from core.config import settings
from core.api.v1.browser_routes import router as browser_router
from core.api.v1.monitor_routes import router as monitor_router
from core.api.v1.intelligence_routes import router as intelligence_router
from core.api.v1.workflow_routes import router as workflow_router

router = APIRouter(prefix="/api/v1", tags=["v1"])


def _validate_enum(value: str, enum_cls, field_name: str) -> None:
    try:
        enum_cls(value)
    except ValueError:
        allowed = ", ".join(member.value for member in enum_cls)
        raise HTTPException(
            status_code=422,
            detail=f"Invalid {field_name}. Allowed values: {allowed}",
        )


# --- System ---
@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "disconnected"
    return HealthResponse(status="ok", app_name=settings.APP_NAME, database=db_status)


@router.get("/system/info", response_model=SystemInfoResponse)
def system_info():
    return SystemInfoResponse(
        app_name=settings.APP_NAME,
        app_env=settings.APP_ENV,
        timezone=settings.APP_TIMEZONE,
        database=settings.DATABASE_URL,
    )


# --- Courses ---
@router.get("/courses", response_model=list[CourseResponse])
def get_courses(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    svc = CourseService(db)
    return svc.get_all(skip=skip, limit=limit)


@router.get("/courses/{course_id}", response_model=CourseResponse)
def get_course(course_id: int, db: Session = Depends(get_db)):
    svc = CourseService(db)
    course = svc.get_by_id(course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@router.post("/courses", response_model=CourseResponse, status_code=201)
def create_course(data: CourseCreate, db: Session = Depends(get_db)):
    svc = CourseService(db)
    if svc.get_by_code(data.course_code):
        raise HTTPException(status_code=409, detail="Course code already exists")
    try:
        course = svc.create(data.model_dump())
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Course code already exists")
    ActivityLogService(db).log("create", "CourseService", f"Course {data.course_code} created")
    return course


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, db: Session = Depends(get_db)):
    svc = CourseService(db)
    if not svc.delete(course_id):
        raise HTTPException(status_code=404, detail="Course not found")
    ActivityLogService(db).log("delete", "CourseService", f"Course {course_id} deleted")


# --- Assignments ---
@router.get("/assignments", response_model=list[AssignmentResponse])
def get_assignments(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    course_id: Optional[int] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    if status is not None:
        _validate_enum(status, AssignmentStatus, "status")
    svc = AssignmentService(db)
    return svc.get_all(skip=skip, limit=limit, course_id=course_id, status=status)


@router.get("/assignments/{assignment_id}", response_model=AssignmentResponse)
def get_assignment(assignment_id: int, db: Session = Depends(get_db)):
    svc = AssignmentService(db)
    assignment = svc.get_by_id(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return assignment


@router.post("/assignments", response_model=AssignmentResponse, status_code=201)
def create_assignment(data: AssignmentCreate, db: Session = Depends(get_db)):
    if not CourseService(db).get_by_id(data.course_id):
        raise HTTPException(status_code=404, detail="Course not found")
    status = data.status or AssignmentStatus.NOT_STARTED.value
    priority = data.priority or "normal"
    _validate_enum(status, AssignmentStatus, "status")
    payload = data.model_dump()
    payload["status"] = status
    payload["priority"] = priority
    svc = AssignmentService(db)
    try:
        assignment = svc.create(payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Assignment with this title already exists for this course",
        )
    ActivityLogService(db).log("create", "AssignmentService", f"Assignment {data.title} created")
    return assignment


@router.patch("/assignments/{assignment_id}", response_model=AssignmentResponse)
def update_assignment(assignment_id: int, data: AssignmentUpdate, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude_unset=True)
    for required_field in ("title", "priority", "status"):
        if required_field in payload and payload[required_field] is None:
            raise HTTPException(status_code=422, detail=f"{required_field} cannot be null")
    if "status" in payload:
        _validate_enum(payload["status"], AssignmentStatus, "status")
    svc = AssignmentService(db)
    if not svc.get_by_id(assignment_id):
        raise HTTPException(status_code=404, detail="Assignment not found")
    try:
        result = svc.update(assignment_id, payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Assignment with this title already exists for this course",
        )
    if not result:
        raise HTTPException(status_code=404, detail="Assignment not found")
    ActivityLogService(db).log("update", "AssignmentService", f"Assignment {assignment_id} updated")
    return result


# --- Submissions ---
@router.get("/submissions", response_model=list[SubmissionResponse])
def get_submissions(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    svc = SubmissionService(db)
    return svc.get_all(skip=skip, limit=limit)


@router.get("/submissions/{submission_id}", response_model=SubmissionResponse)
def get_submission(submission_id: int, db: Session = Depends(get_db)):
    svc = SubmissionService(db)
    submission = svc.get_by_id(submission_id)
    if not submission:
        raise HTTPException(status_code=404, detail="Submission not found")
    return submission


@router.post("/submissions", response_model=SubmissionResponse, status_code=201)
def create_submission(data: SubmissionCreate, db: Session = Depends(get_db)):
    if not AssignmentService(db).get_by_id(data.assignment_id):
        raise HTTPException(status_code=404, detail="Assignment not found")
    status = data.submission_status or SubmissionStatus.NOT_SUBMITTED.value
    _validate_enum(status, SubmissionStatus, "submission_status")
    payload = data.model_dump()
    payload["submission_status"] = status
    svc = SubmissionService(db)
    try:
        submission = svc.create(payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Submission could not be created")
    ActivityLogService(db).log("create", "SubmissionService", f"Submission {submission.id} created")
    return submission


# --- Materials ---
@router.get("/materials", response_model=list[MaterialResponse])
def get_materials(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    svc = MaterialService(db)
    return svc.get_all(skip=skip, limit=limit)


@router.post("/materials", response_model=MaterialResponse, status_code=201)
def create_material(data: MaterialCreate, db: Session = Depends(get_db)):
    if not CourseService(db).get_by_id(data.course_id):
        raise HTTPException(status_code=404, detail="Course not found")
    material_type = data.material_type or MaterialType.OTHER.value
    _validate_enum(material_type, MaterialType, "material_type")
    payload = data.model_dump()
    payload["material_type"] = material_type
    svc = MaterialService(db)
    try:
        material = svc.create(payload)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Material could not be created")
    ActivityLogService(db).log("create", "MaterialService", f"Material {material.title} created")
    return material


# --- Monitoring ---
@router.get("/monitoring/history", response_model=list[SyncHistoryResponse])
def get_monitoring_history(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    svc = MonitoringService(db)
    return svc.get_history(skip=skip, limit=limit)


@router.get("/monitoring/summary")
def get_monitoring_summary(db: Session = Depends(get_db)):
    svc = MonitoringService(db)
    return svc.get_summary(db)


# --- Logs ---
@router.get("/logs", response_model=list[ActivityLogResponse])
def get_logs(skip: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    svc = ActivityLogService(db)
    return svc.get_all(skip=skip, limit=limit)


# --- Browser & Authentication ---
router.include_router(browser_router)

# --- Academic Monitor ---
router.include_router(monitor_router)

# --- Deadline & Assignment Intelligence ---
router.include_router(intelligence_router)

# --- Submission Workflow, Notifications & Reports ---
router.include_router(workflow_router)
