import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initPullToRefresh } from "../pull-to-refresh.js";

vi.mock("../debug.js", () => ({ debug: () => vi.fn() }));

const reload = vi.fn();

function setStandalone(value: boolean | undefined): void {
  Object.defineProperty(navigator, "standalone", {
    value,
    configurable: true,
  });
}

function touch(
  type: string,
  { clientY, target = document.body }: { clientY: number; target?: Element },
): void {
  const event = new Event(type, { bubbles: true, cancelable: true });
  Object.defineProperty(event, "touches", { value: [{ clientY }] });
  target.dispatchEvent(event);
}

function pull(distance: number, target: Element = document.body): void {
  touch("touchstart", { clientY: 0, target });
  touch("touchmove", { clientY: distance, target });
  touch("touchend", { clientY: distance, target });
}

describe("initPullToRefresh", () => {
  beforeEach(() => {
    document.body.innerHTML = "<main><input id='field'></main>";
    reload.mockReset();
    vi.stubGlobal("location", { ...window.location, reload });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    Reflect.deleteProperty(navigator, "standalone");
    document.querySelectorAll(".ptr-indicator").forEach((el) => el.remove());
  });

  it("does nothing outside iOS standalone", () => {
    setStandalone(undefined);

    initPullToRefresh();
    pull(400);

    expect(document.querySelector(".ptr-indicator")).toBeNull();
    expect(reload).not.toHaveBeenCalled();
  });

  it("reloads when pulled past the threshold from the top", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(400);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("does not reload on a short pull and resets the indicator", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(40);

    const indicator = document.querySelector(".ptr-indicator");
    expect(reload).not.toHaveBeenCalled();
    expect(indicator?.classList.contains("ptr-pulling")).toBe(false);
  });

  it("ignores a pull that starts on a form field", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(400, document.getElementById("field") as Element);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores an upward drag", () => {
    setStandalone(true);

    initPullToRefresh();
    touch("touchstart", { clientY: 300 });
    touch("touchmove", { clientY: 100 });
    touch("touchend", { clientY: 100 });

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a pull when the page is scrolled down", () => {
    setStandalone(true);
    vi.spyOn(document, "scrollingElement", "get").mockReturnValue({
      scrollTop: 120,
    } as Element);

    initPullToRefresh();
    pull(400);

    expect(reload).not.toHaveBeenCalled();
  });
});
