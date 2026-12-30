/* SHREDRADAR // snow.crsp.in
   Fetches status.json (written by the scraper, read from GitHub) and renders the cards.
   The verdict rules are in computeVerdict() below: one function, on purpose. */
"use strict";

const TZ = "Europe/London";
const FRESH_HOURS = 24;          // open/partial/scheduled reports older than this aren't trusted
const CLOSED_TRUST_DAYS = 7;     // "closed" stays believable for a week
const WATCH_CM = 10;             // model snow over 3 days that turns "swerve" into "watch"
const WEEKEND_FORECAST_CM = 5;   // Mon-Wed weekend box threshold
// Words in a report that mean "running, but not for you": never call those "worth it".
const RESTRICTED = /pass holders only|members only|season pass only|do not travel|don'?t travel|private (session|hire)/i;
const STATUS_ORDER = { open: 0, partial: 1, scheduled: 2, closed: 3, unknown: 4 };
const ACCENTS = ["acc-yellow", "acc-cyan", "acc-green", "acc-pink"];

const params = new URLSearchParams(location.search);
const DEMO = params.get("demo") === "1";
let DATA = null;
let filter = "ALL";

// ---------------------------------------------------------------- helpers
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const ukDate = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" }).format(d);
const ukWeekday = (d) => new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short" }).format(d);
const ukWhen = (d) => new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(d);
const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const dayName = (iso) => new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", weekday: "short" }).format(new Date(iso + "T12:00:00Z")).toUpperCase();
const hoursSince = (iso, now) => (iso ? (now - new Date(iso)) / 36e5 : Infinity);

function ago(iso, now) {
  if (!iso) return "time not given";
  const h = hoursSince(iso, now);
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min ago`;
  if (h < 36) return `${Math.round(h)} hour${Math.round(h) === 1 ? "" : "s"} ago`;
  const d = Math.round(h / 24);
  return `${d} days ago`;
}
// Stock phrases are picked by resort + date so they don't change on every reload.
function pick(list, seed) {
  let h = 0;
  for (const c of seed) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return list[h % list.length];
}
const inSeason = (now) => { const m = Number(ukDate(now).slice(5, 7)); return m >= 11 || m <= 4; };

// Small inline icons (replacing Font Awesome)
const ICON = {
  snow: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 4l3 2 3-2M9 20l3-2 3 2"/></svg>',
  cloud: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7 19a5 5 0 0 1-.6-10A6.5 6.5 0 0 1 19 9.5 4.8 4.8 0 0 1 18 19Z"/></svg>',
  rain: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7 15a4.5 4.5 0 0 1-.5-9A6 6 0 0 1 18 7a4 4 0 0 1-.5 8Z"/><path stroke="currentColor" stroke-width="2" stroke-linecap="round" d="m8 18-1 3m5-3-1 3m5-3-1 3"/></svg>',
  sun: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="5" fill="currentColor"/><path stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M12 1v3m0 16v3M1 12h3m16 0h3M4.2 4.2l2.1 2.1m11.4 11.4 2.1 2.1M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/></svg>',
  lift: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" d="M2 5l20-3M12 3.5V9M6 9h12v9a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2Zm0 5h12"/></svg>',
  ruler: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" d="M8 2h8v20H8zM8 6h4M8 10h3M8 14h4M8 18h3"/></svg>',
  cam: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M3 6h12a2 2 0 0 1 2 2v1.5l4-2.5v10l-4-2.5V16a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z"/></svg>',
  clock: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm1 5v5.4l3.3 3.3-1.4 1.4-3.9-3.9V7Z"/></svg>',
  fire: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2s5 4.5 5 10a5 5 0 0 1-10 0c0-2 1-3.5 1-3.5S9 11 10.5 11C10.5 7 12 2 12 2Z"/></svg>',
  skull: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a8 8 0 0 0-5 14.2V20h3v-2h1v2h2v-2h1v2h3v-3.8A8 8 0 0 0 12 2ZM9 9.5a1.8 1.8 0 1 1 0 3.6 1.8 1.8 0 0 1 0-3.6Zm6 0a1.8 1.8 0 1 1 0 3.6 1.8 1.8 0 0 1 0-3.6Z"/></svg>',
  eye: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 5C6 5 2 12 2 12s4 7 10 7 10-7 10-7-4-7-10-7Zm0 11a4 4 0 1 1 0-8 4 4 0 0 1 0 8Z"/></svg>',
  q: '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20Zm1 16h-2v-2h2Zm1.6-6.4-.9.9c-.6.6-.7 1-.7 2h-2v-.5c0-1 .3-1.7 1-2.4l1.2-1.2a1.7 1.7 0 1 0-2.9-1.2H8.5a3.5 3.5 0 1 1 6.1 2.4Z"/></svg>',
};
function weatherIcon(code, snowCm) {
  if (snowCm > 0 || (code >= 71 && code <= 77) || code === 85 || code === 86) return ICON.snow;
  if (code >= 51) return ICON.rain;
  if (code >= 2) return ICON.cloud;
  return ICON.sun;
}

// ---------------------------------------------------------------- the verdict
/* One function, visible rules. Returns {key, badge, headline, why}.
   - worth:  open/partial/scheduled for today or tomorrow AND report < 24h old
   - watch:  closed (believably recent) AND model shows >= 10cm in the next 3 days
   - swerve: closed (believably recent) AND model shows < 10cm
   - check:  no data, a scrape error, a report too old to trust, or a running
             resort whose report says it's restricted ("pass holders only")
   Headlines are stock phrases; the "why" line only states what the data says. */
function computeVerdict(r, now) {
  const today = ukDate(now);
  const tomorrow = addDays(today, 1);
  const age = hoursSince(r.source_updated_at, now);
  const snow3 = forecastNext(r, now, 3).reduce((s, d) => s + (d.snow_cm || 0), 0);
  const seed = r.id + today;
  const lifts = r.lifts_total ? `${r.lifts_open} of ${r.lifts_total} lifts open` : null;

  if (r.no_adapter) {
    return { key: "check", badge: "Check the source", headline: pick(["CHECK THE HOTLINE!", "PHONE A FRIEND!", "DO YOUR HOMEWORK!"], seed),
      why: "We don't read this club's report automatically yet. Use the links below." };
  }
  if (r.error || r.status === "unknown") {
    return { key: "check", badge: "Check the source", headline: pick(["CHECK THE HOTLINE!", "PHONE A FRIEND!", "DO YOUR HOMEWORK!"], seed),
      why: r.error ? "We couldn't read the report on the last check." : "The report doesn't say clearly whether it's open. Read it below." };
  }
  const forDate = r.status_for_date;
  const current = !forDate || forDate >= today;
  if (["open", "partial", "scheduled"].includes(r.status)) {
    if (age <= FRESH_HOURS && current && (!forDate || forDate <= tomorrow) && RESTRICTED.test(r.report_text || "")) {
      return { key: "check", badge: "Read the report", headline: pick(["SMALL PRINT ALERT!", "READ BEFORE YOU DRIVE!", "NOT FOR EVERYONE!"], seed),
        why: `${lifts ? lifts + ", but the" : "The"} report mentions restrictions (like "pass holders only" or "do not travel"). Read it before you go.` };
    }
    if (age <= FRESH_HOURS && current && (!forDate || forDate <= tomorrow)) {
      const when = forDate === tomorrow ? "tomorrow" : "today";
      const why = r.status === "open" ? `${lifts || "Running"} ${when}, report ${ago(r.source_updated_at, now)}.`
        : r.status === "partial" ? `Beginner lifts only ${when}${lifts ? ` (${lifts})` : ""}, report ${ago(r.source_updated_at, now)}.`
        : `Lifts declared for ${when}${r.is_provisional ? " (provisional)" : ""}, posted ${ago(r.source_updated_at, now)}.`;
      return { key: "worth", badge: r.status === "partial" ? "Worth it (beginners)" : "Worth it",
        headline: pick(r.status === "partial" ? ["NURSERY SLOPE SESH!", "BABY STEPS!", "LEARNERS' DAY OUT!"]
          : ["SEND IT!", "WAX THE PLANKS!", "GET UP THERE!", "CALL IN SICK!"], seed), why };
    }
    return { key: "check", badge: "Check the source", headline: pick(["IS IT STILL ON?", "CHECK THE HOTLINE!", "DOUBLE-CHECK IT!"], seed),
      why: `Last report said ${r.status}, but that was ${ago(r.source_updated_at, now)}${!current ? ` (for ${dayName(forDate)})` : ""}.` };
  }
  // closed
  if (age > CLOSED_TRUST_DAYS * 24) {
    return { key: "check", badge: "Check the source", headline: pick(["GONE QUIET!", "CHECK THE HOTLINE!", "DUST ON THE REPORT!"], seed),
      why: `Last report (closed) was ${ago(r.source_updated_at, now)}. Nothing newer yet.` };
  }
  if (snow3 >= WATCH_CM) {
    return { key: "watch", badge: "Watch it", headline: pick(["FINGERS CROSSED!", "SNOW DANCE TIME!", "KEEP AN EYE ON IT!"], seed),
      why: `Closed now, but the model shows about ${snow3}cm up top in the next 3 days.` };
  }
  return { key: "swerve", badge: "Swerve it", headline: pick(["STRAIGHT TO THE PUB!", "WAX AND WAIT!", "NOT TODAY, PAL!", "BACK TO THE DRY SLOPE!"], seed),
    why: `Closed, and the model shows ${snow3 ? `only ${snow3}cm` : "no snow"} in the next 3 days.` };
}

function forecastNext(r, now, n) {
  const days = (r.forecast && r.forecast.days) || [];
  const today = ukDate(now);
  return days.filter((d) => d.date >= today).slice(0, n);
}

// ---------------------------------------------------------------- rendering
function statusPill(r, now) {
  const today = ukDate(now);
  let label = { open: "OPEN", partial: "BEGINNER LIFTS ONLY", scheduled: "LIFTS PLANNED", closed: "CLOSED", unknown: "NO LIVE STATUS" }[r.status] || "NO LIVE STATUS";
  let sub = "";
  if (r.status_for_date && r.status !== "unknown") {
    if (r.status_for_date > today) sub = `for ${dayName(r.status_for_date)}${r.is_provisional ? " (provisional)" : ""}`;
    else if (r.status_for_date < today) sub = `as of ${dayName(r.status_for_date)}`;
  }
  if (r.error) { label = "COULDN'T READ"; sub = "see last known below"; }
  const cls = r.error ? "unknown" : r.status;
  return `<div class="status-pill st-${esc(cls)}">${esc(label)}${sub ? `<small>${esc(sub)}</small>` : ""}</div>`;
}

function liftsPill(r) {
  const info = r.info || {};
  const text = r.lifts_total ? `${r.lifts_open} / ${r.lifts_total} LIFTS` : (r.lifts_label || info.lifts_note || "Lifts: see report");
  return `<div class="lifts-pill">${ICON.lift} ${esc(text)}</div>`;
}

function snowBox(r) {
  const s = r.snow || {};
  const upper = s.upper_cm;
  const bits = [];
  if (s.lower_cm != null) bits.push(`<span class="mini">LOWER: ${esc(s.lower_cm)}CM</span>`);
  if (s.last_24h_cm != null) bits.push(`<span class="mini">LAST 24H: ${esc(s.last_24h_cm)}CM</span>`);
  if (s.snow_level_m != null) bits.push(`<span class="mini">SNOW LEVEL: ${esc(s.snow_level_m)}M</span>`);
  const main = upper != null
    ? `<div><span class="big">${esc(upper)}</span> <span class="unit">CM UPPER</span></div>`
    : `<div><span class="big nr">NOT REPORTED</span></div>`;
  return `<div class="snowbox">
      <div class="label">${ICON.ruler} Snow depth (resort report)</div>
      <div class="snow-figs">${main}${bits.join("")}</div>
    </div>`;
}

function camBox(r) {
  const info = r.info || {};
  if (r.webcam_stills && r.webcam_stills.length) {
    return `<button class="btn camlink" data-cam="${esc(r.id)}">
        <span class="live"><span class="dot rec" aria-hidden="true"></span> LIVE STILL</span>
        ${ICON.cam}<strong>WATCH WEBCAM</strong></button>`;
  }
  const url = info.links && info.links.webcams;
  if (!url) return "";
  return `<a class="btn camlink" href="${esc(url)}" target="_blank" rel="noopener">
      <span class="live"><span class="dot rec" aria-hidden="true"></span> OPENS RESORT SITE</span>
      ${ICON.cam}<strong>${esc(info.webcam_label || "WATCH WEBCAM")}</strong><span class="sr-only"> (opens in a new tab)</span></a>`;
}

function forecastBox(r, now) {
  const days = forecastNext(r, now, 3);
  if (!days.length) return "";
  const total = days.reduce((s, d) => s + (d.snow_cm || 0), 0);
  const today = ukDate(now);
  const cells = days.map((d) => {
    const snowy = d.snow_cm > 0;
    const name = d.date === today ? "TODAY" : dayName(d.date);
    return `<div class="day ${snowy ? "snowy" : ""}">
        <div class="dname">${name}</div>
        ${weatherIcon(d.weather_code, d.snow_cm)}
        <div class="cm">${snowy ? "+" + d.snow_cm : "0"}CM</div>
        <div class="meta">${d.temp_min_c ?? "?"}°/${d.temp_max_c ?? "?"}°C • ${d.gust_max_mph ?? "?"}mph gust</div>
      </div>`;
  }).join("");
  const f = r.forecast;
  return `<div class="forecast">
      <div class="forecast-head">
        <span class="label">${ICON.snow} Snow forecast up top (model)</span>
        <span class="total">+${total}CM</span>
      </div>
      <div class="days">${cells}</div>
      <p class="model-note">Met Office UKMO model via Open-Meteo at ${esc(f.elevation_m)}m. A computer estimate, not the resort's report.${f.stale ? " (Forecast from an earlier check.)" : ""}</p>
    </div>`;
}

function reportBlock(r, now) {
  const parts = [];
  if (r.error && r.last_good && r.last_good.status) {
    parts.push(`<div class="lastgood">Last known (${esc(ago(r.last_good.source_updated_at, now))}): ${esc(r.last_good.status.toUpperCase())}${r.last_good.lifts_total ? `, ${esc(r.last_good.lifts_open)} of ${esc(r.last_good.lifts_total)} lifts` : ""}</div>`);
  }
  const text = r.report_text || (r.last_good && r.last_good.report_text);
  if (text) {
    const long = text.length > 180 || text.split("\n").length > 3;
    parts.push(`<div class="report">
        <div class="label">From the ${r.source && r.source.name === "Winterhighland" ? "official report (via Winterhighland)" : r.confidence === "low" ? "club's own words" : "resort's report"}</div>
        <p class="report-text ${long ? "clamp" : ""}" id="rt-${esc(r.id)}">${esc(text)}</p>
        ${long ? `<button class="more" aria-expanded="false" aria-controls="rt-${esc(r.id)}">Read more</button>` : ""}
        ${(r.recent_reports || []).length > 1 ? `<ul class="earlier">${r.recent_reports.slice(1, 3).map((e) => `<li><strong>${esc(ukWhen(new Date(e.at)))}:</strong> ${esc(e.text)}</li>`).join("")}</ul>` : ""}
      </div>`);
  }
  return parts.join("");
}

function factsBlock(r) {
  const rows = [];
  if (r.road_status) rows.push(["Road", r.road_status]);
  if (r.weather_text) rows.push(["Weather", r.weather_text]);
  if (!rows.length) return "";
  return `<dl class="facts">${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`;
}

function linksBlock(r) {
  const L = (r.info && r.info.links) || {};
  const b = r.info && r.info.base;
  const items = [
    [r.source && r.source.url, `Source: ${r.source ? r.source.name : "report"}`, "primary"],
    [L.official !== (r.source && r.source.url) && L.official, "Official site"],
    [L.report !== (r.source && r.source.url) && L.report !== L.official && L.report, "Resort report"],
    [L.winterhighland !== (r.source && r.source.url) && L.winterhighland, "Winterhighland"],
    [L.facebook, "Facebook group"],
    [L.snow_forecast, "Snow-forecast.com"],
    [L.mwis, "MWIS forecast"],
    [L.sais, "SAIS avalanche"],
    [b && `https://www.google.com/maps/dir/?api=1&destination=${b.lat},${b.lon}`, "Directions"],
  ].filter((x) => x[0]);
  return `<nav class="links" aria-label="${esc(r.name)} links">${items.map(([u, t, c]) =>
    `<a class="btn ${c || ""}" href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}</a>`).join("")}</nav>`;
}

function card(r, i, now) {
  const info = r.info || {};
  const v = r._verdict;
  const age = hoursSince(r.source_updated_at, now);
  const stale = !r.no_adapter && (r.error || age > FRESH_HOURS) && inSeason(now);
  const cat = info.category === "SCOTLAND" ? "scotland" : "england";
  const vIcon = v.key === "worth" ? ICON.fire : v.key === "check" ? ICON.q : v.key === "watch" ? ICON.eye : ICON.skull;
  return `<article class="card box shadow-lg ${i % 2 ? "tilt-r" : "tilt-l"} ${stale ? "is-stale" : ""}" aria-labelledby="h-${esc(r.id)}">
    <div class="card-head ${ACCENTS[i % ACCENTS.length]}">
      <div>
        <div class="badges">
          <span class="badge-cat ${cat}">${cat === "scotland" ? "Scotland resort" : "N. England club"}</span>
          <span class="badge-region">${esc(info.region || "")}</span>
        </div>
        <h3 id="h-${esc(r.id)}">${esc(r.name)}</h3>
      </div>
      ${liftsPill(r)}
    </div>
    <div class="card-body">
      <div class="status-row">
        ${statusPill(r, now)}
        <div class="age ${stale ? "stale" : ""}" title="${r.source_updated_at ? esc(ukWhen(new Date(r.source_updated_at))) : ""}">
          ${ICON.clock} ${r.no_adapter ? "no live feed" : `report updated ${esc(ago(r.source_updated_at, now))}`}
          ${r.confidence === "low" && !r.no_adapter ? '<span class="low-conf">status read from free text: check their words</span>' : ""}
        </div>
      </div>
      <div class="row-snow">${snowBox(r)}<div style="display:flex">${camBox(r)}</div></div>
      ${factsBlock(r)}
      ${forecastBox(r, now)}
      <div class="verdict v-${v.key}">
        <div class="v-stamp">${vIcon} Verdict: ${esc(v.badge)}</div>
        <h4>${esc(v.headline)}</h4>
        <p class="why">${esc(v.why)}</p>
      </div>
      ${reportBlock(r, now)}
      ${linksBlock(r)}
      <p class="source-line">Checked ${esc(ago(r.fetched_at, now))}${r.fallback_reason ? " (resort site unavailable, used Winterhighland)" : ""}.</p>
    </div>
  </article>`;
}

function weekendSummary(resorts, now) {
  const dow = new Intl.DateTimeFormat("en-GB", { timeZone: TZ, weekday: "long" }).format(now);
  const n = resorts.length;
  const earlyWeek = ["Monday", "Tuesday", "Wednesday"].includes(dow);
  if (earlyWeek) {
    // forecast only: count resorts with 5cm+ forecast between today and Sunday
    const today = ukDate(now);
    const toSunday = { Monday: 6, Tuesday: 5, Wednesday: 4 }[dow];
    const sunday = addDays(today, toSunday);
    const hits = resorts.filter((r) => ((r.forecast && r.forecast.days) || [])
      .filter((d) => d.date >= today && d.date <= sunday).reduce((s, d) => s + (d.snow_cm || 0), 0) >= WEEKEND_FORECAST_CM);
    return `<span class="hl ${hits.length ? "" : "none"}">${hits.length} OF ${n} HAVE ${WEEKEND_FORECAST_CM}CM+ FORECAST BY SUNDAY</span>
      ${hits.length ? esc(hits.map((r) => r.info.short || r.name).join(", ")) + "." : "Nothing much on the model yet."}
      <span class="basis">Based on the model forecast only: it's ${dow}, too early for resort reports.</span>`;
  }
  const by = (k) => resorts.filter((r) => r._verdict.key === k);
  const worth = by("worth"), watch = by("watch");
  const names = (list) => esc(list.map((r) => r.info.short || r.name).join(", "));
  return `<span class="hl ${worth.length ? "" : "none"}">${worth.length} OF ${n} WORTH A LOOK RIGHT NOW</span>
    ${worth.length ? names(worth) + "." : "Nothing running that we can vouch for."}
    ${watch.length ? ` Watch: ${names(watch)}.` : ""}
    <span class="basis">Based on today's resort reports and verdicts. Re-check on the day.</span>`;
}

function ticker(resorts, now) {
  const items = [];
  for (const r of resorts) {
    if (r.no_adapter || r.error) continue;
    const name = (r.info.short || r.name).toUpperCase();
    let phrase;
    if (r.lifts_total) {
      phrase = { open: `${r.lifts_open} OF ${r.lifts_total} LIFTS OPEN`, partial: "BEGINNER LIFTS ONLY",
        scheduled: `LIFTS PLANNED${r.status_for_date ? " " + dayName(r.status_for_date) : ""}`, closed: "CLOSED" }[r.status];
    } else if (r.report_text) {
      const first = r.report_text.split(/[\n.!]/)[0].trim();
      phrase = first.length > 60 ? first.slice(0, 57) + "…" : first;
      phrase = phrase.toUpperCase();
    }
    if (phrase) items.push([`${name}: ${phrase}`, ""]);
    const snow3 = forecastNext(r, now, 3).reduce((s, d) => s + (d.snow_cm || 0), 0);
    if (snow3 >= WATCH_CM) items.push([`${name}: +${snow3}CM ON THE MODEL NEXT 3 DAYS`, "c3"]);
  }
  const fixed = [["NO FRIENDS ON A POWDER DAY", "c2"], ["WAX YOUR PLANKS & CHECK YOUR EDGES", "c1"], ["ALWAYS CHECK THE RESORT BEFORE YOU DRIVE", ""]];
  const mixed = [];
  items.forEach((it, i) => { mixed.push(it); if (i % 3 === 2 && fixed.length) mixed.push(fixed.shift()); });
  mixed.push(...fixed);
  const html = (hidden) => mixed.map(([t, c]) => `<span class="${c}"${hidden ? ' aria-hidden="true"' : ""}>❄ ${esc(t)}</span>`).join("");
  return html(false) + html(true); // duplicated for a seamless loop
}

function render() {
  const now = new Date();
  const resorts = DATA.resorts.map((r) => ({ ...r }));
  for (const r of resorts) r._verdict = computeVerdict(r, now);
  resorts.sort((a, b) => (STATUS_ORDER[a.error ? "unknown" : a.status] - STATUS_ORDER[b.error ? "unknown" : b.status])
    || ((a.info.drive_mins || 999) - (b.info.drive_mins || 999)));

  const counts = {
    ALL: resorts.length,
    FAV: resorts.filter((r) => r.info.favourite).length,
    WORTH: resorts.filter((r) => r._verdict.key === "worth").length,
    SCOTLAND: resorts.filter((r) => r.info.category === "SCOTLAND").length,
    ENGLAND: resorts.filter((r) => r.info.category === "ENGLAND").length,
  };
  document.querySelectorAll("[data-count]").forEach((el) => {
    const k = el.dataset.count;
    el.textContent = k === "ALL" ? `${counts.ALL}` : counts[k];
  });

  const shown = resorts.filter((r) => filter === "ALL"
    || (filter === "FAV" ? r.info.favourite : filter === "WORTH" ? r._verdict.key === "worth" : r.info.category === filter));
  const grid = document.getElementById("grid");
  grid.innerHTML = shown.length ? shown.map((r, i) => card(r, i, now)).join("")
    : `<p class="box empty">Nothing here right now. ${filter === "WORTH" ? "No resort is open with a fresh report." : ""}</p>`;

  document.getElementById("weekend-text").innerHTML = weekendSummary(resorts, now);
  document.getElementById("ticker").innerHTML = ticker(resorts, now);
  const gen = DATA.generated_at ? `${ukWhen(new Date(DATA.generated_at))} (${ago(DATA.generated_at, now)})` : "unknown";
  document.getElementById("generated").textContent = DATA.generated_at ? ukWhen(new Date(DATA.generated_at)).toUpperCase() : "?";
  document.getElementById("generated-foot").textContent = gen;
  document.getElementById("credits-list").innerHTML = DATA.resorts.filter((r) => r.info && r.info.links)
    .map((r) => `<a href="${esc(r.info.links.official)}">${esc(r.name)}</a>`).join(", ");
}

// ---------------------------------------------------------------- webcam dialog
function openCam(id) {
  const r = DATA.resorts.find((x) => x.id === id);
  if (!r || !r.webcam_stills) return;
  const dlg = document.getElementById("cam");
  const show = (i) => {
    const c = r.webcam_stills[i];
    const img = document.getElementById("cam-img");
    const loading = document.getElementById("cam-loading");
    loading.hidden = false;
    img.onload = () => { loading.hidden = true; };
    img.onerror = () => { loading.textContent = "NO SIGNAL. TRY THE CLUB WEBSITE."; };
    img.alt = `${r.name} webcam: ${c.name}`;
    img.src = `${c.image}?t=${Math.floor(Date.now() / 60000)}`; // cache-buster, changes each minute
    document.getElementById("cam-title").textContent = `${r.info.short || r.name} // ${c.name}`;
    document.getElementById("cam-time").textContent = c.updated_at ? `IMAGE: ${ukWhen(new Date(c.updated_at)).toUpperCase()}` : "IMAGE TIME UNKNOWN";
    document.querySelectorAll("#cam-switch .btn").forEach((b, j) => b.setAttribute("aria-pressed", String(j === i)));
  };
  document.getElementById("cam-switch").innerHTML = r.webcam_stills.map((c, i) => `<button class="btn" data-still="${i}" aria-pressed="false">${esc(c.name)}</button>`).join("");
  document.getElementById("cam-switch").onclick = (e) => { const b = e.target.closest("[data-still]"); if (b) show(Number(b.dataset.still)); };
  const src = document.getElementById("cam-source");
  src.href = (r.info.links && r.info.links.webcams) || r.source.url;
  dlg.showModal();
  show(0);
}

// ---------------------------------------------------------------- demo data
function demoify(data) {
  const today = ukDate(new Date());
  data.generated_at = new Date().toISOString();
  data.resorts.forEach((r, i) => {
    if (r.no_adapter) return;
    r.error = null;
    r.status = i % 4 === 3 ? "partial" : "open";
    r.status_for_date = today;
    r.source_updated_at = new Date(Date.now() - 2 * 36e5).toISOString();
    r.fetched_at = new Date().toISOString();
    if (r.lifts && r.lifts.length) { r.lifts_total = r.lifts.length; r.lifts_open = Math.max(1, r.lifts.length - 2); }
    r.snow = { upper_cm: 120 - i * 8, lower_cm: 60 - i * 5, last_24h_cm: 25, snow_level_m: 300 };
    r.report_text = "DEMO: made-up text. In real life this is the resort's own report, word for word.";
    r.recent_reports = [];
    if (r.forecast) r.forecast.days = r.forecast.days.map((d, j) => ({ ...d, snow_cm: [28, 24, 8, 5, 3, 0, 0][j] || 0, weather_code: 75 }));
  });
  return data;
}

// ---------------------------------------------------------------- wiring
document.addEventListener("click", (e) => {
  const f = e.target.closest("[data-filter]");
  if (f) {
    filter = f.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach((b) => b.setAttribute("aria-pressed", String(b === f)));
    render();
    return;
  }
  const more = e.target.closest(".more");
  if (more) {
    const p = document.getElementById(more.getAttribute("aria-controls"));
    const open = more.getAttribute("aria-expanded") === "true";
    p.classList.toggle("clamp", open);
    more.setAttribute("aria-expanded", String(!open));
    more.textContent = open ? "Read more" : "Show less";
    return;
  }
  const cam = e.target.closest("[data-cam]");
  if (cam) openCam(cam.dataset.cam);
});
document.getElementById("cam-close").addEventListener("click", () => document.getElementById("cam").close());
document.getElementById("cam").addEventListener("click", (e) => { if (e.target.id === "cam") e.target.close(); });

// The data is read straight from GitHub, where the scraper commits it, so fresh
// snow data doesn't need a Netlify deploy (the free plan only covers ~20 a month).
// data/status.json on our own site is just a backup, as old as the last deploy.
const LIVE_DATA = "https://raw.githubusercontent.com/crispinread/snow-report/main/site/data/status.json";
const BACKUP_DATA = "data/status.json";
const IS_LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname); // use your own scrape when developing
const REFRESH_MS = 5 * 60 * 1000;
let lastLoad = 0;
let loading = false;

async function getData(url) {
  const r = await fetch(url, { cache: "no-cache" });
  if (!r.ok) throw new Error(r.status);
  return { data: await r.json(), saved: Boolean(r.headers.get("X-From-Saved-Copy")) };
}

async function load() {
  if (loading) return;
  loading = true;
  try {
    let got;
    let backup = false;
    try {
      got = await getData(IS_LOCAL ? BACKUP_DATA : LIVE_DATA);
    } catch (err) {
      if (IS_LOCAL || DATA) throw err; // never swap what's on screen for an older backup
      got = await getData(BACKUP_DATA);
      backup = true;
    }
    DATA = DEMO ? demoify(got.data) : got.data;
    lastLoad = Date.now();
    document.getElementById("offline-note").hidden = !(got.saved || backup);
    document.getElementById("demo-banner").hidden = !DEMO;
    render();
  } catch (err) {
    if (DATA) {
      document.getElementById("offline-note").hidden = false;
      render(); // keep the old report, but update its "N hours ago"
      return;
    }
    document.getElementById("grid").innerHTML = `<p class="box empty">Couldn't load the snow data (${esc(err.message)}). Try again in a minute, and check the resorts directly.</p>`;
    document.getElementById("weekend-text").textContent = "No data loaded.";
  } finally {
    loading = false;
  }
}

load();
// Phones keep a home-screen app in memory and reopen it without reloading the page,
// so fetch again when it comes back into view, and every 5 minutes while it's open.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && Date.now() - lastLoad > 60 * 1000) load();
});
setInterval(() => { if (document.visibilityState === "visible") load(); }, REFRESH_MS);

// ---------------------------------------------------------------- home screen (PWA)
// sw.js keeps a copy of the page and the last data so it opens with no signal.
if ("serviceWorker" in navigator && !DEMO) {
  window.addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
}

// The "Add to my home screen" button. Chrome, Edge and Samsung Internet (Android)
// offer a real install prompt via "beforeinstallprompt". iPhones and iPads never
// do, so there the button shows the Share > Add to Home Screen steps instead.
const installBtn = document.getElementById("install-btn");
const installHelp = document.getElementById("install-help");
const isInstalled = () => matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
const isIOS = /iphone|ipad|ipod/i.test(navigator.userAgent)
  || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1); // iPadOS reports as a Mac
const isPhone = matchMedia("(pointer: coarse)").matches;
let installPrompt = null;

function showInstallButton() { installBtn.hidden = isInstalled(); }
if (isIOS || isPhone) showInstallButton();

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();          // stop the browser's own mini-banner; we use our button
  installPrompt = e;
  showInstallButton();
});
window.addEventListener("appinstalled", () => { installBtn.hidden = true; installPrompt = null; });

installBtn.addEventListener("click", async () => {
  if (installPrompt) {
    installPrompt.prompt();
    const { outcome } = await installPrompt.userChoice;
    installPrompt = null;
    if (outcome === "accepted") installBtn.hidden = true;
    return;
  }
  const share = '<svg viewBox="0 0 24 24" width="18" height="18" aria-label="Share"><path d="M12 3v12M7 8l5-5 5 5" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M5 12v8h14v-8" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/></svg>';
  const steps = isIOS
    ? [`Tap the <b>Share</b> button ${share} (bottom of the screen in Safari, top right in Chrome).`,
       "Scroll down and tap <b>Add to Home Screen</b>.",
       "Tap <b>Add</b>."]
    : ["Open your browser's menu (usually <b>⋮</b> or <b>☰</b>).",
       "Tap <b>Add to Home screen</b> or <b>Install app</b>.",
       "Confirm."];
  document.getElementById("install-steps").innerHTML = steps.map((s) => `<li>${s}</li>`).join("");
  installHelp.showModal();
});
document.getElementById("install-help-close").addEventListener("click", () => installHelp.close());
installHelp.addEventListener("click", (e) => { if (e.target === installHelp) installHelp.close(); });
