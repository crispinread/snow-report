# snow.crsp.in: UK snow and lift status board

## What this is

A single, fast, mobile-friendly web page showing whether you can ski today (or tomorrow) at the UK resorts within reach of Leeds and the Yorkshire Dales. A scheduled job scrapes each resort's own report, normalises it into one JSON file, and a static page renders it. Each resort card links to its webcams.

It's a personal project, shared with friends. Keep it simple, cheap to run (free tier everything) and easy to maintain one resort at a time.

Owner: Crispin Read. Personal GitHub account. Deploys to GitHub Pages (preferred) or Netlify, on the custom domain `snow.crsp.in`.

## Resorts in scope (stage one)

| id | Resort | Primary source | Fallback source |
|---|---|---|---|
| `weardale` | Weardale Ski Club (Swinhope, North Pennines) | https://skiweardale.com/ | Facebook group (link only, do not scrape) |
| `glenshee` | Glenshee Snowsports Centre | https://ski-glenshee.co.uk/Glenshee-Lift-Status | https://www.winterhighland.info/glenshee/ |
| `glencoe` | Glencoe Mountain Resort | https://www.glencoemountain.co.uk/snow-report/ | https://www.winterhighland.info/glencoe/ |
| `cairngorm` | Cairngorm Mountain | https://www.cairngormmountain.co.uk/weather-webcams/mountain-report | https://www.winterhighland.info/cairngorm/ |

The design mockup (see "Design direction") shows nine cards. The other five are in scope as cards from day one, with live data added after the first four work:

| id | Resort | Starting point |
|---|---|---|
| `nevis` | Nevis Range | https://www.winterhighland.info/nevisrange/ plus the resort's own report |
| `lecht` | The Lecht 2090 | https://www.winterhighland.info/lecht/ plus the resort's own report |
| `yadmoss` | Yad Moss (Alston) | Club website; find it and check how it posts reports |
| `raise` | Lake District Ski Club, Raise | Club website; find it and check how it posts reports |
| `allenheads` | Ski Allenheads | Check it's still operating before adding; if not, drop the card |

Until an adapter exists, a card shows `status: "unknown"`, "Check the club's report" and the links. That's a valid state, not a bug.

## What each source looks like (checked Nov 2026, verify before writing parsers)

**Weardale.** Volunteer-run club with two button tows, F1 and F2. There is no structured lift status. The snow report is free text loaded into the home page by JavaScript ("Loading latest Snow Reports..."). News loads from `https://www.skiweardale.com/ajax/news/news.php`, which returns dated entries with an "Update By" signature; the snow report almost certainly comes from a sibling endpoint. Open the page, watch the network requests, find it. Webcam stills are direct images: `https://www.skiweardale.com/currentImage/f1.jpg` and `/currentImage/f2.jpg` (add a cache-busting query string). The club aims to open weekends and Wednesdays when there's cover and volunteers, so "open" has to be inferred from the latest report text. Don't guess: surface the latest report text and its timestamp, and set status from simple keyword rules (see below) with `confidence: "low"`.

**Glenshee.** Own site has a "Daily status" page at `/Glenshee-Lift-Status` with lifts open, road status, weather and cafe hours. Check whether lift-by-lift detail is in the HTML or loaded by JS. Around 21 to 24 lifts grouped by area (Cairnwell, Sunnyside, Meall Odhar, Fionn Coire & Glas Maol). Webcams: https://www.ski-glenshee.co.uk/Webcam

**Glencoe.** WordPress site. `/snow-report/` shows lift status per lift, forecast, snow fall last 24hrs, upper and lower depth, snow level, road status, plus a free-text news block. Glencoe often posts a *provisional* status for the next day the evening before (Winterhighland labels these "Scheduled"). Capture that distinction. Webcams: https://www.glencoemountain.co.uk/webcams/ (also https://www.winterhighland.info/cams/glencoe/).

**Cairngorm.** Mountain report page has road status, funicular status, current and forecast weather, a lift status table (lift name, status, length) and a run status table (run, status, difficulty), plus a "last updated" stamp and summit weather. Webcams are linked from the same page ("View All Webcams"); find the real URL.

**Winterhighland** (`winterhighland.info`) republishes each Scottish resort's official report in a consistent layout: last update time, report text, numbered lift list with Open / Closed / Scheduled / Closing, road status. It's the best fallback and possibly an easier primary. The data is marked © the resort and Winterhighland Ltd. Use it as a fallback only, credit it on the page, and don't hammer it. If we later want it as primary, Crispin will email them first.

Other places that summarise the same data (skiresort.info, OnTheSnow, snow-forecast.com, VisitScotland) are not to be scraped. Snow-forecast.com is fine as an outbound "forecast" link per resort.

## Architecture

Keep it boring.

```
design/mockup.html             Crispin's visual mockup (reference only, not served)
.github/workflows/scrape.yml   scheduled scrape, commits data/status.json
scraper/
  run.py                       entry point: runs every adapter, writes JSON
  adapters/
    base.py                    shared fetch (UA, timeout, retries), status mapping
    weardale.py
    glenshee.py
    glencoe.py
    cairngorm.py
    winterhighland.py          one parser, takes a resort slug
  tests/
    fixtures/                  saved HTML from each source
    test_*.py                  parser tests against fixtures
site/
  index.html
  styles.css
  app.js                       fetches data/status.json, renders cards
  data/status.json             written by the scraper
  data/history/YYYY-MM-DD.json daily snapshot (keep for later trend views)
  CNAME                        contains: snow.crsp.in
resorts.json                   static config: names, URLs, webcams, coords, drive links
```

- **Scraper:** Python 3.12, `httpx` + `selectolax` (or BeautifulSoup if simpler). No headless browser unless a source truly needs one; if it does, find the XHR/JSON endpoint the page calls and hit that instead.
- **Front end:** plain HTML, CSS and vanilla JS. No framework, no build step. GitHub Pages serves `site/` directly.
- **Schedule:** GitHub Actions cron. Crispin asked for daily; resorts update early morning and again late afternoon (Glencoe posts next-day provisional status in the evening), so run at roughly 06:30, 08:00, 12:00 and 17:30 UK time. Note Actions cron is UTC, so it drifts an hour in BST; acceptable. Runs can be delayed by GitHub, also acceptable. Add `workflow_dispatch` so it can be run by hand.
- **Deploy:** scrape job commits `site/data/` only if it changed, then Pages redeploys. Use a `[skip ci]`-style message for data commits if any other workflow exists.

## Data contract (`site/data/status.json`)

```json
{
  "generated_at": "2026-11-29T08:00:12Z",
  "resorts": [
    {
      "id": "glencoe",
      "name": "Glencoe Mountain Resort",
      "status": "open | partial | closed | scheduled | unknown",
      "status_for_date": "2026-11-29",
      "is_provisional": false,
      "lifts_open": 1,
      "lifts_total": 10,
      "lifts": [{ "name": "Access Chairlift", "status": "open | closed | scheduled | closing | unknown" }],
      "runs": [{ "name": "Snowbadger Learners 1", "status": "open", "difficulty": "easy" }],
      "road_status": "Access road is clear.",
      "snow": { "upper_cm": 70, "lower_cm": 0, "last_24h_cm": 0, "snow_level_m": null },
      "weather_text": "Snow showers and a light SE wind",
      "report_text": "The Access Chairlift open, Thur 26th Nov 9am...",
      "source_updated_at": "2026-11-25T16:22:00Z",
      "source": { "name": "Glencoe Mountain Resort", "url": "https://..." },
      "fetched_at": "2026-11-29T08:00:05Z",
      "confidence": "high | low",
      "error": null
    }
  ]
}
```

Rules:

- **Never invent status.** If a parse fails, set `status: "unknown"`, fill `error`, and keep the previous good values in a `last_good` object so the page can say "last known: ...".
- **Use `null`, not 0, for missing numbers.** "0 cm" and "not reported" mean different things.
- **Always keep `source_updated_at`.** Stale data is the main way this page can mislead someone into a long drive. The page must show "updated 3 days ago" prominently and grey out cards older than 24 hours during the season.
- **Status mapping:** `open` when the main uplift is running, `partial` when only beginner/carpet lifts are open, `scheduled` for a declared next-day plan, `closed` when the source says so. Put the mapping in `base.py` with tests.
- **Weardale text rules:** look for phrases like "tows will run/operate", "open", "no skiing", "tows won't run", "closed". Store `confidence: "low"` and always show the raw report text alongside.

## Design direction

`design/mockup.html` is Crispin's mockup ("SHREDRADAR", 90s snow zine). Match its look closely: cream dotted background, thick black borders, hard offset shadows, slight card tilts, Archivo Black / Space Mono / Permanent Marker, the neon pink / acid yellow / cyan / slime green palette, ticker tape, hazard-stripe divider, the verdict stamp on each card, filter buttons (All / Worth it / Scotland / N. England).

The mockup is a visual, not a spec. Every number and phrase in it is placeholder. Keep the style, replace the content with real data:

- **Card fields map to the data contract.** "Lifts" pill = `lifts_open / lifts_total` (or the club's own words for tows). "Base snow report" = `snow.upper_cm` / `snow.lower_cm`, shown as "not reported" when null. The surface tag ("packed powder" etc.) only appears if the resort reports it; never write one ourselves.
- **Three-day snow forecast** needs a forecast source we don't have yet. Use Open-Meteo (free, no API key): daily snowfall, min temp and max wind at each resort's upper lift coordinates. Label it clearly as a model forecast, not the resort's report.
- **The verdict ("Worth it" / "Swerve it")** must be computed, not written by hand. Simple, visible rules in one function, e.g. open or partial today/tomorrow AND report less than 24h old → "Worth it"; closed with 10cm+ forecast → "Watch it"; closed and nothing forecast → "Swerve it"; stale or unknown → "Check the source". Headline and sub-line are picked from a small set of stock phrases per verdict (zine voice is fine and encouraged), plus the resort's real report text underneath. Never generate a claim about conditions that the data doesn't support ("Flypaper is loaded").
- **Weekend verdict box** summarises the computed verdicts ("3 of 9 worth a look this weekend"). On Mon to Wed, say "this weekend" based on forecast only and label it as such.
- **Ticker tape:** real items only, e.g. "GLENCOE: ACCESS CHAIR RUNNING THURS", "WEARDALE: NO SKIING UNTIL MORE SNOW". A few fixed fun lines ("NO FRIENDS ON A POWDER DAY") can stay mixed in. Remove "cams updated every 15 mins" and the "polar vortex" alert unless they come from data.
- **Webcam modal:** drop the generated SVG mountain and fake HUD figures. Stage one: the "Watch webcam" button opens the resort's webcam page in a new tab. Where a direct still image exists (Weardale F1/F2), the modal can show that real image with the VHS/CRT frame and scanlines around it, captioned with the image time if we can get it.
- **Remove** the "Simulate powder dump" button (keep it only behind `?demo=1` for showing friends what a big day looks like, clearly labelled DEMO). Remove "Issue #94", "100% unfiltered gnar" can stay, footer line about "mountain patrol telemetry" becomes the real credits and "unofficial personal page, check the resort before you travel".
- **Build without the Tailwind CDN.** `cdn.tailwindcss.com` is for prototyping and is slow on a phone. Either hand-write the CSS (it's one page) or use the Tailwind standalone CLI to produce a small CSS file committed to `site/`. Self-host or subset the fonts if they slow first load; Font Awesome can go, use a handful of inline SVG icons.
- **Accessibility:** wrap the marquee, tilts-on-hover and blinking REC dot in `prefers-reduced-motion`; keep body text upright and readable (tilts on containers only, small angles); check contrast for white text on neon pink and yellow on black; status must not rely on colour alone (the word OPEN/CLOSED is always there).

## The page

- One card per resort, ordered by status (open first), then by drive time from Leeds.
- Each card: big status pill, "lifts open X of Y", road status, snow depths, a short weather line, the latest report text (collapsed after 3 lines), source link, "updated N hours ago".
- Webcams, stage one: a "Webcams" link per resort. Weardale's F1/F2 stills can show as small thumbnails because they're plain JPEGs; everything else is a link.
- Extra links per resort: official site, Winterhighland page (Scottish), snow-forecast.com page, MWIS / SAIS avalanche forecast for the Scottish ones, Google Maps directions.
- Footer: data credits to each resort and Winterhighland, "this is an unofficial personal page, always check the resort before you travel", last generated time.
- Fast on a phone with poor signal in a car park. No web fonts required, no tracking, small JS.
- UK English throughout.

## Being a good citizen

- Set a clear User-Agent, e.g. `snow.crsp.in status bot (contact: <email Crispin provides>)`.
- Respect robots.txt. Check each source before shipping its adapter.
- No more than one request per page per scheduled run, 10 second timeout, two retries with backoff.
- Link back to every source on every card.
- Don't hotlink anything except the Weardale webcam stills; if they object, switch to links.

## Testing

- Save a real HTML snapshot from each source into `scraper/tests/fixtures/` and test parsers against it. Out of season the pages say "closed" for everything, so also hand-craft at least one "open" fixture per resort from the structure (or grab one from the Wayback Machine).
- `python -m scraper.run --dry-run` prints the JSON without writing.
- The workflow should fail loudly (red X, GitHub email) if every adapter errors, but not if one does.

## Deploy and domain

1. Repo on Crispin's personal GitHub, public (Pages is free for public repos).
2. Settings > Pages > deploy from GitHub Actions, serving `site/`.
3. `site/CNAME` contains `snow.crsp.in`.
4. At the DNS provider for `crsp.in`, add a CNAME record: host `snow`, value `<github-username>.github.io`.
5. Back in Pages settings, tick "Enforce HTTPS" once the certificate is issued (can take up to an hour).

If using Netlify instead: same repo, publish directory `site`, no build command; keep the GitHub Action for scraping; add the custom domain in Netlify and point the `snow` CNAME at the Netlify site address.

## Build order

1. `resorts.json` with all nine resorts' static info and links. Build the zine-style page from `design/mockup.html`, rendering from `resorts.json` with every card showing "unknown". Deploy and get `snow.crsp.in` working.
2. Winterhighland adapter (covers three resorts in one parser) plus the data contract and staleness display.
3. Official-site adapters for Glencoe, Cairngorm, Glenshee, with Winterhighland as automatic fallback.
4. Weardale: find the snow report endpoint, text rules, webcam thumbnails.
5. Open-Meteo three-day forecast per resort, then the computed verdicts and weekend summary.
6. Nevis Range and The Lecht via Winterhighland, then Yad Moss, Raise and Allenheads.
7. Daily history snapshots.

Stage two ideas, not now: webcam embeds, push or email alerts when a resort opens.

## Working with Crispin

He has a software background but wants the "why is it here" explained when it comes to tooling: say what a file or setting does and why it lives where it does (e.g. what `.github/workflows/` is, what the `CNAME` file does, why cron is in UTC). Keep explanations short. Ask before adding dependencies or paid services.
