"""API integration tests against an isolated temporary database."""

COURSE_PAYLOAD = {
    "course_code": "IF101",
    "course_name": "Pemrograman",
    "lecturer": "Dosen",
    "semester": "1",
    "academic_year": "2026/2027",
}


def _create_course(client, **overrides):
    payload = {**COURSE_PAYLOAD, **overrides}
    response = client.post("/api/v1/courses", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _create_assignment(client, course_id, **overrides):
    payload = {"course_id": course_id, "title": "Tugas 1", **overrides}
    return client.post("/api/v1/assignments", json=payload)


def test_root_and_health(client):
    root = client.get("/")
    assert root.status_code == 200
    assert "UTDI" in root.json()["message"]

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    info = client.get("/api/v1/system/info")
    assert info.status_code == 200
    assert info.json()["timezone"] == "Asia/Jakarta"


def test_course_crud_and_duplicate(client):
    course = _create_course(client)
    assert course["course_code"] == "IF101"

    duplicate = client.post("/api/v1/courses", json=COURSE_PAYLOAD)
    assert duplicate.status_code == 409

    listing = client.get("/api/v1/courses")
    assert listing.status_code == 200
    assert [c["course_code"] for c in listing.json()] == ["IF101"]

    fetched = client.get(f"/api/v1/courses/{course['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["course_name"] == "Pemrograman"

    deleted = client.delete(f"/api/v1/courses/{course['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/courses/{course['id']}").status_code == 404


def test_assignment_flow_and_validation(client):
    course = _create_course(client)

    missing_course = _create_assignment(client, 9999)
    assert missing_course.status_code == 404

    invalid_status = _create_assignment(client, course["id"], status="bogus")
    assert invalid_status.status_code == 422

    created = _create_assignment(
        client, course["id"], deadline="2026-12-31T10:00:00Z"
    )
    assert created.status_code == 201, created.text
    assignment = created.json()
    assert assignment["status"] == "not_started"
    assert assignment["deadline"].startswith("2026-12-31T10:00:00")

    duplicate = _create_assignment(client, course["id"])
    assert duplicate.status_code == 409

    patched = client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        json={"status": "in_progress"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["status"] == "in_progress"

    invalid_patch = client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        json={"status": "bogus"},
    )
    assert invalid_patch.status_code == 422

    null_title = client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        json={"title": None},
    )
    assert null_title.status_code == 422

    missing_assignment = client.patch(
        "/api/v1/assignments/9999",
        json={"status": "completed"},
    )
    assert missing_assignment.status_code == 404

    filtered = client.get("/api/v1/assignments", params={"status": "in_progress"})
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1

    invalid_filter = client.get("/api/v1/assignments", params={"status": "bogus"})
    assert invalid_filter.status_code == 422

    clear_deadline = client.patch(
        f"/api/v1/assignments/{assignment['id']}",
        json={"deadline": None},
    )
    assert clear_deadline.status_code == 200
    assert clear_deadline.json()["deadline"] is None


def test_submission_and_material_validation(client):
    course = _create_course(client)
    assignment = _create_assignment(client, course["id"]).json()

    missing_assignment = client.post(
        "/api/v1/submissions", json={"assignment_id": 9999}
    )
    assert missing_assignment.status_code == 404

    bad_submission_status = client.post(
        "/api/v1/submissions",
        json={"assignment_id": assignment["id"], "submission_status": "bogus"},
    )
    assert bad_submission_status.status_code == 422

    submission = client.post(
        "/api/v1/submissions", json={"assignment_id": assignment["id"]}
    )
    assert submission.status_code == 201, submission.text
    assert submission.json()["submission_status"] == "not_submitted"

    fetched = client.get(f"/api/v1/submissions/{submission.json()['id']}")
    assert fetched.status_code == 200

    missing_course = client.post(
        "/api/v1/materials", json={"course_id": 9999, "title": "Slide"}
    )
    assert missing_course.status_code == 404

    bad_material_type = client.post(
        "/api/v1/materials",
        json={"course_id": course["id"], "title": "Slide", "material_type": "exe"},
    )
    assert bad_material_type.status_code == 422

    material = client.post(
        "/api/v1/materials",
        json={
            "course_id": course["id"],
            "title": "Slide",
            "material_type": "pdf",
            "source_url": "https://example.com/slide.pdf",
        },
    )
    assert material.status_code == 201, material.text
    assert material.json()["material_type"] == "pdf"

    materials = client.get("/api/v1/materials")
    assert materials.status_code == 200
    assert [m["title"] for m in materials.json()] == ["Slide"]


def test_monitoring_and_logs_endpoints(client):
    course = _create_course(client)
    _create_assignment(client, course["id"])

    summary = client.get("/api/v1/monitoring/summary")
    assert summary.status_code == 200
    assert summary.json() == {
        "total_courses": 1,
        "total_assignments": 1,
        "total_submissions": 0,
    }

    history = client.get("/api/v1/monitoring/history")
    assert history.status_code == 200
    assert history.json() == []

    logs = client.get("/api/v1/logs")
    assert logs.status_code == 200
    actions = {(entry["action"], entry["module"]) for entry in logs.json()}
    assert ("create", "CourseService") in actions
    assert ("create", "AssignmentService") in actions


def test_browser_status_endpoint_without_browser(client):
    status = client.get("/api/v1/browser/status")
    assert status.status_code == 200
    payload = status.json()
    assert payload["running"] is False
    assert payload["url"] == ""

    stopped = client.post("/api/v1/browser/stop")
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "stopped"
