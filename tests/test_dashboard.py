"""Dashboard frontend tests: local-only assets and route wiring."""
import re


def test_dashboard_html_served(client):
    for path in ("/dashboard", "/dashboard/"):
        response = client.get(path)
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/html")
        body = response.text
        assert "UTDI Academic" in body
        assert "/static/css/dashboard.css" in body
        assert "/static/js/dashboard.js" in body
        assert "data-view=\"overview\"" in body
        assert "data-view=\"deadlines\"" in body
        assert "data-view=\"reports\"" in body
        assert "data-view=\"sync\"" in body


def test_dashboard_has_no_external_assets(client):
    body = client.get("/dashboard").text
    # Tidak boleh ada stylesheet/script/gambar dari CDN eksternal.
    external_refs = re.findall(r'(?:src|href)="(https?://[^"]+)"', body)
    assert external_refs == []
    assert "cdn." not in body.lower()
    assert "@import" not in body

    css = client.get("/static/css/dashboard.css")
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert "http://" not in css.text
    assert "https://" not in css.text

    js = client.get("/static/js/dashboard.js")
    assert js.status_code == 200
    assert "javascript" in js.headers["content-type"]
    assert "cdn." not in js.text.lower()


def test_dashboard_local_static_assets(client):
    favicon = client.get("/static/favicon.svg")
    assert favicon.status_code == 200
    assert "svg" in favicon.headers["content-type"]

    missing = client.get("/static/js/tidak-ada.js")
    assert missing.status_code == 404


def test_root_keeps_json_and_links_dashboard(client):
    root = client.get("/")
    assert root.status_code == 200
    payload = root.json()
    assert "UTDI" in payload["message"]
    assert payload["dashboard"] == "/dashboard"
    assert payload["docs"] == "/docs"


def test_dashboard_analysis_defaults_to_local(client):
    js = client.get("/static/js/dashboard.js").text
    match = re.search(r'<input[^>]*id="analyze-use-ai"[^>]*>', js)
    assert match is not None
    assert "checked" not in match.group(0)
    assert "useAiCheckbox ? useAiCheckbox.checked : false" in js
    assert "use_ai: useAi" in js
    assert "function esc(" in js
