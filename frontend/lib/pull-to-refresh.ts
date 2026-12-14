import { debug } from "./debug.js";
import { isIosStandalone } from "./standalone.js";

const log = debug("pwa");

// Finger travel is damped so the indicator trails the finger, and the pull
// counts once the damped distance passes the threshold.
const PULL_RESISTANCE = 0.5;
const REFRESH_THRESHOLD_PX = 64;
const MAX_PULL_PX = 110;

const INDICATOR_CLASS = "ptr-indicator";
const INDICATOR_PULLING_CLASS = "ptr-pulling";
const INDICATOR_READY_CLASS = "ptr-ready";
const INDICATOR_REFRESHING_CLASS = "ptr-refreshing";
const PULL_DISTANCE_PROPERTY = "--ptr-pull";

const IGNORED_TARGET_SELECTOR =
  "input, textarea, select, [contenteditable='true'], .modal.show";

/** A scrolled ancestor means the touch is scrolling content, not pulling the page. */
function hasScrolledAncestor(start: Element | null): boolean {
  for (
    let element = start;
    element !== null && element !== document.documentElement;
    element = element.parentElement
  ) {
    const { overflowY } = getComputedStyle(element);
    const scrolls = overflowY === "auto" || overflowY === "scroll";
    if (
      scrolls &&
      element.scrollHeight > element.clientHeight &&
      element.scrollTop > 0
    ) {
      return true;
    }
  }
  return false;
}

/** A touch-action: none ancestor is a drag surface (sheet handle, drawer) that owns its gesture. */
function hasDragSurfaceAncestor(start: Element | null): boolean {
  for (let element = start; element !== null; element = element.parentElement) {
    if (getComputedStyle(element).touchAction === "none") return true;
  }
  return false;
}

function canStartPull(target: EventTarget | null): boolean {
  if (!(target instanceof Element)) return false;
  if ((document.scrollingElement?.scrollTop ?? 0) > 0) return false;
  if (target.closest(IGNORED_TARGET_SELECTOR) !== null) return false;
  if (hasDragSurfaceAncestor(target)) return false;
  return !hasScrolledAncestor(target);
}

function createIndicator(): HTMLElement {
  const indicator = document.createElement("div");
  indicator.className = INDICATOR_CLASS;
  indicator.setAttribute("aria-hidden", "true");
  document.body.appendChild(indicator);
  return indicator;
}

/**
 * Pull-to-refresh for the iOS home-screen web app, which has no address bar or
 * reload control and ignores Safari's own pull gesture. Reloads the page when
 * the user drags down from the top. No-op outside iOS standalone. Returns a
 * teardown that removes the listeners and the indicator.
 */
export function initPullToRefresh(): () => void {
  if (!isIosStandalone()) return () => {};

  const indicator = createIndicator();
  const controller = new AbortController();
  const { signal } = controller;
  let startX = 0;
  let startY = 0;
  let tracking = false;
  let pullDistance = 0;
  let refreshing = false;

  function reset(): void {
    tracking = false;
    pullDistance = 0;
    indicator.classList.remove(INDICATOR_READY_CLASS, INDICATOR_PULLING_CLASS);
    indicator.style.setProperty(PULL_DISTANCE_PROPERTY, "0px");
  }

  document.addEventListener(
    "touchstart",
    (event: TouchEvent) => {
      if (refreshing) return;
      if (event.touches.length > 1) {
        reset();
        return;
      }
      if (event.touches.length !== 1) return;
      if (!canStartPull(event.target)) return;
      startX = event.touches[0].clientX;
      startY = event.touches[0].clientY;
      tracking = true;
      pullDistance = 0;
    },
    { passive: true, signal },
  );

  document.addEventListener(
    "touchmove",
    (event: TouchEvent) => {
      if (!tracking) return;
      if (event.touches.length !== 1) {
        reset();
        return;
      }
      const fingerTravel = event.touches[0].clientY - startY;
      const horizontalTravel = event.touches[0].clientX - startX;
      if (fingerTravel <= 0 || Math.abs(horizontalTravel) > fingerTravel) {
        reset();
        return;
      }
      pullDistance = Math.min(fingerTravel * PULL_RESISTANCE, MAX_PULL_PX);
      indicator.style.setProperty(PULL_DISTANCE_PROPERTY, `${pullDistance}px`);
      indicator.classList.add(INDICATOR_PULLING_CLASS);
      indicator.classList.toggle(
        INDICATOR_READY_CLASS,
        pullDistance >= REFRESH_THRESHOLD_PX,
      );
      if (event.cancelable) event.preventDefault();
    },
    { passive: false, signal },
  );

  document.addEventListener(
    "touchend",
    () => {
      if (!tracking) return;
      if (pullDistance < REFRESH_THRESHOLD_PX) {
        reset();
        return;
      }
      refreshing = true;
      tracking = false;
      indicator.classList.add(INDICATOR_REFRESHING_CLASS);
      log("pull to refresh: reloading");
      window.location.reload();
    },
    { passive: true, signal },
  );

  document.addEventListener("touchcancel", reset, { passive: true, signal });

  return () => {
    controller.abort();
    indicator.remove();
  };
}
