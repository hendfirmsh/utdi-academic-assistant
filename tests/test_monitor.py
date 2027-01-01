"""Academic Monitor tests: parsers, sync service, and API endpoint (isolated)."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest

from browser.moodle_parser import (
    derive_assignment_status,
    parse_assignment_page,
    parse_course_page,
    parse_dashboard_courses,
    parse_moodle_datetime,
)
from core.database.models import (
    Assignment,
    AssignmentStatus,
    Course,
    Material,
    MaterialType,
    SyncHistory,
    SyncStatus,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"
BASE = "https://elearning.utdi.ac.id"
FIXED_NOW = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)


def _load(name: str) -> str:
    return (FIXTURE_DIR / name).read_text(encoding="utf-8")


def _pages() -> dict:
    return {
        f"{BASE}/my/": _load("moodle_dashboard.html"),
        f"{BASE}/course/view.php?id=101": _load("moodle_course_101.html"),
        f"{BASE}/course/view.php?id=102": _load("moodle_course_102.html"),
        f"{BASE}/mod/assign/view.php?id=5001": _load("moodle_assign_5001.html"),
        f"{BASE}/mod/assign/view.php?id=5002": _load("moodle_assign_5002.html"),
        f"{BASE}/mod/assign/view.php?id=5003": _load("moodle_assign_5003.html"),
    }


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


class FakePage:
    def __init__(self, pages):
        self.pages = pages
        self.url = ""
        self.visited = []

    def is_closed(self):
        return False

    async def goto(self, url, wait_until=None, timeout=None):
        self.visited.append(url)
        self.url = url
        if url not in self.pages:
            raise RuntimeError(f"Page not available: {url}")

    async def content(self):
        if self.url not in self.pages:
            raise RuntimeError(f"Page not available: {self.url}")
        return self.pages[self.url]


class FakeBrowserManager:
    def __init__(self, pages=None, running=True, timeout=1000):
        self.page = FakePage(pages if pages is not None else _pages())
        self.running = running
        self.timeout = timeout

    def is_running(self):
        return self.running

    def get_page(self):
        return self.page if self.running else None


class FakeAuthManager:
    def __init__(self, status=None):
        from browser.authentication import AuthStatus
        self.status = status or AuthStatus.AUTHENTICATED

    async def check_authentication(self):
        return self.status


def _make_monitor(running=True, auth_status=None, pages=None):
    from browser.academic_monitor import AcademicMonitor
    return AcademicMonitor(
        FakeBrowserManager(pages=pages, running=running),
        FakeAuthManager(auth_status),
    )


# --- Parsers ---
def test_parse_dashboard_courses_deduplicates_and_preserves_order():
    courses = parse_dashboard_courses(_load("moodle_dashboard.html"))
    assert [c.course_id for c in courses] == ["101", "102"]
    assert courses[0].url == f"{BASE}/course/view.php?id=101"
    assert courses[0].name == "ALJABAR101"
    assert courses[1].name == "MPPL102"


def test_parse_course_page_extracts_activities_and_material_types():
    url = f"{BASE}/course/view.php?id=101"
    page = parse_course_page(_load("moodle_course_101.html"), url)
    assert page.course_id == "101"
    assert page.course_name == "ALJABAR LINEAR IF-1 Ganjil 2026 - MIF101"

    by_mod = {(a.mod_type, a.mod_id): a for a in page.activities}
    assert by_mod[("forum", "9001")].title == "Forum Pengumuman"
    assert by_mod[("forum", "9001")].material_type is None
    assert by_mod[("attendance", "9002")].material_type is None
    assert by_mod[("resource", "7001")].title == "Materi Matriks"
    assert by_mod[("resource", "7001")].material_type == MaterialType.PDF
    assert by_mod[("resource", "7002")].material_type == MaterialType.SLIDES
    assert by_mod[("resource", "7003")].material_type == MaterialType.DOCX
    assert by_mod[("url", "7004")].material_type == MaterialType.LINK
    assert by_mod[("resource", "7005")].material_type == MaterialType.OTHER
    assert by_mod[("assign", "5001")].title == "Tugas 1 Aljabar"
    assert by_mod[("assign", "5001")].url == f"{BASE}/mod/assign/view.php?id=5001"


def test_parse_assignment_page_extracts_fields():
    url = f"{BASE}/mod/assign/view.php?id=5001"
    details = parse_assignment_page(_load("moodle_assign_5001.html"), url)
    assert details.title == "Tugas 1 Aljabar"
    assert details.description == "Tentukan determinan matriks berikut."
    assert details.submission_status == "No attempt"
    assert details.grading_status == "Not graded"
    assert details.time_remaining == "3 days"
    # Monday, 28 Dec 2026 00:00 WIB -> 27 Dec 2026 17:00 UTC
    assert _naive(details.opened_at) == datetime(2026, 12, 27, 17, 0)
    # Tuesday, 5 Jan 2027 00:00 WIB -> 4 Jan 2027 17:00 UTC
    assert _naive(details.deadline) == datetime(2027, 1, 4, 17, 0)


def test_parse_moodle_datetime_converts_wib_to_utc():
    parsed = parse_moodle_datetime("Tuesday, 5 January 2027, 12:00 AM")
    assert parsed == datetime(2027, 1, 4, 17, 0, tzinfo=timezone.utc)
    evening = parse_moodle_datetime("Monday, 1 December 2025, 11:59 PM")
    assert evening == datetime(2025, 12, 1, 16, 59, tzinfo=timezone.utc)
    assert parse_moodle_datetime("not a date") is None
    assert parse_moodle_datetime("") is None


def test_derive_assignment_status():
    future = datetime(2027, 1, 10, 0, 0, tzinfo=timezone.utc)
    past = datetime(2025, 1, 10, 0, 0, tzinfo=timezone.utc)
    assert derive_assignment_status(future, "No attempt", now=FIXED_NOW) == AssignmentStatus.NOT_STARTED
    assert derive_assignment_status(past, "No attempt", now=FIXED_NOW) == AssignmentStatus.OVERDUE
    assert derive_assignment_status(past, "Submitted for grading", now=FIXED_NOW) == AssignmentStatus.COMPLETED
    assert derive_assignment_status(None, None, now=FIXED_NOW) == AssignmentStatus.NOT_STARTED


# --- Monitor sync ---
def test_sync_requires_running_browser(db_session):
    from browser.academic_monitor import MonitorError
    monitor = _make_monitor(running=False)
    with pytest.raises(MonitorError) as exc_info:
        asyncio.run(monitor.sync(db_session, now=FIXED_NOW))
    assert exc_info.value.status_code == 409
    assert db_session.query(Course).count() == 0
    assert db_session.query(SyncHistory).count() == 0


def test_sync_requires_authentication(db_session):
    from browser.academic_monitor import MonitorError
    from browser.authentication import AuthStatus
    monitor = _make_monitor(auth_status=AuthStatus.WAITING_FOR_MANUAL_LOGIN)
    with pytest.raises(MonitorError) as exc_info:
        asyncio.run(monitor.sync(db_session, now=FIXED_NOW))
    assert exc_info.value.status_code == 409
    assert db_session.query(SyncHistory).count() == 0


def test_sync_invalid_sync_type(db_session):
    from browser.academic_monitor import MonitorError
    monitor = _make_monitor()
    with pytest.raises(MonitorError) as exc_info:
        asyncio.run(monitor.sync(db_session, sync_type="bogus", now=FIXED_NOW))
    assert exc_info.value.status_code == 422
    assert db_session.query(SyncHistory).count() == 0


def test_sync_creates_courses_assignments_materials(db_session):
    monitor = _make_monitor()
    result = asyncio.run(monitor.sync(db_session, now=FIXED_NOW))

    assert result["status"] == SyncStatus.COMPLETED.value
    assert result["courses_synced"] == 2
    assert result["assignments_synced"] == 3
    assert result["materials_synced"] == 6
    assert result["records_processed"] == 11
    assert result["errors"] == []

    courses = {c.course_code: c for c in db_session.query(Course).all()}
    assert set(courses) == {"MOODLE-101", "MOODLE-102"}
    assert courses["MOODLE-101"].course_name == "ALJABAR LINEAR IF-1 Ganjil 2026 - MIF101"

    materials = db_session.query(Material).filter_by(course_id=courses["MOODLE-101"].id).all()
    assert {m.material_type for m in materials} == {
        MaterialType.PDF, MaterialType.SLIDES, MaterialType.DOCX,
        MaterialType.LINK, MaterialType.OTHER,
    }
    assert db_session.query(Material).filter_by(course_id=courses["MOODLE-102"].id).count() == 1

    assignments = {a.title: a for a in db_session.query(Assignment).all()}
    assert set(assignments) == {"Tugas 1 Aljabar", "Tugas 0 Terlambat", "Tugas Presentasi"}
    assert assignments["Tugas 1 Aljabar"].status == AssignmentStatus.NOT_STARTED
    assert assignments["Tugas 0 Terlambat"].status == AssignmentStatus.OVERDUE
    assert assignments["Tugas Presentasi"].status == AssignmentStatus.COMPLETED
    assert _naive(assignments["Tugas 1 Aljabar"].deadline) == datetime(2027, 1, 4, 17, 0)
    assert _naive(assignments["Tugas 1 Aljabar"].created_at_source) == datetime(2026, 12, 27, 17, 0)
    assert assignments["Tugas 1 Aljabar"].description == "Tentukan determinan matriks berikut."
    assert assignments["Tugas Presentasi"].priority == "normal"

    history = db_session.query(SyncHistory).all()
    assert len(history) == 1
    assert history[0].status == SyncStatus.COMPLETED
    assert history[0].records_processed == 11
    assert history[0].error_message is None

    from core.database.models import ActivityLog
    logs = db_session.query(ActivityLog).filter_by(module="AcademicMonitor").all()
    assert any(log.action == "sync" for log in logs)

    visited = monitor.browser_manager.page.visited
    assert visited[0] == f"{BASE}/my/"
    assert f"{BASE}/course/view.php?id=101" in visited
    assert f"{BASE}/mod/assign/view.php?id=5001" in visited
    assert visited[-1] == f"{BASE}/my/"


def test_sync_is_idempotent_and_preserves_user_status(db_session):
    monitor = _make_monitor()
    asyncio.run(monitor.sync(db_session, now=FIXED_NOW))

    assignment = db_session.query(Assignment).filter_by(title="Tugas 1 Aljabar").first()
    assignment.status = AssignmentStatus.IN_PROGRESS
    assignment.priority = "high"
    db_session.commit()

    later = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)
    result = asyncio.run(monitor.sync(db_session, now=later))

    assert result["status"] == "completed"
    assert result["errors"] == []
    assert db_session.query(Course).count() == 2
    assert db_session.query(Assignment).count() == 3
    assert db_session.query(Material).count() == 6

    db_session.expire_all()
    refreshed = db_session.query(Assignment).filter_by(title="Tugas 1 Aljabar").first()
    assert refreshed.status == AssignmentStatus.IN_PROGRESS
    assert refreshed.priority == "high"
    assert _naive(refreshed.last_synced_at) == datetime(2027, 1, 2, 10, 0)


def test_sync_limits_courses_and_assignments(db_session):
    monitor = _make_monitor()
    result = asyncio.run(
        monitor.sync(
            db_session,
            max_courses=1,
            max_assignments_per_course=1,
            now=FIXED_NOW,
        )
    )
    assert result["courses_synced"] == 1
    assert result["assignments_synced"] == 1
    assert result["materials_synced"] == 5
    assert [c.course_code for c in db_session.query(Course).all()] == ["MOODLE-101"]
    assert [a.title for a in db_session.query(Assignment).all()] == ["Tugas 1 Aljabar"]


def test_sync_partial_failure_records_error_and_continues(db_session):
    pages = _pages()
    pages.pop(f"{BASE}/mod/assign/view.php?id=5001")
    monitor = _make_monitor(pages=pages)

    result = asyncio.run(monitor.sync(db_session, max_courses=1, now=FIXED_NOW))

    assert result["status"] == "completed"
    assert result["courses_synced"] == 1
    assert result["assignments_synced"] == 1
    assert len(result["errors"]) == 1
    assert "assignment 5001" in result["errors"][0]
    assert db_session.query(Assignment).filter_by(title="Tugas 0 Terlambat").first() is not None
    assert db_session.query(Assignment).filter_by(title="Tugas 1 Aljabar").first() is None
    history = db_session.query(SyncHistory).one()
    assert history.status == SyncStatus.COMPLETED
    assert "assignment 5001" in history.error_message


def test_sync_empty_dashboard_fails_sync_history(db_session):
    from browser.academic_monitor import MonitorError
    pages = _pages()
    pages[f"{BASE}/my/"] = "<html><body><h1>No courses</h1></body></html>"
    monitor = _make_monitor(pages=pages)
    with pytest.raises(MonitorError) as exc_info:
        asyncio.run(monitor.sync(db_session, now=FIXED_NOW))
    assert exc_info.value.status_code == 409
    history = db_session.query(SyncHistory).one()
    assert history.status == SyncStatus.FAILED
    assert "No courses found" in history.error_message


# --- API ---
def test_monitor_sync_endpoint(client):
    from main import app
    from core.api.v1.monitor_routes import get_academic_monitor

    monitor = _make_monitor()
    app.dependency_overrides[get_academic_monitor] = lambda: monitor

    response = client.post(
        "/api/v1/monitor/sync",
        json={"max_courses": 1, "max_assignments_per_course": 1},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["courses_synced"] == 1
    assert payload["assignments_synced"] == 1
    assert payload["materials_synced"] == 5
    assert payload["records_processed"] == 7
    assert payload["errors"] == []

    courses = client.get("/api/v1/courses").json()
    assert [c["course_code"] for c in courses] == ["MOODLE-101"]
    assignments = client.get("/api/v1/assignments").json()
    assert [a["title"] for a in assignments] == ["Tugas 1 Aljabar"]
    materials = client.get("/api/v1/materials").json()
    assert len(materials) == 5
    history = client.get("/api/v1/monitoring/history").json()
    assert history[0]["status"] == "completed"
    logs = client.get("/api/v1/logs").json()
    assert any(log["action"] == "sync" and log["module"] == "AcademicMonitor" for log in logs)


def test_monitor_sync_endpoint_requires_browser(client):
    from main import app
    from core.api.v1.monitor_routes import get_academic_monitor

    monitor = _make_monitor(running=False)
    app.dependency_overrides[get_academic_monitor] = lambda: monitor

    response = client.post("/api/v1/monitor/sync", json={})
    assert response.status_code == 409
    assert "Browser is not running" in response.json()["detail"]


def test_monitor_sync_endpoint_validates_request(client):
    from main import app
    from core.api.v1.monitor_routes import get_academic_monitor

    app.dependency_overrides[get_academic_monitor] = lambda: _make_monitor()
    response = client.post("/api/v1/monitor/sync", json={"max_courses": 0})
    assert response.status_code == 422
