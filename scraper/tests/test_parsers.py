"""Parser tests against saved real pages.

Files named *_2026-11-29 were fetched live at the start of the 2026/27 season.
The *_open_*, *_provisional_* and *_expected_* files are real pages from the
Wayback Machine (web.archive.org) on days when lifts were running or planned.
"""
from datetime import date
from pathlib import Path

import pytest

from scraper.adapters import base, cairngorm, glencoe, glenshee, weardale, winterhighland, yadmoss
from scraper.adapters.base import ParseError

FIX = Path(__file__).parent / "fixtures"


def read(name):
    return (FIX / name).read_text(encoding="utf-8", errors="replace")


@pytest.fixture(autouse=True)
def glenshee_beginners():
    base.EXTRA_BEGINNER.add("dink dink poma")
    yield
    base.EXTRA_BEGINNER.discard("dink dink poma")


# ---------------- Glencoe
def test_glencoe_out_of_season_access_chair_only_is_closed():
    r = glencoe.parse(read("glencoe_2026-11-29.html"), today=date(2026, 11, 29))
    assert r["status"] == "closed"
    assert (r["lifts_open"], r["lifts_total"]) == (0, 10)
    assert r["source_updated_at"] == "2026-11-29T11:58:00Z"
    assert r["snow"] == {"upper_cm": 40, "lower_cm": 35, "last_24h_cm": 5, "snow_level_m": None}
    assert r["road_status"] == "Access road is clear."
    assert "Not enough snow for skiing" in r["report_text"]
    assert "twitter" not in r["report_text"].lower()
    assert len(r["runs"]) == 15


def test_glencoe_open_day():
    r = glencoe.parse(read("glencoe_open_2026-01-31.html"), today=date(2026, 1, 31))
    assert r["status"] == "open"
    assert r["lifts_open"] == 5
    assert r["snow"]["upper_cm"] == 70


def test_glencoe_evening_provisional_is_for_tomorrow():
    r = glencoe.parse(read("glencoe_provisional_2026-02-01.html"), today=date(2026, 2, 1))
    assert r["status"] == "scheduled"
    assert r["is_provisional"] is True
    assert r["status_for_date"] == "2026-02-01"  # posted 17:32 on 31 Jan


# ---------------- Cairngorm
def test_cairngorm_beginner_only_is_partial():
    r = cairngorm.parse(read("cairngorm_2026-11-29.html"), today=date(2026, 11, 29))
    assert r["status"] == "partial"
    assert r["road_status"] == "Open"
    assert r["snow"]["snow_level_m"] == 700
    assert r["source_updated_at"] == "2026-11-29T09:36:00Z"
    assert "Season Pass holders" in r["report_text"]
    assert len(r["runs"]) == 35


def test_cairngorm_open_day():
    r = cairngorm.parse(read("cairngorm_open_2026-01-24.html"), today=date(2026, 1, 24))
    assert r["status"] == "open"
    assert r["lifts_open"] == 4


# ---------------- Glenshee
def test_glenshee_closed():
    r = glenshee.parse(read("glenshee_2026-11-29.html"), today=date(2026, 11, 29))
    assert r["status"] == "closed"
    assert r["lifts_total"] == 22
    assert r["road_status"] == "Open"
    assert r["source_updated_at"] == "2026-11-27T11:58:00Z"


def test_glenshee_open_day():
    r = glenshee.parse(read("glenshee_open_2026-03-07.html"), today=date(2026, 3, 7))
    assert r["status"] == "open"
    assert r["lifts_open"] == 10


def test_glenshee_expected_to_open_in_evening_is_tomorrow():
    r = glenshee.parse(read("glenshee_expected_2026-02-10.html"), today=date(2026, 2, 10))
    assert r["status"] == "scheduled"
    assert r["status_for_date"] == "2026-02-11"


# ---------------- Winterhighland
@pytest.mark.parametrize("rid,status,total", [
    ("glencoe", "closed", 9), ("glenshee", "closed", 22), ("cairngorm", "partial", 13),
    ("nevis", "closed", 10), ("lecht", "closed", 10),
])
def test_winterhighland(rid, status, total):
    r = winterhighland.parse(read(f"wh_{rid}_2026-11-29.html"), rid, rid, today=date(2026, 11, 29))
    assert r["status"] == status
    assert r["lifts_total"] == total
    assert r["source"]["name"] == "Winterhighland"
    assert r["source_updated_at"]


def test_winterhighland_open_day():
    r = winterhighland.parse(read("wh_glencoe_open_2026-02-08.html"), "glencoe", "Glencoe")
    assert r["status"] == "open"
    assert r["lifts_open"] == 7


def test_winterhighland_ignores_years_old_depths():
    r = winterhighland.parse(read("wh_cairngorm_2026-11-29.html"), "cairngorm", "Cairngorm")
    assert r["snow"]["upper_cm"] is None  # block says "Last Measured: 26/01/13"


def test_winterhighland_lecht_groups_beginner_lifts():
    r = winterhighland.parse(read("wh_lecht_2026-11-29.html"), "lecht", "Lecht")
    kinds = {l["name"]: l["kind"] for l in r["lifts"]}
    assert kinds["Robin Carpet"] == "beginner"
    assert kinds["Eagle Poma"] == "main"


def test_garbage_raises():
    with pytest.raises(ParseError):
        winterhighland.parse("<html><body>nope</body></html>", "glencoe", "Glencoe")
    with pytest.raises(ParseError):
        glencoe.parse("<html></html>")


# ---------------- Weardale (free text, low confidence)
def test_weardale_latest_entry():
    r = weardale.parse(read("weardale_2026-11-29.html"), today=date(2026, 11, 29))
    assert r["status"] == "closed"
    assert r["confidence"] == "low"
    assert r["report_text"] == "Tows wont run until new snow"
    assert "Update By" not in r["report_text"]
    assert r["source_updated_at"] == "2026-11-27T14:31:00Z"


@pytest.mark.parametrize("text,expected", [
    ("Tows wont run until new snow", ("closed", False)),
    ("The tows will not run today(Wednesday).", ("closed", False)),
    ("No skiing this weekend", ("closed", False)),
    ("f2 also running, better snow with height, still snowing.", ("open", False)),
    ("We intend to operate the tow or tows tomorrow Sunday from 9.30", ("scheduled", True)),
    ("Tows will run Sat from 930 . Road clear to car park but may snow overnight.", ("scheduled", False)),
    ("We will check conditions in the morning and update if we intend to open", ("unknown", False)),
    ("there is a chance of skiing in the morning", ("unknown", False)),
    ("Winter tyres or chains needed", ("unknown", False)),
])
def test_weardale_text_rules(text, expected):
    assert weardale.infer_status(text) == expected


# ---------------- Yad Moss
def test_yadmoss_badge():
    r = yadmoss.parse(read("yadmoss_2026-11-29.html"), today=date(2026, 11, 29))
    assert r["status"] == "closed"
    assert r["source_updated_at"] == "2026-11-18T09:04:00Z"
    assert "Greg" not in (r["report_text"] or "")  # poster's name never stored
