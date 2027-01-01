"""Phase 3 tests: Browser Manager, Authentication Manager, Session Manager (unit-level, isolated)."""
import asyncio
import pytest


AUTH_SIGNALS = {
    "hasLogout": True,
    "hasLoginForm": False,
    "hasLoginLink": False,
    "notLoggedIn": False,
}

GUEST_SIGNALS = {
    "hasLogout": False,
    "hasLoginForm": False,
    "hasLoginLink": True,
    "notLoggedIn": True,
}


class FakePage:
    def __init__(self, url="", title="", closed=False, signals=None):
        self.url = url
        self._title = title
        self._closed = closed
        self.signals = signals if signals is not None else {}

    def is_closed(self):
        return self._closed

    async def title(self):
        return self._title

    async def evaluate(self, script):
        return self.signals

    async def goto(self, url, timeout=None):
        self.url = url

    async def close(self):
        self._closed = True


class FakeBrowserManager:
    def __init__(self, page=None):
        self.page = page
        self.timeout = 30000

    def get_page(self):
        return self.page

    async def start_browser(self, persistent=False, user_data_dir=None):
        return self.page is not None

    async def close_browser(self):
        self.page = None
        return True


class TestBrowserManager:
    def test_browser_manager_init(self, monkeypatch):
        monkeypatch.setenv("BROWSER_HEADLESS", "false")
        monkeypatch.setenv("BROWSER_TIMEOUT", "30000")
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        assert bm.headless is False
        assert bm.timeout == 30000
        assert bm.page is None
        assert bm.is_running() is False

    def test_browser_channel_option(self, monkeypatch):
        monkeypatch.setenv("BROWSER_CHANNEL", "chrome")
        monkeypatch.setenv("BROWSER_ENGINE", "chromium")
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        assert bm.channel == "chrome"
        assert bm.engine == "chromium"
        assert bm._launch_options()["channel"] == "chrome"

        monkeypatch.setenv("BROWSER_CHANNEL", "chromium")
        bm_default = BrowserManager()
        assert "channel" not in bm_default._launch_options()

    def test_browser_cdp_url_option(self, monkeypatch):
        monkeypatch.setenv("BROWSER_CDP_URL", "http://127.0.0.1:9222")
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        assert bm.cdp_url == "http://127.0.0.1:9222"
        assert bm._connected_over_cdp is False

    def test_browser_status_when_not_started(self):
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        status = asyncio.run(bm.get_browser_status())
        assert status["running"] is False
        assert status["url"] == ""
        assert status["title"] == ""

    def test_close_browser_when_not_started(self):
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        assert asyncio.run(bm.close_browser()) is True
        assert bm.page is None
        assert bm.context is None
        assert bm.browser is None
        assert bm.playwright is None

    def test_close_browser_resets_state(self):
        from browser.browser_manager import BrowserManager
        bm = BrowserManager()
        bm.page = FakePage(url="https://elearning.utdi.ac.id/my/", title="Dashboard")
        assert bm.is_running() is True
        status = asyncio.run(bm.get_browser_status())
        assert status["running"] is True
        assert status["url"] == "https://elearning.utdi.ac.id/my/"
        assert status["title"] == "Dashboard"
        assert asyncio.run(bm.close_browser()) is True
        assert bm.page is None
        assert bm.is_running() is False
        status_after = asyncio.run(bm.get_browser_status())
        assert status_after["running"] is False
        assert status_after["url"] == ""


class TestAuthenticationManager:
    def _make_mgr(self, tmp_path, page=None):
        from browser.authentication import AuthenticationManager
        from browser.session_manager import SessionManager
        return AuthenticationManager(
            FakeBrowserManager(page),
            SessionManager(profile_dir=tmp_path / "profile"),
        )

    def test_status_not_initialized(self, tmp_path):
        mgr = self._make_mgr(tmp_path)
        assert mgr.get_status()["status"] == "not_initialized"
        assert mgr.get_status()["authenticated"] is False

    def test_get_status_shape(self, tmp_path):
        mgr = self._make_mgr(tmp_path)
        status = mgr.get_status()
        assert "status" in status
        assert "authenticated" in status
        assert "url" in status

    def test_cloudflare_challenge_waits_for_manual_login(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage("https://elearning.utdi.ac.id/", "Just a moment...")
        mgr = self._make_mgr(tmp_path, page)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.WAITING_FOR_MANUAL_LOGIN

    def test_login_page_waits_for_manual_login(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage("https://elearning.utdi.ac.id/login/index.php", "Log in to the site")
        mgr = self._make_mgr(tmp_path, page)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.WAITING_FOR_MANUAL_LOGIN

    def test_authenticated_dashboard(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage(
            "https://elearning.utdi.ac.id/my/", "Dashboard", signals=AUTH_SIGNALS
        )
        mgr = self._make_mgr(tmp_path, page)
        status = asyncio.run(mgr.confirm_authentication())
        assert status == AuthStatus.AUTHENTICATED
        assert mgr.get_status()["authenticated"] is True
        assert mgr.get_status()["status"] == "authenticated"

    def test_guest_root_page_is_not_treated_as_authenticated(self, tmp_path):
        """Regression: root URL without login must not be a false positive."""
        from browser.authentication import AuthStatus
        page = FakePage(
            "https://elearning.utdi.ac.id/",
            "E-Learning Universitas Teknologi Digital Indonesia",
            signals=GUEST_SIGNALS,
        )
        mgr = self._make_mgr(tmp_path, page)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.WAITING_FOR_MANUAL_LOGIN
        assert mgr.get_status()["authenticated"] is False

    def test_authenticated_requires_dom_evidence(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage("https://elearning.utdi.ac.id/my/", "Dashboard", signals={})
        mgr = self._make_mgr(tmp_path, page)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.WAITING_FOR_MANUAL_LOGIN

    def test_login_link_blocks_authentication(self, tmp_path):
        from browser.authentication import AuthStatus
        signals = {**AUTH_SIGNALS, "hasLoginLink": True}
        page = FakePage("https://elearning.utdi.ac.id/", "Dashboard", signals=signals)
        mgr = self._make_mgr(tmp_path, page)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.WAITING_FOR_MANUAL_LOGIN

    def test_missing_page_returns_browser_error(self, tmp_path):
        from browser.authentication import AuthStatus
        mgr = self._make_mgr(tmp_path, None)
        assert asyncio.run(mgr.check_authentication()) == AuthStatus.BROWSER_ERROR

    def test_start_authentication_reports_waiting(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage("about:blank", "Just a moment...")
        mgr = self._make_mgr(tmp_path, page)
        status = asyncio.run(mgr.start_authentication())
        assert status == AuthStatus.WAITING_FOR_MANUAL_LOGIN
        assert page.url == "https://elearning.utdi.ac.id/"

    def test_stop_resets_status(self, tmp_path):
        from browser.authentication import AuthStatus
        page = FakePage(
            "https://elearning.utdi.ac.id/my/", "Dashboard", signals=AUTH_SIGNALS
        )
        mgr = self._make_mgr(tmp_path, page)
        asyncio.run(mgr.check_authentication())
        assert mgr.status == AuthStatus.AUTHENTICATED
        asyncio.run(mgr.stop())
        assert mgr.status == AuthStatus.NOT_INITIALIZED
        assert mgr.current_url == ""


class TestSessionManager:
    def test_custom_profile_dir_used(self, tmp_path):
        from browser.session_manager import SessionManager
        profile = tmp_path / "profile"
        sm = SessionManager(profile_dir=profile)
        assert sm.profile_dir == profile
        assert profile.exists()
        assert sm.get_session_status()["profile_exists"] is True

    def test_clear_session_requires_confirmation(self, tmp_path):
        from browser.session_manager import SessionManager
        sm = SessionManager(profile_dir=tmp_path / "profile")
        (sm.profile_dir / "cookie.txt").write_text("x")
        assert sm.clear_session_with_confirmation(confirm=False) is False
        assert (sm.profile_dir / "cookie.txt").exists()

    def test_clear_session_with_confirmation(self, tmp_path):
        from browser.session_manager import SessionManager
        sm = SessionManager(profile_dir=tmp_path / "profile")
        (sm.profile_dir / "cookie.txt").write_text("x")
        assert sm.clear_session_with_confirmation(confirm=True) is True
        assert sm.profile_dir.exists()
        assert not (sm.profile_dir / "cookie.txt").exists()

    def test_default_profile_clear_refused_during_pytest(self, tmp_path, monkeypatch):
        from browser import session_manager as sm_module
        from browser.session_manager import SessionManager
        monkeypatch.setattr(sm_module, "get_project_root", lambda: tmp_path)
        monkeypatch.setenv("PYTEST_CURRENT_TEST", "test_default_profile_clear_refused")
        sm = SessionManager()  # default profile path, redirected under tmp_path
        marker = sm.profile_dir / "session.bin"
        marker.write_text("keep me")
        assert sm.clear_session_with_confirmation(confirm=True) is False
        assert marker.exists()


class TestAuthStatusEnum:
    def test_enum_values(self):
        from browser.authentication import AuthStatus
        assert AuthStatus.NOT_INITIALIZED.value == "not_initialized"
        assert AuthStatus.AUTHENTICATED.value == "authenticated"
        assert AuthStatus.SESSION_EXPIRED.value == "session_expired"
