"""Glenshee Snowsports Centre: https://www.ski-glenshee.co.uk/Glenshee-Lift-Status

Plain server-rendered HTML. Each lift is a div.runtable with a <label> and a
<span class="tag closed|open|opening">. In the evening Glenshee marks the next
day's lifts "Expected to Open", which becomes status "scheduled".
"""
from __future__ import annotations

import re
from datetime import date

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .base import (
    fetch_and_parse,
    ParseError, clean, empty_result, fetch, finish_from_lifts, make_lift, parse_uk_datetime,
)

URL = "https://www.ski-glenshee.co.uk/Glenshee-Lift-Status"
SOURCE_NAME = "Glenshee Snowsports Centre"


def parse(html: str, *, today: date | None = None) -> dict:
    tree = HTMLParser(html)
    result = empty_result("glenshee", "Glenshee Snowsports Centre", SOURCE_NAME, URL)

    stamp = None
    for h2 in tree.css("section.banner h2"):
        t = clean(h2.text())
        if t.startswith("Lift Status at"):
            stamp = t.replace("Lift Status at", "")
    if not stamp:
        raise ParseError("Glenshee: no 'Lift Status at' heading")
    updated = parse_uk_datetime(stamp, today=today)

    info = tree.css_first("div.pagelinks.infos")
    if info is None:
        raise ParseError("Glenshee: no info block")
    for block in (n for n in info.iter() if n.tag == "div"):
        h4 = block.css_first("h4")
        if h4 is None:
            continue
        label = clean(h4.text()).lower()
        if label == "roads":
            price = block.css_first("div.price")
            result["road_status"] = clean(price.text()).rstrip(".") if price else None
        elif label.startswith("condition of runs"):
            p = block.css_first("p")
            result["report_text"] = clean(p.text()) if p else None
        elif label == "weather":
            bits = []
            for row in block.css("div.runtable"):
                t = clean(row.text())
                if t.startswith(("Wind Speed", "Temperature", "Wind Chill")):
                    bits.append(t)
            result["weather_text"] = ", ".join(bits) or None

    forecast = None
    for h4 in tree.css("h4"):
        if clean(h4.text()) == "Weather Forecast":
            p = h4.next
            while p is not None and p.tag != "p":
                p = p.next
            forecast = clean(p.text()) if p is not None else None
    if forecast:
        result["weather_text"] = f"{result['weather_text']}. Forecast: {forecast}" \
            if result["weather_text"] else f"Forecast: {forecast}"

    # lifts: the block whose heading is "Lifts"
    for h4 in tree.css("h4"):
        if clean(h4.text()) != "Lifts":
            continue
        for row in h4.parent.css("div.runtable"):
            label = row.css_first("label")
            tag = row.css_first("span.tag")
            if label is not None:
                result["lifts"].append(make_lift(label.text(), tag.text() if tag else None))
    if not result["lifts"]:
        raise ParseError("Glenshee: no lifts found")

    return finish_from_lifts(result, updated)


def scrape() -> dict:
    return fetch_and_parse(URL, parse)
