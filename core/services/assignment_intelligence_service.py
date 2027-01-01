"""Assignment Intelligence: details, instruction analysis, and checklist state."""
from datetime import datetime
import json
from typing import Optional

from sqlalchemy.orm import Session, joinedload, selectinload

from agent.ai_assignment_worker import AIAssignmentWorker
from core.database.models import Assignment, AssignmentAnalysis, ChecklistItem
from core.schemas import (
    AssignmentResponse,
    ChecklistItemResponse,
    CourseResponse,
)
from core.services.activity_log_service import ActivityLogService
from core.services.deadline_service import (
    DeadlineIntelligenceService,
    as_utc,
)


class AssignmentIntelligenceService:
    def __init__(self, db: Session):
        self.db = db

    def _get_assignment(self, assignment_id: int) -> Optional[Assignment]:
        return (
            self.db.query(Assignment)
            .options(
                joinedload(Assignment.course),
                selectinload(Assignment.analysis),
                selectinload(Assignment.checklist_items),
            )
            .filter(Assignment.id == assignment_id)
            .first()
        )

    @staticmethod
    def _serialize_analysis(analysis: AssignmentAnalysis) -> dict:
        key_points: list[str] = []
        if analysis.key_points:
            try:
                loaded = json.loads(analysis.key_points)
                if isinstance(loaded, list):
                    key_points = [str(point) for point in loaded]
            except (TypeError, ValueError):
                key_points = []
        return {
            "id": analysis.id,
            "assignment_id": analysis.assignment_id,
            "summary": analysis.summary,
            "key_points": key_points,
            "provider": analysis.provider,
            "model": analysis.model,
            "created_at": analysis.created_at,
            "updated_at": analysis.updated_at,
        }

    def get_detail(
        self,
        assignment_id: int,
        now: Optional[datetime] = None,
    ) -> Optional[dict]:
        assignment = self._get_assignment(assignment_id)
        if not assignment:
            return None
        deadline_info = DeadlineIntelligenceService(self.db).compute_info(
            assignment, now=now
        )
        checklist = [
            ChecklistItemResponse.model_validate(item).model_dump()
            for item in assignment.checklist_items
        ]
        return {
            "assignment": AssignmentResponse.model_validate(assignment).model_dump(),
            "course": CourseResponse.model_validate(assignment.course).model_dump(),
            "deadline_info": deadline_info,
            "analysis": (
                self._serialize_analysis(assignment.analysis)
                if assignment.analysis
                else None
            ),
            "checklist": checklist,
        }

    async def analyze_assignment(
        self,
        assignment_id: int,
        worker: AIAssignmentWorker,
        *,
        use_ai: bool = True,
        force: bool = False,
        now: Optional[datetime] = None,
    ) -> Optional[dict]:
        assignment = self._get_assignment(assignment_id)
        if not assignment:
            return None

        if assignment.analysis is not None and not force:
            detail = self.get_detail(assignment_id, now=now)
            detail["from_cache"] = True
            detail["warning"] = None
            return detail

        result = await worker.analyze(
            title=assignment.title,
            description=assignment.description,
            course_name=assignment.course.course_name if assignment.course else "",
            deadline=as_utc(assignment.deadline),
            use_ai=use_ai,
        )

        preserved_completion = {
            item.text.strip().lower(): bool(item.completed)
            for item in assignment.checklist_items
        }

        analysis = assignment.analysis
        if analysis is None:
            analysis = AssignmentAnalysis(assignment_id=assignment.id)
            self.db.add(analysis)
        analysis.summary = result.summary
        analysis.key_points = json.dumps(result.key_points)
        analysis.provider = result.provider
        analysis.model = result.model

        existing_items = (
            self.db.query(ChecklistItem)
            .filter(ChecklistItem.assignment_id == assignment.id)
            .all()
        )
        for item in existing_items:
            self.db.delete(item)
        self.db.flush()

        source = "ai" if result.used_ai else "heuristic"
        for index, text in enumerate(result.checklist):
            cleaned = " ".join((text or "").split())[:500]
            if not cleaned:
                continue
            self.db.add(
                ChecklistItem(
                    assignment_id=assignment.id,
                    text=cleaned,
                    completed=preserved_completion.get(cleaned.lower(), False),
                    order_index=index,
                    source=source,
                )
            )

        self.db.commit()
        self.db.expire_all()
        ActivityLogService(self.db).log(
            "analyze",
            "AssignmentIntelligence",
            f"Assignment {assignment.id} analyzed using {result.provider} "
            f"({len(result.checklist)} checklist items)",
        )

        detail = self.get_detail(assignment_id, now=now)
        detail["from_cache"] = False
        detail["warning"] = result.warning
        return detail

    def update_checklist_item(
        self,
        item_id: int,
        completed: bool,
    ) -> Optional[dict]:
        item = self.db.query(ChecklistItem).filter(ChecklistItem.id == item_id).first()
        if not item:
            return None
        item.completed = completed
        self.db.commit()
        self.db.refresh(item)
        ActivityLogService(self.db).log(
            "checklist_update",
            "AssignmentIntelligence",
            f"Checklist item {item.id} set to {'completed' if completed else 'pending'}",
        )
        return ChecklistItemResponse.model_validate(item).model_dump()
