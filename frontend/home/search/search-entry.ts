import { debug } from "../../lib/debug.js";

// Browser-history bookkeeping for the cross-UTub search overlay and its options
// modal, so the browser/mobile Back button closes them instead of leaving the app.
//
// Opening pushes one same-URL entry that carries a marker key on top of the entry
// beneath it (`{ ...base, crossSearchOpen: true }`). Closing from inside the page
// consumes that entry exactly once: "back" pops it with history.back() (flagged,
// so the resulting popstate is swallowed), "replace" strips the marker in place
// (for closes that immediately push another entry, where an async back() would
// race the push), and "none" does nothing (the browser already popped it).
// The options modal does the same one layer higher with its own marker.

const log = debug("search-entry");

const SEARCH_OPEN_KEY = "crossSearchOpen";
const OPTIONS_OPEN_KEY = "crossSearchOptionsOpen";
// The pre-existing entry that records a submitted query for result restore.
const RESULTS_KEY = "crossSearch";
export const SELF_BACK_TIMEOUT_MS = 1500;

export type EntryRelease = "back" | "replace" | "none";

let _pendingSelfBacks = 0;
let _selfBackTimer: ReturnType<typeof setTimeout> | null = null;
let _optionsEntryActive = false;
// The state of the entry beneath the search entry (null when unknown).
let _baseState: unknown = null;

function asRecord(state: unknown): Record<string, unknown> | null {
  return typeof state === "object" && state !== null
    ? (state as Record<string, unknown>)
    : null;
}

function withoutKey({
  state,
  key,
}: {
  state: unknown;
  key: string;
}): Record<string, unknown> | null {
  const record = asRecord(state);
  if (record === null) return null;
  const rest = { ...record };
  delete rest[key];
  return Object.keys(rest).length > 0 ? rest : null;
}

function hasKey({ state, key }: { state: unknown; key: string }): boolean {
  return asRecord(state)?.[key] === true;
}

/** True for an entry that stands for the open search overlay. */
export function isSearchEntryState(state: unknown): boolean {
  const record = asRecord(state);
  if (record === null) return false;
  return record[SEARCH_OPEN_KEY] === true || RESULTS_KEY in record;
}

/** True when the state is the options modal's marker entry. */
export function isOptionsEntryState(state: unknown): boolean {
  return hasKey({ state, key: OPTIONS_OPEN_KEY });
}

/** True for the plain overlay marker (not the results entry). */
export function isSearchOpenMarkerState(state: unknown): boolean {
  return hasKey({ state, key: SEARCH_OPEN_KEY });
}

function startSelfBackTimer(): void {
  if (_selfBackTimer !== null) clearTimeout(_selfBackTimer);
  // A back() that never produces a popstate must not wedge later pops.
  _selfBackTimer = setTimeout(() => {
    _selfBackTimer = null;
    _pendingSelfBacks = 0;
  }, SELF_BACK_TIMEOUT_MS);
}

function selfBack(): void {
  _pendingSelfBacks += 1;
  startSelfBackTimer();
  history.back();
}

/** Consume-once: true when this popstate is one of our own back() calls. */
export function consumeSearchSelfBack(): boolean {
  if (_pendingSelfBacks === 0) return false;
  _pendingSelfBacks -= 1;
  if (_pendingSelfBacks === 0 && _selfBackTimer !== null) {
    clearTimeout(_selfBackTimer);
    _selfBackTimer = null;
  }
  return true;
}

/** The state beneath the search entry (null when unknown). */
export function getSearchBaseState(): unknown {
  return _baseState;
}

/**
 * Called when the overlay opens. Pushes the marker entry unless the current
 * entry already stands for search (a Forward reopen or a results restore), in
 * which case no entry is added.
 */
export function pushSearchEntry(): void {
  const current: unknown = history.state;
  // While a self-back is still in flight, history.state is the entry about to be
  // popped, so it must not be mistaken for a reusable search entry: push anew.
  if (_pendingSelfBacks === 0 && isSearchEntryState(current)) {
    _baseState = hasKey({ state: current, key: SEARCH_OPEN_KEY })
      ? withoutKey({ state: current, key: SEARCH_OPEN_KEY })
      : null;
    return;
  }
  _baseState = current;
  history.pushState(
    { ...asRecord(current), [SEARCH_OPEN_KEY]: true },
    "",
    location.href,
  );
}

/** Removes the overlay marker from the current entry in place. */
function stripSearchMarker(): void {
  if (!isSearchOpenMarkerState(history.state)) return;
  history.replaceState(
    withoutKey({ state: history.state, key: SEARCH_OPEN_KEY }),
    "",
    location.href,
  );
}

/**
 * Called when the overlay closes. "back" consumes the pushed entry, "replace"
 * strips its marker (a navigation follows), "none" leaves history alone.
 */
export function releaseSearchEntry({ mode }: { mode: EntryRelease }): void {
  _baseState = null;
  if (mode === "none") return;
  if (!isSearchEntryState(history.state)) {
    log("release skipped: current entry is not the search entry", { mode });
    return;
  }
  if (mode === "back") {
    selfBack();
    return;
  }
  stripSearchMarker();
}

/** Records a submitted query on the entry that stands for the open overlay. */
export function replaceSearchEntryWithResults({
  results,
}: {
  results: unknown;
}): boolean {
  if (!isSearchEntryState(history.state)) return false;
  history.replaceState({ [RESULTS_KEY]: results }, "", "/home");
  return true;
}

/** True while the options modal's marker entry is pushed. */
export function isOptionsEntryActive(): boolean {
  return _optionsEntryActive;
}

/** Called when the options modal starts to show. */
export function pushOptionsEntry(): void {
  if (_optionsEntryActive) return;
  _optionsEntryActive = true;
  history.pushState(
    { ...asRecord(history.state), [OPTIONS_OPEN_KEY]: true },
    "",
    location.href,
  );
}

/**
 * Called when the options modal starts to hide. "back" consumes the entry;
 * "none" is for a hide the browser's own pop already unwound.
 */
export function releaseOptionsEntry({ mode }: { mode: "back" | "none" }): void {
  if (!_optionsEntryActive) return;
  _optionsEntryActive = false;
  if (mode === "none") return;
  if (!isOptionsEntryState(history.state)) {
    log("options release skipped: current entry is not the options entry");
    return;
  }
  selfBack();
}

/**
 * pageshow guard: a reload (or bfcache restore into a fresh page) can land on an
 * entry still carrying a search marker while no overlay is open. Strip the
 * markers in place so nothing reopens and no new entry is added.
 */
export function stripStaleSearchMarkers(): void {
  const state: unknown = history.state;
  if (!isSearchOpenMarkerState(state) && !isOptionsEntryState(state)) return;
  const stripped = withoutKey({
    state: withoutKey({ state, key: OPTIONS_OPEN_KEY }),
    key: SEARCH_OPEN_KEY,
  });
  history.replaceState(stripped, "", location.href);
}

/** Test-only reset of module state. */
export function resetSearchEntryState(): void {
  _pendingSelfBacks = 0;
  if (_selfBackTimer !== null) clearTimeout(_selfBackTimer);
  _selfBackTimer = null;
  _optionsEntryActive = false;
  _baseState = null;
}
