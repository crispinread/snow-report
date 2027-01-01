# snow.crsp.in: Crispin and Neil's SHREDRADAR

Can we ski this weekend? A single page showing lift status, snow reports and a model snow forecast for the UK's natural-snow ski areas within reach of Leeds. It's unofficial: always check the resort before you travel.

## How it works

1. **GitHub Actions** runs `python -m scraper.run` four times a day ([.github/workflows/scrape.yml](.github/workflows/scrape.yml)).
2. The scraper reads each resort's own report, works out a status, adds a Met Office model forecast from Open-Meteo, and writes [site/data/status.json](site/data/status.json).
3. If that file changed, the workflow commits it to `main`. That's all it takes to go live: data commits don't trigger a deploy.
4. **GitHub Pages** hosts `site/` (plain HTML, CSS and JS, no build step). [.github/workflows/pages.yml](.github/workflows/pages.yml) redeploys it only when the page itself changes.
5. The page ([site/app.js](site/app.js)) fetches the JSON from GitHub (`raw.githubusercontent.com`) when it opens, when you come back to it, and every 5 minutes. So the repo has to stay public. It works out each verdict in the browser, so "updated N hours ago" stays accurate.

## Sources

| Resort | Source | Notes |
|---|---|---|
| Glencoe, Cairngorm, Glenshee | Resort's own report page | If it fails, Winterhighland is used automatically |
| Nevis Range, The Lecht | Winterhighland | Winterhighland republishes the official report |
| Weardale | Club's snow report feed | Free text, so status comes from keyword rules (confidence "low") |
| Yad Moss | Club's snow report page | Uses the club's status badge |
| Raise, Allenheads | None yet (links only) | Raise posts on X and Facebook. Allenheads has an RSS feed, so an adapter is a good next step |

## Running it locally

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest -q                       # parser tests against saved pages
.venv/bin/python -m scraper.run --dry-run           # scrape live, print JSON, write nothing
.venv/bin/python -m scraper.run                     # scrape and write site/data/
python3 -m http.server -d site 8000                 # view at http://localhost:8000 (add ?demo=1 for the demo)
```

## What each file is for

- `resorts.json`: static info per resort (links, coordinates, drive time). Edit it by hand. The scraper copies it into `status.json`.
- `scraper/adapters/base.py`: shared fetching (User-Agent, 10s timeout, 2 retries) and **the status rules**, so all the logic is in one place.
- `scraper/adapters/*.py`: one parser per source. Each has a pure `parse(html)` so it can be tested against saved pages in `scraper/tests/fixtures/`.
- `scraper/forecast.py`: Open-Meteo request and the snow estimate.
- `.github/workflows/`: GitHub runs these files. `scrape.yml` runs on a timer (cron times are UTC because GitHub only uses UTC). `test.yml` runs the tests when scraper code changes. `pages.yml` publishes the site.
- `netlify.toml`: left over from Netlify hosting. It only tells Netlify to skip deploys; delete it once the Netlify project is unlinked.
- `site/CNAME`: records the custom domain. The setting that counts is in the repo's Settings > Pages.
- `site/manifest.webmanifest`, `site/sw.js`, `site/icons/`: make the page installable on a phone home screen (a "progressive web app"). The manifest gives the name and icons; the service worker keeps a copy of the page and the last data so it opens with no signal. If you rename or add a file the page needs, add it to `SHELL` in `sw.js`.
- `site/og-image.jpg`: the picture shown when someone shares the link (1200×630, the size WhatsApp, iMessage, Slack and Facebook expect). The `og:` tags in `index.html` point to it.
- `site/data/history/`: one snapshot per day, kept for later trend views.

## When a resort changes its website

The run carries on without it. That card shows "couldn't read" with the last known values, and the Action only goes red if *every* source fails. To fix one:

1. Save the new page into `scraper/tests/fixtures/`.
2. Update that adapter.
3. Run `pytest`.
