/*
 * InsureGuard service worker (PWA).
 *
 * Deliberately simple and safe for a data app:
 * - Every request goes to the network, so figures are always live and no
 *   insurance data, page or API answer is ever stored in the browser cache.
 * - Only the offline page and the app icons are cached. When a page cannot be
 *   loaded because the device is offline, the offline page is shown instead.
 * - Requests to other sites (the AI API, Supabase) are not touched.
 */
const VERSION = "insureguard-v1";
const OFFLINE_URL = "/offline.html";
const PRECACHE = [OFFLINE_URL, "/icons/icon-192.png", "/icons/icon-512.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== VERSION).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Page loads: always from the network; the offline page if that fails.
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)));
    return;
  }
  // The cached icons and offline page; everything else is left to the browser.
  if (PRECACHE.includes(url.pathname)) {
    event.respondWith(caches.match(request).then((hit) => hit || fetch(request)));
  }
});
