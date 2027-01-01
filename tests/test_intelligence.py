"""Deadline & Assignment Intelligence tests (isolated DB, mocked AI HTTP)."""
import asyncio
from datetime import datetime, timedelta, timezone
import json

import httpx

from agent.ai_assignment_worker import (
    AIAssignmentWorker,
    AnalysisResult,
    redact_sensitive_text,
)
from core.database.models import (
    ActivityLog,
    Assignment,
    AssignmentAnalysis,
    AssignmentStatus,
    ChecklistItem,
    Course,
)
from core.services.assignment_intelligence_service import (
    AssignmentIntelligenceService,
)
from core.services.deadline_service import DeadlineIntelligenceService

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
    description=None,
    priority="normal",
):
    assignment = Assignment(
        course_id=course.id,
        title=title,
        description=description,
        deadline=deadline,
        status=status,
        priority=priority,
    )
    db_session.add(assignment)
    db_session.commit()
    db_session.refresh(assignment)
    return assignment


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


# --- Deadline Intelligence ---
def test_deadline_classification_and_sorting(db_session):
    _course, assignments = _seed_deadline_set(db_session)
    service = DeadlineIntelligenceService(db_session)

    result = service.get_deadlines(now=NOW)
    assert result["timezone"] == "Asia/Jakarta"
    assert result["total"] == 6  # completed excluded by default
    titles = [item["title"] for item in result["items"]]
    assert titles == [
        "Overdue", "Due Today", "Due Soon", "Upcoming", "Later", "No Deadline",
    ]

    by_title = {item["title"]: item for item in result["items"]}
    assert by_title["Overdue"]["urgency"] == "overdue"
    assert by_title["Overdue"]["is_overdue"] is True
    assert by_title["Overdue"]["suggested_priority"] == "critical"
    assert by_title["Due Today"]["urgency"] == "due_today"
    assert by_title["Due Today"]["suggested_priority"] == "critical"
    assert by_title["Due Soon"]["urgency"] == "due_soon"
    assert by_title["Due Soon"]["suggested_priority"] == "high"
    assert by_title["Upcoming"]["urgency"] == "upcoming"
    assert by_title["Upcoming"]["suggested_priority"] == "medium"
    assert by_title["Later"]["urgency"] == "later"
    assert by_title["Later"]["suggested_priority"] == "low"
    assert by_title["No Deadline"]["urgency"] == "no_deadline"
    assert by_title["No Deadline"]["suggested_priority"] == "normal"
    assert by_title["No Deadline"]["hours_remaining"] is None
    assert by_title["Overdue"]["hours_remaining"] == -24.0
    assert by_title["Due Soon"]["deadline"] == NOW + timedelta(days=2)
    assert by_title["Due Today"]["course_code"] == "IF101"
    # User priority must remain untouched by the computed suggestion.
    assert by_title["Overdue"]["priority"] == "normal"

    with_completed = service.get_deadlines(include_completed=True, now=NOW)
    assert with_completed["total"] == 7
    last = with_completed["items"][-1]
    assert last["title"] == "Completed"
    assert last["urgency"] == "completed"
    assert last["is_overdue"] is False

    limited = service.get_deadlines(limit=2, now=NOW)
    assert [item["title"] for item in limited["items"]] == ["Overdue", "Due Today"]
    assert limited["total"] == 6

    horizon = service.get_deadlines(horizon_days=3, now=NOW)
    assert [item["title"] for item in horizon["items"]] == [
        "Overdue", "Due Today", "Due Soon",
    ]

    by_course = service.get_deadlines(course_id=assignments["overdue"].course_id, now=NOW)
    assert by_course["total"] == 6


def test_deadline_uses_local_jakarta_date_for_due_today(db_session):
    course = _make_course(db_session)
    # 2027-01-01 16:30 UTC == 23:30 WIB on Jan 1.
    now = datetime(2027, 1, 1, 16, 30, tzinfo=timezone.utc)
    same_day = _make_assignment(
        db_session,
        course,
        "Before Midnight",
        deadline=datetime(2027, 1, 1, 16, 45, tzinfo=timezone.utc),
    )
    next_day = _make_assignment(
        db_session,
        course,
        "After Midnight",
        deadline=datetime(2027, 1, 1, 17, 30, tzinfo=timezone.utc),
    )
    service = DeadlineIntelligenceService(db_session)
    by_id = {item["assignment_id"]: item for item in service.get_deadlines(now=now)["items"]}
    assert by_id[same_day.id]["urgency"] == "due_today"
    assert by_id[next_day.id]["urgency"] == "due_soon"
    assert by_id[next_day.id]["suggested_priority"] == "critical"


def test_deadline_summary_counts(db_session):
    _seed_deadline_set(db_session)
    summary = DeadlineIntelligenceService(db_session).get_summary(now=NOW)
    assert summary["timezone"] == "Asia/Jakarta"
    assert summary["total_assignments"] == 7
    assert summary["active_assignments"] == 6
    assert summary["completed_assignments"] == 1
    assert summary["overdue"] == 1
    assert summary["due_today"] == 1
    assert summary["due_soon"] == 1
    assert summary["upcoming"] == 1
    assert summary["later"] == 1
    assert summary["no_deadline"] == 1
    assert summary["due_within_24h"] == 1
    assert summary["due_within_7d"] == 3
    assert summary["next_deadline"]["title"] == "Due Today"


def test_deadline_summary_next_deadline_none_when_only_overdue_or_none(db_session):
    course = _make_course(db_session)
    _make_assignment(db_session, course, "Old", deadline=NOW - timedelta(days=1))
    _make_assignment(db_session, course, "Undated")
    summary = DeadlineIntelligenceService(db_session).get_summary(now=NOW)
    assert summary["next_deadline"] is None
    assert summary["overdue"] == 1
    assert summary["no_deadline"] == 1


# --- AI Assignment Worker ---
def test_redact_sensitive_text():
    text = (
        "Kerjakan tugas. sesskey=SUPER_SECRET; MoodleSession=COOKIE_SECRET; "
        "password=hunter2; Bearer abc.def.ghi"
    )
    redacted = redact_sensitive_text(text)
    assert "Kerjakan tugas." in redacted
    assert "SUPER_SECRET" not in redacted
    assert "COOKIE_SECRET" not in redacted
    assert "hunter2" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "sesskey=***" in redacted


def test_ai_worker_local_analysis_and_fallback():
    worker = AIAssignmentWorker(provider="local")
    assert worker.resolve_provider() == "local"
    description = (
        "- Buat diagram UML\n"
        "- Tulis laporan minimal 5 halaman\n"
        "Kumpulkan paling lambat 10 Januari 2027."
    )
    result = asyncio.run(
        worker.analyze(
            title="Laporan Praktikum",
            description=description,
            course_name="MPPL",
            use_ai=True,
        )
    )
    assert result.used_ai is False
    assert result.provider == "local"
    assert result.model is None
    assert result.warning is not None and "local" in result.warning.lower()
    assert 3 <= len(result.checklist) <= 10
    assert any("Buat diagram UML" in step for step in result.checklist)
    assert any("Tulis laporan minimal 5 halaman" in step for step in result.checklist)
    assert any("paling lambat" in point.lower() for point in result.key_points)
    assert "Laporan Praktikum" in result.checklist[-1] or len(result.checklist) >= 3

    empty = asyncio.run(
        worker.analyze(title="Tugas Tanpa Deskripsi", description="", use_ai=True)
    )
    assert len(empty.checklist) >= 3
    assert "Tugas Tanpa Deskripsi" in empty.summary


def test_ai_worker_local_choice_without_keys():
    worker = AIAssignmentWorker(
        claude_api_key="your_claude_api_key_here",
        gemini_api_key="",
        provider="auto",
    )
    assert worker.resolve_provider() == "local"


def test_ai_worker_anthropic_request_redacts_and_parses():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        ai_payload = {
            "summary": "Membuat laporan praktikum.",
            "key_points": ["Minimal 5 halaman"],
            "checklist": ["Siapkan data", "Buat laporan", "Kumpulkan tugas"],
        }
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": json.dumps(ai_payload)}]},
        )

    worker = AIAssignmentWorker(
        claude_api_key="test-anthropic-key",
        provider="auto",
        model="test-model",
        transport=httpx.MockTransport(handler),
    )
    assert worker.resolve_provider() == "anthropic"
    result = asyncio.run(
        worker.analyze(
            title="Tugas Rahasia",
            description=(
                "Kerjakan laporan. sesskey=SUPER_SECRET_SESSKEY; "
                "MoodleSession=COOKIE_SECRET_VALUE; password=pw_SECRET"
            ),
            course_name="Keamanan",
            deadline=NOW + timedelta(days=2),
            use_ai=True,
        )
    )

    assert result.used_ai is True
    assert result.provider == "anthropic"
    assert result.model == "test-model"
    assert result.summary == "Membuat laporan praktikum."
    assert result.checklist == ["Siapkan data", "Buat laporan", "Kumpulkan tugas"]
    assert result.key_points == ["Minimal 5 halaman"]
    assert result.warning is None

    assert captured["url"] == "https://api.anthropic.com/v1/messages"
    assert captured["headers"]["x-api-key"] == "test-anthropic-key"
    assert captured["headers"]["anthropic-version"] == "2023-06-01"
    assert captured["body"]["model"] == "test-model"
    prompt = captured["body"]["messages"][0]["content"]
    assert "Kerjakan laporan." in prompt
    assert "Tugas Rahasia" in prompt
    assert "Keamanan" in prompt
    for secret in ("SUPER_SECRET_SESSKEY", "COOKIE_SECRET_VALUE", "pw_SECRET"):
        assert secret not in prompt
    assert "test-anthropic-key" not in prompt
    assert "sesskey=***" in prompt


def test_ai_worker_gemini_request_and_fenced_json():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        ai_payload = {
            "summary": "Ringkasan Gemini.",
            "key_points": ["Poin 1"],
            "checklist": ["Langkah A", "Langkah B", "Langkah C"],
        }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "```json\n"
                                    + json.dumps(ai_payload)
                                    + "\n```"
                                }
                            ]
                        }
                    }
                ]
            },
        )

    worker = AIAssignmentWorker(
        gemini_api_key="test-gemini-key",
        provider="gemini",
        model="gemini-test-model",
        transport=httpx.MockTransport(handler),
    )
    assert worker.resolve_provider() == "gemini"
    result = asyncio.run(
        worker.analyze(
            title="Tugas Gemini",
            description="Buat ringkasan.",
            course_name="AI",
            use_ai=True,
        )
    )
    assert result.used_ai is True
    assert result.provider == "gemini"
    assert result.checklist == ["Langkah A", "Langkah B", "Langkah C"]

    assert captured["url"].endswith(
        "/v1beta/models/gemini-test-model:generateContent"
    )
    assert captured["headers"]["x-goog-api-key"] == "test-gemini-key"
    prompt = captured["body"]["contents"][0]["parts"][0]["text"]
    assert "Buat ringkasan." in prompt
    assert "test-gemini-key" not in prompt


def test_ai_worker_falls_back_on_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "boom"})

    worker = AIAssignmentWorker(
        claude_api_key="test-key",
        provider="anthropic",
        transport=httpx.MockTransport(handler),
    )
    result = asyncio.run(
        worker.analyze(
            title="Tugas Error",
            description="Kerjakan tugas ini.",
            use_ai=True,
        )
    )
    assert result.used_ai is False
    assert result.provider == "local"
    assert result.warning == "AI analysis failed; using local heuristic analysis."
    assert "test-key" not in (result.warning or "")
    assert len(result.checklist) >= 3


def test_ai_worker_use_ai_false_skips_provider_call():
    called = {"count": 0}

    class CountingWorker(AIAssignmentWorker):
        async def _call_provider(self, provider, model, prompt):
            called["count"] += 1
            return "{}"

    worker = CountingWorker(claude_api_key="test-key", provider="anthropic")
    result = asyncio.run(
        worker.analyze(
            title="Tugas",
            description="Kerjakan tugas.",
            use_ai=False,
        )
    )
    assert called["count"] == 0
    assert result.used_ai is False
    assert result.warning is None


# --- Assignment Intelligence service ---
def test_service_analyze_persists_and_preserves_checklist_completion(db_session):
    course = _make_course(db_session)
    assignment = _make_assignment(
        db_session,
        course,
        "Laporan Praktikum",
        description=(
            "- Siapkan data praktikum\n"
            "- Buat laporan minimal 5 halaman\n"
            "Kumpulkan paling lambat 10 Januari 2027."
        ),
        deadline=NOW + timedelta(days=5),
    )
    service = AssignmentIntelligenceService(db_session)
    worker = AIAssignmentWorker(provider="local")

    initial_detail = service.get_detail(assignment.id, now=NOW)
    assert initial_detail["analysis"] is None
    assert initial_detail["checklist"] == []
    assert initial_detail["deadline_info"]["urgency"] == "upcoming"
    assert initial_detail["assignment"]["title"] == "Laporan Praktikum"

    first = asyncio.run(
        service.analyze_assignment(
            assignment.id, worker, use_ai=False, now=NOW
        )
    )
    assert first is not None
    assert first["from_cache"] is False
    assert first["warning"] is None
    assert first["analysis"]["provider"] == "local"
    assert first["analysis"]["model"] is None
    assert first["analysis"]["summary"]
    assert first["analysis"]["key_points"]
    assert 3 <= len(first["checklist"]) <= 10
    assert all(item["source"] == "heuristic" for item in first["checklist"])
    assert all(item["completed"] is False for item in first["checklist"])
    assert db_session.query(AssignmentAnalysis).count() == 1
    initial_item_count = db_session.query(ChecklistItem).count()

    cached = asyncio.run(
        service.analyze_assignment(assignment.id, worker, use_ai=False, now=NOW)
    )
    assert cached["from_cache"] is True
    assert cached["analysis"]["id"] == first["analysis"]["id"]
    assert db_session.query(ChecklistItem).count() == initial_item_count

    first_item = first["checklist"][0]
    updated = service.update_checklist_item(first_item["id"], True)
    assert updated["completed"] is True
    assert db_session.get(ChecklistItem, first_item["id"]).completed is True

    refreshed = asyncio.run(
        service.analyze_assignment(
            assignment.id, worker, use_ai=False, force=True, now=NOW
        )
    )
    assert refreshed["from_cache"] is False
    assert db_session.query(AssignmentAnalysis).count() == 1
    assert db_session.query(ChecklistItem).count() == len(refreshed["checklist"])
    preserved = {
        item["text"]: item["completed"] for item in refreshed["checklist"]
    }
    assert preserved[first_item["text"]] is True

    logs = db_session.query(ActivityLog).filter_by(module="AssignmentIntelligence").all()
    assert {log.action for log in logs} >= {"analyze", "checklist_update"}
    serialized_logs = " ".join(log.description or "" for log in logs)
    assert "Siapkan data praktikum" not in serialized_logs
    assert "sesskey" not in serialized_logs.lower()


def test_service_analysis_uses_ai_worker_output(db_session):
    course = _make_course(db_session)
    assignment = _make_assignment(
        db_session, course, "Tugas AI", description="Buat program."
    )

    class StubWorker:
        async def analyze(self, **kwargs):
            return AnalysisResult(
                summary="Ringkasan AI.",
                key_points=["Poin A", "Poin B"],
                checklist=["Langkah 1", "Langkah 2", "Langkah 3"],
                provider="anthropic",
                model="claude-test",
                used_ai=True,
            )

    service = AssignmentIntelligenceService(db_session)
    result = asyncio.run(
        service.analyze_assignment(assignment.id, StubWorker(), now=NOW)
    )
    assert result["analysis"]["provider"] == "anthropic"
    assert result["analysis"]["model"] == "claude-test"
    assert result["analysis"]["key_points"] == ["Poin A", "Poin B"]
    assert [item["text"] for item in result["checklist"]] == [
        "Langkah 1", "Langkah 2", "Langkah 3",
    ]
    assert all(item["source"] == "ai" for item in result["checklist"])


def test_service_missing_assignment_and_checklist(db_session):
    service = AssignmentIntelligenceService(db_session)
    assert service.get_detail(9999) is None
    assert service.update_checklist_item(9999, True) is None
    worker = AIAssignmentWorker(provider="local")
    assert asyncio.run(service.analyze_assignment(9999, worker)) is None


def test_deleting_assignment_cascades_analysis_and_checklist(db_session):
    course = _make_course(db_session)
    assignment = _make_assignment(
        db_session, course, "Akan Dihapus", description="Buat laporan."
    )
    service = AssignmentIntelligenceService(db_session)
    asyncio.run(
        service.analyze_assignment(
            assignment.id,
            AIAssignmentWorker(provider="local"),
            use_ai=False,
            now=NOW,
        )
    )
    assert db_session.query(AssignmentAnalysis).count() == 1
    assert db_session.query(ChecklistItem).count() >= 3

    db_session.delete(assignment)
    db_session.commit()
    assert db_session.query(AssignmentAnalysis).count() == 0
    assert db_session.query(ChecklistItem).count() == 0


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


def test_intelligence_deadlines_and_summary_endpoints(client):
    course = _api_create_course(client)
    now = datetime.now(timezone.utc)
    overdue = _api_create_assignment(
        client,
        course["id"],
        "Terlambat",
        deadline=(now - timedelta(days=1)).isoformat(),
    )
    due_soon = _api_create_assignment(
        client,
        course["id"],
        "Segera",
        deadline=(now + timedelta(days=2)).isoformat(),
    )
    undated = _api_create_assignment(client, course["id"], "Tanpa Deadline")
    completed = _api_create_assignment(
        client,
        course["id"],
        "Selesai",
        deadline=(now - timedelta(days=2)).isoformat(),
        status="completed",
    )

    deadlines = client.get("/api/v1/intelligence/deadlines")
    assert deadlines.status_code == 200, deadlines.text
    payload = deadlines.json()
    assert payload["total"] == 3
    assert [item["title"] for item in payload["items"]] == [
        "Terlambat", "Segera", "Tanpa Deadline",
    ]
    assert payload["items"][0]["assignment_id"] == overdue["id"]
    assert payload["items"][0]["urgency"] == "overdue"
    assert payload["items"][1]["assignment_id"] == due_soon["id"]
    assert payload["items"][2]["assignment_id"] == undated["id"]

    with_completed = client.get(
        "/api/v1/intelligence/deadlines",
        params={"include_completed": "true"},
    )
    assert with_completed.status_code == 200
    assert with_completed.json()["items"][-1]["assignment_id"] == completed["id"]
    assert with_completed.json()["items"][-1]["urgency"] == "completed"

    limited = client.get("/api/v1/intelligence/deadlines", params={"limit": 1})
    assert limited.status_code == 200
    assert len(limited.json()["items"]) == 1
    assert limited.json()["total"] == 3

    horizon = client.get(
        "/api/v1/intelligence/deadlines", params={"horizon_days": 1}
    )
    assert horizon.status_code == 200
    assert [item["assignment_id"] for item in horizon.json()["items"]] == [
        overdue["id"]
    ]

    bad = client.get(
        "/api/v1/intelligence/deadlines", params={"horizon_days": 0}
    )
    assert bad.status_code == 422

    summary = client.get("/api/v1/intelligence/summary")
    assert summary.status_code == 200, summary.text
    counts = summary.json()
    assert counts["total_assignments"] == 4
    assert counts["completed_assignments"] == 1
    assert counts["active_assignments"] == 3
    assert counts["overdue"] == 1
    assert counts["due_soon"] == 1
    assert counts["no_deadline"] == 1
    assert counts["next_deadline"]["assignment_id"] == due_soon["id"]


def test_intelligence_assignment_detail_analyze_checklist_api(client):
    from main import app
    from core.api.v1.intelligence_routes import get_ai_worker

    course = _api_create_course(client)
    assignment = _api_create_assignment(
        client,
        course["id"],
        "Tugas Analisis",
        description=(
            "- Siapkan data\n- Buat laporan\nKumpulkan paling lambat besok. "
            "sesskey=SECRET_VALUE"
        ),
        deadline=(datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
    )

    def local_worker():
        return AIAssignmentWorker(provider="local")

    app.dependency_overrides[get_ai_worker] = local_worker

    detail = client.get(f"/api/v1/intelligence/assignments/{assignment['id']}")
    assert detail.status_code == 200, detail.text
    detail_payload = detail.json()
    assert detail_payload["assignment"]["id"] == assignment["id"]
    assert detail_payload["course"]["id"] == course["id"]
    assert detail_payload["analysis"] is None
    assert detail_payload["checklist"] == []
    assert detail_payload["deadline_info"]["urgency"] == "due_soon"

    analyzed = client.post(
        f"/api/v1/intelligence/assignments/{assignment['id']}/analyze",
        json={"use_ai": False},
    )
    assert analyzed.status_code == 200, analyzed.text
    payload = analyzed.json()
    assert payload["from_cache"] is False
    assert payload["warning"] is None
    assert payload["analysis"]["provider"] == "local"
    assert payload["analysis"]["summary"]
    assert len(payload["checklist"]) >= 3
    assert all(item["completed"] is False for item in payload["checklist"])
    analysis_id = payload["analysis"]["id"]
    item_id = payload["checklist"][0]["id"]
    item_text = payload["checklist"][0]["text"]

    cached = client.post(
        f"/api/v1/intelligence/assignments/{assignment['id']}/analyze",
        json={"use_ai": False},
    )
    assert cached.status_code == 200
    assert cached.json()["from_cache"] is True
    assert cached.json()["analysis"]["id"] == analysis_id
    assert len(cached.json()["checklist"]) == len(payload["checklist"])

    toggled = client.patch(
        f"/api/v1/intelligence/checklist/{item_id}",
        json={"completed": True},
    )
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["completed"] is True

    detail_after = client.get(f"/api/v1/intelligence/assignments/{assignment['id']}")
    assert detail_after.status_code == 200
    after_items = {
        item["id"]: item for item in detail_after.json()["checklist"]
    }
    assert after_items[item_id]["completed"] is True

    reanalyzed = client.post(
        f"/api/v1/intelligence/assignments/{assignment['id']}/analyze",
        json={"use_ai": False, "force": True},
    )
    assert reanalyzed.status_code == 200, reanalyzed.text
    assert reanalyzed.json()["from_cache"] is False
    preserved = {
        item["text"]: item["completed"]
        for item in reanalyzed.json()["checklist"]
    }
    assert preserved[item_text] is True
    assert len(reanalyzed.json()["checklist"]) == len(payload["checklist"])

    missing_detail = client.get("/api/v1/intelligence/assignments/9999")
    assert missing_detail.status_code == 404
    missing_analyze = client.post(
        "/api/v1/intelligence/assignments/9999/analyze", json={"use_ai": False}
    )
    assert missing_analyze.status_code == 404
    missing_item = client.patch(
        "/api/v1/intelligence/checklist/9999", json={"completed": True}
    )
    assert missing_item.status_code == 404

    logs = client.get("/api/v1/logs").json()
    relevant = [log for log in logs if log["module"] == "AssignmentIntelligence"]
    assert any(log["action"] == "analyze" for log in relevant)
    assert any(log["action"] == "checklist_update" for log in relevant)
    log_text = " ".join(str(log) for log in relevant)
    assert "SECRET_VALUE" not in log_text
    assert "Siapkan data" not in log_text
