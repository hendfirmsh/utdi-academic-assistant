"""Session manager for persistent browser authentication."""
import os
import shutil
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from core.config import get_project_root
from core.logging_manager import logger


class SessionManager:
    def __init__(self, profile_dir: Optional[Path] = None):
        self._uses_default_profile = profile_dir is None
        if profile_dir is None:
            self.profile_dir = get_project_root() / "data" / "browser-profile"
        else:
            self.profile_dir = Path(profile_dir)
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        if self._uses_default_profile:
            self._ensure_gitignore()

    def _ensure_gitignore(self):
        gitignore = get_project_root() / ".gitignore"
        entry = "data/browser-profile/"
        if gitignore.exists():
            content = gitignore.read_text(encoding="utf-8")
            if entry not in content:
                with open(gitignore, "a", encoding="utf-8") as f:
                    f.write(f"\n{entry}\n")
                logger.info("Added browser-profile to .gitignore")

    async def create_persistent_context(self, playwright_instance):
        return await playwright_instance.chromium.launch_persistent_context(
            user_data_dir=str(self.profile_dir),
            headless=False,
            timeout=30000,
        )

    def check_session(self, page) -> bool:
        """Basic authenticated-session heuristic: UTDI e-learning host, not a login path."""
        try:
            url = page.url
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            if host != "elearning.utdi.ac.id" and not host.endswith(".elearning.utdi.ac.id"):
                return False
            path_and_query = f"{parsed.path}?{parsed.query}".lower()
            if "login" in path_and_query:
                return False
            return True
        except Exception:
            return False

    def clear_session_with_confirmation(self, confirm: bool = False) -> bool:
        if not confirm:
            logger.warning("Session clear requires explicit confirmation")
            return False
        # Hard safety guard: never let a test run wipe the real browser profile.
        if self._uses_default_profile and os.getenv("PYTEST_CURRENT_TEST"):
            logger.error("Refusing to clear the default browser profile during a test run")
            return False
        if self.profile_dir.exists():
            shutil.rmtree(self.profile_dir)
            self.profile_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Browser profile cleared")
        return True

    def get_session_status(self) -> dict:
        return {
            "profile_exists": self.profile_dir.exists(),
            "profile_path": str(self.profile_dir),
        }
