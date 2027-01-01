"""Logging manager for UTDI Academic Assistant."""
import logging
import sys
from pathlib import Path
from core.config import get_project_root


def setup_logging(log_level: str = "INFO") -> logging.Logger:
    """Configure application logging."""
    root = get_project_root()
    log_dir = root / "logs"
    log_dir.mkdir(exist_ok=True)

    logger = logging.getLogger("utdi_assistant")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    if not logger.handlers:
        # Console handler (force UTF-8 so Playwright/Unicode errors don't crash logging)
        console_stream = sys.stdout
        try:
            console_stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        console_handler = logging.StreamHandler(console_stream)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

        # File handler
        file_handler = logging.FileHandler(log_dir / "app.log", encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(module)s - %(message)s"
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

    return logger


logger = setup_logging()