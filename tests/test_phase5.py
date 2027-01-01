"""Phase 5 tests: submission workflow, notifications, reports (isolated DB & files)."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from core.database.models import (
    ActivityLog,
    Assignment,
    AssignmentStatus,
    Course,
    Submission,
    SubmissionStatus,
)
from core.services.notification_service import NotificationError, NotificationService
from core.services.report_service import ReportService
from core.services.submission_workflow_service import (
    SubmissionWorkflowError,
    SubmissionWorkflowService,
)

NOW = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)  # 17:00 WIB


def _make_course(db_session, code="IF101", name="Pemrograman"):
    course = Course(course_code=code, course_name=name)
    db_session.add(course)
    db_session.commit()
    db_session.refresh(course)
    return course


def _make_assignment(
    db_session,
    course,
    title,
    *,
    deadline=None,
    status=AssignmentStatus.NOT_STARTED,
    assignment_url=None,
):
    assignment = Assignment(
        course_id=course.id,
        title=title,
        deadline=deadline,
        status=status,
        assignment_url=assignment_url,
    )
    db_session.add(assignment)
    db_session.commit()
    db_session.refresh(assignment)
    return assignment


def _make_submission(db_session, assignment, **overrides):
    payload = {"assignment_id": assignment.id}
    payload.update(overrides)
    submission = Submission(**payload)
    db_session.add(submission)
    db_session.commit()
    db_session.refresh(submission)
    return submission


def _seed_deadline_set(db_session):
    course = _make_course(db_session)
    assignments = {
        "overdue": _make_assignment(
            db_session, course, "Overdue", deadline=NOW - timedelta(days=1)
        ),
        "today": _make_assignment(
            db_session,
            course,
            "Due Today",
            deadline=datetime(2027, 1, 1, 16, 59, tzinfo=timezone.utc),
        ),
        "soon": _make_assignment(
            db_session, course, "Due Soon", deadline=NOW + timedelta(days=2)
        ),
        "upcoming": _make_assignment(
            db_session, course, "Upcoming", deadline=NOW + timedelta(days=5)
        ),
        "later": _make_assignment(
            db_session, course, "Later", deadline=NOW + timedelta(days=20)
        ),
        "none": _make_assignment(db_session, course, "No Deadline"),
        "completed": _make_assignment(
            db_session,
            course,
            "Completed",
            deadline=NOW - timedelta(days=2),
            status=AssignmentStatus.COMPLETED,
        ),
    }
    return course, assignments


# --- Submission workflow service ---
def test_submission_workflow_happy_path_and_manual_upload(db_session, tmp_path):
    allowed = tmp_path / "submissions"
    allowed.mkdir()
    artifact = allowed / "laporan.pdf"
    artifact.write_bytes(b"%PDF-1.4 dummy")

    course = _make_course(db_session)
    assignment = _make_assignment(
        db_session,
        course,
        "Laporan Praktikum",
        assignment_url="https://elearning.utdi.ac.id/mod/assign/view.php?id=10",
    )
    submission = _make_submission(db_session, assignment)
    service = SubmissionWorkflowService(db_session, allowed_dir=allowed)

    prepared = service.prepare_submission(
        submission.id, file_path="laporan.pdf"
    )
    assert prepared.verification_status == "pending_approval"
    assert prepared.submission_status == SubmissionStatus.NOT_SUBMITTED
    assert Path(prepared.submitted_file) == artifact.resolve()
    assert prepared.submission_url == assignment.assignment_url
    assert prepared.submitted_at is None

    # Cannot confirm upload before explicit human approval.
    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.confirm_uploaded(submission.id, now=NOW)
    assert excinfo.value.status_code == 409

    approved = service.decide_submission(submission.id, approved=True)
    assert approved.verification_status == "approved"

    # Approval can only be decided once.
    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.decide_submission(submission.id, approved=False)
    assert excinfo.value.status_code == 409

    confirmed = service.confirm_uploaded(submission.id, now=NOW)
    assert confirmed.submission_status == SubmissionStatus.SUBMITTED
    assert confirmed.verification_status == "verified"
    assert confirmed.submitted_at.replace(tzinfo=timezone.utc) == NOW
    refreshed_assignment = db_session.get(Assignment, assignment.id)
    assert refreshed_assignment.status == AssignmentStatus.COMPLETED

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.confirm_uploaded(submission.id, now=NOW)
    assert excinfo.value.status_code == 409

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.prepare_submission(submission.id, file_path="laporan.pdf")
    assert excinfo.value.status_code == 409

    logs = db_session.query(ActivityLog).filter_by(module="SubmissionManager").all()
    actions = {log.action for log in logs}
    assert actions == {
        "prepare_submission",
        "approve_submission",
        "confirm_upload",
    }
    descriptions = " ".join(log.description or "" for log in logs)
    assert "dummy" not in descriptions
    assert "sesskey" not in descriptions.lower()


def test_submission_workflow_reject_and_url_validation(db_session, tmp_path):
    allowed = tmp_path / "submissions"
    allowed.mkdir()
    (allowed / "tugas.pdf").write_bytes(b"data")
    course = _make_course(db_session)
    assignment = _make_assignment(db_session, course, "Tugas Reject")
    submission = _make_submission(db_session, assignment)
    service = SubmissionWorkflowService(db_session, allowed_dir=allowed)

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.decide_submission(submission.id, approved=False)
    assert excinfo.value.status_code == 409

    prepared = service.prepare_submission(submission.id, file_path="tugas.pdf")
    assert prepared.verification_status == "pending_approval"
    rejected = service.decide_submission(submission.id, approved=False)
    assert rejected.verification_status == "rejected"
    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.decide_submission(submission.id, approved=False)
    assert excinfo.value.status_code == 409
    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.confirm_uploaded(submission.id, now=NOW)
    assert excinfo.value.status_code == 409

    for bad_url in ("javascript:alert(1)", "ftp://example.com/file", "x" * 501):
        with pytest.raises(SubmissionWorkflowError) as excinfo:
            service.prepare_submission(
                submission.id, file_path="tugas.pdf", submission_url=bad_url
            )
        assert excinfo.value.status_code == 422
    db_session.refresh(submission)
    assert submission.verification_status == "rejected"

    reprepared = service.prepare_submission(
        submission.id,
        file_path="tugas.pdf",
        submission_url="https://elearning.utdi.ac.id/mod/assign/view.php?id=9",
    )
    assert reprepared.verification_status == "pending_approval"
    assert reprepared.submission_url.endswith("id=9")


def test_submission_workflow_blocks_path_traversal_and_invalid_files(
    db_session, tmp_path
):
    allowed = tmp_path / "submissions"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("rahasia", encoding="utf-8")
    course = _make_course(db_session)
    assignment = _make_assignment(db_session, course, "Tugas Path")
    submission = _make_submission(db_session, assignment)
    service = SubmissionWorkflowService(db_session, allowed_dir=allowed)

    for bad_path in (
        str(outside),
        "../outside.txt",
        "missing.pdf",
        str(allowed / ".." / "outside.txt"),
    ):
        with pytest.raises(SubmissionWorkflowError) as excinfo:
            service.prepare_submission(submission.id, file_path=bad_path)
        assert excinfo.value.status_code == 422

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.prepare_submission(submission.id)
    assert excinfo.value.status_code == 422

    db_session.refresh(submission)
    assert submission.verification_status == "unverified"
    assert submission.submitted_file is None

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.prepare_submission(9999, file_path=str(outside))
    assert excinfo.value.status_code == 404


def test_submission_workflow_confirm_requires_approved_and_existing_record(
    db_session, tmp_path
):
    allowed = tmp_path / "submissions"
    allowed.mkdir()
    (allowed / "a.pdf").write_bytes(b"data")
    course = _make_course(db_session)
    assignment = _make_assignment(db_session, course, "Tugas Confirm")
    submission = _make_submission(db_session, assignment)
    service = SubmissionWorkflowService(db_session, allowed_dir=allowed)

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.confirm_uploaded(submission.id, now=NOW)
    assert excinfo.value.status_code == 409

    with pytest.raises(SubmissionWorkflowError) as excinfo:
        service.decide_submission(9999, approved=True)
    assert excinfo.value.status_code == 404


# --- Notifications ---
def test_notification_build_filters_and_messages(db_session):
    _course, assignments = _seed_deadline_set(db_session)
    service = NotificationService(db_session)

    result = service.build_deadlines(horizon_days=7, now=NOW)
    assert result["timezone"] == "Asia/Jakarta"
    assert result["horizon_days"] == 7
    titles = [item["title"] for item in result["notifications"]]
    assert titles == ["Overdue", "Due Today", "Due Soon", "Upcoming"]
    assert result["total"] == 4

    by_title = {item["title"]: item for item in result["notifications"]}
    assert by_title["Overdue"]["message"].startswith(
        "[TERLAMBAT] Overdue — IF101 — deadline"
    )
    assert "terlambat 24 jam" in by_title["Overdue"]["message"]
    assert "[HARI INI]" in by_title["Due Today"]["message"]
    assert "[SEGERA]" in by_title["Due Soon"]["message"]
    assert "WIB" in by_title["Due Soon"]["message"]

    without_overdue = service.build_deadlines(
        horizon_days=7, include_overdue=False, now=NOW
    )
    assert [item["title"] for item in without_overdue["notifications"]] == [
        "Due Today",
        "Due Soon",
        "Upcoming",
    ]

    short_horizon = service.build_deadlines(horizon_days=1, now=NOW)
    assert [item["title"] for item in short_horizon["notifications"]] == [
        "Overdue",
        "Due Today",
    ]

    with pytest.raises(NotificationError) as excinfo:
        service.build_deadlines(horizon_days=0, now=NOW)
    assert excinfo.value.status_code == 422


def test_notification_sanitizes_message(db_session):
    course = _make_course(db_session)
    _make_assignment(
        db_session,
        course,
        "Tugas password=rahasia",
        deadline=NOW + timedelta(days=1),
    )
    service = NotificationService(db_session)
    result = service.build_deadlines(horizon_days=7, now=NOW)
    message = result["notifications"][0]["message"]
    assert "rahasia" not in message
    assert "password=***" in message


def test_notification_dispatch_logs_safely(db_session, monkeypatch):
    emitted = []

    class StubLogger:
        def info(self, message):
            emitted.append(message)

    monkeypatch.setattr(
        "core.services.notification_service.logger", StubLogger()
    )
    course = _make_course(db_session)
    _make_assignment(
        db_session,
        course,
        "Tugas Normal",
        deadline=NOW + timedelta(days=1),
    )
    service = NotificationService(db_session)

    preview = service.dispatch(horizon_days=7, dry_run=True, now=NOW)
    assert preview["dry_run"] is True
    assert preview["channel"] == "console"
    assert preview["dispatched_count"] == 0
    assert emitted == []

    dry_logs = db_session.query(ActivityLog).filter_by(
        module="NotificationManager"
    ).all()
    assert dry_logs == []

    sent = service.dispatch(horizon_days=7, dry_run=False, now=NOW)
    assert sent["dispatched_count"] == 1
    assert len(emitted) == 1
    assert "Tugas Normal" in emitted[0]
    logs = db_session.query(ActivityLog).filter_by(module="NotificationManager").all()
    assert len(logs) == 1
    assert logs[0].action == "notify_deadline"
    assert "1 deadline notifications" in logs[0].description
    assert "Tugas Normal" not in logs[0].description


# --- Reports ---
def test_daily_and_weekly_reports(db_session):
    _course, _assignments = _seed_deadline_set(db_session)
    service = ReportService(db_session)

    daily = service.daily_report(now=NOW)
    assert daily["report_type"] == "daily"
    assert daily["timezone"] == "Asia/Jakarta"
    assert daily["period_start"] == datetime(
        2026, 12, 31, 17, 0, tzinfo=timezone.utc
    )
    assert daily["period_end"] == datetime(2027, 1, 1, 17, 0, tzinfo=timezone.utc)
    assert [item["title"] for item in daily["items"]] == ["Overdue", "Due Today"]
    assert daily["summary"]["total_assignments"] == 7
    assert "Laporan Harian Akademik" in daily["text"]
    assert "Overdue" in daily["text"]

    weekly = service.weekly_report(now=NOW)
    assert weekly["report_type"] == "weekly"
    assert weekly["period_start"] == datetime(
        2026, 12, 31, 17, 0, tzinfo=timezone.utc
    )
    assert weekly["period_end"] == datetime(2027, 1, 7, 17, 0, tzinfo=timezone.utc)
    assert [item["title"] for item in weekly["items"]] == [
        "Overdue",
        "Due Today",
        "Due Soon",
        "Upcoming",
    ]
    assert len(weekly["text"]) <= 4000
    assert "Laporan Mingguan Akademik" in weekly["text"]


def test_reports_empty_database(db_session):
    service = ReportService(db_session)
    daily = service.daily_report(now=NOW)
    assert daily["items"] == []
    assert "Tidak ada tugas" in daily["text"]
    weekly = service.weekly_report(now=NOW)
    assert weekly["items"] == []
    assert weekly["summary"]["total_assignments"] == 0


# --- API ---
def _api_create_course(client, code="IF101", name="Pemrograman"):
    response = client.post(
        "/api/v1/courses", json={"course_code": code, "course_name": name}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _api_create_assignment(client, course_id, title, **overrides):
    response = client.post(
        "/api/v1/assignments",
        json={"course_id": course_id, "title": title, **overrides},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_submission_workflow_api(client, temp_engine, tmp_path):
    from main import app
    from core.api.v1.workflow_routes import get_submission_workflow_service

    allowed = tmp_path / "submissions"
    allowed.mkdir()
    (allowed / "tugas.pdf").write_bytes(b"%PDF-1.4")
    _engine, Session = temp_engine

    def override_service():
        session = Session()
        try:
            yield SubmissionWorkflowService(session, allowed_dir=allowed)
        finally:
            session.close()

    app.dependency_overrides[get_submission_workflow_service] = override_service
    try:
        course = _api_create_course(client)
        assignment = _api_create_assignment(
            client,
            course["id"],
            "Tugas API",
            assignment_url="https://elearning.utdi.ac.id/mod/assign/view.php?id=1",
        )
        created = client.post(
            "/api/v1/submissions", json={"assignment_id": assignment["id"]}
        )
        assert created.status_code == 201, created.text
        submission_id = created.json()["id"]

        bad_prepare = client.post(
            f"/api/v1/submissions/{submission_id}/prepare",
            json={"file_path": "../escape.txt"},
        )
        assert bad_prepare.status_code == 422

        prepared = client.post(
            f"/api/v1/submissions/{submission_id}/prepare",
            json={"file_path": "tugas.pdf"},
        )
        assert prepared.status_code == 200, prepared.text
        assert prepared.json()["verification_status"] == "pending_approval"

        early_confirm = client.post(
            f"/api/v1/submissions/{submission_id}/confirm-uploaded", json={}
        )
        assert early_confirm.status_code == 409

        approved = client.post(f"/api/v1/submissions/{submission_id}/approve")
        assert approved.status_code == 200, approved.text
        assert approved.json()["verification_status"] == "approved"

        confirmed = client.post(
            f"/api/v1/submissions/{submission_id}/confirm-uploaded", json={}
        )
        assert confirmed.status_code == 200, confirmed.text
        body = confirmed.json()
        assert body["submission_status"] == "submitted"
        assert body["verification_status"] == "verified"
        assert body["submitted_at"] is not None

        assignment_after = client.get(f"/api/v1/assignments/{assignment['id']}")
        assert assignment_after.status_code == 200
        assert assignment_after.json()["status"] == "completed"

        missing = client.post("/api/v1/submissions/9999/prepare", json={})
        assert missing.status_code == 404
    finally:
        app.dependency_overrides.pop(get_submission_workflow_service, None)


def test_notification_and_report_api(client):
    course = _api_create_course(client)
    now = datetime.now(timezone.utc)
    _api_create_assignment(
        client,
        course["id"],
        "Segera Dikumpul",
        deadline=(now + timedelta(days=1)).isoformat(),
    )
    _api_create_assignment(
        client,
        course["id"],
        "Nanti Saja",
        deadline=(now + timedelta(days=20)).isoformat(),
    )

    preview = client.get(
        "/api/v1/notifications/deadlines",
        params={"horizon_days": 7, "include_overdue": "false"},
    )
    assert preview.status_code == 200, preview.text
    payload = preview.json()
    assert payload["total"] == 1
    assert payload["notifications"][0]["title"] == "Segera Dikumpul"
    assert "SEGERA" in payload["notifications"][0]["message"]

    dry = client.post(
        "/api/v1/notifications/dispatch",
        json={"horizon_days": 7, "include_overdue": False, "dry_run": True},
    )
    assert dry.status_code == 200, dry.text
    assert dry.json()["dispatched_count"] == 0
    assert dry.json()["dry_run"] is True

    sent = client.post(
        "/api/v1/notifications/dispatch",
        json={"horizon_days": 7, "include_overdue": False, "dry_run": False},
    )
    assert sent.status_code == 200, sent.text
    assert sent.json()["dispatched_count"] == 1
    logs = client.get("/api/v1/logs").json()
    assert any(
        log["module"] == "NotificationManager" and log["action"] == "notify_deadline"
        for log in logs
    )

    daily = client.get("/api/v1/reports/daily")
    assert daily.status_code == 200, daily.text
    assert daily.json()["report_type"] == "daily"
    assert "Laporan Harian Akademik" in daily.json()["text"]

    weekly = client.get("/api/v1/reports/weekly")
    assert weekly.status_code == 200, weekly.text
    weekly_body = weekly.json()
    assert weekly_body["report_type"] == "weekly"
    assert [item["title"] for item in weekly_body["items"]] == ["Segera Dikumpul"]
