"""Cairngorm Mountain: https://www.cairngormmountain.co.uk/mountain-report/

Server-rendered WordPress page (the "Loading Report Data..." widget is separate;
the report itself is in the HTML). Lift and run tables use <span class="open">
/ <span class="closed">.
"""
from __future__ import annotations

import re
from datetime import date

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import (
    fetch_and_parse,
    ParseError, clean, dedupe_paragraphs, empty_result, fetch, finish_from_lifts,
    html_to_text, make_lift, parse_uk_datetime,
)

URL = "https://www.cairngormmountain.co.uk/mountain-report/"
SOURCE_NAME = "Cairngorm Mountain"


def _table_after(h2):
    node = h2.next
    while node is not None:
        if node.tag == "table":
            return node
        if node.tag == "div":
            t = node.css_first("table")
            if t is not None:
                return t
        if node.tag == "h2":
            return None
        node = node.next
    return None


def parse(html: str, *, today: date | None = None) -> dict:
    tree = HTMLParser(html)
    result = empty_result("cairngorm", "Cairngorm Mountain", SOURCE_NAME, URL)

    content = tree.css_first("div.content-text")
    if content is None:
        raise ParseError("Cairngorm: no content-text block")

    road = content.css_first("#report-info li.road")
    if road is not None:
        result["road_status"] = re.sub(r"^Road:\s*", "", clean(road.text())) or None
    funicular = content.css_first("#report-info li.funicular")

    stamp = content.css_first("h4 span.red")
    if stamp is None:
        raise ParseError("Cairngorm: no update timestamp")
    updated = parse_uk_datetime(stamp.text(), today=today)

    # report: the paragraphs between the timestamp and "News from the Slopes"
    parts: list[str] = []
    node = stamp.parent.next
    while node is not None and node.tag != "h2" and node.tag != "hr":
        if node.tag == "p":
            t = clean(node.text())
            m = re.match(r"Snow Level:\s*(\d+)\s*m", t)
            if m:
                result["snow"]["snow_level_m"] = int(m.group(1))
            else:
                parts.append(html_to_text(node.html))
        node = node.next
    h2s = {clean(h.text()): h for h in content.css("h2")}
    news = h2s.get("News from the Slopes")
    if news is not None:
        ul = news.next
        while ul is not None and ul.tag not in ("ul", "h2"):
            ul = ul.next
        if ul is not None and ul.tag == "ul":
            parts.extend(clean(li.text()) for li in ul.css("li"))
    if funicular is not None:
        parts.insert(0, clean(funicular.text()))
    result["report_text"] = dedupe_paragraphs("\n".join(p for p in parts if p)) or None

    weather = []
    for p in content.css("div.col-2 p"):
        t = html_to_text(p.html).replace("\n", " ")
        if t.startswith("Current Weather:"):
            weather.insert(0, t.replace("Current Weather:", "").strip())
        elif t.startswith("Forecast Weather:"):
            weather.append("Forecast: " + t.replace("Forecast Weather:", "").strip())
    result["weather_text"] = " ".join(weather) or None

    lift_h2 = h2s.get("Lift Status")
    lift_table = _table_after(lift_h2) if lift_h2 is not None else None
    if lift_table is None:
        raise ParseError("Cairngorm: no lift table")
    for tr in lift_table.css("tr"):
        tds = tr.css("td")
        if len(tds) >= 2:
            result["lifts"].append(make_lift(tds[0].text(), tds[1].text()))
    if not result["lifts"]:
        raise ParseError("Cairngorm: lift table empty")

    run_h2 = h2s.get("Run Status")
    run_table = _table_after(run_h2) if run_h2 is not None else None
    if run_table is not None:
        for tr in run_table.css("tr"):
            tds = tr.css("td")
            if len(tds) >= 3:
                result["runs"].append({
                    "name": clean(tds[0].text()),
                    "status": make_lift("x", tds[1].text())["status"],
                    "difficulty": clean(tds[2].text()).lower() or None,
                })

    return finish_from_lifts(result, updated)


def scrape() -> dict:
    return fetch_and_parse(URL, parse)
