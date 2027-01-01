"""Deadline & Assignment Intelligence API routes."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from agent.ai_assignment_worker import AIAssignmentWorker
from core.config import settings
from core.database.db import get_db
from core.schemas import (
    AnalyzeAssignmentRequest,
    AnalyzeAssignmentResponse,
    AssignmentDetailResponse,
    ChecklistItemResponse,
    ChecklistUpdateRequest,
    DeadlineListResponse,
    DeadlineSummaryResponse,
)
from core.services.assignment_intelligence_service import (
    AssignmentIntelligenceService,
)
from core.services.deadline_service import DeadlineIntelligenceService

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


def get_ai_worker() -> AIAssignmentWorker:
    return AIAssignmentWorker(
        claude_api_key=settings.CLAUDE_API_KEY,
        gemini_api_key=settings.GEMINI_API_KEY,
        provider=settings.AI_PROVIDER,
        model=settings.AI_MODEL,
        timeout=settings.AI_TIMEOUT,
    )


@router.get("/deadlines", response_model=DeadlineListResponse)
def get_deadlines(
    include_completed: bool = False,
    course_id: Optional[int] = Query(None, ge=1),
    horizon_days: Optional[int] = Query(None, ge=1, le=365),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    return DeadlineIntelligenceService(db).get_deadlines(
        include_completed=include_completed,
        course_id=course_id,
        horizon_days=horizon_days,
        limit=limit,
    )


@router.get("/summary", response_model=DeadlineSummaryResponse)
def get_intelligence_summary(db: Session = Depends(get_db)):
    return DeadlineIntelligenceService(db).get_summary()


@router.get(
    "/assignments/{assignment_id}",
    response_model=AssignmentDetailResponse,
)
def get_assignment_detail(assignment_id: int, db: Session = Depends(get_db)):
    result = AssignmentIntelligenceService(db).get_detail(assignment_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return result


@router.post(
    "/assignments/{assignment_id}/analyze",
    response_model=AnalyzeAssignmentResponse,
)
async def analyze_assignment(
    assignment_id: int,
    request: Optional[AnalyzeAssignmentRequest] = None,
    db: Session = Depends(get_db),
    worker: AIAssignmentWorker = Depends(get_ai_worker),
):
    payload = request or AnalyzeAssignmentRequest()
    result = await AssignmentIntelligenceService(db).analyze_assignment(
        assignment_id,
        worker,
        use_ai=payload.use_ai,
        force=payload.force,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return AnalyzeAssignmentResponse(**result)


@router.patch(
    "/checklist/{item_id}",
    response_model=ChecklistItemResponse,
)
def update_checklist_item(
    item_id: int,
    data: ChecklistUpdateRequest,
    db: Session = Depends(get_db),
):
    result = AssignmentIntelligenceService(db).update_checklist_item(
        item_id, data.completed
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    return result
