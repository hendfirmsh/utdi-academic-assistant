"""Submission workflow with mandatory human approval and no automatic submit.

Flow:
    draft (not_submitted/unverified)
      -> prepare            (file validated; pending_approval)
      -> approve / reject   (human decision)
      -> manual upload      (user uploads in E-Learning browser)
      -> confirm_uploaded   (submitted + verified; assignment marked completed)

The service never talks to Moodle or uploads a file automatically. A submission
cannot be confirmed as uploaded unless a human explicitly approved it.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from core.config import get_project_root
from core.database.models import (
    Assignment,
    AssignmentStatus,
    Submission,
    SubmissionStatus,
)
from core.security import SecurityManager
from core.services.activity_log_service import ActivityLogService


class SubmissionWorkflowError(Exception):
    """User-facing workflow error with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _as_utc(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _status_value(status) -> str:
    return getattr(status, "value", str(status))


class SubmissionWorkflowService:
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    VERIFIED = "verified"

    def __init__(self, db: Session, allowed_dir: Optional[Path] = None):
        self.db = db
        self.allowed_dir = (
            Path(allowed_dir)
            if allowed_dir is not None
            else get_project_root() / "workspace" / "submissions"
        )

    def _get(self, submission_id: int) -> Optional[Submission]:
        return (
            self.db.query(Submission)
            .options(joinedload(Submission.assignment))
            .filter(Submission.id == submission_id)
            .first()
        )

    def _require(self, submission_id: int) -> Submission:
        submission = self._get(submission_id)
        if not submission:
            raise SubmissionWorkflowError("Submission not found", status_code=404)
        return submission

    def _validate_file(self, file_path: str) -> Path:
        candidate = Path(file_path.strip())
        if not candidate.is_absolute():
            candidate = self.allowed_dir / candidate
        try:
            resolved = SecurityManager.validate_path(str(candidate), self.allowed_dir)
        except ValueError:
            raise SubmissionWorkflowError(
                "file_path must be inside the allowed submissions directory",
                status_code=422,
            )
        if not resolved.is_file():
            raise SubmissionWorkflowError(
                "Submission file not found inside the allowed submissions directory",
                status_code=422,
            )
        return resolved

    @staticmethod
    def _validate_url(url: Optional[str]) -> Optional[str]:
        if url is None:
            return None
        cleaned = url.strip()
        if not cleaned:
            return None
        if len(cleaned) > 500:
            raise SubmissionWorkflowError("submission_url is too long", status_code=422)
        lowered = cleaned.lower()
        if not (lowered.startswith("http://") or lowered.startswith("https://")):
            raise SubmissionWorkflowError(
                "submission_url must start with http:// or https://",
                status_code=422,
            )
        return cleaned

    def prepare_submission(
        self,
        submission_id: int,
        *,
        file_path: Optional[str] = None,
        submission_url: Optional[str] = None,
    ) -> Submission:
        submission = self._require(submission_id)
        if _status_value(submission.submission_status) in (
            SubmissionStatus.SUBMITTED.value,
            SubmissionStatus.VERIFIED.value,
        ):
            raise SubmissionWorkflowError(
                "Submission is already completed", status_code=409
            )
        if submission.assignment is None:
            raise SubmissionWorkflowError("Assignment not found", status_code=404)

        resolved_file: Optional[Path] = None
        if file_path is not None and file_path.strip():
            resolved_file = self._validate_file(file_path)
        elif not submission.submitted_file:
            raise SubmissionWorkflowError(
                "file_path is required to prepare a submission",
                status_code=422,
            )

        validated_url: Optional[str] = None
        if submission_url is not None and submission_url.strip():
            validated_url = self._validate_url(submission_url)

        if resolved_file is not None:
            submission.submitted_file = str(resolved_file)
        if validated_url is not None:
            submission.submission_url = validated_url
        elif not submission.submission_url:
            submission.submission_url = submission.assignment.assignment_url

        submission.submission_status = SubmissionStatus.NOT_SUBMITTED
        submission.submitted_at = None
        submission.verification_status = self.PENDING_APPROVAL
        self.db.commit()
        self.db.refresh(submission)

        filename = Path(submission.submitted_file).name if submission.submitted_file else "(no file)"
        ActivityLogService(self.db).log(
            "prepare_submission",
            "SubmissionManager",
            f"Submission {submission.id} prepared for manual approval (file: {filename})",
        )
        return submission

    def decide_submission(self, submission_id: int, approved: bool) -> Submission:
        submission = self._require(submission_id)
        if submission.verification_status != self.PENDING_APPROVAL:
            raise SubmissionWorkflowError(
                "Submission is not waiting for approval", status_code=409
            )
        submission.verification_status = (
            self.APPROVED if approved else self.REJECTED
        )
        self.db.commit()
        self.db.refresh(submission)
        ActivityLogService(self.db).log(
            "approve_submission" if approved else "reject_submission",
            "SubmissionManager",
            f"Submission {submission.id} {'approved' if approved else 'rejected'} by user",
        )
        return submission

    def confirm_uploaded(
        self,
        submission_id: int,
        *,
        submission_url: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Submission:
        submission = self._require(submission_id)
        if submission.verification_status != self.APPROVED:
            raise SubmissionWorkflowError(
                "Submission must be approved before confirming upload",
                status_code=409,
            )
        if _status_value(submission.submission_status) in (
            SubmissionStatus.SUBMITTED.value,
            SubmissionStatus.VERIFIED.value,
        ):
            raise SubmissionWorkflowError(
                "Submission is already confirmed as uploaded", status_code=409
            )

        validated_url: Optional[str] = None
        if submission_url is not None and submission_url.strip():
            validated_url = self._validate_url(submission_url)
        if not submission.submitted_file and not (validated_url or submission.submission_url):
            raise SubmissionWorkflowError(
                "No submission file or URL is recorded", status_code=422
            )
        if validated_url is not None:
            submission.submission_url = validated_url

        submitted_at = _as_utc(now)
        submission.submission_status = SubmissionStatus.SUBMITTED
        submission.verification_status = self.VERIFIED
        submission.submitted_at = submitted_at
        assignment = submission.assignment
        if assignment is not None and assignment.status != AssignmentStatus.COMPLETED:
            assignment.status = AssignmentStatus.COMPLETED

        self.db.commit()
        self.db.refresh(submission)
        ActivityLogService(self.db).log(
            "confirm_upload",
            "SubmissionManager",
            f"Submission {submission.id} upload confirmed by user; "
            f"assignment {submission.assignment_id} marked completed",
        )
        return submission
