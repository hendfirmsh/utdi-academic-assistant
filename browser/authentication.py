"""Authentication manager for E-Learning UTDI."""
from enum import Enum
from typing import Optional
from core.logging_manager import logger
from core.security import SecurityManager


class AuthStatus(str, Enum):
    NOT_INITIALIZED = "not_initialized"
    BROWSER_READY = "browser_ready"
    WAITING_FOR_MANUAL_LOGIN = "waiting_for_manual_login"
    AUTHENTICATED = "authenticated"
    SESSION_EXPIRED = "session_expired"
    AUTHENTICATION_FAILED = "authentication_failed"
    BROWSER_ERROR = "browser_error"


class AuthenticationManager:
    ELEARNING_URL = "https://elearning.utdi.ac.id/"
    CLOUDFLARE_TITLE_INDICATORS = (
        "just a moment",
        "performing security verification",
        "security verification",
        "attention required",
        "cloudflare",
    )

    def __init__(self, browser_manager, session_manager):
        self.browser_manager = browser_manager
        self.session_manager = session_manager
        self.status = AuthStatus.NOT_INITIALIZED
        self.current_url = ""

    @classmethod
    def _is_cloudflare_challenge(cls, title: str, url: str) -> bool:
        title_lower = (title or "").lower()
        url_lower = (url or "").lower()
        if any(indicator in title_lower for indicator in cls.CLOUDFLARE_TITLE_INDICATORS):
            return True
        if "challenges.cloudflare.com" in url_lower or "/cdn-cgi/challenge-platform" in url_lower:
            return True
        return False

    async def start_authentication(self) -> AuthStatus:
        try:
            started = await self.browser_manager.start_browser(
                persistent=True,
                user_data_dir=str(self.session_manager.profile_dir),
            )
            if not started:
                self.status = AuthStatus.BROWSER_ERROR
                return self.status
            self.status = AuthStatus.BROWSER_READY
            page = self.browser_manager.get_page()
            if page is None:
                self.status = AuthStatus.BROWSER_ERROR
                return self.status
            await page.goto(self.ELEARNING_URL, timeout=self.browser_manager.timeout)
            self.current_url = page.url
            status = await self.check_authentication()
            if status != AuthStatus.AUTHENTICATED:
                logger.info("Waiting for manual login / Cloudflare verification")
            return status
        except Exception as e:
            logger.error(f"Authentication start failed: {SecurityManager.sanitize_log(str(e))}")
            self.status = AuthStatus.BROWSER_ERROR
            return self.status

    async def _get_login_signals(self, page) -> dict:
        """Read DOM evidence of login state (Moodle): logout link/menu vs login form/link/text."""
        try:
            return await page.evaluate(
                """() => {
                    const body = (document.body && document.body.innerText ? document.body.innerText : '').toLowerCase();
                    const hasLogout =
                        !!document.querySelector('a[href*="login/logout.php"]') ||
                        !!document.querySelector('[data-region="user-menu"]') ||
                        body.includes('you are logged in as');
                    const hasLoginForm = !!document.querySelector(
                        'form#login, input[name="username"], input[name="password"]'
                    );
                    let hasLoginLink = false;
                    for (const a of document.querySelectorAll('a[href*="login/index.php"]')) {
                        const text = (a.innerText || '').trim().toLowerCase();
                        if (text.includes('log in') || text.includes('masuk') || text.includes('login')) {
                            hasLoginLink = true;
                            break;
                        }
                    }
                    const notLoggedIn = body.includes('you are not logged in');
                    return { hasLogout, hasLoginForm, hasLoginLink, notLoggedIn };
                }"""
            ) or {}
        except Exception:
            return {}

    async def check_authentication(self) -> AuthStatus:
        try:
            page = self.browser_manager.get_page()
            if page is None or page.is_closed():
                self.status = AuthStatus.BROWSER_ERROR
                return self.status
            self.current_url = page.url
            title = await page.title()
            if self._is_cloudflare_challenge(title, self.current_url):
                self.status = AuthStatus.WAITING_FOR_MANUAL_LOGIN
            elif (
                "login" in self.current_url.lower()
                or "login" in title.lower()
                or "masuk" in title.lower()
            ):
                self.status = AuthStatus.WAITING_FOR_MANUAL_LOGIN
            else:
                signals = await self._get_login_signals(page)
                on_elearning = self.session_manager.check_session(page)
                positively_authenticated = (
                    on_elearning
                    and bool(signals.get("hasLogout"))
                    and not signals.get("hasLoginForm")
                    and not signals.get("hasLoginLink")
                    and not signals.get("notLoggedIn")
                )
                if positively_authenticated:
                    self.status = AuthStatus.AUTHENTICATED
                else:
                    self.status = AuthStatus.WAITING_FOR_MANUAL_LOGIN
            return self.status
        except Exception as e:
            logger.error(f"Auth check failed: {SecurityManager.sanitize_log(str(e))}")
            self.status = AuthStatus.BROWSER_ERROR
            return self.status

    async def confirm_authentication(self) -> AuthStatus:
        status = await self.check_authentication()
        if status == AuthStatus.AUTHENTICATED:
            logger.info("Authentication confirmed by user")
        return status

    async def stop(self):
        await self.browser_manager.close_browser()
        self.status = AuthStatus.NOT_INITIALIZED
        self.current_url = ""

    def get_status(self) -> dict:
        return {
            "status": self.status.value,
            "url": self.current_url,
            "authenticated": self.status == AuthStatus.AUTHENTICATED,
        }
