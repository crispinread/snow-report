"""Glencoe Mountain Resort: https://www.glencoemountain.co.uk/snow-report/

WordPress page. Lift and run status are shown as images: /images/0.jpg closed,
/images/1.jpg open, /images/2.jpg opening. Verified against archived pages
(31 Jan 2026: "5 of" operating, five lifts on 1.jpg). Glencoe posts the next
day's plan in the evening as all-"2": that becomes status "scheduled".
"""
from __future__ import annotations

import re
from datetime import date

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import (
    fetch_and_parse,
    ParseError, clean, cm, dedupe_paragraphs, empty_result, fetch,
    finish_from_lifts, html_to_text, make_lift, parse_uk_datetime,
)

URL = "https://www.glencoemountain.co.uk/snow-report/"
SOURCE_NAME = "Glencoe Mountain Resort"
IMAGE_STATUS = {"0": "closed", "1": "open", "2": "opening"}
DROP_LINES = re.compile(r"twitter|x\.com/", re.I)


def _img_status(node) -> str | None:
    img = node.css_first("img")
    if img is None:
        return None
    m = re.search(r"/images/(\d+)\.jpg", img.attributes.get("src") or "")
    return IMAGE_STATUS.get(m.group(1), "unknown") if m else None


def parse(html: str, *, today: date | None = None) -> dict:
    tree = HTMLParser(html)
    result = empty_result("glencoe", "Glencoe Mountain Resort", SOURCE_NAME, URL)

    top = tree.css_first("table.snow-top")
    if top is None:
        raise ParseError("Glencoe: no snow-top table")
    top_text = clean(top.text())
    m = re.search(r"Last Update\s*(\d{1,2}/\d{1,2}/\d{4}\s*at\s*\d{1,2}:\d{2}\s*[ap]m)", top_text, re.I)
    if not m:
        raise ParseError("Glencoe: no 'Last Update'")
    updated = parse_uk_datetime(m.group(1), today=today)

    # "Snow Level: 1000 ft" is left out on purpose: it reads the same in January
    # and November, so it looks like a fixed template value, not a report.

    # report text: every paragraph after the first (the first is the stats line)
    paras = top.css("p")[1:]
    text = "\n".join(html_to_text(p.html) for p in paras)
    text = "\n".join(ln for ln in text.split("\n") if not DROP_LINES.search(ln))
    text = re.sub(r"^NEWS:\s*", "", dedupe_paragraphs(text))
    result["report_text"] = text or None

    # lifts
    lift_table = tree.css_first("table.snow-lift")
    if lift_table is None:
        raise ParseError("Glencoe: no lift table")
    for tr in lift_table.css("tbody tr"):
        tds = tr.css("td")
        if len(tds) < 2:
            continue
        name = clean(tds[0].text())
        status = _img_status(tds[1])
        if name and status and "lifts status" not in name.lower():
            result["lifts"].append(make_lift(name, status))
    if not result["lifts"]:
        raise ParseError("Glencoe: lift table empty")

    # forecast / depths / road: label cells are followed by their value cell
    fc = tree.css_first("table.snow-forecast")
    if fc is not None:
        cells = [clean(td.text()) for td in fc.css("td")]
        labels = {
            "snow fall last 24hrs": "last24", "upper depth": "upper", "lower depth": "lower",
            "current weather conditions": "weather", "road status": "road",
        }
        for i, c in enumerate(cells[:-1]):
            key = labels.get(c.lower())
            if not key:
                continue
            val = cells[i + 1]
            if key == "last24":
                result["snow"]["last_24h_cm"] = cm(val)
            elif key == "upper":
                result["snow"]["upper_cm"] = cm(val)
            elif key == "lower":
                result["snow"]["lower_cm"] = cm(val)
            elif key == "weather":
                result["weather_text"] = val or None
            elif key == "road":
                result["road_status"] = val or None
        # first inner cell is the day's forecast text
        inner = fc.css_first("table td")
        if inner is not None and not result["weather_text"]:
            result["weather_text"] = clean(inner.text()) or None

    # runs
    for tr in tree.css("tr"):
        left = tr.css_first('div[align="left"]')
        right = tr.css_first('div[align="right"]')
        if left is None or right is None or "Difficulty" not in right.text():
            continue
        diff = right.css_first("span")
        result["runs"].append({
            "name": clean(left.text()),
            "status": {"opening": "scheduled"}.get(_img_status(right) or "", _img_status(right) or "unknown"),
            "difficulty": clean(diff.text()).lower() if diff else None,
        })

    return finish_from_lifts(result, updated)


def scrape() -> dict:
    return fetch_and_parse(URL, parse)
