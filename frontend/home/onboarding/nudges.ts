/**
 * Core onboarding-nudge engine: show a manual-trigger Bootstrap tooltip anchored
 * to a key home-page button, and dismiss it via an act-or-tap-away model with
 * **mark-seen-on-dismissal** (never on show). At most one tip is visible at a
 * time.
 *
 * Reuses the existing programmatic Bootstrap-tooltip lifecycle from
 * `urls/cards/copy.ts` (`getOrCreateInstance` + `setContent` + `show`/`hide`)
 * but drops the auto-hide timer. Because `showTip()` rebuilds a fresh, enabled
 * instance via `getOrCreateInstance(anchor)` on every call, teardown is
 * `hide()` + a deferred `dispose()` (a one-shot) rather than the `hide(); disable();`
 * precedent in the edit flows (`update-string.ts`, `tags/create.ts`,
 * `tags/combobox.ts`), which reuse one persistent instance across repeated
 * edit-toggle cycles and therefore must stay re-enable-able.
 *
 * The registry, eligibility gating, contextual sequencing, and init wiring live
 * in Step 6; the metrics hooks live in Step 5. This module owns only the
 * show/dismiss primitive and its accessibility announcement.
 */
import { $, bootstrap } from "../../lib/globals.js";
import { APP_CONFIG } from "../../lib/config.js";
import { debug } from "../../lib/debug.js";
import { on, AppEvents } from "../../lib/event-bus.js";
import { emit as emitMetric } from "../../lib/metrics-client.js";
import { getOpenForm } from "../../lib/modal-tracking.js";
import { ONBOARDING_TIP_SHOWN_TIP_ID } from "../../types/metrics-dim-values.js";
import { UI_EVENTS } from "../../types/metrics-events.js";
import { getState } from "../../store/app-store.js";
import { isCrossUtubSearchActive } from "../search/cross-utub-search.js";
import { isPanelSettingsOpen } from "../panel-settings/state.js";
import { isUTubSearchActive } from "../utubs/search.js";
import { canAddMembers, canTag } from "../utubs/policy.js";
import {
  _resetOnboardingStorageForTests,
  clearAllSeenTips,
  clearTipSeen,
  hasSeenTip,
  markTipSeen,
} from "./nudge-storage.js";

const log = debug("onboarding");

// The single source of truth for tip identifiers, threaded through showTip's
// `tipId`, `_activeTipId`, and `NUDGE_REGISTRY`. Derived from the generated
// `ONBOARDING_TIP_SHOWN_TIP_ID` dim-value constant (codegen'd from the Pydantic
// metrics registry; `ONBOARDING_TIP_DISMISSED_TIP_ID` aliases the same object)
// so the metrics registry — not a hand-maintained union — is the SSOT, and the
// two `emitMetric` `tip_id` values below stay locked to the generated dimension.
// The emit sites pass the dynamic `tipId` directly rather than re-deriving a
// per-site value→constant lookup (which would only re-list these same literals);
// deriving the type here is the meaningful, non-redundant consumption of the
// generated constant while preserving the exact compile-time `tip_id` guarantee.
export type TipId =
  (typeof ONBOARDING_TIP_SHOWN_TIP_ID)[keyof typeof ONBOARDING_TIP_SHOWN_TIP_ID];

// Real, styled tooltip skin defined in `styles/home/onboarding-nudges.css`.
const NUDGE_CUSTOM_CLASS = "onboarding-nudge-tooltip";
const CLICK_NAMESPACE = "click.onboardingNudge";
const PANEL_SETTINGS_CLICK_EXEMPT_SELECTOR =
  ".panelSettingsGear, #panelSettingsPopover";
const KEYDOWN_NAMESPACE = "keydown.onboardingNudge";
// Shared visually-hidden aria-live region (see `pages/home.html`).
const ANNOUNCER_SELECTOR = "#onboardingNudgeAnnouncement";

// Module-local single-active-tip state (only one nudge shows at a time).
let _activeTip: ReturnType<
  typeof bootstrap.Tooltip.getOrCreateInstance
> | null = null;
let _activeTipId: TipId | null = null;
// The anchor element the active tip is attached to. `_activeTip` is the Tooltip
// instance, not its element, and dismissal needs the element to clear the
// `aria-describedby` Bootstrap leaves behind (see `dismissActiveTip`). Captured
// here rather than re-queried by selector so dismissal can never race a DOM swap.
let _activeAnchor: HTMLElement | null = null;
// Id of the one-tick deferred listener-bind timer, so a dismiss fired before
// the bind executes can cancel it outright (no orphaned document handlers).
let _pendingBindTimer: ReturnType<typeof setTimeout> | null = null;
// Bootstrap's tooltip fade is 150ms; `dismissActiveTip` defers its `dispose()`
// past that window so `hide()`'s transition-queued cleanup callback can complete
// first (see the comment in `dismissActiveTip`).
const TIP_DISPOSE_DELAY_MS = 200;
// The tip whose `dispose()` is deferred, its anchor, and its timer id — so a
// re-show ON THAT SAME ANCHOR can flush it early. Same "deferred work a later
// action must cancel" shape as `_pendingBindTimer` above.
let _pendingDisposeTip: ReturnType<
  typeof bootstrap.Tooltip.getOrCreateInstance
> | null = null;
let _pendingDisposeAnchor: HTMLElement | null = null;
let _pendingDisposeTimer: ReturnType<typeof setTimeout> | null = null;
// Id of the in-flight tag-sheet-open show-retry timer (see the TAG_SHEET_TOGGLED
// subscription), so a fresh open cancels a stale retry loop and test teardown can
// clear it.
let _sheetOpenShowTimer: ReturnType<typeof setTimeout> | null = null;
// The tag sheet's open slide transitions the tag-deck button container's
// (inherited) `visibility` over ~0.3s, so the addTag anchor (#utubTagBtnCreate)
// is NOT yet rendered-visible on the first tick after TAG_SHEET_TOGGLED fires.
// Re-evaluate across a few short intervals until the anchor resolves visible (a
// tip becomes active) or the cap is reached (addTag genuinely ineligible), rather
// than a single too-early tick that silently skips the not-yet-visible anchor.
const SHEET_OPEN_SHOW_RETRY_MAX = 12;
const SHEET_OPEN_SHOW_RETRY_INTERVAL_MS = 40;
// Guards initOnboardingNudges against double-binding its event-bus
// subscriptions on a repeated call (subscriptions accumulate otherwise),
// mirroring swipe.ts's `_swipeInitialized` idempotency guard.
let _onboardingInitialized = false;

/**
 * Tears down the add-member tip when it is the active one, without marking it
 * seen. Called when a policy change takes the add button away from the viewer.
 */
export function dismissAddMemberTipIfActive(): void {
  if (_activeTipId === "addMember") dismissActiveTip({ markSeen: false });
}

/**
 * Tears down the add-tag tip when it is the active one, without marking it
 * seen. Called when a policy change takes tagging away from the viewer.
 */
export function dismissAddTagTipIfActive(): void {
  if (_activeTipId === "addTag") dismissActiveTip({ markSeen: false });
}

/**
 * Dismiss the currently-active tip, if any: clear the anchor's
 * `aria-describedby`, hide the tooltip (disposing it once the hide transition
 * has run — see below), remove the document click/Escape handlers, cancel a
 * still-pending listener bind, and — only when `markSeen` is true (user-driven
 * act / tap-away / Escape) — persist the seen flag. Environment-driven teardown
 * passes `markSeen: false`.
 *
 * The `tipId` capture-and-guard at the top narrows `_activeTipId` from
 * `TipId | null` to `TipId` for the rest of the function (guard-clause idiom,
 * matching `swipe.ts`), so `markTipSeen(tipId)` type-checks under strict mode.
 */
export function dismissActiveTip({ markSeen }: { markSeen: boolean }): void {
  const tipId = _activeTipId;
  if (_activeTip === null || tipId === null) return;

  const dismissedTip = _activeTip;
  const dismissedAnchor = _activeAnchor;

  // Bootstrap 5.2.3 only clears the anchor's `aria-describedby` inside the
  // callback `hide()` queues behind the fade transition. Two things go wrong if
  // we then `dispose()` synchronously: `dispose()` nulls every own property on
  // the instance, so the queued callback throws in `_isWithActiveTrigger()`
  // (`_activeTrigger` is null by then) *before* it reaches `removeAttribute`,
  // leaving the anchor permanently pointing at a removed element. Verified
  // empirically against the live app. Belt and braces, because each half fixes a
  // different symptom:
  //   (a) clear `aria-describedby` up front — the accessibility contract holds
  //       even if (b) is ever reverted or its timing changes;
  //   (b) defer `dispose()` past the hide transition — lets the queued callback
  //       run to completion, which is what silences the uncaught TypeError.
  dismissedAnchor?.removeAttribute("aria-describedby");
  dismissedTip.hide();
  _pendingDisposeTip = dismissedTip;
  _pendingDisposeAnchor = dismissedAnchor;
  _pendingDisposeTimer = setTimeout(() => {
    _pendingDisposeTimer = null;
    _pendingDisposeTip = null;
    _pendingDisposeAnchor = null;
    dismissedTip.dispose();
  }, TIP_DISPOSE_DELAY_MS);
  log("tip dismissed", { tipId, markSeen });

  // Emit the dismissed metric ONLY on user-driven dismissal (markSeen: true —
  // act / tap-away / Escape). Environment-driven teardown (markSeen: false)
  // intentionally does not emit, keeping this a pure user-outcome signal. The
  // narrowed local `tipId` (TipId, not TipId | null) type-checks against the
  // matching Literal `tip_id` dimension with no cast.
  if (markSeen) {
    emitMetric({ event: UI_EVENTS.UI_ONBOARDING_TIP_DISMISSED, tip_id: tipId });
  }

  _activeTip = null;
  _activeTipId = null;
  _activeAnchor = null;

  if (_pendingBindTimer !== null) {
    clearTimeout(_pendingBindTimer);
    _pendingBindTimer = null;
  }
  $(document).off(CLICK_NAMESPACE);
  $(document).off(KEYDOWN_NAMESPACE);

  // Mark seen ONLY here (on dismissal), never on show.
  if (markSeen) markTipSeen(tipId);
}

/**
 * Run a still-pending deferred `dispose()` immediately, but ONLY when the tip
 * about to be shown reuses the very anchor that dispose is pending on. Bootstrap
 * keys one instance per element, so a re-show on that anchor would otherwise be
 * handed back the still-hiding instance instead of a fresh, enabled one. A
 * re-show on any OTHER anchor needs no flush — `getOrCreateInstance` builds a
 * separate instance there, and the pending one disposes safely on its own timer
 * once its hide transition has completed.
 *
 * Narrowing the flush to the same anchor matters: an early dispose is exactly
 * what makes Bootstrap's queued hide callback throw, so the reachable multi-tip
 * paths (e.g. the MOBILE_DECK_SWITCHED handler's `dismissActiveTip()` followed
 * synchronously by `maybeShowNextTip()`, which lands on a different anchor) never
 * take it.
 *
 * The residual same-anchor case is a deliberate, measured trade-off. Both
 * alternatives were tested live against Bootstrap 5.2.3: disposing early logs an
 * uncaught TypeError but renders the new bubble correctly with a correct
 * `aria-describedby`; reusing the still-hiding instance silences the TypeError
 * but lets the stale queued callback tear the freshly-shown bubble back down
 * ~150ms later — a visible bug, so the console noise is the lesser evil here.
 */
function flushPendingTipDispose(anchor: HTMLElement): void {
  if (_pendingDisposeTimer === null || _pendingDisposeAnchor !== anchor) return;
  clearTimeout(_pendingDisposeTimer);
  _pendingDisposeTimer = null;
  const pendingTip = _pendingDisposeTip;
  _pendingDisposeTip = null;
  _pendingDisposeAnchor = null;
  pendingTip?.dispose();
}

// Any click that survives the one-tick deferral is a real user interaction:
// both the act path (a click on/within the anchor) and the tap-away path (a
// click elsewhere) dismiss with markSeen:true. The act path is not
// special-cased because we never `preventDefault`/`stopPropagation`, so the
// anchor's own click handler still runs and opens its form as usual.
function handleDocumentClick(event: JQuery.TriggeredEvent): void {
  // The settings gear and popover own their clicks: opening one dismisses the
  // tip itself (without marking it seen), so a click inside must not mark it.
  if ($(event.target).closest(PANEL_SETTINGS_CLICK_EXEMPT_SELECTOR).length > 0)
    return;
  dismissActiveTip({ markSeen: true });
}

function handleDocumentKeydown(event: JQuery.TriggeredEvent): void {
  if (event.key !== "Escape") return;
  // Escape closes the settings popover first, not the tip.
  if (isPanelSettingsOpen()) return;
  dismissActiveTip({ markSeen: true });
}

/**
 * Show a single onboarding tip anchored to `anchorSelector`. No-ops if the
 * anchor is not in the DOM (visibility/eligibility gating is Step 6). Binding of
 * the act-or-tap-away listeners is deferred one tick so the interaction that
 * triggered the show can never immediately self-dismiss the tip.
 */
export function showTip({
  tipId,
  anchorSelector,
  titleKey,
  bodyKey,
}: {
  tipId: TipId;
  anchorSelector: string;
  titleKey: string;
  bodyKey: string;
}): void {
  const anchor = document.querySelector<HTMLElement>(anchorSelector);
  if (anchor === null) return;

  const title = APP_CONFIG.strings[titleKey];
  const body = APP_CONFIG.strings[bodyKey];
  // Defensive: `APP_CONFIG.strings` is a `Record<string, string>`, so a
  // mis-bridged/typo'd key resolves to runtime-`undefined` without a compile
  // error. Skip loudly rather than seed `data-bs-title="undefined"` (which would
  // still satisfy the gate below and surface literal "undefined" copy to users).
  if (!title || !body) {
    log("tip skipped: missing bridged copy", { tipId, titleKey, bodyKey });
    return;
  }

  // Self-enforce the single-active-tip invariant: if a tip is somehow already
  // live (defensive — Step 6's maybeShowNextTip is the caller-side gate), tear
  // it down first WITHOUT marking it seen so it can re-show later when eligible.
  if (_activeTip !== null) dismissActiveTip({ markSeen: false });

  anchor.setAttribute("data-bs-toggle", "tooltip");
  anchor.setAttribute("data-bs-custom-class", NUDGE_CUSTOM_CLASS);
  anchor.setAttribute("data-bs-placement", "bottom");
  anchor.setAttribute("data-bs-trigger", "manual");
  // Point the caret at the anchor's visible ICON, not its box edge. The nudge
  // anchors (#utubBtnCreate/#urlBtnCreate) are icon <button>s that, on touch
  // devices, get a 44px tap-target box (buttons.css `@media (any-pointer:coarse)`)
  // with the ~30px icon centred — a symmetric inset. Popper aims the caret at the
  // box edge, so on a coarse-pointer device the caret lands ~7px short of the
  // visible icon and reads as a gap (invisible on desktop, where the box hugs the
  // icon so the inset is 0). Pull the caret in along the main axis by exactly that
  // measured inset via a negative Popper offset distance — self-adjusting: 0 on
  // desktop, ~7px on touch, and resilient if the tap-target size ever changes.
  const iconEl = anchor.querySelector<SVGElement>("svg");
  let caretInset = 0;
  if (iconEl !== null) {
    const anchorRect = anchor.getBoundingClientRect();
    const iconRect = iconEl.getBoundingClientRect();
    caretInset = Math.max(
      0,
      Math.round((anchorRect.width - iconRect.width) / 2),
    );
  }
  anchor.setAttribute("data-bs-offset", `0,${-caretInset}`);
  // Render the title/body markup as real elements so Step 3's
  // `.onboarding-nudge-title`/`.onboarding-nudge-body` rules apply. Bootstrap's
  // default sanitizer (sanitize:true) permits `div`/`class`, and the strings are
  // developer-authored bridged constants, so this stays XSS-safe.
  anchor.setAttribute("data-bs-html", "true");

  // Bootstrap 5's `Tooltip.show()` early-returns unless the instance has
  // non-empty title content (`_isWithContent()`), so a tooltip configured ONLY
  // via `setContent()` never renders. Seed a real title (read from the data
  // attribute at instance creation) purely to satisfy that gate; `setContent`
  // below then overrides `.tooltip-inner` with the title+body markup that is
  // actually displayed. (The mocked Vitest Bootstrap in Step 4 lacks this gate,
  // so this only surfaces against the real library.)
  anchor.setAttribute("data-bs-title", title);

  // Never hand back an instance on THIS anchor that is still mid-deferred-dispose.
  flushPendingTipDispose(anchor);

  const tip = bootstrap.Tooltip.getOrCreateInstance(anchor);
  tip.setContent({
    ".tooltip-inner": `<div class="onboarding-nudge-title">${title}</div><div class="onboarding-nudge-body">${body}</div>`,
  });
  tip.show();

  _activeTip = tip;
  _activeTipId = tipId;
  _activeAnchor = anchor;

  // Announce for screen readers via the shared visually-hidden live region.
  // Do NOT move focus to the bubble (non-modal informational tip).
  $(ANNOUNCER_SELECTOR).text(`${title}. ${body}`);

  log("tip shown", { tipId });

  // `tipId` is typed `TipId`, which matches the codegen's UI_ONBOARDING_TIP_SHOWN
  // `tip_id` Literal dimension, so this emit type-checks with no cast.
  emitMetric({ event: UI_EVENTS.UI_ONBOARDING_TIP_SHOWN, tip_id: tipId });

  // Defer the act-or-tap-away bind one tick so the triggering click does not
  // self-dismiss. dismissActiveTip clears this timer if it fires first.
  _pendingBindTimer = setTimeout(() => {
    _pendingBindTimer = null;
    $(document).offAndOnExact(CLICK_NAMESPACE, handleDocumentClick);
    $(document).offAndOnExact(KEYDOWN_NAMESPACE, handleDocumentKeydown);
  }, 0);
}

// A single curated tip: its identity, the anchor button it points at, the
// bridged title/body string keys, and an eligibility predicate over app-store
// state. Walked in priority order by `maybeShowNextTip`.
interface NudgeConfig {
  tipId: TipId;
  anchorSelector: string;
  titleKey: string;
  bodyKey: string;
  isEligible(): boolean;
  // "Left the empty state" predicate: true once this tip's deck holds content.
  // Drives `rearmCompletedTips` — the seen flag is cleared (re-armed) only when
  // the deck is non-empty, so a user who dismisses while empty and stays empty
  // is never re-nagged. Inverse-ish of `isEligible` but deliberately independent
  // (isEligible layers on additional suppression like multiSelectMode).
  hasContent(): boolean;
}

// The curated, contextually-sequenced tip set. Order is priority order: the
// Create-UTub tip precedes the Add-URL tip, so a brand-new user is guided to
// create their first UTub before being nudged to add a URL to it. Each nudge
// anchors to its deck's header "+" button (never the empty-state CTA) for
// anchor-consistency across the set.
const NUDGE_REGISTRY: readonly NudgeConfig[] = [
  {
    tipId: "createUtub",
    anchorSelector: "#utubBtnCreate",
    titleKey: "ONBOARDING_CREATE_UTUB_TIP_TITLE",
    bodyKey: "ONBOARDING_CREATE_UTUB_TIP_BODY",
    isEligible: (): boolean => getState().utubs.length === 0,
    hasContent: (): boolean => getState().utubs.length > 0,
  },
  {
    tipId: "addUrl",
    anchorSelector: "#urlBtnCreate",
    titleKey: "ONBOARDING_ADD_URL_TIP_TITLE",
    bodyKey: "ONBOARDING_ADD_URL_TIP_BODY",
    isEligible: (): boolean =>
      getState().activeUTubID !== null &&
      getState().urls.length === 0 &&
      !getState().multiSelectMode,
    hasContent: (): boolean =>
      getState().activeUTubID !== null && getState().urls.length > 0,
  },
  {
    // Organize: once a UTub holds URLs but no tags, nudge to add the first tag.
    // Not owner-gated, but a plain member needs the Tagging permission.
    tipId: "addTag",
    anchorSelector: "#utubTagBtnCreate",
    titleKey: "ONBOARDING_ADD_TAG_TIP_TITLE",
    bodyKey: "ONBOARDING_ADD_TAG_TIP_BODY",
    isEligible: (): boolean =>
      canTag() &&
      getState().activeUTubID !== null &&
      getState().urls.length > 0 &&
      getState().tags.length === 0 &&
      !getState().multiSelectMode,
    hasContent: (): boolean =>
      getState().activeUTubID !== null && getState().tags.length > 0,
  },
  {
    // Collaborate: a lone owner/co-creator (only member is themselves) is nudged
    // to invite. `members` includes the owner, so `<= 1` means "only you".
    tipId: "addMember",
    anchorSelector: "#memberBtnCreate",
    titleKey: "ONBOARDING_ADD_MEMBER_TIP_TITLE",
    bodyKey: "ONBOARDING_ADD_MEMBER_TIP_BODY",
    isEligible: (): boolean =>
      canAddMembers() &&
      getState().activeUTubID !== null &&
      getState().members.length <= 1 &&
      !getState().multiSelectMode,
    hasContent: (): boolean =>
      getState().activeUTubID !== null && getState().members.length > 1,
  },
];

/**
 * Re-arm any tip whose deck now holds content (the user has left the empty
 * state): clear that tip's persisted seen flag so it becomes eligible to show
 * again if the user later re-empties the deck (deletes all UTubs, or all URLs in
 * a UTub). The clear is gated on `hasContent()`, so a user who dismissed a tip
 * while empty and remained empty is never re-nagged — nothing gets cleared while
 * the deck stays empty. Only touches tips that are actually marked seen, to
 * avoid needless read-merge-write churn.
 */
function rearmCompletedTips(): void {
  for (const tip of NUDGE_REGISTRY) {
    if (tip.hasContent() && hasSeenTip(tip.tipId)) clearTipSeen(tip.tipId);
  }
}

/**
 * True only when `anchor` is rendered-visible with respect to the CSS
 * `visibility` property of itself AND every ancestor. `offsetParent` does NOT
 * catch this: it stays non-null through a `visibility:hidden` ancestor (only
 * `display:none`/detachment nulls it), which is exactly how the collapsed
 * mobile tag sheet hides its body (`#tagSheetBody { visibility: hidden; }`,
 * `tag-sheet.css:262-268`).
 *
 * We deliberately do NOT use the native `checkVisibility({ visibilityProperty:
 * true })`: it only inspects the element's OWN computed `visibility`, so it
 * MISSES a `visibility:hidden` ancestor whenever the anchor re-asserts
 * `visibility:visible` on itself — which is precisely the collapsed-tag-sheet
 * case, where `buildTagDeck` calls `showClassNormal()` on `#utubTagBtnCreate`
 * (adding the `.visible` class → `visibility:visible`) inside the still
 * `visibility:hidden` `#tagSheetBody`. `checkVisibility` then reports the button
 * as visible and the tip wrongly shows over the collapsed sheet. Walking the
 * ancestor chain and rejecting any element whose OWN computed `visibility` is
 * `hidden` correctly catches the hidden `#tagSheetBody` ancestor regardless of
 * the anchor's self-override. The walk also works in environments (e.g.
 * happy-dom) that lack `checkVisibility`.
 */
function isRenderedVisible(anchor: HTMLElement): boolean {
  let element: HTMLElement | null = anchor;
  while (element !== null) {
    if (getComputedStyle(element).visibility === "hidden") return false;
    if (element === document.body) break;
    element = element.parentElement;
  }
  return true;
}

/**
 * A tip is only worth showing when its anchor is actually rendered-visible.
 * `offsetParent === null` is true for an element inside a `.hidden` ancestor
 * (e.g. a mobile panel that is not the current deck), matching the same
 * opener-visibility check `tags/sheet.ts` uses. Inherently correct on both
 * desktop (both panels visible) and mobile (off-panel anchors are hidden). The
 * additional `isRenderedVisible` check also rejects a `visibility:hidden`
 * ancestor (which `offsetParent` misses) so a tip never shows over the collapsed
 * mobile tag sheet on initial load — BOTH checks must pass.
 */
function isAnchorVisible(anchorSelector: string): boolean {
  const anchor = document.querySelector<HTMLElement>(anchorSelector);
  return (
    anchor !== null && anchor.offsetParent !== null && isRenderedVisible(anchor)
  );
}

/**
 * Re-arm completed tips (clear the seen flag of any tip whose deck now has
 * content) first, so a tip re-shows if the user later returns to that empty
 * state. Then show the highest-priority eligible tip, or nothing. Suppressed
 * entirely while
 * a conflicting home UI owns the space the bubble would occupy (an open form,
 * an active UTub-name/cross-UTub search, or multi-select mode) — in which case
 * any currently-active tip is also torn down WITHOUT marking it seen, so it can
 * re-show once the conflicting UI closes. Otherwise walks the registry in
 * priority order and shows the first tip that is unseen, eligible, and whose
 * anchor is visible. At most one tip is ever shown.
 */
export function maybeShowNextTip(): void {
  // Re-arm first: every re-evaluation clears the seen flag of any tip whose deck
  // now has content, so a tip re-shows if the user returns to that empty state.
  rearmCompletedTips();

  const suppressed =
    getOpenForm() !== null ||
    Boolean(getState().pendingShare) ||
    getState().multiSelectMode ||
    getState().isCurrentUTubLocked ||
    isUTubSearchActive() ||
    isCrossUtubSearchActive() ||
    isPanelSettingsOpen();
  if (suppressed) {
    if (_activeTip !== null) dismissActiveTip({ markSeen: false });
    return;
  }

  // A tip is already visible — never stack a second one.
  if (_activeTip !== null) return;

  for (const nudge of NUDGE_REGISTRY) {
    if (hasSeenTip(nudge.tipId)) continue;
    if (!nudge.isEligible()) continue;
    if (!isAnchorVisible(nudge.anchorSelector)) continue;
    showTip({
      tipId: nudge.tipId,
      anchorSelector: nudge.anchorSelector,
      titleKey: nudge.titleKey,
      bodyKey: nudge.bodyKey,
    });
    return;
  }
}

/**
 * Dev-only convenience: when the page URL carries the `#resetNudges` hash
 * fragment, clear all persisted "seen" flags so the onboarding sequence replays
 * — the reset path for testing nudges on a device with no DevTools console
 * (e.g. mobile). Disabled in production so it can never fire for real users;
 * active in local + dev/staging.
 *
 * A hash fragment (not a query param) is used deliberately: the `/home` route
 * rejects unknown query params with a 404 "Invalid Request" BEFORE any JS runs,
 * so a `?resetNudges` param could never reach this code. The URL hash is never
 * sent to the server, so `#resetNudges` reaches the browser untouched. After
 * clearing, the hash is stripped from the URL via `history.replaceState` (the
 * query string, if any, is preserved) so a subsequent reload does not
 * repeatedly reset.
 */
function maybeHandleNudgeReset(): void {
  if (APP_CONFIG.isProduction) return;

  const hash = window.location.hash.replace(/^#/, "");
  if (hash !== "resetNudges") return;

  clearAllSeenTips();

  // Strip only the hash, preserving any existing query string.
  window.history.replaceState(
    {},
    "",
    window.location.pathname + window.location.search,
  );

  log("reset via #resetNudges");
}

/**
 * Initialize the onboarding-nudge system exactly once. Wires the event-bus
 * subscriptions that drive contextual sequencing and mobile-panel teardown,
 * then evaluates the initial (server-rendered) page state so the zero-UTub
 * Create tip fires on first load when applicable.
 *
 * - `UTUB_SELECTED`: after the first UTub is created and auto-selected, advance
 *   from the (now-seen/ineligible) Create-UTub tip to the Add-URL tip.
 * - `UTUB_DELETED`: deleting the last UTub returns to the zero-UTub empty state;
 *   re-evaluate so the re-armed Create-UTub tip re-shows.
 * - `URL_DECK_CHANGED`: emitted on URL create / single delete / bulk delete so
 *   the Add-URL tip re-arms and re-shows INSTANTLY — the moment a user empties a
 *   UTub the tip reappears, and the moment they add a URL its seen flag clears —
 *   instead of only on the next UTub selection or full reload.
 * - `MOBILE_DECK_SWITCHED`: tear down an active tip whose anchor is no longer
 *   visible (environment-driven, `markSeen: false`), THEN re-evaluate so an
 *   eligible tip can (re)show on the now-current panel. Teardown must precede
 *   re-evaluation, else `maybeShowNextTip`'s single-active-tip guard would skip
 *   the new panel's eligible tip.
 * - `MEMBER_DECK_CHANGED` / `TAG_DECK_CHANGED`: emitted (emit-after-setState) on
 *   member add/remove and tag create/delete, so the addMember / addTag tips
 *   hide/re-arm/re-show INSTANTLY — exactly as `URL_DECK_CHANGED` does for
 *   addUrl. `TAG_DECK_CHANGED` covers both tag create and delete; do NOT also
 *   subscribe `TAG_DELETED` (that would double-fire).
 * - `TAG_SHEET_TOGGLED`: on mobile the addTag anchor lives inside the tag bottom
 *   sheet, `visibility:hidden` while collapsed, so the registry walk skips it and
 *   shows addMember first. Opening the sheet emits `{ active: true }`; re-evaluate
 *   so addTag can show anchored inside the now-open sheet. A single deferred tick
 *   is NOT enough: the open slide transitions the tag-deck button container's
 *   inherited `visibility` over ~0.3s, so the anchor is still not rendered-visible
 *   on the next tick — re-evaluate across a few short intervals
 *   (`SHEET_OPEN_SHOW_RETRY_*`) until the anchor resolves visible and the tip
 *   shows, or the cap is hit. Only `{ active: true }` is ever emitted (Step 3);
 *   the `!active` branch is a type-symmetry no-op — sheet close is handled by the
 *   shipped document tap-away handler, not a bespoke event.
 */
export function initOnboardingNudges(): void {
  if (_onboardingInitialized) return;
  _onboardingInitialized = true;

  // Dev-only reset hook (non-production): clear seen flags before the initial
  // evaluation so a fresh load with `#resetNudges` immediately re-shows the
  // eligible tip without a manual second reload.
  maybeHandleNudgeReset();

  on(AppEvents.UTUB_SELECTED, () => maybeShowNextTip());
  // Deleting the last UTub returns the user to the zero-UTub empty state. The
  // re-eval re-arms the (now content-less) Create-UTub tip and re-shows it.
  // No defer needed: the UTUB_DELETED emit site (utubs/delete.ts) calls
  // setState({ utubs: filtered, activeUTubID: null, urls: [] }) BEFORE emitting,
  // and UTUB_SELECTED likewise setStates before emitting (utubs/selectors.ts),
  // so maybeShowNextTip/rearmCompletedTips read the already-updated getState().
  on(AppEvents.UTUB_DELETED, () => maybeShowNextTip());
  // Emptying the active UTub (single/bulk delete) or adding its first URL fires
  // URL_DECK_CHANGED from the store-mutating sites (emit-after-setState), so the
  // Add-URL tip re-shows / re-arms instantly instead of waiting for the next
  // UTub selection or reload.
  on(AppEvents.URL_DECK_CHANGED, () => maybeShowNextTip());
  on(AppEvents.MOBILE_DECK_SWITCHED, () => {
    if (_activeTipId !== null) {
      const activeConfig = NUDGE_REGISTRY.find(
        (nudge) => nudge.tipId === _activeTipId,
      );
      if (
        activeConfig !== undefined &&
        !isAnchorVisible(activeConfig.anchorSelector)
      ) {
        dismissActiveTip({ markSeen: false });
      }
    }
    maybeShowNextTip();
  });
  // Member add/remove and tag create/delete emit these (emit-after-setState) so
  // the addMember / addTag tips re-arm and re-show instantly, exactly like
  // URL_DECK_CHANGED drives addUrl. TAG_DECK_CHANGED covers tag create AND
  // delete (Step 3), so TAG_DELETED is deliberately NOT subscribed here.
  on(AppEvents.MEMBER_DECK_CHANGED, () => maybeShowNextTip());
  on(AppEvents.TAG_DECK_CHANGED, () => maybeShowNextTip());
  // Mobile only: the addTag anchor sits inside the tag bottom sheet, which is
  // visibility:hidden while collapsed — so it is skipped until the sheet opens.
  // Opening emits { active: true }; a single deferred tick is not enough because
  // the open slide transforms the sheet over ~0.3s while emitting no
  // scroll/resize event, so re-evaluate across a few short intervals
  // (SHEET_OPEN_SHOW_RETRY_*): show the tip once the anchor resolves visible,
  // then keep calling the Tooltip's `.update()` across the remaining window so
  // Popper repositions it as the sheet finishes sliding (a CSS transform never
  // triggers Popper's own recompute). Runs the full window rather than stopping
  // at first show, else the tip locks at the early, still-low anchor position.
  // { active: false } is never emitted (sheet close is an ordinary tap-away
  // dismissal), so the !active branch is a type-symmetry no-op.
  on(AppEvents.TAG_SHEET_TOGGLED, ({ active }) => {
    if (!active) return;
    // Cancel any stale retry loop from a prior open so a fresh open restarts
    // cleanly (opens are user-paced, but this keeps at most one loop in flight).
    if (_sheetOpenShowTimer !== null) {
      clearTimeout(_sheetOpenShowTimer);
      _sheetOpenShowTimer = null;
    }
    let attemptsLeft = SHEET_OPEN_SHOW_RETRY_MAX;
    const attemptShow = (): void => {
      _sheetOpenShowTimer = null;
      // Until a tip is up, keep trying to show it (the anchor may still be
      // resolving rendered-visible as the sheet slides open). Once a tip IS up,
      // keep REPOSITIONING it on every remaining tick rather than stopping: the
      // sheet opens via a CSS `transform` slide (~0.3s) that emits no
      // scroll/resize event, so `#tagSheetBody`'s visibility flips visible EARLY
      // in the slide while the anchor is still low on screen. Popper positions
      // the tip at that early anchor position and never recomputes on its own —
      // leaving the bubble stranded ~hundreds of px below the tag "+" button.
      // Calling the Tooltip's `.update()` forces Popper to recompute against the
      // anchor's current position; by the final ticks the slide has settled and
      // the tip lands on the button. On desktop / addMember-mobile the anchor
      // doesn't animate, so repositioning an already-correct tip is a no-op.
      if (_activeTip === null) {
        maybeShowNextTip();
      } else {
        _activeTip.update();
      }
      // Run the FULL retry window (12×40ms = 480ms, comfortably longer than the
      // ~0.3s slide) instead of exiting the instant a tip first shows, so the
      // reposition ticks span the whole transition. Stop only at the cap.
      if (attemptsLeft <= 0) return;
      attemptsLeft -= 1;
      _sheetOpenShowTimer = setTimeout(
        attemptShow,
        SHEET_OPEN_SHOW_RETRY_INTERVAL_MS,
      );
    };
    // First attempt on the next tick (parity with the shipped one-tick defer);
    // subsequent attempts space out to cover the sheet's open transition.
    _sheetOpenShowTimer = setTimeout(attemptShow, 0);
  });

  maybeShowNextTip();
}

/**
 * Test-only reset: clear the active tip, cancel any pending bind, remove the
 * document handlers, reset the init guard, and reset persisted seen state
 * (mirrors `swipe.ts`'s `_resetURLSwipeGestureForTests`).
 */
export function _resetOnboardingNudgesForTests(): void {
  if (_pendingBindTimer !== null) {
    clearTimeout(_pendingBindTimer);
    _pendingBindTimer = null;
  }
  if (_sheetOpenShowTimer !== null) {
    clearTimeout(_sheetOpenShowTimer);
    _sheetOpenShowTimer = null;
  }
  if (_pendingDisposeTimer !== null) {
    clearTimeout(_pendingDisposeTimer);
    _pendingDisposeTimer = null;
  }
  // Dispose rather than drop: teardown ends the test, so there is no transition
  // left to race and an undisposed instance would leak onto the next test's DOM.
  _pendingDisposeTip?.dispose();
  _pendingDisposeTip = null;
  _pendingDisposeAnchor = null;
  _activeTip = null;
  _activeTipId = null;
  _activeAnchor = null;
  _onboardingInitialized = false;
  $(document).off(CLICK_NAMESPACE);
  $(document).off(KEYDOWN_NAMESPACE);
  _resetOnboardingStorageForTests();
}
