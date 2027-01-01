"""Phase 5 API routes: submission workflow, notifications, and reports."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from core.database.db import get_db
from core.schemas import (
    NotificationDispatchRequest,
    NotificationDispatchResponse,
    NotificationListResponse,
    ReportResponse,
    SubmissionConfirmRequest,
    SubmissionPrepareRequest,
    SubmissionResponse,
)
from core.services.notification_service import NotificationError, NotificationService
from core.services.report_service import ReportService
from core.services.submission_workflow_service import (
    SubmissionWorkflowError,
    SubmissionWorkflowService,
)

router = APIRouter(tags=["workflow"])


def get_submission_workflow_service(
    db: Session = Depends(get_db),
) -> SubmissionWorkflowService:
    return SubmissionWorkflowService(db)


# --- Submission workflow (human-approved, manual upload) ---
@router.post(
    "/submissions/{submission_id}/prepare",
    response_model=SubmissionResponse,
)
def prepare_submission(
    submission_id: int,
    data: Optional[SubmissionPrepareRequest] = None,
    service: SubmissionWorkflowService = Depends(get_submission_workflow_service),
):
    payload = data or SubmissionPrepareRequest()
    try:
        return service.prepare_submission(
            submission_id,
            file_path=payload.file_path,
            submission_url=payload.submission_url,
        )
    except SubmissionWorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post(
    "/submissions/{submission_id}/approve",
    response_model=SubmissionResponse,
)
def approve_submission(
    submission_id: int,
    service: SubmissionWorkflowService = Depends(get_submission_workflow_service),
):
    try:
        return service.decide_submission(submission_id, approved=True)
    except SubmissionWorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post(
    "/submissions/{submission_id}/reject",
    response_model=SubmissionResponse,
)
def reject_submission(
    submission_id: int,
    service: SubmissionWorkflowService = Depends(get_submission_workflow_service),
):
    try:
        return service.decide_submission(submission_id, approved=False)
    except SubmissionWorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post(
    "/submissions/{submission_id}/confirm-uploaded",
    response_model=SubmissionResponse,
)
def confirm_submission_uploaded(
    submission_id: int,
    data: Optional[SubmissionConfirmRequest] = None,
    service: SubmissionWorkflowService = Depends(get_submission_workflow_service),
):
    payload = data or SubmissionConfirmRequest()
    try:
        return service.confirm_uploaded(
            submission_id, submission_url=payload.submission_url
        )
    except SubmissionWorkflowError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


# --- Notifications ---
@router.get("/notifications/deadlines", response_model=NotificationListResponse)
def get_deadline_notifications(
    horizon_days: int = Query(7, ge=1, le=365),
    include_overdue: bool = True,
    db: Session = Depends(get_db),
):
    try:
        return NotificationService(db).build_deadlines(
            horizon_days=horizon_days, include_overdue=include_overdue
        )
    except NotificationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@router.post("/notifications/dispatch", response_model=NotificationDispatchResponse)
def dispatch_deadline_notifications(
    data: Optional[NotificationDispatchRequest] = None,
    db: Session = Depends(get_db),
):
    payload = data or NotificationDispatchRequest()
    try:
        return NotificationService(db).dispatch(
            horizon_days=payload.horizon_days,
            include_overdue=payload.include_overdue,
            dry_run=payload.dry_run,
        )
    except NotificationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


# --- Reports ---
@router.get("/reports/daily", response_model=ReportResponse)
def get_daily_report(db: Session = Depends(get_db)):
    return ReportService(db).daily_report()


@router.get("/reports/weekly", response_model=ReportResponse)
def get_weekly_report(db: Session = Depends(get_db)):
    return ReportService(db).weekly_report()
