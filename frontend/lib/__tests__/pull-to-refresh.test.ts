import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initPullToRefresh } from "../pull-to-refresh.js";

vi.mock("../debug.js", () => ({ debug: () => vi.fn() }));

const reload = vi.fn();

// initPullToRefresh registers document listeners it never removes; track them
// so each test starts with only its own handlers attached.
let registeredListeners: Array<[string, EventListenerOrEventListenerObject]> =
  [];

function setStandalone(value: boolean | undefined): void {
  Object.defineProperty(navigator, "standalone", {
    value,
    configurable: true,
  });
}

function touch(
  type: string,
  {
    clientY,
    target = document.body,
    fingers = 1,
  }: { clientY: number; target?: Element; fingers?: number },
): Event {
  const event = new Event(type, { bubbles: true, cancelable: true });
  const touches = Array.from({ length: fingers }, () => ({ clientY }));
  Object.defineProperty(event, "touches", { value: touches });
  target.dispatchEvent(event);
  return event;
}

function pull(distance: number, target: Element = document.body): void {
  touch("touchstart", { clientY: 0, target });
  touch("touchmove", { clientY: distance, target });
  touch("touchend", { clientY: distance, target });
}

function getIndicator(): Element {
  return document.querySelector(".ptr-indicator") as Element;
}

function makeScrollableAncestor(scrollTop: number): Element {
  const scroller = document.createElement("div");
  scroller.id = "scroller";
  scroller.innerHTML = "<span id='inner'></span>";
  document.body.appendChild(scroller);
  Object.defineProperty(scroller, "scrollHeight", { value: 500 });
  Object.defineProperty(scroller, "clientHeight", { value: 100 });
  Object.defineProperty(scroller, "scrollTop", { value: scrollTop });
  const realGetComputedStyle = window.getComputedStyle.bind(window);
  vi.spyOn(window, "getComputedStyle").mockImplementation((element: Element) =>
    element === scroller
      ? ({ overflowY: "auto" } as CSSStyleDeclaration)
      : realGetComputedStyle(element),
  );
  return scroller.querySelector("#inner") as Element;
}

describe("initPullToRefresh", () => {
  beforeEach(() => {
    document.body.innerHTML = "<main><input id='field'></main>";
    reload.mockReset();
    vi.stubGlobal("location", { ...window.location, reload });
    registeredListeners = [];
    const realAddEventListener = document.addEventListener.bind(document);
    vi.spyOn(document, "addEventListener").mockImplementation(
      (
        type: string,
        listener: EventListenerOrEventListenerObject,
        options?: boolean | AddEventListenerOptions,
      ) => {
        registeredListeners.push([type, listener]);
        realAddEventListener(type, listener, options);
      },
    );
  });

  afterEach(() => {
    for (const [type, listener] of registeredListeners) {
      document.removeEventListener(type, listener);
    }
    vi.restoreAllMocks();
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

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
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

  it("ignores a pull that starts inside an open modal", () => {
    setStandalone(true);
    document.body.innerHTML =
      "<div class='modal show'><div id='modalBody'></div></div>";

    initPullToRefresh();
    pull(400, document.getElementById("modalBody") as Element);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a pull inside a scrolled scrollable ancestor", () => {
    setStandalone(true);
    const inner = makeScrollableAncestor(50);

    initPullToRefresh();
    pull(400, inner);

    expect(reload).not.toHaveBeenCalled();
  });

  it("pulls from a scrollable ancestor that is at its top", () => {
    setStandalone(true);
    const inner = makeScrollableAncestor(0);

    initPullToRefresh();
    pull(400, inner);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("ignores a gesture that starts with more than one finger", () => {
    setStandalone(true);

    initPullToRefresh();
    touch("touchstart", { clientY: 0, fingers: 2 });
    touch("touchmove", { clientY: 400 });
    touch("touchend", { clientY: 400 });

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
  });

  it("resets on touchcancel so the following touchend does not reload", () => {
    setStandalone(true);

    initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 400 });
    touch("touchcancel", { clientY: 400 });
    touch("touchend", { clientY: 400 });

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
    expect(getIndicator().classList.contains("ptr-ready")).toBe(false);
  });

  it("reloads only once when a second pull follows a triggered reload", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(400);
    pull(400);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("prevents default on a tracked touchmove only", () => {
    setStandalone(true);

    initPullToRefresh();
    const untracked = touch("touchmove", { clientY: 200 });
    touch("touchstart", { clientY: 0 });
    const tracked = touch("touchmove", { clientY: 200 });

    expect(untracked.defaultPrevented).toBe(false);
    expect(tracked.defaultPrevented).toBe(true);
  });

  it("marks a small pull as pulling but not ready", () => {
    setStandalone(true);

    initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 40 });

    const indicator = getIndicator() as HTMLElement;
    expect(indicator.classList.contains("ptr-pulling")).toBe(true);
    expect(indicator.classList.contains("ptr-ready")).toBe(false);
    expect(indicator.style.getPropertyValue("--ptr-pull")).toBe("20px");
  });

  it("marks a large pull ready and clamps the pull distance", () => {
    setStandalone(true);

    initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 400 });

    const indicator = getIndicator() as HTMLElement;
    expect(indicator.classList.contains("ptr-pulling")).toBe(true);
    expect(indicator.classList.contains("ptr-ready")).toBe(true);
    expect(indicator.style.getPropertyValue("--ptr-pull")).toBe("110px");
  });

  it("shows the refreshing state after releasing a large pull", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(400);

    expect(getIndicator().classList.contains("ptr-refreshing")).toBe(true);
  });

  it("does not reload just under the threshold", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(127);

    expect(reload).not.toHaveBeenCalled();
  });

  it("reloads exactly at the threshold", () => {
    setStandalone(true);

    initPullToRefresh();
    pull(128);

    expect(reload).toHaveBeenCalledTimes(1);
  });
});
