"""Yad Moss: https://www.yadmoss.co.uk/snow-report

The club's own site shows a status badge (e.g. <span class="badge badge-closed">
Closed for now</span>), a headline, "Posted <date>, <time> by <name>" and text.
We use the badge class for status and never store the poster's name.
"""
from __future__ import annotations

import re
from datetime import date

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import fetch_and_parse, ParseError, clean, empty_result, fetch, html_to_text, parse_uk_datetime, uk_to_utc_iso
from .weardale import infer_status

URL = "https://www.yadmoss.co.uk/snow-report"
SOURCE_NAME = "Yad Moss Snowsports Club"
BADGE_STATUS = {"closed": "closed", "open": "open", "opening": "scheduled", "scheduled": "scheduled",
                "planned": "scheduled", "expected": "scheduled"}


def parse(html: str, *, today: date | None = None) -> dict:
    tree = HTMLParser(html)
    result = empty_result("yadmoss", "Yad Moss", SOURCE_NAME, URL)
    result["lifts_label"] = "1 Poma tow (585m)"
    card = tree.css_first("article.report-card")
    if card is None:
        raise ParseError("Yad Moss: no report card")

    meta = card.css_first(".meta")
    m = re.search(r"Posted\s+(.+?)(?:\s+by\s+.*)?$", clean(meta.text()) if meta else "")
    updated = parse_uk_datetime(m.group(1), today=today) if m else None
    if updated is None:
        raise ParseError("Yad Moss: no 'Posted' time")

    headline = clean(card.css_first("h2").text()) if card.css_first("h2") else ""
    prose = card.css_first(".prose")
    body = html_to_text(prose.html) if prose is not None else ""
    result["report_text"] = "\n".join(x for x in (headline, body) if x) or None

    badge = card.css_first(".badge")
    status = "unknown"
    if badge is not None:
        classes = (badge.attributes.get("class") or "").split()
        for c in classes:
            key = c.replace("badge-", "")
            if c.startswith("badge-") and key in BADGE_STATUS:
                status = BADGE_STATUS[key]
        result["badge_text"] = clean(badge.text())
    if status == "unknown":
        status, _ = infer_status(result["report_text"] or "")
        result["confidence"] = "low"

    result["status"] = status
    result["is_provisional"] = status == "scheduled"
    result["status_for_date"] = updated.date().isoformat()
    result["source_updated_at"] = uk_to_utc_iso(updated)
    return result


def scrape() -> dict:
    return fetch_and_parse(URL, parse)
