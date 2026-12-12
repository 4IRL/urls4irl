import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { APP_CONFIG } from "../config.js";
import { registerServiceWorker } from "../register-sw.js";

const logSpy = vi.hoisted(() => vi.fn());

// The real APP_CONFIG is frozen; mock it so the flag is test-controlled.
vi.mock("../config.js", () => ({
  APP_CONFIG: {
    serviceWorkerEnabled: false,
    routes: { serviceWorker: "/sw.js" },
  },
}));
vi.mock("../debug.js", () => ({ debug: () => logSpy }));

const mutableConfig = APP_CONFIG as { serviceWorkerEnabled: boolean };
let readyStateValue: DocumentReadyState = "loading";

function setServiceWorker(value: unknown): void {
  Object.defineProperty(navigator, "serviceWorker", {
    value,
    configurable: true,
  });
}

describe("registerServiceWorker", () => {
  beforeEach(() => {
    logSpy.mockReset();
    readyStateValue = "loading";
    vi.spyOn(document, "readyState", "get").mockImplementation(
      () => readyStateValue,
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
    Reflect.deleteProperty(navigator, "serviceWorker");
    mutableConfig.serviceWorkerEnabled = false;
  });

  it("does nothing when the flag is off", () => {
    const register = vi.fn().mockResolvedValue(undefined);
    setServiceWorker({ register });
    mutableConfig.serviceWorkerEnabled = false;

    registerServiceWorker();
    window.dispatchEvent(new Event("load"));

    expect(register).not.toHaveBeenCalled();
  });

  it("does nothing and does not throw without navigator.serviceWorker", () => {
    mutableConfig.serviceWorkerEnabled = true;
    Reflect.deleteProperty(navigator, "serviceWorker");

    expect(() => registerServiceWorker()).not.toThrow();
    window.dispatchEvent(new Event("load"));
  });

  it("registers /sw.js with scope / after load", () => {
    const register = vi.fn().mockResolvedValue(undefined);
    setServiceWorker({ register });
    mutableConfig.serviceWorkerEnabled = true;

    registerServiceWorker();
    expect(register).not.toHaveBeenCalled();

    window.dispatchEvent(new Event("load"));

    expect(register).toHaveBeenCalledTimes(1);
    expect(register).toHaveBeenCalledWith("/sw.js", { scope: "/" });
  });

  it("registers immediately when the document is already loaded", () => {
    const register = vi.fn().mockResolvedValue(undefined);
    setServiceWorker({ register });
    mutableConfig.serviceWorkerEnabled = true;
    readyStateValue = "complete";

    registerServiceWorker();

    expect(register).toHaveBeenCalledTimes(1);
    expect(register).toHaveBeenCalledWith("/sw.js", { scope: "/" });
  });

  it("logs a rejected registration without an unhandled rejection", async () => {
    const failure = new Error("denied");
    const register = vi.fn().mockRejectedValue(failure);
    setServiceWorker({ register });
    mutableConfig.serviceWorkerEnabled = true;
    readyStateValue = "complete";

    registerServiceWorker();
    await Promise.resolve();
    await Promise.resolve();

    expect(logSpy).toHaveBeenCalledTimes(1);
    expect(logSpy.mock.calls[0][1]).toBe(failure);
  });
});
