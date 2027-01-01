"""Security manager for UTDI Academic Assistant."""
import re
from pathlib import Path
from typing import Optional


class SecurityManager:
    """Handles security-related operations: path validation, log sanitization, secret protection."""

    @staticmethod
    def validate_path(path: str, allowed_base: Optional[Path] = None) -> Path:
        """Validate that a path does not escape the allowed base directory."""
        resolved = Path(path).resolve()
        if allowed_base is not None:
            allowed_resolved = allowed_base.resolve()
            try:
                resolved.relative_to(allowed_resolved)
            except ValueError:
                raise ValueError(f"Path '{path}' escapes allowed base '{allowed_base}'")
        return resolved

    @staticmethod
    def sanitize_log(message: str) -> str:
        """Remove potential secrets from log messages."""
        patterns = [
            (r'password\s*=\s*\S+', 'password=***'),
            (r'api[_-]?key\s*=\s*\S+', 'api_key=***'),
            (r'token\s*=\s*\S+', 'token=***'),
            (r'secret\s*=\s*\S+', 'secret=***'),
        ]
        sanitized = message
        for pattern, replacement in patterns:
            sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
        return sanitized

    @staticmethod
    def is_sensitive_file(path: str) -> bool:
        """Check if a file path is sensitive and should not be logged."""
        sensitive_extensions = {'.env', '.key', '.pem', '.db', '.sqlite'}
        p = Path(path)
        return p.suffix in sensitive_extensions or p.name.startswith('.env')

    @staticmethod
    def get_allowed_host() -> str:
        return "127.0.0.1"