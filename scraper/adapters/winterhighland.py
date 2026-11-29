"""Winterhighland (winterhighland.info): one parser for every Scottish resort.

Winterhighland republishes each resort's official report in the same layout.
The data is (c) the resort and Winterhighland Ltd: we use it as a fallback
(and as the only source for Nevis Range and The Lecht for now), credit it on
every card, and make one request per resort per run.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import (
    fetch_and_parse,
    ParseError, clean, cm, dedupe_paragraphs, empty_result, feet_to_m, fetch,
    finish_from_lifts, html_to_text, make_lift, parse_uk_datetime,
)

SLUGS = {"glencoe": "gc", "glenshee": "gs", "cairngorm": "cg", "nevis": "nr", "lecht": "lt"}
SOURCE_NAME = "Winterhighland"
DEPTH_MAX_AGE_DAYS = 7


def url_for(resort_id: str) -> str:
    return f"https://www.winterhighland.info/snowreports/index.php?resort={SLUGS[resort_id]}"


def parse(html: str, resort_id: str, name: str, *, today: date | None = None) -> dict:
    tree = HTMLParser(html)
    result = empty_result(resort_id, name, SOURCE_NAME, url_for(resort_id))

    # --- last update, e.g. "11.58hrs on Sunday 29th Nov 2026"
    updated = None
    for p in tree.css("p.EditorialBG"):
        t = clean(p.text())
        if t.startswith("Last Update"):
            updated = parse_uk_datetime(t.replace("Last Update", ""), today=today)
            break
    if updated is None:
        raise ParseError("Winterhighland: no 'Last Update' line")

    # --- lifts, with area headings ("Status of Beginner Lifts")
    title = tree.css_first("div.liftstatustitle")
    if title is None:
        raise ParseError("Winterhighland: no lift status table")
    table = title
    while table is not None and table.tag != "table":
        table = table.parent
    group = None
    for tr in table.css("tr"):
        heading = tr.css_first("div.AreaTitleText")
        if heading is not None:
            group = clean(heading.text())
            continue
        for cell in tr.css("td.LiftNameCell"):
            lname = cell.css_first("div.liftname")
            status = cell.css_first("div.status")
            if lname is None or not clean(lname.text()):
                continue
            lift = make_lift(lname.text(), status.text() if status else None, group)
            if group:
                lift["area"] = group.replace("Status of", "").replace("Lifts", "").strip()
            result["lifts"].append(lift)
    if not result["lifts"]:
        raise ParseError("Winterhighland: lift table empty")

    # --- report text: "Official Report" block then "Lift Status & News" block
    texts = []
    for div in tree.css("div.BodyMainText"):
        t = html_to_text(div.html)
        if t:
            texts.append(t)
    report = dedupe_paragraphs("\n".join(texts[:2]))
    result["report_text"] = report or None

    # --- road and weather cells sit after their title cells
    cells = tree.css("td")
    for i, td in enumerate(cells):
        label = clean(td.text()).lower()
        if "liftstatustitle" not in (td.attributes.get("class") or "") or i + 1 >= len(cells):
            continue
        # first line only: road cells also hold links to snowgate webcams
        lines = [clean(x) for x in cells[i + 1].text(separator="\n").split("\n")]
        value = next((x for x in lines if x), None)
        if label == "road status":
            result["road_status"] = value
        elif label == "weather":
            result["weather_text"] = value

    # --- snow level, e.g. "2800 ft (850m)" or "nil ft (nilm)"
    glance = tree.css_first("div.EditorialBG")
    if glance is not None:
        m = re.search(r"Snow Level:\s*(\d+)\s*ft", clean(glance.text()))
        if m:
            result["snow"]["snow_level_m"] = feet_to_m(int(m.group(1)))

    # --- depths, only if measured recently (some blocks are years old)
    for header in tree.css("div.ForumTableHeader"):
        label = clean(header.text()).lower()
        if "base" not in label:
            continue
        box = header.parent.next
        while box is not None and box.tag != "div":
            box = box.next
        if box is None:
            continue
        text = clean(box.text())
        meas = re.search(r"Last Measured:\s*(\d{1,2}/\d{1,2}/\d{2,4})", text)
        measured = parse_uk_datetime(meas.group(1)) if meas else None
        if not measured or (updated.date() - measured.date()) > timedelta(days=DEPTH_MAX_AGE_DAYS):
            continue
        value = cm(text)
        if "upper" in label:
            result["snow"]["upper_cm"] = value
        elif "mid" in label or "lower" in label:
            result["snow"]["lower_cm"] = value

    return finish_from_lifts(result, updated)


def scrape(resort_id: str, name: str) -> dict:
    return fetch_and_parse(url_for(resort_id), parse, resort_id, name)
