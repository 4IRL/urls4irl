import { APP_CONFIG } from "./config.js";
import { debug } from "./debug.js";

const log = debug("pwa");

function register(): void {
  navigator.serviceWorker
    .register(APP_CONFIG.routes.serviceWorker, { scope: "/" })
    .catch((error: unknown) => {
      log("service worker registration failed", error);
    });
}

/**
 * Register the offline-fallback service worker. No-op unless the backend flag
 * is on and the browser supports service workers; failures are only logged.
 */
export function registerServiceWorker(): void {
  if (APP_CONFIG.serviceWorkerEnabled !== true) return;
  if (!("serviceWorker" in navigator)) return;

  if (document.readyState === "complete") {
    register();
    return;
  }
  window.addEventListener("load", register, { once: true });
}
