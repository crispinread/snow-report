"""Weardale Ski Club: free-text snow reports from volunteers.

The home page loads its snow report from ajax/snowReports/snowReport.php, an
HTML fragment of dated entries, newest first:
    <p><b>Fri 27th November 2026 2:31pm</b></br>Tows wont run until new snow<br>Update By - X ...

There's no lift status, so status is inferred from the newest entry with the
simple keyword rules below and always marked confidence "low". The page shows
the raw text next to it.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import (
    fetch_and_parse,
    ParseError, clean, empty_result, fetch, parse_uk_datetime, uk_to_utc_iso, UK,
)
from datetime import datetime
from email.utils import parsedate_to_datetime

URL = "https://www.skiweardale.com/ajax/snowReports/snowReport.php"
PAGE_URL = "https://www.skiweardale.com/"
WEBCAMS = [
    ("F1 tow", "https://www.skiweardale.com/currentImage/f1.jpg"),
    ("F2 tow", "https://www.skiweardale.com/currentImage/f2.jpg"),
]
SOURCE_NAME = "Weardale Ski Club"

# Checked in this order; the first rule that matches decides.
NEGATIVE = re.compile(
    r"won'?t (run|operate|open)|will not (run|operate|open)|not (be )?(running|operating|opening)|"
    r"no skiing|\bclosed\b|until (new|more|further) snow|more snow (is )?needed|buttons removed|"
    r"cancel",
    re.I,
)
# Conditional wording ("will update if we intend to open") isn't a plan.
UNCERTAIN = re.compile(
    r"\bif we\b|chance of|\bmight\b|\bmay (run|open|operate)|\bpossibl|\bhop(e|ing) to",
    re.I,
)
PLANNED = re.compile(
    r"(intend|plan|expect|aim)s? to (run|operate|open)|tows? will (run|operate|open)|"
    r"will (run|operate|open) (the )?tows?|will be (running|operating|open)",
    re.I,
)
RUNNING_NOW = re.compile(
    r"\b(f1|f2|tows?|both tows)\b[^.]*\b(running|operating|now open|is open|are open)\b|"
    r"\bopen for skiing\b|\bskiing (is )?(on|underway)\b",
    re.I,
)
TOMORROW = re.compile(r"\btomorrow\b", re.I)


def infer_status(text: str) -> tuple[str, bool]:
    """Return (status, about_tomorrow) from a report's text."""
    if NEGATIVE.search(text):
        return "closed", False
    if UNCERTAIN.search(text):
        return "unknown", False
    if PLANNED.search(text):
        return "scheduled", bool(TOMORROW.search(text))
    if RUNNING_NOW.search(text):
        return "open", False
    return "unknown", False


def parse_entries(html: str, *, today: date | None = None) -> list[dict]:
    tree = HTMLParser(html)
    entries = []
    for p in tree.css("p"):
        b = p.css_first("b")
        if b is None:
            continue
        when = parse_uk_datetime(b.text(), today=today)
        if when is None:
            continue
        raw = p.html or ""
        raw = raw.split("</b>", 1)[-1]
        raw = re.split(r"Update By", raw, maxsplit=1, flags=re.I)[0]  # drop the volunteer's initials
        text = clean(re.sub(r"<[^>]+>", " ", raw))
        if text:
            entries.append({"at_local": when, "text": text})
    return entries


def parse(html: str, *, today: date | None = None) -> dict:
    result = empty_result("weardale", "Weardale Ski Club", SOURCE_NAME, PAGE_URL)
    result["confidence"] = "low"
    result["lifts_label"] = "2 button tows (F1, F2)"
    entries = parse_entries(html, today=today)
    if not entries:
        raise ParseError("Weardale: no dated snow report entries")
    latest = entries[0]
    status, tomorrow = infer_status(latest["text"])
    result["status"] = status
    result["is_provisional"] = status == "scheduled"
    d = latest["at_local"].date()
    if status == "scheduled" and (tomorrow or latest["at_local"].hour >= 16):
        d += timedelta(days=1)
    result["status_for_date"] = d.isoformat()
    result["source_updated_at"] = uk_to_utc_iso(latest["at_local"])
    result["report_text"] = latest["text"]
    result["recent_reports"] = [
        {"at": uk_to_utc_iso(e["at_local"]), "text": e["text"]} for e in entries[:4]
    ]
    return result


def webcam_times() -> list[dict]:
    """HEAD each still to read its Last-Modified time (no image download)."""
    cams = []
    for name, url in WEBCAMS:
        updated = None
        try:
            r = fetch(url, method="HEAD")
            lm = r.headers.get("last-modified")
            if lm:
                updated = parsedate_to_datetime(lm).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:  # a missing timestamp shouldn't fail the resort
            pass
        cams.append({"name": name, "image": url, "updated_at": updated})
    return cams


def scrape() -> dict:
    result = fetch_and_parse(URL, parse)
    result["webcam_stills"] = webcam_times()
    return result
