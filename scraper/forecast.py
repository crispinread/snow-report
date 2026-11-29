"""Model snow forecast per resort, from Open-Meteo (free, no API key).

We ask for the Met Office's UKMO model ("ukmo_seamless") at each resort's top
lift, with the summit elevation so temperatures are corrected for height.
Open-Meteo doesn't recompute snowfall after that correction (a 1,100m summit
at -2C still shows 0cm snow if the valley is +2C), so we estimate it ourselves:

    an hour's precipitation counts as snow when the height-corrected
    temperature is at or below SNOW_TEMP_C; 1mm of water = 0.7cm of snow
    (the same 7:1 ratio Open-Meteo uses).

It's a model estimate, labelled as such on the page, not a resort report.
One request per run covers every resort.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from .adapters.base import fetch

API = "https://api.open-meteo.com/v1/forecast"
MODEL = "ukmo_seamless"
SOURCE = {"name": "Open-Meteo, Met Office UKMO model", "url": "https://open-meteo.com/"}
SNOW_TEMP_C = 0.5
CM_PER_MM = 0.7
DAYS = 7


def build_url(points: list[dict]) -> str:
    lat = ",".join(f"{p['lat']:.4f}" for p in points)
    lon = ",".join(f"{p['lon']:.4f}" for p in points)
    elev = ",".join(str(int(p["elevation_m"])) for p in points)
    return (
        f"{API}?latitude={lat}&longitude={lon}&elevation={elev}&models={MODEL}"
        "&hourly=temperature_2m,precipitation,wind_speed_10m,wind_gusts_10m,weather_code"
        f"&timezone=Europe%2FLondon&forecast_days={DAYS}&wind_speed_unit=mph"
    )


def summarise(hourly: dict) -> list[dict]:
    """Turn one location's hourly arrays into per-day figures."""
    days: dict[str, dict] = defaultdict(lambda: {
        "snow_cm": 0.0, "precip_mm": 0.0, "temp_min_c": None, "temp_max_c": None,
        "wind_max_mph": None, "gust_max_mph": None, "codes": [],
    })
    keys = ["temperature_2m", "precipitation", "wind_speed_10m", "wind_gusts_10m", "weather_code"]
    for i, ts in enumerate(hourly["time"]):
        t, p, w, g, code = (hourly.get(k, [None] * len(hourly["time"]))[i] for k in keys)
        d = days[ts[:10]]
        if p is not None:
            d["precip_mm"] += p
            if t is not None and t <= SNOW_TEMP_C:
                d["snow_cm"] += p * CM_PER_MM
        if t is not None:
            d["temp_min_c"] = t if d["temp_min_c"] is None else min(d["temp_min_c"], t)
            d["temp_max_c"] = t if d["temp_max_c"] is None else max(d["temp_max_c"], t)
        if w is not None:
            d["wind_max_mph"] = w if d["wind_max_mph"] is None else max(d["wind_max_mph"], w)
        if g is not None:
            d["gust_max_mph"] = g if d["gust_max_mph"] is None else max(d["gust_max_mph"], g)
        if code is not None:
            d["codes"].append(code)
    out = []
    for date_str in sorted(days):
        d = days[date_str]
        # the "worst" weather code of the day (WMO codes rise with severity)
        code = max(d.pop("codes")) if d["codes"] else None
        out.append({
            "date": date_str,
            "snow_cm": round(d["snow_cm"]),
            "precip_mm": round(d["precip_mm"], 1),
            "temp_min_c": None if d["temp_min_c"] is None else round(d["temp_min_c"]),
            "temp_max_c": None if d["temp_max_c"] is None else round(d["temp_max_c"]),
            "wind_max_mph": None if d["wind_max_mph"] is None else round(d["wind_max_mph"]),
            "gust_max_mph": None if d["gust_max_mph"] is None else round(d["gust_max_mph"]),
            "weather_code": code,
        })
    return out


def fetch_forecasts(resorts: list[dict]) -> dict[str, dict]:
    """Return {resort_id: forecast} for resorts that have forecast coordinates."""
    points = [r["forecast_point"] | {"id": r["id"]} for r in resorts if r.get("forecast_point")]
    if not points:
        return {}
    data = fetch(build_url(points)).json()
    if isinstance(data, dict):
        data = [data]
    fetched = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {}
    for point, loc in zip(points, data):
        out[point["id"]] = {
            "source": SOURCE,
            "model_note": f"Model estimate at {point['elevation_m']}m. Snow = precipitation "
                          f"falling at or below {SNOW_TEMP_C}°C.",
            "elevation_m": point["elevation_m"],
            "fetched_at": fetched,
            "days": summarise(loc["hourly"]),
        }
    return out
