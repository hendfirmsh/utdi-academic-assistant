"""Async Playwright browser manager for UTDI Academic Assistant."""
import os
from pathlib import Path
from typing import Optional
from playwright.async_api import (
    async_playwright, Browser, BrowserContext, Page, Playwright,
)
from core.logging_manager import logger
from core.security import SecurityManager


class BrowserManager:
    def __init__(self):
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.headless = os.getenv("BROWSER_HEADLESS", "false").lower() == "true"
        self.timeout = int(os.getenv("BROWSER_TIMEOUT", "30000"))
        self.channel = os.getenv("BROWSER_CHANNEL", "chromium").strip().lower()
        self.engine = os.getenv("BROWSER_ENGINE", "chromium").strip().lower()
        self.cdp_url = os.getenv("BROWSER_CDP_URL", "").strip()
        self._connected_over_cdp = False
        if self.engine not in ("chromium", "firefox", "webkit"):
            logger.warning(f"Unknown BROWSER_ENGINE '{self.engine}', falling back to chromium")
            self.engine = "chromium"

    def _browser_type(self):
        return getattr(self.playwright, self.engine)

    def _launch_options(self) -> dict:
        options = {"headless": self.headless, "timeout": self.timeout}
        # Empty/"chromium" means Playwright's bundled Chromium; other values use an
        # installed browser channel (e.g. "chrome", "msedge").
        if self.engine == "chromium" and self.channel not in ("", "chromium", "default"):
            options["channel"] = self.channel
        return options

    def is_running(self) -> bool:
        return self.page is not None and not self.page.is_closed()

    async def start_browser(self, persistent: bool = False, user_data_dir: str = None) -> bool:
        if self.is_running():
            logger.info("Browser already running")
            return True
        # Clean up any half-initialized / stale instance before starting fresh.
        if any(x is not None for x in (self.page, self.context, self.browser, self.playwright)):
            await self.close_browser()
        try:
            self.playwright = await async_playwright().start()
            if self.cdp_url:
                # Attach to an already-running, user-controlled browser (e.g. normal Chrome
                # launched with --remote-debugging-port). Never close its pages on disconnect.
                self.browser = await self.playwright.chromium.connect_over_cdp(
                    self.cdp_url,
                    timeout=self.timeout,
                )
                self._connected_over_cdp = True
                if self.browser.contexts:
                    self.context = self.browser.contexts[0]
                else:
                    self.context = await self.browser.new_context()
                pages = self.context.pages
                elearning_pages = [p for p in pages if "elearning.utdi.ac.id" in (p.url or "")]
                self.page = (
                    elearning_pages[0]
                    if elearning_pages
                    else (pages[0] if pages else await self.context.new_page())
                )
                self.page.set_default_timeout(self.timeout)
                logger.info(f"Connected to existing browser via CDP ({self.cdp_url})")
                return True
            browser_type = self._browser_type()
            options = self._launch_options()
            if persistent and user_data_dir:
                self.context = await browser_type.launch_persistent_context(
                    user_data_dir=user_data_dir,
                    **options,
                )
                self.browser = None
                self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
            else:
                self.browser = await browser_type.launch(**options)
                self.context = await self.browser.new_context()
                self.page = await self.context.new_page()
            self.page.set_default_timeout(self.timeout)
            logger.info(
                f"Browser started (engine={self.engine}, channel={self.channel}, headless={self.headless})"
            )
            return True
        except Exception as e:
            logger.error(f"Browser start failed: {SecurityManager.sanitize_log(str(e))}")
            await self.close_browser()
            return False

    async def close_browser(self) -> bool:
        """Close browser resources and always reset internal state to None."""
        ok = True
        try:
            if self._connected_over_cdp:
                # Only disconnect from the user's browser; keep it and its pages open so
                # the manual login session survives for the next attach.
                if self.playwright is not None:
                    try:
                        await self.playwright.stop()
                    except Exception as e:
                        ok = False
                        logger.warning(f"Playwright disconnect failed: {e}")
                logger.info("Disconnected from external browser (CDP)")
                return ok
            page, context, browser, playwright = self.page, self.context, self.browser, self.playwright
            if page is not None:
                try:
                    if not page.is_closed():
                        await page.close()
                except Exception as e:
                    ok = False
                    logger.warning(f"Browser page close failed: {e}")
            if context is not None:
                try:
                    await context.close()
                except Exception as e:
                    ok = False
                    logger.warning(f"Browser context close failed: {e}")
            if browser is not None:
                try:
                    await browser.close()
                except Exception as e:
                    ok = False
                    logger.warning(f"Browser close failed: {e}")
            if playwright is not None:
                try:
                    await playwright.stop()
                except Exception as e:
                    ok = False
                    logger.warning(f"Playwright stop failed: {e}")
            logger.info("Browser closed")
            return ok
        finally:
            self.page = None
            self.context = None
            self.browser = None
            self.playwright = None
            self._connected_over_cdp = False

    def get_page(self) -> Optional[Page]:
        return self.page

    async def navigate(self, url: str) -> bool:
        try:
            if not self.is_running():
                logger.error("No page available")
                return False
            await self.page.goto(url, timeout=self.timeout)
            logger.info(f"Navigated to: {url}")
            return True
        except Exception as e:
            logger.error(f"Navigation failed: {SecurityManager.sanitize_log(str(e))}")
            return False

    async def take_screenshot(self, path: str) -> bool:
        try:
            if not self.is_running():
                return False
            safe_path = SecurityManager.validate_path(path, Path(os.getcwd()))
            await self.page.screenshot(path=str(safe_path))
            logger.info(f"Screenshot saved: {safe_path}")
            return True
        except Exception as e:
            logger.error(f"Screenshot failed: {SecurityManager.sanitize_log(str(e))}")
            return False

    async def get_title(self) -> str:
        try:
            if not self.is_running():
                return ""
            return await self.page.title()
        except Exception:
            return ""

    def get_url(self) -> str:
        try:
            return self.page.url if self.page else ""
        except Exception:
            return ""

    async def get_browser_status(self) -> dict:
        running = self.is_running()
        return {
            "running": running,
            "headless": self.headless,
            "url": self.get_url() if running else "",
            "title": await self.get_title() if running else "",
        }
