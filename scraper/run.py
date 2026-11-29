"""Run every adapter and write site/data/status.json.

    python -m scraper.run            # scrape and write files
    python -m scraper.run --dry-run  # scrape and print JSON, write nothing

Exit code is 1 only if *every* adapter failed (so one broken resort doesn't
turn the GitHub Action red, but a total outage does).
"""
from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

from .adapters import base, cairngorm, glencoe, glenshee, weardale, winterhighland, yadmoss
from .adapters.base import empty_result, utc_now_iso, UK
from .forecast import fetch_forecasts

ROOT = Path(__file__).resolve().parent.parent
RESORTS_FILE = ROOT / "resorts.json"
OUT_FILE = ROOT / "site" / "data" / "status.json"
HISTORY_DIR = ROOT / "site" / "data" / "history"

OFFICIAL = {
    "glencoe": glencoe.scrape,
    "cairngorm": cairngorm.scrape,
    "glenshee": glenshee.scrape,
    "weardale": weardale.scrape,
    "yadmoss": yadmoss.scrape,
}
# Fields worth remembering as "last known" when a later scrape fails.
GOOD_FIELDS = ["status", "status_for_date", "is_provisional", "lifts_open", "lifts_total",
               "road_status", "snow", "report_text", "source_updated_at", "source", "fetched_at"]


def scrape_one(cfg: dict) -> dict:
    rid, name, adapter = cfg["id"], cfg["name"], cfg.get("adapter")
    if adapter is None:
        r = empty_result(rid, name, name, cfg["links"]["report"])
        r["report_text"] = cfg.get("no_adapter_note") or "No live data yet. Check the club's report."
        r["confidence"] = "low"
        r["no_adapter"] = True
        return r

    errors = []
    if adapter in OFFICIAL:
        try:
            return OFFICIAL[adapter]()
        except Exception as e:  # noqa: BLE001 - any failure means "try the fallback"
            errors.append(f"{adapter}: {type(e).__name__}: {e}")
            print(f"[{rid}] primary failed: {errors[-1]}", file=sys.stderr)

    if rid in winterhighland.SLUGS:
        try:
            r = winterhighland.scrape(rid, name)
            if errors:
                r["fallback_reason"] = errors[0]
            return r
        except Exception as e:  # noqa: BLE001
            errors.append(f"winterhighland: {type(e).__name__}: {e}")
            print(f"[{rid}] winterhighland failed: {errors[-1]}", file=sys.stderr)

    r = empty_result(rid, name, name, cfg["links"]["report"])
    r["error"] = "; ".join(errors) or "no adapter ran"
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print JSON, don't write files")
    ap.add_argument("--only", help="comma-separated resort ids to scrape (for testing)")
    args = ap.parse_args(argv)

    config = json.loads(RESORTS_FILE.read_text())["resorts"]
    for cfg in config:
        base.EXTRA_BEGINNER.update(n.lower() for n in cfg.get("beginner_lifts", []))
    previous = {}
    if OUT_FILE.exists():
        try:
            previous = {r["id"]: r for r in json.loads(OUT_FILE.read_text())["resorts"]}
        except (ValueError, KeyError):
            pass

    only = set(args.only.split(",")) if args.only else None
    try:
        forecasts = fetch_forecasts(config)
    except Exception as e:  # noqa: BLE001
        print(f"[forecast] failed: {e}", file=sys.stderr)
        forecasts = {}

    resorts, attempted, failed = [], 0, 0
    for cfg in config:
        rid = cfg["id"]
        if only and rid not in only:
            if rid in previous:
                resorts.append(previous[rid])
            continue
        try:
            r = scrape_one(cfg)
        except Exception:  # noqa: BLE001 - never let one resort kill the run
            r = empty_result(rid, cfg["name"], cfg["name"], cfg["links"]["report"])
            r["error"] = traceback.format_exc(limit=1)
        if cfg.get("adapter"):
            attempted += 1
            if r.get("error"):
                failed += 1

        prev = previous.get(rid, {})
        if r.get("error"):
            # keep the last good values so the page can say "last known: ..."
            if prev and not prev.get("error"):
                r["last_good"] = {k: prev.get(k) for k in GOOD_FIELDS}
            else:
                r["last_good"] = prev.get("last_good")
        r["info"] = {k: v for k, v in cfg.items() if k not in ("adapter", "forecast_point", "beginner_lifts")}
        if not r.get("webcam_stills") and cfg.get("webcam_stills"):
            r["webcam_stills"] = cfg["webcam_stills"]
        r["forecast"] = forecasts.get(rid) or (prev.get("forecast") and {**prev["forecast"], "stale": True})
        resorts.append(r)

    out = {
        "generated_at": utc_now_iso(),
        "credits": "Data © each resort; Scottish fallback data © the resort and Winterhighland Ltd. "
                   "Forecast: Open-Meteo (Met Office UKMO model).",
        "resorts": resorts,
    }
    text = json.dumps(out, indent=1, ensure_ascii=False)
    if args.dry_run:
        print(text)
    else:
        OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        OUT_FILE.write_text(text + "\n")
        HISTORY_DIR.mkdir(parents=True, exist_ok=True)
        from datetime import datetime
        (HISTORY_DIR / f"{datetime.now(UK).date().isoformat()}.json").write_text(text + "\n")
        print(f"wrote {OUT_FILE.relative_to(ROOT)}: {len(resorts)} resorts, {failed}/{attempted} adapters failed")

    if attempted and failed == attempted:
        print("every adapter failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
