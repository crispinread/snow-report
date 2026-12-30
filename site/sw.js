// Service worker: lets the page open instantly from the home screen and still
// show the last downloaded report when there's no signal (e.g. in a car park).
//
// - Page files (HTML, CSS, JS, fonts, icons): served from the cache straight away,
//   then refreshed in the background, so a change shows up on the next visit.
// - Snow data (status.json, read from GitHub): always tries the network first. Only if
//   that fails does it fall back to the saved copy, marked so the page can say so.
// - Anything from another site (e.g. Weardale webcam stills) isn't touched.

const CACHE = "shredradar-v4";
const LIVE_DATA = "https://raw.githubusercontent.com/crispinread/snow-report/main/site/data/status.json"; // same as app.js
const SHELL = [
  "./", "index.html", "styles.css", "app.js", "manifest.webmanifest",
  "fonts/archivo-black.woff2", "fonts/permanent-marker.woff2",
  "fonts/space-mono-400.woff2", "fonts/space-mono-700.woff2",
  "icons/icon-192.png",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET") return;
  if (req.url === LIVE_DATA) { e.respondWith(networkFirst(req)); return; }
  if (url.origin !== location.origin) return;

  if (!url.pathname.includes("/data/")) {
    e.respondWith(staleWhileRevalidate(req, e));
  }
});

async function networkFirst(req) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req, { cache: "no-cache" });
    if (!res.ok) throw new Error(res.status);
    await cache.put(LIVE_DATA, res.clone());
    return res;
  } catch (err) {
    const saved = await cache.match(LIVE_DATA);
    if (!saved) throw err;
    const headers = new Headers(saved.headers);
    headers.set("X-From-Saved-Copy", "1");
    return new Response(saved.body, { status: 200, headers });
  }
}

async function staleWhileRevalidate(req, e) {
  const cache = await caches.open(CACHE);
  const key = req.mode === "navigate" ? "./" : req;
  const cached = await cache.match(key, { ignoreSearch: req.mode === "navigate" });
  const refresh = fetch(req)
    .then((res) => { if (res.ok) cache.put(key, res.clone()); return res; })
    .catch(() => cached);
  if (cached) { e.waitUntil(refresh); return cached; }
  return refresh;
}
