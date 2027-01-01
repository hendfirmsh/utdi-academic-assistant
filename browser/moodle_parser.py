"""Pure HTML parsers for E-Learning UTDI (Moodle) pages.

All functions are read-only and operate on HTML strings so they can be tested
against sanitized fixtures without a live browser or real session.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import re
from typing import Optional
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from core.database.models import AssignmentStatus, MaterialType

ELEARNING_BASE_URL = "https://elearning.utdi.ac.id/"
JAKARTA_TZ = timezone(timedelta(hours=7), "WIB")

_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4,
    "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
    # Indonesian fallbacks (in case the Moodle language pack changes)
    "januari": 1, "februari": 2, "maret": 3, "mei": 5,
    "juni": 6, "juli": 7, "agustus": 8, "oktober": 10, "desember": 12,
}

_DATE_CORE = r"([A-Za-z]+),\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4}),\s*(\d{1,2}):(\d{2})\s*([AaPp][Mm])"
_DATE_CORE_RE = re.compile(_DATE_CORE)
_MOD_URL_RE = re.compile(r"/mod/([a-z0-9_]+)/view\.php\?id=(\d+)", re.IGNORECASE)
_COURSE_URL_RE = re.compile(r"course/view\.php\?id=(\d+)", re.IGNORECASE)


@dataclass
class CourseLink:
    course_id: str
    url: str
    name: str = ""


@dataclass
class CourseActivity:
    mod_type: str
    mod_id: str
    title: str
    url: str
    material_type: Optional[MaterialType] = None


@dataclass
class CoursePage:
    course_id: str
    course_name: str
    url: str
    activities: list[CourseActivity] = field(default_factory=list)


@dataclass
class AssignmentPage:
    title: str
    description: Optional[str] = None
    opened_at: Optional[datetime] = None
    deadline: Optional[datetime] = None
    submission_status: Optional[str] = None
    grading_status: Optional[str] = None
    time_remaining: Optional[str] = None


def _clean_text(text: str) -> str:
    return " ".join((text or "").split())


def _multiline_text(el) -> str:
    lines = [line.strip() for line in el.get_text("\n").splitlines()]
    return "\n".join(line for line in lines if line)


def _text_without_accesshide(el) -> str:
    """Text of an element excluding screen-reader-only labels like .accesshide."""
    if el is None:
        return ""
    parts = []
    for node in el.find_all(string=True):
        parent = node.parent
        classes = parent.get("class", []) if hasattr(parent, "get") else []
        if any(c in ("accesshide", "sr-only") for c in classes):
            continue
        text = node.strip()
        if text:
            parts.append(text)
    return _clean_text(" ".join(parts))


def _query_id(url: str) -> Optional[str]:
    try:
        query = parse_qs(urlparse(url or "").query)
        return query.get("id", [None])[0]
    except Exception:
        return None


def parse_moodle_datetime(text: str) -> Optional[datetime]:
    """Parse a Moodle English date like 'Tuesday, 5 January 2027, 12:00 AM'.

    The date is interpreted in Asia/Jakarta (UTC+7, no DST) and returned as
    timezone-aware UTC.
    """
    if not text:
        return None
    match = _DATE_CORE_RE.search(text)
    if not match:
        return None
    _day_name, day, month_name, year, hour, minute, ampm = match.groups()
    month = _MONTHS.get(month_name.lower())
    if not month:
        return None
    hour_int = int(hour) % 12
    if ampm.lower() == "pm":
        hour_int += 12
    try:
        local_dt = datetime(
            int(year), month, int(day), hour_int, int(minute), tzinfo=JAKARTA_TZ
        )
    except ValueError:
        return None
    return local_dt.astimezone(timezone.utc)


def _extract_labeled_date(text: str, label: str) -> Optional[datetime]:
    if not text:
        return None
    match = re.search(rf"{label}\s*:\s*{_DATE_CORE}", text, re.IGNORECASE)
    if not match:
        return None
    return parse_moodle_datetime(match.group(0))


def infer_material_type(mod_type: str, icon_src: str = "", title: str = "") -> MaterialType:
    if mod_type == "url":
        return MaterialType.LINK
    haystack = f"{icon_src or ''} {title or ''}".lower()
    if "pdf" in haystack:
        return MaterialType.PDF
    if any(token in haystack for token in ("powerpoint", "presentation", ".ppt", ".pptx")):
        return MaterialType.SLIDES
    if any(token in haystack for token in ("document", "word", ".doc", ".docx")):
        return MaterialType.DOCX
    return MaterialType.OTHER


def parse_dashboard_courses(html: str, base_url: str = ELEARNING_BASE_URL) -> list[CourseLink]:
    """Extract unique course links (preserving page order) from the dashboard."""
    soup = BeautifulSoup(html or "", "html.parser")
    courses: dict[str, CourseLink] = {}
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href", "")
        match = _COURSE_URL_RE.search(href)
        if not match:
            continue
        course_id = match.group(1)
        candidate = _text_without_accesshide(anchor)
        if not candidate:
            candidate = _clean_text(anchor.get("aria-label") or anchor.get("title") or "")
        if candidate.lower() in ("course image", "course name"):
            candidate = ""
        url = urljoin(base_url, href)
        if course_id not in courses:
            courses[course_id] = CourseLink(course_id=course_id, url=url, name=candidate)
        elif not courses[course_id].name and candidate:
            courses[course_id].name = candidate
    return list(courses.values())


def parse_course_page(
    html: str,
    url: str,
    base_url: str = ELEARNING_BASE_URL,
) -> CoursePage:
    """Extract course name and activities (assignments/materials) from a course page."""
    soup = BeautifulSoup(html or "", "html.parser")
    course_id = _query_id(url) or ""

    course_name = ""
    h1 = soup.find("h1")
    if h1:
        course_name = _text_without_accesshide(h1) or _clean_text(h1.get_text(" ", strip=True))
    if not course_name and soup.title:
        title = _clean_text(soup.title.get_text(" ", strip=True))
        course_name = title[len("Course: "):] if title.lower().startswith("course: ") else title

    activities: list[CourseActivity] = []
    seen: set[tuple[str, str]] = set()

    items = soup.select("li.activity")
    for item in items:
        anchor = item.find(
            "a", href=re.compile(r"/mod/[a-z0-9_]+/view\.php\?id=\d+", re.IGNORECASE)
        )
        if not anchor:
            continue
        href = anchor.get("href", "")
        match = _MOD_URL_RE.search(href)
        if not match:
            continue
        mod_type = match.group(1).lower()
        mod_id = match.group(2)
        if (mod_type, mod_id) in seen:
            continue
        seen.add((mod_type, mod_id))

        instancename = item.select_one(".instancename")
        title = _text_without_accesshide(instancename)
        if not title:
            title = _text_without_accesshide(anchor)
        if not title:
            title = _clean_text(anchor.get("aria-label") or anchor.get("title") or "")
        if not title:
            title = f"{mod_type} {mod_id}"

        icon = item.select_one("img.activityicon") or item.find("img")
        icon_src = (icon.get("src", "") if icon else "") or ""
        material_type = (
            infer_material_type(mod_type, icon_src, title)
            if mod_type in ("resource", "url")
            else None
        )
        activities.append(
            CourseActivity(
                mod_type=mod_type,
                mod_id=mod_id,
                title=title[:255],
                url=urljoin(base_url, href),
                material_type=material_type,
            )
        )

    # Fallback for themes/pages without li.activity markup.
    if not activities:
        for anchor in soup.select('a[href*="/mod/"]'):
            href = anchor.get("href", "")
            match = _MOD_URL_RE.search(href)
            if not match:
                continue
            mod_type, mod_id = match.group(1).lower(), match.group(2)
            if (mod_type, mod_id) in seen:
                continue
            seen.add((mod_type, mod_id))
            title = _text_without_accesshide(anchor) or f"{mod_type} {mod_id}"
            material_type = (
                infer_material_type(mod_type, "", title)
                if mod_type in ("resource", "url")
                else None
            )
            activities.append(
                CourseActivity(
                    mod_type=mod_type,
                    mod_id=mod_id,
                    title=title[:255],
                    url=urljoin(base_url, href),
                    material_type=material_type,
                )
            )

    return CoursePage(
        course_id=course_id,
        course_name=course_name[:255],
        url=url,
        activities=activities,
    )


def _parse_status_rows(soup) -> dict:
    rows: dict[str, str] = {}
    wanted = ("submission status", "grading status", "time remaining")
    for tr in soup.select("table tr"):
        cells = tr.find_all(["th", "td"], recursive=False)
        if len(cells) < 2:
            cells = tr.find_all(["th", "td"])
        if len(cells) < 2:
            continue
        key = _clean_text(cells[0].get_text(" ", strip=True)).lower()
        if key in wanted:
            rows[key] = _clean_text(cells[1].get_text(" ", strip=True))
    return rows


def parse_assignment_page(
    html: str,
    url: str = "",
    fallback_title: Optional[str] = None,
) -> AssignmentPage:
    """Extract assignment title, description, dates, and submission status."""
    soup = BeautifulSoup(html or "", "html.parser")

    title = ""
    for item in reversed(soup.select("ol.breadcrumb li")):
        candidate = _clean_text(item.get_text(" ", strip=True))
        if candidate:
            title = candidate
            break
    if not title and soup.title:
        doc_title = _clean_text(soup.title.get_text(" ", strip=True))
        title = doc_title.split(": ", 1)[1].strip() if ": " in doc_title else doc_title
    if not title and fallback_title:
        title = fallback_title

    description = None
    intro = soup.select_one("#intro")
    if intro:
        body = intro.select_one(".no-overflow")
        description = _multiline_text(body if body else intro) or None

    dates_text = ""
    for selector in (
        '[data-region="activity-dates"]',
        '[data-region="activity-information"]',
    ):
        el = soup.select_one(selector)
        if el:
            candidate = _clean_text(el.get_text(" ", strip=True))
            if candidate:
                dates_text = candidate
                break

    opened_at = _extract_labeled_date(dates_text, "Opened")
    deadline = _extract_labeled_date(dates_text, "Due")

    rows = _parse_status_rows(soup)

    return AssignmentPage(
        title=_clean_text(title)[:255],
        description=description,
        opened_at=opened_at,
        deadline=deadline,
        submission_status=rows.get("submission status"),
        grading_status=rows.get("grading status"),
        time_remaining=rows.get("time remaining"),
    )


def derive_assignment_status(
    deadline: Optional[datetime],
    submission_status: Optional[str] = None,
    now: Optional[datetime] = None,
) -> AssignmentStatus:
    """Infer initial assignment status from Moodle submission info and due date."""
    submitted_text = (submission_status or "").lower()
    if any(token in submitted_text for token in ("submitted", "graded", "complete")):
        return AssignmentStatus.COMPLETED
    if deadline is not None:
        due = deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        if current > due:
            return AssignmentStatus.OVERDUE
    return AssignmentStatus.NOT_STARTED
