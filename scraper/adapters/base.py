"""Shared helpers for every adapter: polite fetching, status mapping, time parsing.

The status rules live here (not in each adapter) so there is one place to read,
test and change how "open", "partial", "scheduled" and "closed" are decided.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone
from html import unescape
from zoneinfo import ZoneInfo

import httpx

UK = ZoneInfo("Europe/London")

# Who we are, for the resorts' server logs. Add a contact email here if you want
# resorts to be able to reach you, e.g. "(+https://snow.crsp.in; you@example.com)".
USER_AGENT = "snow.crsp.in status bot (+https://snow.crsp.in)"
TIMEOUT_S = 10
RETRIES = 2  # so at most 3 attempts per page per run


class ParseError(Exception):
    """The page loaded but didn't look the way the parser expects."""


def fetch(url: str, *, method: str = "GET") -> httpx.Response:
    """Fetch one URL with a clear User-Agent, 10s timeout and two retries with backoff."""
    last: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            r = httpx.request(
                method,
                url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "en-GB"},
                timeout=TIMEOUT_S,
                follow_redirects=True,
            )
            if r.status_code >= 500:
                raise httpx.HTTPStatusError(f"{r.status_code}", request=r.request, response=r)
            r.raise_for_status()
            return r
        except (httpx.HTTPError, httpx.TimeoutException) as e:
            last = e
            if attempt < RETRIES:
                time.sleep(2 * (attempt + 1))
    raise last  # type: ignore[misc]


# --------------------------------------------------------------------------
# Text helpers
# --------------------------------------------------------------------------

def clean(text: str | None) -> str:
    """Collapse whitespace and decode entities."""
    if not text:
        return ""
    text = unescape(text).replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def html_to_text(fragment: str | None) -> str:
    """Turn a small HTML fragment into plain text, keeping paragraph breaks."""
    if not fragment:
        return ""
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", fragment)
    s = re.sub(r"<[^>]+>", "", s)
    s = unescape(s).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def dedupe_paragraphs(text: str) -> str:
    """Some resorts paste the same block twice. Drop exact repeat paragraphs."""
    seen: set[str] = set()
    out: list[str] = []
    for para in [p.strip() for p in text.split("\n") if p.strip()]:
        if para not in seen:
            seen.add(para)
            out.append(para)
    return "\n".join(out)


def cm(text: str | None) -> int | None:
    """'40cm' -> 40. Missing or unparseable -> None (never 0)."""
    if text is None:
        return None
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*cm", text, re.I)
    if not m:
        m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*", text)
    return int(round(float(m.group(1)))) if m else None


def feet_to_m(ft: float) -> int:
    return int(round(ft * 0.3048))


# --------------------------------------------------------------------------
# Time helpers. Sources give UK local times; we store UTC ISO strings.
# --------------------------------------------------------------------------

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def uk_to_utc_iso(dt_local: datetime) -> str:
    return dt_local.replace(tzinfo=UK).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_uk_datetime(text: str, *, today: date | None = None) -> datetime | None:
    """Parse the date/time formats our sources use. Returns a naive UK-local datetime.

    Handles e.g. "29/11/2026 at 11:58 am", "29/11/2026 09:36am",
    "11.58hrs on Sunday 29th Nov 2026", "Fri 27th November 2026 2:31pm",
    "Wednesday 18 November 2026, 09:04", "Fri 27 Nov 11:58am" (no year).
    """
    t = clean(text).lower()
    today = today or datetime.now(UK).date()

    # time part
    hh = mm = None
    m = re.search(r"(\d{1,2})[:.](\d{2})\s*(am|pm)?(?:hrs)?", t)
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if m.group(3) == "pm" and hh < 12:
            hh += 12
        if m.group(3) == "am" and hh == 12:
            hh = 0

    # numeric date dd/mm/yyyy (or yy)
    d = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", t)
    if d:
        day, mon, yr = int(d.group(1)), int(d.group(2)), int(d.group(3))
        if yr < 100:
            yr += 2000
    else:
        d = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*\.?(?:\s+(\d{4}))?", t)
        if not d or d.group(2) not in MONTHS:
            return None
        day, mon = int(d.group(1)), MONTHS[d.group(2)]
        if d.group(3):
            yr = int(d.group(3))
        else:
            # no year: reports aren't from the future, so take the most recent year
            # that isn't more than two days ahead of today (handles Dec/Jan)
            yr = today.year + 1
            while date(yr, mon, min(day, 28)) > today + timedelta(days=2):
                yr -= 1
    try:
        return datetime(yr, mon, day, hh or 0, mm or 0)
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Status mapping
# --------------------------------------------------------------------------

LIFT_STATUS_WORDS = [
    # order matters: first match wins
    ("closing", "closing"),
    ("opening", "scheduled"),   # Winterhighland's "Opening" = declared but not yet running
    ("scheduled", "scheduled"),
    ("expected", "scheduled"),
    ("on hold", "closed"),
    ("hold", "closed"),
    ("closed", "closed"),
    ("open", "open"),
    ("running", "open"),
]


def normalise_lift_status(raw: str | None) -> str:
    """Map a source's lift status word to open | closed | scheduled | closing | unknown."""
    t = clean(raw).lower()
    if not t:
        return "unknown"
    for word, status in LIFT_STATUS_WORDS:
        if word in t:
            return status
    return "unknown"


# Lifts that only teach beginners. If only these run, the resort is "partial".
# Kept deliberately to unambiguous words; anything else can be listed per resort
# in resorts.json ("beginner_lifts") or comes from a source's own grouping.
BEGINNER_PAT = re.compile(
    r"carpet|rope tow|trainer|nursery|learner|beginner|snowbadger|polar express|sunkid",
    re.I,
)
# Lifts that don't tell you whether there's snow skiing: uplift for sightseers,
# sledging carpets and artificial (dry/plastic) slopes. They run even when the
# hill has no skiable snow, so they never count towards a resort's status.
ACCESS_PAT = re.compile(r"funicular|access chair|gondola|sledg|plastic|dry slope", re.I)

# Per-resort extra beginner lift names, filled from resorts.json by run.py.
EXTRA_BEGINNER: set[str] = set()


def lift_kind(name: str, group: str | None = None) -> str:
    """'access' (doesn't count for status), 'beginner' or 'main'."""
    if ACCESS_PAT.search(name):
        return "access"
    if (group and re.search(r"beginner|nursery", group, re.I)) or BEGINNER_PAT.search(name) \
            or name.lower() in EXTRA_BEGINNER:
        return "beginner"
    return "main"


def resort_status(lifts: list[dict]) -> str:
    """Decide resort status from its lift list.

    open      any main lift is open (or closing, i.e. running now)
    partial   only beginner lifts are open
    scheduled no skiing lift running yet, but a skiing lift is declared for later
    closed    lifts are listed and none of the above (access-only counts as closed)
    unknown   no lifts listed
    """
    if not lifts:
        return "unknown"
    by_kind = lambda k, s: any(l["kind"] == k and l["status"] in s for l in lifts)  # noqa: E731
    if by_kind("main", {"open", "closing"}):
        return "open"
    if by_kind("beginner", {"open", "closing"}):
        return "partial"
    if any(l["kind"] != "access" and l["status"] == "scheduled" for l in lifts):
        return "scheduled"
    if all(l["status"] == "unknown" for l in lifts):
        return "unknown"
    return "closed"


def make_lift(name: str, raw_status: str | None, group: str | None = None) -> dict:
    name = clean(name)
    return {"name": name, "status": normalise_lift_status(raw_status), "kind": lift_kind(name, group)}


def count_open(lifts: list[dict]) -> int:
    return sum(1 for l in lifts if l["status"] in ("open", "closing"))


def status_for_date(status: str, updated_local: datetime | None) -> str | None:
    """Which day the status is about. A plan posted from 4pm onwards is for the next day."""
    if not updated_local:
        return None
    d = updated_local.date()
    if status == "scheduled" and updated_local.hour >= 16:
        d += timedelta(days=1)
    return d.isoformat()


def empty_result(resort_id: str, name: str, source_name: str, source_url: str) -> dict:
    """The data-contract shape, with nothing filled in yet."""
    return {
        "id": resort_id,
        "name": name,
        "status": "unknown",
        "status_for_date": None,
        "is_provisional": False,
        "lifts_open": None,
        "lifts_total": None,
        "lifts_label": None,
        "lifts": [],
        "runs": [],
        "road_status": None,
        "snow": {"upper_cm": None, "lower_cm": None, "last_24h_cm": None, "snow_level_m": None},
        "weather_text": None,
        "report_text": None,
        "source_updated_at": None,
        "source": {"name": source_name, "url": source_url},
        "fetched_at": utc_now_iso(),
        "confidence": "high",
        "error": None,
    }


def finish_from_lifts(result: dict, updated_local: datetime | None) -> dict:
    """Fill the lift counts and status fields once an adapter has its lift list."""
    lifts = result["lifts"]
    if lifts:
        result["lifts_open"] = count_open(lifts)
        result["lifts_total"] = len(lifts)
    result["status"] = resort_status(lifts)
    result["is_provisional"] = result["status"] == "scheduled"
    result["status_for_date"] = status_for_date(result["status"], updated_local)
    if updated_local:
        result["source_updated_at"] = uk_to_utc_iso(updated_local)
    return result


def fetch_and_parse(url: str, parse_fn, *args, **kwargs):
    """Fetch a page and parse it; if parsing fails, say what the server sent back."""
    r = fetch(url)
    try:
        return parse_fn(r.text, *args, **kwargs)
    except ParseError as e:
        snippet = clean(re.sub(r"<[^>]+>", " ", r.text))[:200]
        raise ParseError(f"{e} [HTTP {r.status_code}, {len(r.content)} bytes, "
                         f"server={r.headers.get('server', '?')}: {snippet!r}]") from None
