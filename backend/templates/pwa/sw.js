const SW_CONFIG = {{ sw_config | tojson }};

const CACHE_PREFIX = "u4i-offline-";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SW_CONFIG.cacheName)
      .then((cache) =>
        cache.addAll(
          SW_CONFIG.precacheUrls.map((url) => new Request(url, { cache: "reload" })),
        ),
      )
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(
          names
            .filter(
              (name) =>
                name.startsWith(CACHE_PREFIX) && name !== SW_CONFIG.cacheName,
            )
            .map((name) => caches.delete(name)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }

  // Only a network failure falls back; HTTP errors and redirects pass through.
  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() => caches.match(SW_CONFIG.offlineUrl)),
    );
    return;
  }

  const url = new URL(request.url);
  if (
    url.origin === self.location.origin &&
    SW_CONFIG.precacheUrls.includes(url.pathname)
  ) {
    event.respondWith(fetch(request).catch(() => caches.match(request)));
  }
});
