"""Pydantic schemas for UTDI Academic Assistant."""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


# --- Course ---
class CourseBase(BaseModel):
    course_code: str = Field(..., min_length=1, max_length=50)
    course_name: str = Field(..., min_length=1, max_length=255)
    lecturer: Optional[str] = None
    semester: Optional[str] = None
    academic_year: Optional[str] = None


class CourseCreate(CourseBase):
    pass


class CourseResponse(CourseBase):
    id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --- Assignment ---
class AssignmentBase(BaseModel):
    course_id: int
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    assignment_url: Optional[str] = None
    created_at_source: Optional[datetime] = None
    deadline: Optional[datetime] = None
    status: Optional[str] = "not_started"
    priority: Optional[str] = "normal"


class AssignmentCreate(AssignmentBase):
    pass


class AssignmentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    assignment_url: Optional[str] = None
    deadline: Optional[datetime] = None
    status: Optional[str] = None
    priority: Optional[str] = None


class AssignmentResponse(AssignmentBase):
    id: int
    created_at: datetime
    updated_at: datetime
    last_synced_at: Optional[datetime] = None
    model_config = ConfigDict(from_attributes=True)


# --- Submission ---
class SubmissionBase(BaseModel):
    assignment_id: int
    submission_status: Optional[str] = "not_submitted"
    submitted_at: Optional[datetime] = None
    submitted_file: Optional[str] = None
    submission_url: Optional[str] = None
    verification_status: Optional[str] = "unverified"


class SubmissionCreate(SubmissionBase):
    pass


class SubmissionResponse(SubmissionBase):
    id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --- Material ---
class MaterialBase(BaseModel):
    course_id: int
    title: str = Field(..., min_length=1, max_length=255)
    material_type: Optional[str] = "other"
    source_url: Optional[str] = None
    local_file_path: Optional[str] = None
    description: Optional[str] = None


class MaterialCreate(MaterialBase):
    pass


class MaterialResponse(MaterialBase):
    id: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


# --- Sync History ---
class SyncHistoryResponse(BaseModel):
    id: int
    sync_type: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str
    records_processed: int
    error_message: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


# --- Activity Log ---
class ActivityLogResponse(BaseModel):
    id: int
    action: str
    module: str
    description: Optional[str] = None
    status: str
    timestamp: datetime
    model_config = ConfigDict(from_attributes=True)


# --- System ---
class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str = "1.0.0"
    database: str


class SystemInfoResponse(BaseModel):
    app_name: str
    app_env: str
    timezone: str
    database: str


# --- Academic Monitor ---
class MonitorSyncRequest(BaseModel):
    max_courses: Optional[int] = Field(None, ge=1, le=100)
    max_assignments_per_course: Optional[int] = Field(None, ge=1, le=200)
    include_materials: bool = True
    sync_type: str = "manual"


class MonitorSyncResponse(BaseModel):
    sync_id: int
    status: str
    courses_synced: int
    assignments_synced: int
    materials_synced: int
    records_processed: int
    errors: List[str] = []


# --- Deadline & Assignment Intelligence ---
class DeadlineInfo(BaseModel):
    deadline: Optional[datetime] = None
    status: str
    priority: str
    suggested_priority: str
    urgency: str
    is_overdue: bool
    hours_remaining: Optional[float] = None


class DeadlineItem(DeadlineInfo):
    assignment_id: int
    title: str
    course_id: int
    course_code: str
    course_name: str
    description_preview: Optional[str] = None


class DeadlineListResponse(BaseModel):
    generated_at: datetime
    timezone: str
    total: int
    items: List[DeadlineItem] = Field(default_factory=list)


class DeadlineSummaryResponse(BaseModel):
    generated_at: datetime
    timezone: str
    total_assignments: int
    active_assignments: int
    completed_assignments: int
    overdue: int
    due_today: int
    due_soon: int
    upcoming: int
    later: int
    no_deadline: int
    due_within_24h: int
    due_within_7d: int
    next_deadline: Optional[DeadlineItem] = None


class ChecklistItemResponse(BaseModel):
    id: int
    assignment_id: int
    text: str
    completed: bool
    order_index: int
    source: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AssignmentAnalysisResponse(BaseModel):
    id: int
    assignment_id: int
    summary: str
    key_points: List[str] = Field(default_factory=list)
    provider: str
    model: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AssignmentDetailResponse(BaseModel):
    assignment: AssignmentResponse
    course: CourseResponse
    deadline_info: DeadlineInfo
    analysis: Optional[AssignmentAnalysisResponse] = None
    checklist: List[ChecklistItemResponse] = Field(default_factory=list)


class AnalyzeAssignmentRequest(BaseModel):
    use_ai: bool = True
    force: bool = False


class AnalyzeAssignmentResponse(AssignmentDetailResponse):
    from_cache: bool = False
    warning: Optional[str] = None


class ChecklistUpdateRequest(BaseModel):
    completed: bool


# --- Submission Workflow ---
class SubmissionPrepareRequest(BaseModel):
    file_path: Optional[str] = None
    submission_url: Optional[str] = None


class SubmissionConfirmRequest(BaseModel):
    submission_url: Optional[str] = None


# --- Notifications ---
class NotificationItem(BaseModel):
    assignment_id: int
    title: str
    course_code: str
    course_name: str
    deadline: Optional[datetime] = None
    urgency: str
    suggested_priority: str
    message: str


class NotificationListResponse(BaseModel):
    generated_at: datetime
    timezone: str
    horizon_days: int
    total: int
    notifications: List[NotificationItem] = Field(default_factory=list)


class NotificationDispatchRequest(BaseModel):
    horizon_days: int = Field(7, ge=1, le=365)
    include_overdue: bool = True
    dry_run: bool = False


class NotificationDispatchResponse(NotificationListResponse):
    channel: str
    dry_run: bool
    dispatched_count: int


# --- Reports ---
class ReportResponse(BaseModel):
    report_type: str
    generated_at: datetime
    period_start: datetime
    period_end: datetime
    timezone: str
    summary: DeadlineSummaryResponse
    items: List[DeadlineItem] = Field(default_factory=list)
    text: str


# --- Pagination ---
class PaginatedResponse(BaseModel):
    items: List
    total: int
    skip: int
    limit: int