"""Academic Monitor API routes (read-only sync)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from browser.academic_monitor import AcademicMonitor, MonitorError
from core.api.v1 import browser_routes
from core.database.db import get_db
from core.schemas import MonitorSyncRequest, MonitorSyncResponse

router = APIRouter(tags=["monitor"])


def get_academic_monitor() -> AcademicMonitor:
    return AcademicMonitor(
        browser_routes._browser_mgr,
        browser_routes.get_authentication_manager(),
    )


@router.post("/monitor/sync", response_model=MonitorSyncResponse)
async def sync_academic_data(
    request: Optional[MonitorSyncRequest] = None,
    db: Session = Depends(get_db),
    monitor: AcademicMonitor = Depends(get_academic_monitor),
):
    payload = request or MonitorSyncRequest()
    try:
        result = await monitor.sync(
            db,
            max_courses=payload.max_courses,
            max_assignments_per_course=payload.max_assignments_per_course,
            include_materials=payload.include_materials,
            sync_type=payload.sync_type,
        )
    except MonitorError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
    return MonitorSyncResponse(**result)
