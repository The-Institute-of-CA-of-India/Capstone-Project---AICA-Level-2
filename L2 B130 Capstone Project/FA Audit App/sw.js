/* Fixed Asset Audit - service worker. Designed by Andaleeb Girkar
   Pages: network-first (with a short timeout) so updates arrive when online, cache fallback when offline.
   Vendor files (camera reading): cache-first, because they never change and are large. */
const PAGES = "faa-pages-v1";
const VENDOR = "faa-vendor-v1";
const SHELL = ["./", "index.html", "manifest.webmanifest", "icon-192.png", "icon-512.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(PAGES).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== PAGES && k !== VENDOR) await caches.delete(k);
    await self.clients.claim();
  })());
});
function timeout(ms) { return new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), ms)); }
self.addEventListener("fetch", e => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (url.pathname.includes("/vendor/")) {
    e.respondWith((async () => {
      const c = await caches.open(VENDOR);
      const hit = await c.match(req);
      if (hit) return hit;
      const r = await fetch(req);
      if (r.ok) c.put(req, r.clone());
      return r;
    })());
    return;
  }
  e.respondWith((async () => {
    const c = await caches.open(PAGES);
    try {
      const r = await Promise.race([fetch(req), timeout(4000)]);
      if (r && r.ok) c.put(req, r.clone());
      return r;
    } catch (err) {
      const hit = (await c.match(req, { ignoreSearch: true })) || (req.mode === "navigate" ? await c.match("index.html") : null);
      if (hit) return hit;
      return new Response("Offline", { status: 503, statusText: "Offline" });
    }
  })());
});
