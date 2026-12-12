// Runs in the default happy-dom environment: the global test-setup.ts needs `window`.
// The worker is evaluated against a fake scope, so no DOM object is ever asserted.
import { beforeEach, describe, expect, it, vi } from "vitest";

import workerTemplate from "../../backend/templates/pwa/sw.js?raw";

const ORIGIN = "https://app.example";
const CONFIG = {
  cacheName: "u4i-offline-42",
  offlineUrl: "/static/offline/offline.html",
  precacheUrls: [
    "/static/offline/offline.html",
    "/static/offline/offline.css",
    "/static/favicon/android-chrome-192x192.png",
  ],
};

type Listener = (event: FakeEvent) => void;
interface FakeEvent {
  request?: { method: string; mode: string; url: string };
  waitUntil?: (promise: Promise<unknown>) => void;
  respondWith?: (promise: Promise<unknown>) => void;
}

interface Harness {
  listeners: Record<string, Listener>;
  cache: { addAll: ReturnType<typeof vi.fn> };
  caches: {
    open: ReturnType<typeof vi.fn>;
    keys: ReturnType<typeof vi.fn>;
    delete: ReturnType<typeof vi.fn>;
    match: ReturnType<typeof vi.fn>;
  };
  fetchMock: ReturnType<typeof vi.fn>;
  skipWaiting: ReturnType<typeof vi.fn>;
  claim: ReturnType<typeof vi.fn>;
}

function loadWorker(): Harness {
  const lines = workerTemplate.split("\n");
  expect(lines[0].startsWith("const SW_CONFIG = {{")).toBe(true);
  lines[0] = `const SW_CONFIG = ${JSON.stringify(CONFIG)};`;

  const listeners: Record<string, Listener> = {};
  const cache = { addAll: vi.fn().mockResolvedValue(undefined) };
  const caches = {
    open: vi.fn().mockResolvedValue(cache),
    keys: vi.fn().mockResolvedValue([]),
    delete: vi.fn().mockResolvedValue(true),
    match: vi.fn().mockResolvedValue("CACHED"),
  };
  const fetchMock = vi.fn();
  const skipWaiting = vi.fn();
  const claim = vi.fn().mockResolvedValue(undefined);
  const fakeSelf = {
    addEventListener: (name: string, listener: Listener) => {
      listeners[name] = listener;
    },
    skipWaiting,
    clients: { claim },
    location: { origin: ORIGIN },
  };
  class FakeRequest {
    url: string;
    cache: string;
    constructor(url: string, init: { cache: string }) {
      this.url = url;
      this.cache = init.cache;
    }
  }

  new Function("self", "caches", "fetch", "Request", "URL", lines.join("\n"))(
    fakeSelf,
    caches,
    fetchMock,
    FakeRequest,
    URL,
  );
  return { listeners, cache, caches, fetchMock, skipWaiting, claim };
}

function dispatch(
  harness: Harness,
  name: string,
  request?: FakeEvent["request"],
): { waited: Promise<unknown>[]; responded: Promise<unknown>[] } {
  const waited: Promise<unknown>[] = [];
  const responded: Promise<unknown>[] = [];
  harness.listeners[name]({
    request,
    waitUntil: (promise) => waited.push(promise),
    respondWith: (promise) => responded.push(promise),
  });
  return { waited, responded };
}

describe("service worker", () => {
  let harness: Harness;

  beforeEach(() => {
    harness = loadWorker();
  });

  it("install precaches exactly precacheUrls with cache reload", async () => {
    const { waited } = dispatch(harness, "install");
    await Promise.all(waited);

    expect(harness.caches.open).toHaveBeenCalledWith(CONFIG.cacheName);
    const requests = harness.cache.addAll.mock.calls[0][0] as {
      url: string;
      cache: string;
    }[];
    expect(requests.map((request) => request.url).join(",")).toBe(
      CONFIG.precacheUrls.join(","),
    );
    expect(requests.every((request) => request.cache === "reload")).toBe(true);
    expect(harness.skipWaiting).toHaveBeenCalledTimes(1);
  });

  it("activate deletes only stale u4i-offline caches", async () => {
    harness.caches.keys.mockResolvedValue([
      "u4i-offline-41",
      "u4i-offline-42",
      "other-cache",
    ]);
    const { waited } = dispatch(harness, "activate");
    await Promise.all(waited);

    expect(harness.caches.delete.mock.calls.length).toBe(1);
    expect(harness.caches.delete.mock.calls[0][0]).toBe("u4i-offline-41");
    expect(harness.claim).toHaveBeenCalledTimes(1);
  });

  it("failed navigation resolves to the cached offline page", async () => {
    harness.fetchMock.mockRejectedValue(new Error("offline"));
    const { responded } = dispatch(harness, "fetch", {
      method: "GET",
      mode: "navigate",
      url: `${ORIGIN}/home`,
    });

    expect(responded.length).toBe(1);
    expect(await responded[0]).toBe("CACHED");
    expect(harness.caches.match).toHaveBeenCalledWith(CONFIG.offlineUrl);
  });

  it.each([302, 500])(
    "navigation answered with HTTP %i passes through",
    async (status) => {
      harness.fetchMock.mockResolvedValue({ status });
      const { responded } = dispatch(harness, "fetch", {
        method: "GET",
        mode: "navigate",
        url: `${ORIGIN}/home`,
      });

      const result = (await responded[0]) as { status: number };
      expect(result.status).toBe(status);
      expect(harness.caches.match).not.toHaveBeenCalled();
    },
  );

  it("non-navigation non-precache GET gets no respondWith", () => {
    const { responded } = dispatch(harness, "fetch", {
      method: "GET",
      mode: "cors",
      url: `${ORIGIN}/api/utubs`,
    });
    expect(responded.length).toBe(0);
  });

  it("same-path asset on another origin gets no respondWith", () => {
    const { responded } = dispatch(harness, "fetch", {
      method: "GET",
      mode: "no-cors",
      url: "https://cdn.example/static/offline/offline.css",
    });
    expect(responded.length).toBe(0);
  });

  it("POST gets no respondWith", () => {
    const { responded } = dispatch(harness, "fetch", {
      method: "POST",
      mode: "navigate",
      url: `${ORIGIN}/home`,
    });
    expect(responded.length).toBe(0);
  });

  it("precached asset falls back to cache when fetch rejects", async () => {
    harness.fetchMock.mockRejectedValue(new Error("offline"));
    const { responded } = dispatch(harness, "fetch", {
      method: "GET",
      mode: "no-cors",
      url: `${ORIGIN}/static/offline/offline.css`,
    });

    expect(responded.length).toBe(1);
    expect(await responded[0]).toBe("CACHED");
  });

  it("precached asset is served from network when available", async () => {
    harness.fetchMock.mockResolvedValue("NETWORK");
    const { responded } = dispatch(harness, "fetch", {
      method: "GET",
      mode: "no-cors",
      url: `${ORIGIN}/static/offline/offline.css`,
    });
    expect(await responded[0]).toBe("NETWORK");
  });
});
