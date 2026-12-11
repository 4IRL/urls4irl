/**
 * Init ordering for the splash entry point: `registerServiceWorker()` runs once,
 * at module top level after the cookie banner, before the document-ready inits.
 *
 * Every module `splash.ts` imports is mocked; each mocked init records its name in
 * `callOrder`. Kept separate from splash.test.ts so its mocks are not shared.
 */

const { callOrder, track } = vi.hoisted(() => {
  const order: string[] = [];
  return {
    callOrder: order,
    track: (name: string) =>
      vi.fn(() => {
        order.push(name);
      }),
  };
});

vi.mock("bootstrap/dist/css/bootstrap.min.css", () => ({}));
vi.mock("font-awesome/css/font-awesome.min.css", () => ({}));
vi.mock("../styles/base.css", () => ({}));
vi.mock("../styles/splash.css", () => ({}));
vi.mock("../lib/security-check.js", () => ({}));

vi.mock("../lib/globals.js", () => ({
  // jQuery's real .ready is asynchronous; run the callback synchronously.
  $: () => ({
    length: 0,
    ready: (callback: () => void) => callback(),
  }),
  bootstrap: {},
}));

vi.mock("../lib/csrf.js", () => ({ setupCSRF: track("setupCSRF") }));
vi.mock("../lib/jquery-plugins.js", () => ({
  registerJQueryPlugins: track("registerJQueryPlugins"),
}));
vi.mock("../lib/cookie-banner.js", () => ({
  initCookieBanner: track("initCookieBanner"),
}));
vi.mock("../lib/metrics-client.js", () => ({
  initMetricsClient: track("initMetricsClient"),
}));
vi.mock("../lib/register-sw.js", () => ({
  registerServiceWorker: track("registerServiceWorker"),
}));
vi.mock("../splash/navbar.js", () => ({ initNavbar: track("initNavbar") }));
vi.mock("../splash/init.js", () => ({ initSplash: track("initSplash") }));
vi.mock("../splash/reset-password-form.js", () => ({
  initResetPasswordForm: track("initResetPasswordForm"),
}));
vi.mock("../splash/confirm-link-form.js", () => ({
  initConfirmLinkForm: track("initConfirmLinkForm"),
}));
vi.mock("../splash/confirm-email-form.js", () => ({
  announce: track("announce"),
  initConfirmEmailForm: track("initConfirmEmailForm"),
}));
vi.mock("../splash/auth-handoff.js", () => ({
  applyNextToOAuthLinks: track("applyNextToOAuthLinks"),
  openAuthModalFromHint: track("openAuthModalFromHint"),
}));

import "../splash.js";

describe("splash.ts init order", () => {
  it("registers the service worker exactly once", () => {
    expect(
      callOrder.filter((name) => name === "registerServiceWorker"),
    ).toHaveLength(1);
  });

  it("registers the service worker right after the cookie banner", () => {
    expect(callOrder.indexOf("registerServiceWorker")).toBe(
      callOrder.indexOf("initCookieBanner") + 1,
    );
  });

  it("registers the service worker after plugins and CSRF, before the document-ready inits", () => {
    const swIndex = callOrder.indexOf("registerServiceWorker");

    expect(swIndex).toBeGreaterThan(callOrder.indexOf("registerJQueryPlugins"));
    expect(swIndex).toBeGreaterThan(callOrder.indexOf("setupCSRF"));
    expect(swIndex).toBeLessThan(callOrder.indexOf("initMetricsClient"));
    expect(swIndex).toBeLessThan(callOrder.indexOf("initSplash"));
  });
});
