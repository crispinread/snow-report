from datetime import date, datetime

import pytest

from scraper.adapters.base import (
    cm, lift_kind, make_lift, normalise_lift_status, parse_uk_datetime, resort_status,
    status_for_date, uk_to_utc_iso,
)


@pytest.mark.parametrize("raw,expected", [
    ("Open", "open"), (" Open ", "open"), ("Closed", "closed"), ("  Closed", "closed"),
    ("Opening", "scheduled"), ("Scheduled", "scheduled"), (" Expected to Open ", "scheduled"),
    ("Closing", "closing"), ("On Hold", "closed"), ("", "unknown"), (None, "unknown"), ("???", "unknown"),
])
def test_lift_status_words(raw, expected):
    assert normalise_lift_status(raw) == expected


@pytest.mark.parametrize("name,kind", [
    ("Funicular", "access"), ("Access Chairlift", "access"), ("Sledging Magic Carpet", "access"),
    ("Dry Slope Magic Carpet", "access"), ("Plastic Slope Poma", "access"),
    ("Snowbadger Magic Carpet 1", "beginner"), ("Rope Tow", "beginner"),
    ("Polar Express Trainer Lift", "beginner"), ("Main Basin T-Bar", "main"), ("Wall Tow", "main"),
])
def test_lift_kind(name, kind):
    assert lift_kind(name) == kind


def test_group_heading_marks_beginner():
    assert lift_kind("Robin Carpet", "Status of Beginner Lifts") == "beginner"
    assert lift_kind("Kestrel Poma", "Status of Beginner Lifts") == "beginner"
    assert lift_kind("Kestrel Poma", "Status of Main Lifts") == "main"


def L(name, status):
    return make_lift(name, status)


def test_resort_status_rules():
    assert resort_status([]) == "unknown"
    assert resort_status([L("Main Basin T-Bar", "Open"), L("Rope Tow", "Closed")]) == "open"
    assert resort_status([L("Main Basin T-Bar", "Closing")]) == "open"
    assert resort_status([L("Main Basin T-Bar", "Closed"), L("Rope Tow", "Open")]) == "partial"
    assert resort_status([L("Main Basin T-Bar", "Opening"), L("Rope Tow", "Closed")]) == "scheduled"
    assert resort_status([L("Main Basin T-Bar", "Closed"), L("Rope Tow", "Closed")]) == "closed"
    # uplift for sightseers/sledgers alone isn't skiing
    assert resort_status([L("Funicular", "Open"), L("Main Basin T-Bar", "Closed")]) == "closed"
    assert resort_status([L("Access Chairlift", "Opening"), L("Sledging Magic Carpet", "Opening"),
                          L("Main Basin T-Bar", "Closed")]) == "closed"


def test_provisional_date_rolls_to_next_day_after_4pm():
    assert status_for_date("scheduled", datetime(2026, 1, 31, 17, 32)) == "2026-02-01"
    assert status_for_date("scheduled", datetime(2026, 1, 31, 8, 0)) == "2026-01-31"
    assert status_for_date("closed", datetime(2026, 1, 31, 17, 32)) == "2026-01-31"


@pytest.mark.parametrize("text,expected", [
    ("29/11/2026 at 11:58 am", datetime(2026, 11, 29, 11, 58)),
    ("29/11/2026 09:36am", datetime(2026, 11, 29, 9, 36)),
    ("11.58hrs on Sunday 29th Nov 2026", datetime(2026, 11, 29, 11, 58)),
    ("Fri 27th November 2026 2:31pm", datetime(2026, 11, 27, 14, 31)),
    ("Wednesday 18 November 2026, 09:04", datetime(2026, 11, 18, 9, 4)),
    ("Fri 27 Nov 11:58am", datetime(2026, 11, 27, 11, 58)),
    ("Tue 10 Feb 17:00pm", datetime(2026, 2, 10, 17, 0)),   # Glenshee writes this
    ("12:15pm 1/2/2026", datetime(2026, 2, 1, 12, 15)),
    ("not a date", None),
])
def test_parse_uk_datetime(text, expected):
    assert parse_uk_datetime(text, today=date(2026, 11, 29)) == expected


def test_year_inferred_across_new_year():
    assert parse_uk_datetime("Wed 31 Dec 9:00am", today=date(2027, 1, 2)) == datetime(2026, 12, 31, 9, 0)


def test_bst_conversion():
    assert uk_to_utc_iso(datetime(2026, 7, 1, 12, 0)) == "2026-07-01T11:00:00Z"
    assert uk_to_utc_iso(datetime(2026, 12, 1, 12, 0)) == "2026-12-01T12:00:00Z"


def test_cm_never_invents_zero():
    assert cm("40cm") == 40
    assert cm(" 5cm ") == 5
    assert cm("0cm") == 0
    assert cm("") is None
    assert cm(None) is None
    assert cm("n/a") is None
