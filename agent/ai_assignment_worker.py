"""AI Assignment Worker: analyze assignment instructions into a checklist.

Security:
- Only assignment title, sanitized description, course name, and deadline are
  sent to the AI provider. Cookies, session tokens, credentials, and API keys
  are never included in prompts or logs.
- If no provider/key is configured, or the AI call fails, a deterministic local
  heuristic analyzer is used so the feature still works offline.
"""
from dataclasses import dataclass, field
from datetime import datetime
import json
import re
from typing import Optional

import httpx

from core.logging_manager import logger

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)
DEFAULT_ANTHROPIC_MODEL = "claude-3-5-haiku-latest"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_DESCRIPTION_CHARS = 6000
MAX_CHECKLIST_ITEMS = 10

SYSTEM_PROMPT = (
    "You are an academic assignment planning assistant. Analyze ONLY the "
    "provided assignment instructions. Do not invent requirements that are not "
    "present. Respond with strict JSON only, with keys: "
    '"summary" (string, max 3 sentences), '
    '"key_points" (array of max 5 concise strings), and '
    '"checklist" (array of 3 to 10 actionable steps). '
    "Write in the same language as the assignment instructions."
)

_SENSITIVE_PATTERNS = [
    (
        re.compile(
            r"(?i)\b(sesskey|password|passwd|token|api[_-]?key|secret|cookie|sessionid)\s*[:=]\s*[^\s;&]+"
        ),
        r"\1=***",
    ),
    (
        re.compile(r"(?i)\b(MoodleSession|cf_clearance)\s*[:=]\s*[^\s;&]+"),
        r"\1=***",
    ),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]+"), "Bearer ***"),
]

_BULLET_RE = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+(.+)$")
_ACTION_KEYWORDS = (
    "kumpul", "buat", "tulis", "kerja", "jawab", "analisis", "presentasi",
    "baca", "unduh", "unggah", "upload", "submit", "install", "implementasi",
    "program", "laporan", "susun", "hitung", "gambar", "rancang", "uji",
    "test", "create", "write", "build", "design", "read", "use", "explain",
    "compare", "implement", "prepare", "review",
)
_REQUIREMENT_KEYWORDS = (
    "harus", "wajib", "minimal", "maksimal", "format", "deadline",
    "paling lambat", "sebelum", "ketentuan", "syarat", "required", "must",
    "minimum", "maximum", "due", "before",
)


@dataclass
class AnalysisResult:
    summary: str
    key_points: list[str] = field(default_factory=list)
    checklist: list[str] = field(default_factory=list)
    provider: str = "local"
    model: Optional[str] = None
    used_ai: bool = False
    warning: Optional[str] = None


def redact_sensitive_text(text: str) -> str:
    """Remove credential/session-like values before sending text to an AI API."""
    sanitized = text or ""
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def _is_configured_key(value: Optional[str]) -> bool:
    if not value:
        return False
    candidate = value.strip()
    if not candidate:
        return False
    lowered = candidate.lower()
    if lowered.startswith("your_") or "change_this" in lowered or lowered.endswith("_here"):
        return False
    return True


def _clean_text(text: str, max_length: Optional[int] = None) -> str:
    cleaned = " ".join((text or "").split())
    if max_length and len(cleaned) > max_length:
        return cleaned[: max_length - 3].rstrip() + "..."
    return cleaned


def _split_sentences(text: str) -> list[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return [_clean_text(part) for part in parts if _clean_text(part)]


def _extract_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    if not text:
        raise ValueError("Empty AI response")
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    for block in re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE):
        try:
            parsed = json.loads(block.strip())
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("AI response is not a JSON object")


def _clean_string_list(values, max_items: int, max_length: int = 300) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not isinstance(value, str):
            continue
        cleaned = _clean_text(value, max_length)
        key = cleaned.lower().rstrip(" .;:-")
        if len(cleaned) < 3 or key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) >= max_items:
            break
    return result


class AIAssignmentWorker:
    def __init__(
        self,
        claude_api_key: Optional[str] = None,
        gemini_api_key: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 30.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.claude_api_key = (
            claude_api_key.strip() if _is_configured_key(claude_api_key) else None
        )
        self.gemini_api_key = (
            gemini_api_key.strip() if _is_configured_key(gemini_api_key) else None
        )
        self.provider = (provider or "auto").strip().lower()
        self.model = (model or "").strip() or None
        self.timeout = timeout
        self.transport = transport

    def resolve_provider(self) -> str:
        """Return the provider that will be used: anthropic, gemini, or local."""
        if self.provider in ("local", "none", "off", "disabled"):
            return "local"
        if self.provider == "anthropic":
            return "anthropic" if self.claude_api_key else "local"
        if self.provider == "gemini":
            return "gemini" if self.gemini_api_key else "local"
        if self.provider == "auto":
            if self.claude_api_key:
                return "anthropic"
            if self.gemini_api_key:
                return "gemini"
            return "local"
        return "local"

    def _model_for(self, provider: str) -> str:
        if self.model:
            return self.model
        if provider == "anthropic":
            return DEFAULT_ANTHROPIC_MODEL
        return DEFAULT_GEMINI_MODEL

    def build_prompt(
        self,
        *,
        title: str,
        description: Optional[str],
        course_name: str = "",
        deadline: Optional[datetime] = None,
    ) -> str:
        safe_title = _clean_text(redact_sensitive_text(title), 255)
        safe_course = _clean_text(redact_sensitive_text(course_name), 255)
        safe_description = redact_sensitive_text(description or "").strip()
        if len(safe_description) > MAX_DESCRIPTION_CHARS:
            safe_description = safe_description[:MAX_DESCRIPTION_CHARS].rstrip() + "..."
        if not safe_description:
            safe_description = "(no description provided)"
        deadline_text = deadline.isoformat() if deadline else "not specified"
        return (
            f"Course: {safe_course or '(unknown)'}\n"
            f"Assignment: {safe_title or '(untitled)'}\n"
            f"Deadline (UTC): {deadline_text}\n"
            "Instructions:\n"
            f"{safe_description}"
        )

    async def analyze(
        self,
        *,
        title: str,
        description: Optional[str],
        course_name: str = "",
        deadline: Optional[datetime] = None,
        use_ai: bool = True,
    ) -> AnalysisResult:
        local_result = self._local_analysis(title, description)
        if not use_ai:
            return local_result

        provider = self.resolve_provider()
        if provider == "local":
            local_result.warning = (
                "AI provider is not configured; using local heuristic analysis."
            )
            return local_result

        prompt = self.build_prompt(
            title=title,
            description=description,
            course_name=course_name,
            deadline=deadline,
        )
        model = self._model_for(provider)
        try:
            raw = await self._call_provider(provider, model, prompt)
            parsed = _extract_json_object(raw)
            summary = _clean_text(str(parsed.get("summary") or ""), 1000)
            key_points = _clean_string_list(parsed.get("key_points"), max_items=5)
            checklist = _clean_string_list(
                parsed.get("checklist"), max_items=MAX_CHECKLIST_ITEMS
            )
            if not summary or not checklist:
                raise ValueError("AI response missing summary or checklist")
            return AnalysisResult(
                summary=summary,
                key_points=key_points,
                checklist=checklist,
                provider=provider,
                model=model,
                used_ai=True,
            )
        except Exception as exc:  # noqa: BLE001 - fall back safely on any provider error
            logger.warning(
                "AI assignment analysis failed (%s: %s); using local fallback.",
                provider,
                type(exc).__name__,
            )
            local_result.warning = (
                "AI analysis failed; using local heuristic analysis."
            )
            return local_result

    async def _call_provider(self, provider: str, model: str, prompt: str) -> str:
        client_kwargs = {"timeout": self.timeout}
        if self.transport is not None:
            client_kwargs["transport"] = self.transport
        async with httpx.AsyncClient(**client_kwargs) as client:
            if provider == "anthropic":
                return await self._call_anthropic(client, model, prompt)
            if provider == "gemini":
                return await self._call_gemini(client, model, prompt)
        raise ValueError(f"Unsupported AI provider: {provider}")

    async def _call_anthropic(
        self, client: httpx.AsyncClient, model: str, prompt: str
    ) -> str:
        response = await client.post(
            ANTHROPIC_MESSAGES_URL,
            headers={
                "x-api-key": self.claude_api_key or "",
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 1200,
                "temperature": 0.2,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": prompt}],
            },
        )
        response.raise_for_status()
        data = response.json()
        blocks = data.get("content") or []
        texts = [
            block.get("text", "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        combined = "\n".join(text for text in texts if text)
        if not combined:
            raise ValueError("Anthropic response contained no text")
        return combined

    async def _call_gemini(
        self, client: httpx.AsyncClient, model: str, prompt: str
    ) -> str:
        response = await client.post(
            GEMINI_ENDPOINT_TEMPLATE.format(model=model),
            headers={
                "x-goog-api-key": self.gemini_api_key or "",
                "content-type": "application/json",
            },
            json={
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.2,
                    "maxOutputTokens": 1200,
                    "responseMimeType": "application/json",
                },
            },
        )
        response.raise_for_status()
        data = response.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError("Gemini response contained no candidates")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        combined = "\n".join(
            part.get("text", "") for part in parts if isinstance(part, dict)
        )
        if not combined:
            raise ValueError("Gemini response contained no text")
        return combined

    @staticmethod
    def _local_analysis(title: str, description: Optional[str]) -> AnalysisResult:
        clean_title = _clean_text(title, 255) or "Tugas"
        text = (description or "").strip()
        sentences = _split_sentences(text)

        checklist: list[str] = []
        seen: set[str] = set()

        def add_step(candidate: str) -> None:
            cleaned = _clean_text(candidate, 300)
            key = cleaned.lower().rstrip(" .;:-")
            if len(cleaned) < 4 or key in seen:
                return
            seen.add(key)
            checklist.append(cleaned)

        for line in text.splitlines():
            match = _BULLET_RE.match(line)
            if match:
                add_step(match.group(1))

        for sentence in sentences:
            lowered = sentence.lower()
            if any(keyword in lowered for keyword in _ACTION_KEYWORDS):
                add_step(sentence)
            elif any(keyword in lowered for keyword in _REQUIREMENT_KEYWORDS):
                add_step(sentence)

        defaults = [
            f'Baca dan pahami instruksi tugas "{clean_title}"',
            "Siapkan materi, data, atau referensi yang dibutuhkan",
            "Kerjakan tugas sesuai ketentuan dan format yang diminta",
            "Periksa kembali hasil pekerjaan sebelum dikumpulkan",
            "Kumpulkan tugas sebelum deadline",
        ]
        for default_step in defaults:
            if len(checklist) >= 5:
                break
            add_step(default_step)
        checklist = checklist[:MAX_CHECKLIST_ITEMS]

        key_points: list[str] = []
        seen_points: set[str] = set()
        for sentence in sentences:
            lowered = sentence.lower()
            if not any(keyword in lowered for keyword in _REQUIREMENT_KEYWORDS):
                continue
            cleaned = _clean_text(sentence, 300)
            key = cleaned.lower().rstrip(" .;:-")
            if len(cleaned) < 4 or key in seen_points:
                continue
            seen_points.add(key)
            key_points.append(cleaned)
            if len(key_points) >= 5:
                break

        if sentences:
            summary = _clean_text(sentences[0], 300)
        else:
            summary = (
                f"Tugas {clean_title}. Tidak ada deskripsi instruksi rinci; "
                "gunakan checklist umum dan sesuaikan dengan arahan dosen."
            )

        return AnalysisResult(
            summary=summary,
            key_points=key_points,
            checklist=checklist,
            provider="local",
            model=None,
            used_ai=False,
        )
