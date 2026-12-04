/**
 * Share chooser: with a pending Android share, turns the UTub list into a radio
 * group under the "Add shared link" banner. Picking a row names it on the Confirm
 * button; Cancel/Escape drop the shared link; Confirm opens the prefilled add-URL form.
 */

import { $ } from "../../lib/globals.js";
import { APP_CONFIG } from "../../lib/config.js";
import { debug } from "../../lib/debug.js";
import { AppEvents, on } from "../../lib/event-bus.js";
import { setDisabledReason } from "../../lib/disabled-reason.js";
import { emit } from "../../lib/metrics-client.js";
import {
  clearOpenForm,
  getOpenForm,
  setOpenForm,
} from "../../lib/modal-tracking.js";
import { KEYS, TABLET_WIDTH } from "../../lib/constants.js";
import { getState, setState, subscribe } from "../../store/app-store.js";
import { UI_EVENTS } from "../../types/metrics-events.js";
import {
  FORM_CANCEL_TRIGGER,
  HOME_FORM,
} from "../../types/metrics-dim-values.js";
import { refreshDeckHeaderDisclosure } from "../collapsible-decks.js";
import {
  isMobile,
  setMobileUIWhenUTubDeckSelected,
  setMobileUIWhenUTubNotSelectedOrUTubDeleted,
  setMobileUIWhenUTubSelectedOrURLNavSelected,
} from "../mobile.js";
import { maybeShowNextTip } from "../onboarding/nudges.js";
import { selectUTub } from "../utubs/selectors.js";
import { createURLShowInputPrefilled } from "../urls/cards/create.js";
import { showURLOutcomeBanner } from "../urls/outcome-banner.js";
import { SHARE_CHOOSING_CLASS } from "./state.js";

const log = debug("share-target");

const BANNER_ID = "ShareTargetBanner";
const CANCEL_ID = "ShareTargetCancel";
const CONFIRM_ID = "ShareTargetConfirm";
const PROMPT_ID = "ShareTargetPrompt";
const NO_UTUBS_ID = "ShareTargetNoUTubs";
const HINT_ID = "ShareTargetEnterHint";
const ANNOUNCE_ID = "shareTargetAnnouncement";
const LIST_ID = "listUTubs";
const TRASH_WRAP_ID = "TrashSelectorWrap";
const CREATE_WRAP_ID = "createUTubWrap";
const CREATE_BUTTON_ID = "utubBtnCreate";
const UTUB_DECK_HEADER_ID = "UTubDeckHeaderAndCaret";
const INERT_CONTROL_IDS = [
  "lhsToggleSeam",
  "lhsToggleHeader",
  UTUB_DECK_HEADER_ID,
  "toCrossUtubSearch",
] as const;

const ROW_SELECTOR = ".UTubSelector";
const PICKED_CLASS = "sharePicked";
const LOCKED_CLASS = "shareLocked";
const ROW_LEFT_CLASS = "shareRowLeft";
const RADIO_CLASS = "shareRadio";
const LOCKED_NOTE_CLASS = "shareLockedNote";
const CONFIRM_LABEL_CLASS = "shareConfirmLabel";
const HIDDEN_CLASS = "hidden";
const ACTIVE_CLASS = "active";
const URL_PREVIEW_CHARS = 80;
const KEYUP_HOLD_FALLBACK_MS = 300;

type CancelTrigger = "cancel_button" | "escape_key";

interface KeyupHold {
  key: string | null;
  timer: ReturnType<typeof setTimeout>;
  onKeyup: (event: KeyboardEvent) => void;
}

let active = false;
let pickedUTubID: number | null = null;
let inNoUTubsState = false;
let trashWasHidden = false;
let teardownListeners: Array<() => void> = [];
let listObserver: MutationObserver | null = null;
let createWrapObserver: MutationObserver | null = null;
let keyupHold: KeyupHold | null = null;
let cancelKeydownKey: string | null = null;
let confirmKeydownKey: string | null = null;

function byId(id: string): HTMLElement | null {
  return document.getElementById(id);
}

function getRows(): HTMLElement[] {
  const list = byId(LIST_ID);
  if (list === null) return [];
  return Array.from(list.querySelectorAll<HTMLElement>(ROW_SELECTOR));
}

function childWithClass({
  row,
  className,
}: {
  row: HTMLElement;
  className: string;
}): HTMLElement | null {
  const match = Array.from(row.children).find((child) =>
    child.classList.contains(className),
  );
  return match instanceof HTMLElement ? match : null;
}

function rowUTubID(row: HTMLElement): number | null {
  const raw = row.getAttribute("utubid");
  if (raw === null) return null;
  const parsed = parseInt(raw);
  return Number.isNaN(parsed) ? null : parsed;
}

function findRow(utubID: number): HTMLElement | null {
  return getRows().find((candidate) => rowUTubID(candidate) === utubID) ?? null;
}

// Present in the store: locked state comes from the store, the same per-UTub
// field the padlock renders from. A row the store does not know is not pickable.
function isRowLocked(row: HTMLElement): boolean {
  const utubID = rowUTubID(row);
  const utub = getState().utubs.find((item) => item.id === utubID);
  return utub === undefined || utub.isLocked;
}

function isRowPickable(row: HTMLElement): boolean {
  return !isRowLocked(row) && !row.classList.contains(HIDDEN_CLASS);
}

function getPickableRows(): HTMLElement[] {
  return getRows().filter(isRowPickable);
}

function hasUnlockedUTub(): boolean {
  return getState().utubs.some((utub) => !utub.isLocked);
}

function addListener({
  target,
  type,
  handler,
  capture = false,
}: {
  target: EventTarget;
  type: string;
  handler: EventListener;
  capture?: boolean;
}): void {
  target.addEventListener(type, handler, capture);
  teardownListeners.push(() =>
    target.removeEventListener(type, handler, capture),
  );
}

function truncateUrlForAnnouncement(url: string): string {
  if (url.length <= URL_PREVIEW_CHARS) return url;
  const preview = url.slice(0, URL_PREVIEW_CHARS);
  let host = "";
  try {
    host = new URL(url).host;
  } catch {
    host = "";
  }
  const lead = host !== "" && !preview.includes(host) ? `${host}: ` : "";
  return `${lead}${preview}…`;
}

function writeAnnouncement(text: string): void {
  const region = byId(ANNOUNCE_ID);
  if (region !== null) region.textContent = text;
}

// ---------------------------------------------------------------- confirm

function confirmButton(): HTMLElement | null {
  return byId(CONFIRM_ID);
}

function confirmLabel(): HTMLElement | null {
  return (
    confirmButton()?.querySelector<HTMLElement>(`.${CONFIRM_LABEL_CLASS}`) ??
    null
  );
}

function isForeignFormOpen(): boolean {
  const openForm = getOpenForm();
  if (openForm !== null && openForm !== HOME_FORM.SHARE_TARGET_CHOOSE)
    return true;
  const createWrap = byId(CREATE_WRAP_ID);
  return createWrap !== null && !createWrap.classList.contains(HIDDEN_CLASS);
}

// One writer for Confirm's text and enabled state. A blocking foreign form wins
// over the pick; once it closes the state is re-derived from the pick (never from
// the helper's restored original, which may predate a pick made meanwhile).
function updateConfirm(): void {
  writeConfirm();
  syncPickedHint();
}

// "Press Enter again to add" is only true while Confirm is enabled.
function syncPickedHint(): void {
  const hintShown = byId(HINT_ID) !== null && !isConfirmDisabled();
  for (const row of getRows()) {
    const isPicked = pickedUTubID !== null && rowUTubID(row) === pickedUTubID;
    if (isPicked && hintShown) row.setAttribute("aria-describedby", HINT_ID);
    else row.removeAttribute("aria-describedby");
  }
}

function writeConfirm(): void {
  const confirm = confirmButton();
  if (confirm === null) return;
  const label = confirmLabel();
  if (label !== null) {
    const pickedRow = pickedUTubID === null ? null : findRow(pickedUTubID);
    const pickedName = pickedRow?.querySelector(".UTubName")?.textContent ?? "";
    label.textContent =
      pickedUTubID === null
        ? APP_CONFIG.strings.SHARE_TARGET_CONFIRM_PICK
        : `${APP_CONFIG.strings.SHARE_TARGET_CONFIRM_ADD_TO}${pickedName}`;
  }
  if (isForeignFormOpen()) {
    setDisabledReason({
      element: confirm,
      reason: APP_CONFIG.strings.SHARE_TARGET_CONFIRM_BLOCKED,
    });
    return;
  }
  setDisabledReason({ element: confirm, reason: null });
  if (pickedUTubID === null) confirm.setAttribute("aria-disabled", "true");
  else confirm.removeAttribute("aria-disabled");
}

function isConfirmDisabled(): boolean {
  return confirmButton()?.getAttribute("aria-disabled") === "true";
}

type ConfirmHandler = (args: {
  utubID: number;
  heldKey?: string | null;
}) => void;

/** Overrides what an enabled Confirm does (default: open the prefilled form). */
export function setShareConfirmHandler(handler: ConfirmHandler | null): void {
  confirmHandler = handler ?? confirmPick;
}

function activateConfirm({ heldKey }: { heldKey?: string | null }): void {
  if (!active || isConfirmDisabled() || pickedUTubID === null) return;
  log("confirm activated", { utubID: pickedUTubID });
  confirmHandler({ utubID: pickedUTubID, heldKey });
}

interface SharePayload {
  url: string;
  title: string;
}

let dropConfirmSubscription: (() => void) | null = null;

function focusFirstRowOrCreate(): JQuery {
  const firstRow = getRows().find(
    (candidate) => !candidate.classList.contains(HIDDEN_CLASS),
  );
  if (firstRow !== undefined) return $(firstRow);
  return $(`#${CREATE_BUTTON_ID}`);
}

function finishShare(): void {
  setState({ pendingShare: null });
}

// The UTub is open (selected, or already the active one): prefill, or report a
// target that turned out locked. The store flag is set before UTUB_SELECTED fires.
function openPrefilledForm({
  utubID,
  payload,
}: {
  utubID: number;
  payload: SharePayload;
}): void {
  if (getState().isCurrentUTubLocked) {
    const returnFocusTo = focusFirstRowOrCreate();
    // After clearURLOutcomeBanner (a UTUB_SELECTED listener) has run.
    setTimeout(() => {
      showURLOutcomeBanner({
        variant: "partial",
        message: APP_CONFIG.strings.SHARE_TARGET_LOCKED_NOTICE,
        returnFocusTo,
      });
    }, 0);
    finishShare();
    maybeShowNextTip();
    return;
  }
  createURLShowInputPrefilled({
    utubID,
    urlString: payload.url,
    urlTitle: payload.title,
  });
  finishShare();
}

function confirmPick({
  utubID,
  heldKey,
}: {
  utubID: number;
  heldKey?: string | null;
}): void {
  // Backstop: Confirm is already aria-disabled while another form is open.
  if (isForeignFormOpen()) return;
  const payload = getState().pendingShare;
  const pickedRow = findRow(utubID);
  if (payload === null || payload === undefined || pickedRow === null) return;

  exitShareChooser({ heldKey, confirming: true });

  if (getState().activeUTubID === utubID) {
    if (isMobile()) setMobileUIWhenUTubSelectedOrURLNavSelected();
    openPrefilledForm({ utubID, payload });
    return;
  }

  // selectUTub is a no-op on an already-active row (no UTUB_SELECTED would ever
  // fire), so the share would linger; end it instead of waiting.
  if (pickedRow.classList.contains(ACTIVE_CLASS)) {
    finishShare();
    maybeShowNextTip();
    return;
  }

  dropConfirmSubscription?.();
  const offSelected = on(AppEvents.UTUB_SELECTED, ({ utubID: selectedID }) => {
    dropConfirmSubscription?.();
    // The chooser released its form slot at exit, so the user may have opened
    // another form while the fetch ran: never prefill over it.
    if (selectedID !== utubID || isForeignFormOpen()) {
      finishShare();
      maybeShowNextTip();
      return;
    }
    openPrefilledForm({ utubID, payload });
  });
  const onPageHide = (): void => {
    dropConfirmSubscription?.();
    finishShare();
  };
  window.addEventListener("pagehide", onPageHide);
  dropConfirmSubscription = () => {
    offSelected();
    window.removeEventListener("pagehide", onPageHide);
    dropConfirmSubscription = null;
  };
  selectUTub(utubID, $(pickedRow));
}

let confirmHandler: ConfirmHandler = confirmPick;

// ------------------------------------------------------------------ rows

function decorateRow(row: HTMLElement): void {
  row.setAttribute("role", "radio");
  row.setAttribute(
    "aria-checked",
    rowUTubID(row) === pickedUTubID ? "true" : "false",
  );

  const name = row.querySelector<HTMLElement>(".UTubName");
  let left = childWithClass({ row, className: ROW_LEFT_CLASS });
  if (left === null && name !== null) {
    left = document.createElement("div");
    left.className = `${ROW_LEFT_CLASS} flex-row align-center`;
    const radio = document.createElement("span");
    radio.className = RADIO_CLASS;
    radio.setAttribute("aria-hidden", "true");
    left.append(radio);
    row.insertBefore(left, name);
    left.append(name);
  }

  const locked = isRowLocked(row);
  row.classList.toggle(LOCKED_CLASS, locked);
  const existingNote = childWithClass({ row, className: LOCKED_NOTE_CLASS });
  if (locked) {
    row.setAttribute("aria-disabled", "true");
    if (existingNote === null && left !== null) {
      const padlockLabel = row
        .querySelector(".utubLockedIcon")
        ?.getAttribute("aria-label");
      if (padlockLabel) {
        const note = document.createElement("span");
        note.className = LOCKED_NOTE_CLASS;
        note.setAttribute("aria-hidden", "true");
        note.textContent = padlockLabel;
        left.after(note);
      }
    }
  } else {
    row.removeAttribute("aria-disabled");
    existingNote?.remove();
  }
}

function undecorateRow(row: HTMLElement): void {
  row.removeAttribute("role");
  row.removeAttribute("aria-checked");
  row.removeAttribute("aria-disabled");
  row.removeAttribute("aria-describedby");
  row.classList.remove(PICKED_CLASS, LOCKED_CLASS);
  childWithClass({ row, className: LOCKED_NOTE_CLASS })?.remove();
  const left = childWithClass({ row, className: ROW_LEFT_CLASS });
  if (left !== null) {
    const name = left.querySelector(".UTubName");
    if (name !== null) left.before(name);
    left.remove();
  }
  row.setAttribute("tabindex", "0");
}

// Callers follow with updateConfirm(), which owns aria-describedby.
function syncPickToRows(): void {
  for (const row of getRows()) {
    const isPicked = pickedUTubID !== null && rowUTubID(row) === pickedUTubID;
    row.classList.toggle(PICKED_CLASS, isPicked);
    row.setAttribute("aria-checked", isPicked ? "true" : "false");
  }
}

// Exactly one tab stop, always on a pickable row: the picked one, else the first.
function updateRovingTabStop(): void {
  const pickable = getPickableRows();
  const picked =
    pickedUTubID === null
      ? undefined
      : pickable.find((row) => rowUTubID(row) === pickedUTubID);
  const stop = picked ?? pickable[0];
  for (const row of getRows()) {
    row.setAttribute("tabindex", row === stop ? "0" : "-1");
  }
}

function setPick({ utubID }: { utubID: number | null }): void {
  pickedUTubID = utubID;
  syncPickToRows();
  updateRovingTabStop();
  updateConfirm();
}

function focusRow(row: HTMLElement): void {
  row.setAttribute("tabindex", "0");
  row.focus();
}

// ----------------------------------------------------- state A / B / C

function updateNoUTubsState(): void {
  const prompt = byId(PROMPT_ID);
  const confirm = confirmButton();
  const noUTubs = byId(NO_UTUBS_ID);
  const noUnlocked = !hasUnlockedUTub();

  prompt?.classList.toggle(HIDDEN_CLASS, noUnlocked);
  confirm?.classList.toggle(HIDDEN_CLASS, noUnlocked);
  noUTubs?.classList.toggle(HIDDEN_CLASS, !noUnlocked);

  if (noUnlocked) {
    const message =
      getState().utubs.length === 0
        ? APP_CONFIG.strings.SHARE_TARGET_NO_UTUBS
        : APP_CONFIG.strings.SHARE_TARGET_ALL_LOCKED;
    if (noUTubs !== null) noUTubs.textContent = message;
    if (!inNoUTubsState) {
      writeAnnouncement(message);
      byId(CANCEL_ID)?.focus();
    }
  }
  inNoUTubsState = noUnlocked;
}

// Idempotent re-decoration after any rebuild or filter change.
function refresh(): void {
  if (!active) return;
  // The observers watch the attributes written here; pause them to avoid a loop.
  listObserver?.disconnect();
  const rows = getRows();
  rows.forEach(decorateRow);
  const pickedRow = pickedUTubID === null ? null : findRow(pickedUTubID);
  if (pickedRow === null || !isRowPickable(pickedRow)) pickedUTubID = null;
  syncPickToRows();
  updateRovingTabStop();
  updateNoUTubsState();
  updateConfirm();
  observeList();
}

function observeList(): void {
  const list = byId(LIST_ID);
  if (list === null || listObserver === null) return;
  listObserver.observe(list, {
    childList: true,
    subtree: true,
    attributes: true,
    attributeFilter: ["class"],
  });
}

// --------------------------------------------------------- keyboard / click

function onListKeydown(event: KeyboardEvent): void {
  if (!active) return;
  if (event.key === KEYS.ESCAPE) {
    event.preventDefault();
    cancelChooser({ trigger: "escape_key" });
    return;
  }
  const target = event.target;
  if (!(target instanceof HTMLElement)) return;
  const row = target.closest<HTMLElement>(ROW_SELECTOR);
  if (row === null) return;
  const pickable = getPickableRows();
  const rowID = rowUTubID(row);

  if (event.key === KEYS.ARROW_DOWN || event.key === KEYS.ARROW_UP) {
    event.preventDefault();
    const index = pickable.indexOf(row);
    const delta = event.key === KEYS.ARROW_DOWN ? 1 : -1;
    const nextIndex =
      index === -1
        ? delta === 1
          ? 0
          : pickable.length - 1
        : Math.min(Math.max(index + delta, 0), pickable.length - 1);
    const next = pickable[nextIndex];
    if (next === undefined) return;
    setPick({ utubID: rowUTubID(next) });
    focusRow(next);
    return;
  }

  if (event.key === KEYS.SPACE) {
    event.preventDefault();
    if (isRowPickable(row) && rowID !== pickedUTubID)
      setPick({ utubID: rowID });
    return;
  }

  if (event.key === KEYS.ENTER) {
    event.preventDefault();
    if (!isRowPickable(row)) return;
    if (rowID === pickedUTubID) activateConfirm({ heldKey: KEYS.ENTER });
    else setPick({ utubID: rowID });
  }
}

function onListClick(event: MouseEvent): void {
  if (!active) return;
  const target = event.target;
  if (!(target instanceof HTMLElement)) return;
  const row = target.closest<HTMLElement>(ROW_SELECTOR);
  if (row === null || !isRowPickable(row)) return;
  setPick({ utubID: rowUTubID(row) });
}

function onBannerKeydown(event: KeyboardEvent): void {
  if (!active || event.key !== KEYS.ESCAPE) return;
  event.preventDefault();
  cancelChooser({ trigger: "escape_key" });
}

function onCancelKeydown(event: KeyboardEvent): void {
  cancelKeydownKey = event.key;
}

function onCancelClick(event: MouseEvent): void {
  // Enter activates a native button on keydown (key still down, so hold the
  // choosing class until its keyup); Space activates on keyup (key already up).
  const heldKey =
    event.detail === 0 && cancelKeydownKey === KEYS.ENTER
      ? KEYS.ENTER
      : undefined;
  cancelKeydownKey = null;
  cancelChooser({ trigger: "cancel_button", heldKey });
}

function onConfirmKeydown(event: KeyboardEvent): void {
  confirmKeydownKey = event.key;
}

function onConfirmClick(event: MouseEvent): void {
  // Same as Cancel: Enter clicks on keydown, so hold the class until its keyup.
  const heldKey =
    event.detail === 0 && confirmKeydownKey === KEYS.ENTER
      ? KEYS.ENTER
      : undefined;
  confirmKeydownKey = null;
  activateConfirm({ heldKey });
}

// ------------------------------------------------------------- inert controls

function applyInertControls(): void {
  for (const id of INERT_CONTROL_IDS) {
    const element = byId(id);
    if (element === null) continue;
    setDisabledReason({
      element,
      reason: APP_CONFIG.strings.SHARE_TARGET_INERT_REASON,
    });
  }
}

function releaseInertControls(): void {
  for (const id of INERT_CONTROL_IDS) {
    const element = byId(id);
    if (element === null) continue;
    setDisabledReason({ element, reason: null });
  }
  // Re-derive the deck headers' ARIA from the live DOM: a deck-lock change made
  // while choosing (create-while-choosing selects a UTub) must survive.
  if (!isMobile()) refreshDeckHeaderDisclosure();
}

// ------------------------------------------------------------------- keyup hold

function releaseKeyupHold(): void {
  if (keyupHold === null) return;
  clearTimeout(keyupHold.timer);
  document.removeEventListener("keyup", keyupHold.onKeyup);
  window.removeEventListener("pagehide", releaseKeyupHold);
  keyupHold = null;
  document.body.classList.remove(SHARE_CHOOSING_CLASS);
}

// A keyboard exit keeps `body.shareChoosing` until the key's keyup, so the keyup
// cannot reach the newly focused row's own Enter handler and select a UTub.
function holdChoosingClassUntilKeyup({ key }: { key: string | null }): void {
  releaseKeyupHold();
  const onKeyup = (event: KeyboardEvent): void => {
    if (key === null || event.key === key) releaseKeyupHold();
  };
  const timer = setTimeout(releaseKeyupHold, KEYUP_HOLD_FALLBACK_MS);
  keyupHold = { key, timer, onKeyup };
  document.addEventListener("keyup", onKeyup);
  window.addEventListener("pagehide", releaseKeyupHold);
}

// ------------------------------------------------------------------------ exit

function focusAfterExit(): void {
  const firstVisible = getRows().find(
    (row) => !row.classList.contains(HIDDEN_CLASS),
  );
  (firstVisible ?? byId(CREATE_BUTTON_ID))?.focus();
}

/**
 * Shared exit routine (Cancel and Escape here; Step 7's confirm reuses it).
 * Unsubscribes, marks the chooser inactive, clears the open-form slot only when
 * the chooser still owns it, removes every trace of chooser mode and re-evaluates
 * the first-run tip. `heldKey` is set when a keyboard action triggered the exit:
 * the choosing class then survives until that key's keyup.
 */
export function exitShareChooser({
  heldKey,
  confirming = false,
}: {
  heldKey?: string | null;
  confirming?: boolean;
}): void {
  if (!active) return;
  active = false;
  teardownListeners.forEach((undo) => undo());
  teardownListeners = [];
  listObserver?.disconnect();
  listObserver = null;
  createWrapObserver?.disconnect();
  createWrapObserver = null;
  if (getOpenForm() === HOME_FORM.SHARE_TARGET_CHOOSE) clearOpenForm();

  getRows().forEach(undecorateRow);
  byId(LIST_ID)?.removeAttribute("role");
  byId(LIST_ID)?.removeAttribute("aria-label");
  byId(LIST_ID)?.removeAttribute("aria-describedby");
  byId(HINT_ID)?.remove();
  byId(BANNER_ID)?.classList.add(HIDDEN_CLASS);
  const confirm = confirmButton();
  if (confirm !== null) setDisabledReason({ element: confirm, reason: null });
  if (!trashWasHidden) byId(TRASH_WRAP_ID)?.classList.remove(HIDDEN_CLASS);
  releaseInertControls();
  writeAnnouncement("");

  pickedUTubID = null;
  inNoUTubsState = false;
  // Confirm keeps the payload for the prefill and neither refocuses a row nor
  // re-evaluates the tip (the add-URL form takes focus and is open).
  if (!confirming) setState({ pendingShare: null });

  if (heldKey !== undefined) holdChoosingClassUntilKeyup({ key: heldKey });
  else document.body.classList.remove(SHARE_CHOOSING_CLASS);

  if (confirming) return;
  focusAfterExit();
  maybeShowNextTip();
}

function cancelChooser({
  trigger,
  heldKey,
}: {
  trigger: CancelTrigger;
  heldKey?: string | null;
}): void {
  if (!active) return;
  emit({
    event: UI_EVENTS.UI_FORM_CANCEL,
    form: HOME_FORM.SHARE_TARGET_CHOOSE,
    trigger:
      trigger === "escape_key"
        ? FORM_CANCEL_TRIGGER.ESCAPE_KEY
        : FORM_CANCEL_TRIGGER.CANCEL_BUTTON,
  });
  exitShareChooser({
    heldKey: trigger === "escape_key" ? KEYS.ESCAPE : heldKey,
  });
}

// -------------------------------------------------------------------- activation

function createHint(): void {
  const banner = byId(BANNER_ID);
  if (banner === null) return;
  const hint = document.createElement("span");
  hint.id = HINT_ID;
  hint.className = "visually-hidden";
  hint.textContent = APP_CONFIG.strings.SHARE_TARGET_CONFIRM_HINT;
  banner.append(hint);
}

function initConfirmLabel(): void {
  const confirm = confirmButton();
  if (confirm === null) return;
  // A dedicated label span, so a disabled-reason lock glyph prepended to the
  // button is never wiped by a text write.
  confirm.textContent = "";
  const label = document.createElement("span");
  label.className = CONFIRM_LABEL_CLASS;
  confirm.append(label);
}

// mobile.ts's own breakpoint handler re-derives the deck headers (it may run
// after this listener), so re-assert on a later task, once it has finished.
function reapplyInertOnBreakpoint(): void {
  setTimeout(() => {
    if (active) applyInertControls();
  }, 0);
}

function activate({ url }: { url: string }): void {
  active = true;
  pickedUTubID = null;
  inNoUTubsState = false;
  document.body.classList.add(SHARE_CHOOSING_CLASS);

  byId(BANNER_ID)?.classList.remove(HIDDEN_CLASS);
  const list = byId(LIST_ID);
  list?.setAttribute("role", "radiogroup");
  list?.setAttribute(
    "aria-label",
    APP_CONFIG.strings.SHARE_TARGET_CONFIRM_PICK,
  );
  list?.setAttribute("aria-describedby", PROMPT_ID);
  const trash = byId(TRASH_WRAP_ID);
  trashWasHidden = trash?.classList.contains(HIDDEN_CLASS) ?? false;
  trash?.classList.add(HIDDEN_CLASS);

  createHint();
  initConfirmLabel();
  setOpenForm(HOME_FORM.SHARE_TARGET_CHOOSE);

  // Another form closing returns the slot to null: take it back while active.
  teardownListeners.push(
    on(AppEvents.FORM_MODE_CHANGED, () => {
      if (!active) return;
      if (getOpenForm() === null) setOpenForm(HOME_FORM.SHARE_TARGET_CHOOSE);
      else updateConfirm();
    }),
  );
  // A UTub created while choosing is selected by the create flow: it is the pick.
  teardownListeners.push(
    on(AppEvents.UTUB_SELECTED, ({ utubID }) => {
      if (!active) return;
      if (isMobile()) setMobileUIWhenUTubDeckSelected();
      const row = findRow(utubID);
      if (row !== null) {
        refresh();
        if (isRowPickable(row)) setPick({ utubID });
      }
    }),
  );
  // Lock state is read from the store: re-decorate when the UTub list changes.
  teardownListeners.push(
    subscribe((changedKeys) => {
      if (active && changedKeys.includes("utubs")) refresh();
    }),
  );
  if (typeof window.matchMedia === "function") {
    const query = window.matchMedia(`(max-width: ${TABLET_WIDTH}px)`);
    query.addEventListener("change", reapplyInertOnBreakpoint);
    teardownListeners.push(() =>
      query.removeEventListener("change", reapplyInertOnBreakpoint),
    );
  }

  if (list !== null) {
    addListener({
      target: list,
      type: "keydown",
      handler: onListKeydown as EventListener,
    });
    addListener({
      target: list,
      type: "click",
      handler: onListClick as EventListener,
    });
  }
  const banner = byId(BANNER_ID);
  if (banner !== null) {
    addListener({
      target: banner,
      type: "keydown",
      handler: onBannerKeydown as EventListener,
    });
  }
  const cancel = byId(CANCEL_ID);
  if (cancel !== null) {
    addListener({
      target: cancel,
      type: "keydown",
      handler: onCancelKeydown as EventListener,
    });
    addListener({
      target: cancel,
      type: "click",
      handler: onCancelClick as EventListener,
    });
  }
  const confirm = confirmButton();
  if (confirm !== null) {
    addListener({
      target: confirm,
      type: "keydown",
      handler: onConfirmKeydown as EventListener,
    });
    addListener({
      target: confirm,
      type: "click",
      handler: onConfirmClick as EventListener,
    });
  }

  applyInertControls();

  listObserver = new MutationObserver(refresh);
  const createWrap = byId(CREATE_WRAP_ID);
  if (createWrap !== null) {
    createWrapObserver = new MutationObserver(updateConfirm);
    createWrapObserver.observe(createWrap, {
      attributes: true,
      attributeFilter: ["class"],
    });
  }

  if (isMobile() && isUrlPanelShowing()) {
    setMobileUIWhenUTubNotSelectedOrUTubDeleted();
  }

  refresh();
  if (!inNoUTubsState) {
    writeAnnouncement(
      `${APP_CONFIG.strings.SHARE_TARGET_ANNOUNCE} ${truncateUrlForAnnouncement(url)}`,
    );
    const first = getPickableRows()[0];
    if (first !== undefined) first.focus();
  }
  log("chooser active", { rows: getRows().length });
}

function isUrlPanelShowing(): boolean {
  const left = byId("leftPanel");
  const center = byId("centerPanel");
  return (
    (left?.classList.contains(HIDDEN_CLASS) ?? false) ||
    (center?.classList.contains("visible-flex") ?? false)
  );
}

/** Starts chooser mode when the page carries a pending share; otherwise a no-op. */
export function initShareChooser(): void {
  const payload = getState().pendingShare;
  if (payload === null || payload === undefined) return;
  if (byId(BANNER_ID) === null) {
    log("pending share but no banner markup — chooser not started");
    return;
  }
  activate({ url: payload.url });
}

/** Test seam: forget module state between tests. */
export function _resetShareChooserForTests(): void {
  teardownListeners.forEach((undo) => undo());
  teardownListeners = [];
  listObserver?.disconnect();
  listObserver = null;
  createWrapObserver?.disconnect();
  createWrapObserver = null;
  releaseKeyupHold();
  active = false;
  cancelKeydownKey = null;
  pickedUTubID = null;
  inNoUTubsState = false;
  trashWasHidden = false;
  confirmHandler = confirmPick;
  confirmKeydownKey = null;
  dropConfirmSubscription?.();
}
