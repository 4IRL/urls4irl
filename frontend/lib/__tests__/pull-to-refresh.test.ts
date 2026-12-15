import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initPullToRefresh } from "../pull-to-refresh.js";

vi.mock("../debug.js", () => ({ debug: () => vi.fn() }));

const reload = vi.fn();

let teardown: () => void = () => {};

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
    clientX = 0,
    target = document.body,
    fingers = 1,
  }: { clientY: number; clientX?: number; target?: Element; fingers?: number },
): Event {
  const event = new Event(type, { bubbles: true, cancelable: true });
  const touches = Array.from({ length: fingers }, () => ({ clientY, clientX }));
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

function getPullProperty(): string {
  return document.documentElement.style.getPropertyValue("--ptr-pull");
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
    teardown = () => {};
  });

  afterEach(() => {
    teardown();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    Reflect.deleteProperty(navigator, "standalone");
    document.querySelectorAll(".ptr-indicator").forEach((el) => el.remove());
  });

  it("does nothing outside iOS standalone", () => {
    setStandalone(undefined);

    teardown = initPullToRefresh();
    pull(400);

    expect(document.querySelector(".ptr-indicator")).toBeNull();
    expect(reload).not.toHaveBeenCalled();
  });

  it("reloads when pulled past the threshold from the top", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(400);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("does not reload on a short pull and resets the indicator", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(40);

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
  });

  it("ignores a pull that starts on a form field", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(400, document.getElementById("field") as Element);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores an upward drag", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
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

    teardown = initPullToRefresh();
    pull(400);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a pull that starts inside an open modal", () => {
    setStandalone(true);
    document.body.innerHTML =
      "<div class='modal show'><div id='modalBody'></div></div>";

    teardown = initPullToRefresh();
    pull(400, document.getElementById("modalBody") as Element);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a pull inside a scrolled scrollable ancestor", () => {
    setStandalone(true);
    const inner = makeScrollableAncestor(50);

    teardown = initPullToRefresh();
    pull(400, inner);

    expect(reload).not.toHaveBeenCalled();
  });

  it("pulls from a scrollable ancestor that is at its top", () => {
    setStandalone(true);
    const inner = makeScrollableAncestor(0);

    teardown = initPullToRefresh();
    pull(400, inner);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("ignores a gesture that starts with more than one finger", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0, fingers: 2 });
    touch("touchmove", { clientY: 400 });
    touch("touchend", { clientY: 400 });

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
  });

  it("resets on touchcancel so the following touchend does not reload", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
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

    teardown = initPullToRefresh();
    pull(400);
    pull(400);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("prevents default on a tracked touchmove only", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    const untracked = touch("touchmove", { clientY: 200 });
    touch("touchstart", { clientY: 0 });
    const tracked = touch("touchmove", { clientY: 200 });

    expect(untracked.defaultPrevented).toBe(false);
    expect(tracked.defaultPrevented).toBe(true);
  });

  it("marks a small pull as pulling but not ready", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 40 });

    const indicator = getIndicator() as HTMLElement;
    expect(indicator.classList.contains("ptr-pulling")).toBe(true);
    expect(indicator.classList.contains("ptr-ready")).toBe(false);
    expect(getPullProperty()).toBe("20px");
    expect(
      document.documentElement.style.getPropertyValue("--ptr-progress"),
    ).toBe("0.3125");
    expect(document.body.classList.contains("ptr-dragging")).toBe(true);
  });

  it("marks a large pull ready and clamps the pull distance", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 400 });

    const indicator = getIndicator() as HTMLElement;
    expect(indicator.classList.contains("ptr-pulling")).toBe(true);
    expect(indicator.classList.contains("ptr-ready")).toBe(true);
    expect(getPullProperty()).toBe("110px");
    expect(
      document.documentElement.style.getPropertyValue("--ptr-progress"),
    ).toBe("1");
  });

  it("holds the page at the threshold while the reload runs", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(400);

    expect(getPullProperty()).toBe("96px");
    expect(document.body.classList.contains("ptr-dragging")).toBe(true);
  });

  it("keeps the held state when touchcancel arrives during the reload", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(400);
    touch("touchcancel", { clientY: 400 });

    expect(getPullProperty()).toBe("96px");
    expect(document.body.classList.contains("ptr-dragging")).toBe(true);
    expect(getIndicator().classList.contains("ptr-refreshing")).toBe(true);
  });

  it("leaves the body untouched when a tap resets without a drag", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchcancel", { clientY: 0 });

    expect(document.body.classList.contains("ptr-settling")).toBe(false);
    expect(document.body.classList.contains("ptr-dragging")).toBe(false);
  });

  it("sets the spin angle from the pull and clears it on teardown", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 40 });
    const angle = () =>
      document.documentElement.style.getPropertyValue("--ptr-angle");

    expect(angle()).toBe("80deg");
    teardown();
    expect(angle()).toBe("0deg");
  });

  it("mounts the indicator on the root element and removes it on teardown", () => {
    setStandalone(true);

    teardown = initPullToRefresh();

    expect(getIndicator().parentElement === document.documentElement).toBe(
      true,
    );
    teardown();
    expect(document.querySelector(".ptr-indicator")).toBeNull();
  });

  it("cancels the settle timer when a new pull starts", () => {
    vi.useFakeTimers();
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(40);
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 40 });
    vi.advanceTimersByTime(200);

    expect(document.body.classList.contains("ptr-dragging")).toBe(true);
    expect(document.body.classList.contains("ptr-settling")).toBe(false);
    vi.useRealTimers();
  });

  it("eases the page back after a short pull, then clears the drag state", () => {
    vi.useFakeTimers();
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(40);

    expect(getPullProperty()).toBe("0px");
    expect(document.body.classList.contains("ptr-settling")).toBe(true);
    expect(document.body.classList.contains("ptr-dragging")).toBe(true);

    vi.advanceTimersByTime(200);

    expect(document.body.classList.contains("ptr-settling")).toBe(false);
    expect(document.body.classList.contains("ptr-dragging")).toBe(false);
    vi.useRealTimers();
  });

  it("clears the drag state on teardown mid-pull", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 100 });
    teardown();

    expect(document.body.classList.contains("ptr-dragging")).toBe(false);
    expect(getPullProperty()).toBe("0px");
  });

  it("shows the refreshing state after releasing a large pull", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(400);

    expect(getIndicator().classList.contains("ptr-refreshing")).toBe(true);
  });

  it("does not reload just under the threshold", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(127);

    expect(reload).not.toHaveBeenCalled();
  });

  it("ignores a pull that starts inside a touch-action none drag surface", () => {
    setStandalone(true);
    document.body.innerHTML =
      "<div id='sheet' style='touch-action: none'><span id='handle'></span></div>";
    const realGetComputedStyle = window.getComputedStyle.bind(window);
    vi.spyOn(window, "getComputedStyle").mockImplementation(
      (element: Element) =>
        element.id === "sheet"
          ? ({
              overflowY: "visible",
              touchAction: "none",
            } as CSSStyleDeclaration)
          : realGetComputedStyle(element),
    );

    teardown = initPullToRefresh();
    pull(400, document.getElementById("handle") as Element);

    expect(reload).not.toHaveBeenCalled();
  });

  it("pulls from an element without a touch-action none ancestor", () => {
    setStandalone(true);
    document.body.innerHTML = "<div id='plain'><span id='leaf'></span></div>";

    teardown = initPullToRefresh();
    pull(400, document.getElementById("leaf") as Element);

    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("cancels the pull when a second finger lands mid-pull", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 100 });
    touch("touchstart", { clientY: 100, fingers: 2 });
    touch("touchmove", { clientY: 400 });
    touch("touchend", { clientY: 400 });

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
  });

  it("cancels the pull when a touchmove reports multiple touches", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0 });
    touch("touchmove", { clientY: 400, fingers: 2 });
    touch("touchend", { clientY: 400 });

    expect(reload).not.toHaveBeenCalled();
  });

  it("cancels a horizontal-dominant diagonal drag", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    touch("touchstart", { clientY: 0, clientX: 0 });
    touch("touchmove", { clientY: 150, clientX: 200 });
    touch("touchend", { clientY: 150, clientX: 200 });

    expect(reload).not.toHaveBeenCalled();
    expect(getIndicator().classList.contains("ptr-pulling")).toBe(false);
  });

  it("removes the indicator and listeners on teardown", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    teardown();
    pull(400);

    expect(document.querySelector(".ptr-indicator")).toBeNull();
    expect(reload).not.toHaveBeenCalled();
  });

  it("reloads exactly at the threshold", () => {
    setStandalone(true);

    teardown = initPullToRefresh();
    pull(128);

    expect(reload).toHaveBeenCalledTimes(1);
  });
});
