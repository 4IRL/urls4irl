/**
 * Admin webhooks screen controller.
 *
 * Wires each destination card (`#AdminWebhookCard-<name>`, rendered by
 * `admin_portal/webhooks/index.html`) to the three JSON routes: Save/Replace,
 * Send test and the `state` re-read. The webhook URL only ever travels from the
 * input to the replace POST: it is never stored, logged or written back into
 * the DOM, and the form has no method/action so it can never reach a query
 * string.
 *
 * Every request on a card goes through `startRequest`: a per-card in-flight
 * flag plus a request token, so a response that is no longer current is
 * ignored. `renderCard` is the single re-render path.
 */

import { APP_CONFIG, requireAdminRoute } from "../lib/config.js";
import { ajaxCall, is429Handled } from "../lib/ajax.js";
import { debug } from "../lib/debug.js";
import type { Schema } from "../types/api-helpers.d.ts";
import { AdminActionErrorCodes } from "../types/error-codes.js";

const log = debug("admin-webhooks");

// AJAX timeouts exceed the server worst cases (replace 15 s, test 20 s, list 5 s);
// ajaxCall's own 1000 ms default is never used here.
const REPLACE_TIMEOUT_MS = 20_000;
const TEST_TIMEOUT_MS = 30_000;
const STATE_TIMEOUT_MS = 10_000;
const DEAD_RECHECK_DELAY_MS = 2_000;

const ROOT_ID = "AdminWebhooks";
const BADGE_ID = "AdminNavWebhooksBadge";
const CARD_SELECTOR = "[data-destination]";
const GENERATED_META_SELECTOR =
  ".admin-webhook-note, .admin-webhook-has-url, .admin-webhook-last-changed";
const CHIP_CLASS_BY_STATE: Record<WebhookView["display_state"], string> = {
  not_set_up: "status-pending",
  active: "status-up",
  disabled: "status-down",
  unknown: "status-neutral",
};
const CHIP_STATE_CLASSES = Object.values(CHIP_CLASS_BY_STATE);
const NOTE_RECHECK = "recheck";
const NOTE_REFRESH_FAILED = "refresh-failed";
type NoteKind = typeof NOTE_RECHECK | typeof NOTE_REFRESH_FAILED;

type WebhookView = Schema<"WebhookDestinationView">;
type StateResponse = Schema<"WebhookStateResponse">;
type TestResponse = Schema<"WebhookTestResponse">;
type ResultKind = "success" | "error" | "neutral" | "";

interface FailureBody {
  message?: string;
  errorCode?: number;
  destination?: WebhookView | null;
}

interface WebhookCard {
  name: string;
  root: HTMLElement;
  form: HTMLFormElement;
  input: HTMLInputElement;
  saveBtn: HTMLButtonElement;
  testBtn: HTMLButtonElement;
  tryAgainBtn: HTMLButtonElement;
  reloadBtn: HTMLButtonElement;
  replaceAnywayBtn: HTMLButtonElement;
  result: HTMLElement;
  stale: HTMLElement;
  staleDetail: HTMLElement;
  chip: HTMLElement;
  chips: HTMLElement;
  hint: HTMLElement;
  label: HTMLElement;
  canReplace: boolean;
  canTest: boolean;
  unknown: boolean;
  staleOpen: boolean;
  inFlight: boolean;
  requestToken: number;
  recheckTimer: ReturnType<typeof setTimeout> | null;
}

const cards = new Map<string, WebhookCard>();

/** Bind every webhook card on the page. A no-op without `#AdminWebhooks`. */
export function initWebhooks(): void {
  cancelAllTimers();
  cards.clear();
  const rootEl = document.getElementById(ROOT_ID);
  if (rootEl === null) return;

  rootEl.querySelectorAll<HTMLElement>(CARD_SELECTOR).forEach((cardRoot) => {
    const card = buildCard(cardRoot);
    if (card === null) {
      log("card missing elements", cardRoot.dataset.destination);
      return;
    }
    cards.set(card.name, card);
    bindCard(card);
    applyControls(card);
  });
}

function cancelAllTimers(): void {
  cards.forEach((card) => {
    if (card.recheckTimer !== null) clearTimeout(card.recheckTimer);
    card.recheckTimer = null;
  });
}

function buildCard(root: HTMLElement): WebhookCard | null {
  const name = root.dataset.destination ?? "";
  const pick = <Elem extends HTMLElement>(selector: string): Elem | null =>
    root.querySelector<Elem>(selector);
  const form = pick<HTMLFormElement>("form.admin-webhook-form");
  const input = pick<HTMLInputElement>(".admin-webhook-url-input");
  const saveBtn = pick<HTMLButtonElement>(".admin-webhook-save");
  const testBtn = pick<HTMLButtonElement>(".admin-webhook-test");
  const tryAgainBtn = pick<HTMLButtonElement>(".admin-webhook-try-again");
  const reloadBtn = pick<HTMLButtonElement>(".admin-webhook-reload");
  const replaceAnywayBtn = pick<HTMLButtonElement>(
    ".admin-webhook-replace-anyway",
  );
  const result = pick<HTMLElement>(".admin-action-inline-result");
  const stale = pick<HTMLElement>(".admin-stale-warning");
  const staleDetail = pick<HTMLElement>(".admin-webhook-stale-detail");
  const chip = pick<HTMLElement>(".admin-webhook-chip");
  const chips = pick<HTMLElement>(".admin-webhook-chips");
  const hint = pick<HTMLElement>(".admin-webhook-hint");
  const label = pick<HTMLElement>(".admin-webhook-field label");
  if (
    name === "" ||
    form === null ||
    input === null ||
    saveBtn === null ||
    testBtn === null ||
    tryAgainBtn === null ||
    reloadBtn === null ||
    replaceAnywayBtn === null ||
    result === null ||
    stale === null ||
    staleDetail === null ||
    chip === null ||
    chips === null ||
    hint === null ||
    label === null
  ) {
    return null;
  }
  return {
    name,
    root,
    form,
    input,
    saveBtn,
    testBtn,
    tryAgainBtn,
    reloadBtn,
    replaceAnywayBtn,
    result,
    stale,
    staleDetail,
    chip,
    chips,
    hint,
    label,
    canReplace: !input.disabled,
    canTest: !testBtn.disabled,
    unknown: root.dataset.pending === "unknown",
    staleOpen: false,
    inFlight: false,
    requestToken: 0,
    recheckTimer: null,
  };
}

function bindCard(card: WebhookCard): void {
  card.form.addEventListener("submit", (event: Event) => {
    event.preventDefault();
    submitReplace({ card, overwrite: false });
  });
  card.replaceAnywayBtn.addEventListener("click", () =>
    submitReplace({ card, overwrite: true }),
  );
  card.testBtn.addEventListener("click", () => sendTest(card));
  card.reloadBtn.addEventListener("click", () => reloadCard(card));
  card.tryAgainBtn.addEventListener("click", () => tryAgain(card));
}

// ---------------------------------------------------------------------------
// Request bookkeeping
// ---------------------------------------------------------------------------

function cancelRecheck(card: WebhookCard): void {
  if (card.recheckTimer === null) return;
  clearTimeout(card.recheckTimer);
  card.recheckTimer = null;
  card.requestToken += 1;
}

/** Mark the card busy and return the token the settling request must match. */
function startRequest(card: WebhookCard): number {
  cancelRecheck(card);
  card.inFlight = true;
  card.requestToken += 1;
  applyControls(card);
  return card.requestToken;
}

function isCurrent({
  card,
  token,
}: {
  card: WebhookCard;
  token: number;
}): boolean {
  return token === card.requestToken;
}

/**
 * True when the global 429 handler already took the failure (checked first in
 * every `.fail`). The card still settles so its buttons are not left disabled.
 */
function isRateLimited({
  card,
  token,
  xhr,
}: {
  card: WebhookCard;
  token: number;
  xhr: JQuery.jqXHR;
}): boolean {
  if (!is429Handled(xhr)) return false;
  if (isCurrent({ card, token })) settle(card);
  return true;
}

function settle(card: WebhookCard): void {
  card.inFlight = false;
  applyControls(card);
}

/**
 * The one control-state rule. Save and Send test need their capability, a
 * closed stale warning and no request in flight; Replace anyway and Reload
 * only need no request in flight; the URL input stays enabled while busy so
 * typed text is never lost.
 */
function applyControls(card: WebhookCard): void {
  const idle = !card.inFlight;
  card.saveBtn.disabled = !(card.canReplace && !card.staleOpen && idle);
  card.testBtn.disabled = !(card.canTest && !card.staleOpen && idle);
  card.replaceAnywayBtn.disabled = !idle;
  card.reloadBtn.disabled = !idle;
  card.tryAgainBtn.hidden = !card.unknown;
  card.tryAgainBtn.disabled = !idle;
  card.input.disabled = !card.canReplace;

  const hintVisible = !card.hint.hidden;
  setDescribedBy({
    element: card.input,
    hintId: card.hint.id,
    on: hintVisible && !card.canReplace,
  });
  setDescribedBy({
    element: card.saveBtn,
    hintId: card.hint.id,
    on: hintVisible && !card.canReplace,
  });
  setDescribedBy({
    element: card.testBtn,
    hintId: card.hint.id,
    on: hintVisible && !card.canTest,
  });
}

function setDescribedBy({
  element,
  hintId,
  on,
}: {
  element: HTMLElement;
  hintId: string;
  on: boolean;
}): void {
  if (on) element.setAttribute("aria-describedby", hintId);
  else element.removeAttribute("aria-describedby");
}

function setStaleOpen({
  card,
  open,
}: {
  card: WebhookCard;
  open: boolean;
}): void {
  card.staleOpen = open;
  card.stale.hidden = !open;
  if (!open) card.staleDetail.textContent = "";
  applyControls(card);
}

// ---------------------------------------------------------------------------
// Result region
// ---------------------------------------------------------------------------

function setResult({
  card,
  text,
  kind,
}: {
  card: WebhookCard;
  text: string;
  kind: ResultKind;
}): void {
  card.result.className = `admin-action-inline-result${
    kind === "" ? "" : ` is-${kind}`
  }`;
  card.result.textContent = text;
}

function appendResultNote({
  card,
  text,
  noteKind,
}: {
  card: WebhookCard;
  text: string;
  noteKind: NoteKind;
}): void {
  const note = document.createElement("span");
  note.className = "admin-webhook-result-note";
  note.dataset.note = noteKind;
  note.textContent = text;
  card.result.append(note);
}

function removeResultNote({
  card,
  noteKind,
}: {
  card: WebhookCard;
  noteKind: NoteKind;
}): void {
  card.result
    .querySelectorAll(`[data-note="${noteKind}"]`)
    .forEach((note) => note.remove());
}

/**
 * Focus rule shared by Save, Send test, Replace anyway, Reload and Try again:
 * write the in-progress text and move focus to the result region first, then
 * mark the card busy (which disables the focused-from button).
 */
function beginRequest({
  card,
  progressText,
}: {
  card: WebhookCard;
  progressText: string;
}): number {
  setResult({ card, text: progressText, kind: "neutral" });
  card.result.focus();
  return startRequest(card);
}

function showHubDown(card: WebhookCard): void {
  setResult({
    card,
    text: APP_CONFIG.strings.WEBHOOK_HUB_DOWN_RESULT,
    kind: "error",
  });
  card.result.focus();
}

// ---------------------------------------------------------------------------
// Rendering
// ---------------------------------------------------------------------------

function fillTemplate({
  template,
  values,
}: {
  template: string;
  values: Record<string, string>;
}): string {
  return Object.entries(values).reduce(
    (text, [key, value]) => text.replace(`{${key}}`, value),
    template,
  );
}

function formatChangeTime(raw: string): string | null {
  // A timestamp without an offset is UTC (the server reads it the same way).
  const hasOffset = /(Z|[+-]\d{2}:?\d{2})$/.test(raw);
  const parsed = new Date(hasOffset ? raw : `${raw}Z`);
  if (Number.isNaN(parsed.getTime())) return null;
  return `${parsed.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

function lastChangedText(view: WebhookView): string | null {
  if (!view.last_changed_by || !view.last_changed_at) return null;
  const display = formatChangeTime(view.last_changed_at);
  if (display === null) return null;
  return fillTemplate({
    template: APP_CONFIG.strings.WEBHOOK_LAST_CHANGED,
    values: { by: view.last_changed_by, at: display },
  });
}

function submitLabel(view: WebhookView): string {
  const strings = APP_CONFIG.strings;
  const disabled = view.display_state === "disabled";
  if (
    view.display_state === "not_set_up" ||
    (disabled && view.pending && !view.locked)
  ) {
    return disabled
      ? strings.WEBHOOK_SAVE_AND_ENABLE_LABEL
      : strings.WEBHOOK_SAVE_LABEL;
  }
  if (disabled && !view.locked) return strings.WEBHOOK_REPLACE_AND_ENABLE_LABEL;
  if (view.display_state === "unknown" && view.pending) {
    return strings.WEBHOOK_SAVE_LABEL;
  }
  return strings.WEBHOOK_REPLACE_LABEL;
}

function noteText(view: WebhookView): string {
  const strings = APP_CONFIG.strings;
  if (view.display_state === "not_set_up") {
    return `${strings.WEBHOOK_NOT_SET_UP_NOTE} ${strings.WEBHOOK_UNDELIVERED_NOTE}`;
  }
  if (view.display_state !== "disabled") return "";
  if (view.locked) return strings.WEBHOOK_LOCKED_NOTE;
  if (view.pending) {
    return `${strings.WEBHOOK_DISABLED_PENDING_NOTE} ${strings.WEBHOOK_UNDELIVERED_NOTE}`;
  }
  const reason = view.disabled_reason
    ? ` ${fillTemplate({
        template: strings.WEBHOOK_DISABLED_REASON,
        values: { reason: view.disabled_reason },
      })}`
    : "";
  return `${strings.WEBHOOK_DISABLED_NOTE}${reason}`;
}

function chipLabel(state: WebhookView["display_state"]): string {
  const strings = APP_CONFIG.strings;
  const labels: Record<WebhookView["display_state"], string> = {
    not_set_up: strings.WEBHOOK_STATE_NOT_SET_UP,
    active: strings.WEBHOOK_STATE_ACTIVE,
    disabled: strings.WEBHOOK_STATE_DISABLED,
    unknown: strings.WEBHOOK_STATE_UNKNOWN,
  };
  return labels[state];
}

function chipClass(state: WebhookView["display_state"]): string {
  return CHIP_CLASS_BY_STATE[state];
}

function metaParagraph({
  className,
  text,
}: {
  className: string;
  text: string;
}): HTMLParagraphElement {
  const paragraph = document.createElement("p");
  paragraph.className = className;
  paragraph.textContent = text;
  return paragraph;
}

function setChip({
  card,
  state,
  locked,
}: {
  card: WebhookCard;
  state: WebhookView["display_state"];
  locked: boolean;
}): void {
  card.chip.classList.remove(...CHIP_STATE_CLASSES);
  card.chip.classList.add(chipClass(state));
  card.chip.textContent = chipLabel(state);
  card.chips.querySelectorAll(".admin-locked-badge").forEach((el) => {
    el.remove();
  });
  if (!locked) return;
  const badge = document.createElement("span");
  badge.className = "admin-locked-badge";
  badge.textContent = APP_CONFIG.strings.WEBHOOK_LOCKED_BADGE;
  card.chips.append(badge);
}

function setInputLabel({
  card,
  view,
}: {
  card: WebhookCard;
  view: WebhookView;
}): void {
  card.label.textContent = view.pending
    ? APP_CONFIG.strings.WEBHOOK_URL_LABEL_NEW
    : APP_CONFIG.strings.WEBHOOK_URL_LABEL_REPLACE;
}

function setHint({ card, text }: { card: WebhookCard; text: string }): void {
  card.hint.textContent = text;
  card.hint.hidden = text === "";
}

function setLastChanged({
  card,
  view,
}: {
  card: WebhookCard;
  view: WebhookView | null;
}): void {
  const text = view === null ? null : lastChangedText(view);
  card.root.dataset.lastChangedAt =
    view !== null && view.last_changed_at && view.last_changed_by
      ? view.last_changed_at
      : "";
  if (text !== null) {
    card.form.before(
      metaParagraph({
        className: "admin-webhook-meta admin-webhook-last-changed",
        text,
      }),
    );
  }
}

/**
 * The single re-render. Rewrites every state-dependent element from the view
 * and closes the stale warning; it never replaces the URL input, the result
 * region or the stale container, never clears a typed value and never moves
 * focus.
 */
function renderCard(view: WebhookView): void {
  const card = cards.get(view.name);
  if (card === undefined) return;
  if (view.display_state === "unknown") {
    renderUnknown({ card, view });
    return;
  }
  const strings = APP_CONFIG.strings;
  setStaleOpen({ card, open: false });
  card.root.querySelectorAll(GENERATED_META_SELECTOR).forEach((el) => {
    el.remove();
  });

  card.root.dataset.displayState = view.display_state;
  card.root.dataset.pending = view.pending ? "true" : "false";
  setChip({
    card,
    state: view.display_state,
    locked: view.locked,
  });
  const note = noteText(view);
  if (note !== "") {
    card.form.before(
      metaParagraph({ className: "admin-webhook-note", text: note }),
    );
  }
  if (!view.pending) {
    card.form.before(
      metaParagraph({
        className: "admin-webhook-meta admin-webhook-has-url",
        text: strings.WEBHOOK_HAS_URL_LABEL,
      }),
    );
  }
  setLastChanged({ card, view });

  setInputLabel({ card, view });
  card.saveBtn.textContent = submitLabel(view);
  if (view.locked) setHint({ card, text: strings.WEBHOOK_LOCKED_HINT });
  else if (!view.can_test) setHint({ card, text: strings.WEBHOOK_TEST_HINT });
  else setHint({ card, text: "" });

  card.canReplace = view.can_replace;
  card.canTest = view.can_test;
  card.unknown = false;
  applyControls(card);
  syncNavBadge();
}

/**
 * The one client render for a card whose state could not be read. `view` is
 * the unknown view the server derived, or `null` when the read itself failed.
 */
function renderUnknown({
  card,
  view,
}: {
  card: WebhookCard;
  view: WebhookView | null;
}): void {
  setStaleOpen({ card, open: false });
  card.root.querySelectorAll(GENERATED_META_SELECTOR).forEach((el) => {
    el.remove();
  });
  card.root.dataset.displayState = "unknown";
  card.root.dataset.pending = "unknown";
  setChip({ card, state: "unknown", locked: false });
  setLastChanged({ card, view });
  if (view !== null) {
    setInputLabel({ card, view });
    card.saveBtn.textContent = submitLabel(view);
  }
  setHint({ card, text: APP_CONFIG.strings.WEBHOOK_UNKNOWN_HINT });
  card.canReplace = false;
  card.canTest = false;
  card.unknown = true;
  applyControls(card);
  syncNavBadge();
}

/**
 * Keep the nav badge equal to the number of not-set-up cards. An unknown card
 * makes the count unknown, so the badge goes. The badge is never created here:
 * the page can only move cards out of not-set-up.
 */
function syncNavBadge(): void {
  const badge = document.getElementById(BADGE_ID);
  if (badge === null) return;
  const allCards = Array.from(cards.values());
  const anyUnknown = allCards.some(
    (card) => card.root.dataset.pending === "unknown",
  );
  const pending = allCards.filter(
    (card) => card.root.dataset.pending === "true",
  ).length;
  if (anyUnknown || pending === 0) {
    badge.remove();
    return;
  }
  const visible = badge.querySelector('[aria-hidden="true"]');
  const hidden = badge.querySelector(".visually-hidden");
  if (visible !== null) visible.textContent = String(pending);
  if (hidden !== null) {
    hidden.textContent = fillTemplate({
      template: APP_CONFIG.strings.WEBHOOK_BADGE_HIDDEN_TEXT,
      values: { count: String(pending) },
    });
  }
}

// ---------------------------------------------------------------------------
// Requests
// ---------------------------------------------------------------------------

function fetchState(card: WebhookCard): JQuery.jqXHR {
  const base = requireAdminRoute("adminWebhookState");
  return ajaxCall(
    "get",
    `${base}?destination=${encodeURIComponent(card.name)}`,
    null,
    STATE_TIMEOUT_MS,
  );
}

function failureBody(xhr: JQuery.jqXHR): FailureBody {
  return (xhr.responseJSON as FailureBody | undefined) ?? {};
}

function isHubDown({
  xhr,
  body,
}: {
  xhr: JQuery.jqXHR;
  body: FailureBody;
}): boolean {
  return (
    xhr.status === 0 ||
    body.errorCode === AdminActionErrorCodes.WEBHOOK_HUB_UNAVAILABLE
  );
}

/**
 * Re-read the card after an outcome that may have changed it (dead test, test
 * 409, lock). The result message stays; a failed read keeps it, appends the
 * refresh-failed note and renders the card unknown. When `recheck` is set and
 * the card still reads `active`, the dead message gets a short note and one
 * more read is scheduled.
 */
function refreshCard({
  card,
  recheck,
}: {
  card: WebhookCard;
  recheck: boolean;
}): void {
  const token = startRequest(card);
  fetchState(card)
    .done((response: StateResponse) => {
      if (!isCurrent({ card, token })) return;
      settle(card);
      renderCard(response.destination);
      if (recheck && response.destination.display_state === "active") {
        appendResultNote({
          card,
          text: APP_CONFIG.strings.WEBHOOK_DEAD_RECHECK_NOTE,
          noteKind: NOTE_RECHECK,
        });
        scheduleRecheck(card);
      }
    })
    .fail((xhr: JQuery.jqXHR) => {
      if (isRateLimited({ card, token, xhr })) return;
      if (!isCurrent({ card, token })) return;
      settle(card);
      refreshFailed(card);
    });
}

function refreshFailed(card: WebhookCard): void {
  removeResultNote({ card, noteKind: NOTE_RECHECK });
  appendResultNote({
    card,
    text: APP_CONFIG.strings.WEBHOOK_REFRESH_FAILED,
    noteKind: NOTE_REFRESH_FAILED,
  });
  renderUnknown({ card, view: null });
}

function scheduleRecheck(card: WebhookCard): void {
  card.recheckTimer = setTimeout(() => {
    card.recheckTimer = null;
    if (card.inFlight) return;
    const token = startRequest(card);
    fetchState(card)
      .done((response: StateResponse) => {
        if (!isCurrent({ card, token })) return;
        settle(card);
        removeResultNote({ card, noteKind: NOTE_RECHECK });
        renderCard(response.destination);
      })
      .fail((xhr: JQuery.jqXHR) => {
        if (isRateLimited({ card, token, xhr })) return;
        if (!isCurrent({ card, token })) return;
        settle(card);
        refreshFailed(card);
      });
  }, DEAD_RECHECK_DELAY_MS);
}

function submitReplace({
  card,
  overwrite,
}: {
  card: WebhookCard;
  overwrite: boolean;
}): void {
  if (card.inFlight || !card.canReplace) return;
  if (card.staleOpen && !overwrite) return;

  const webhookUrl = card.input.value.trim();
  if (webhookUrl === "") {
    setResult({
      card,
      text: APP_CONFIG.strings.WEBHOOK_EMPTY_INPUT,
      kind: "error",
    });
    card.result.focus();
    return;
  }

  const token = beginRequest({
    card,
    progressText: APP_CONFIG.strings.WEBHOOK_SAVING,
  });
  ajaxCall(
    "post",
    requireAdminRoute("adminWebhookReplace"),
    {
      destination: card.name,
      webhook_url: webhookUrl,
      expected_last_changed_at: card.root.dataset.lastChangedAt ?? "",
      overwrite,
    },
    REPLACE_TIMEOUT_MS,
  )
    .done((response: StateResponse) => {
      if (!isCurrent({ card, token })) return;
      settle(card);
      renderCard(response.destination);
      card.input.value = "";
      setResult({
        card,
        text:
          response.message ?? APP_CONFIG.strings.ADMIN_ACTION_SUCCESS_DEFAULT,
        kind: "success",
      });
      card.result.focus();
      log("replace ok", card.name);
    })
    .fail((xhr: JQuery.jqXHR) => {
      if (isRateLimited({ card, token, xhr })) return;
      if (!isCurrent({ card, token })) return;
      settle(card);
      handleReplaceFailure({ card, xhr });
    });
}

function handleReplaceFailure({
  card,
  xhr,
}: {
  card: WebhookCard;
  xhr: JQuery.jqXHR;
}): void {
  const body = failureBody(xhr);
  log("replace failed", card.name, xhr.status, body.errorCode);

  if (isHubDown({ xhr, body })) {
    showHubDown(card);
    return;
  }
  if (
    body.errorCode === AdminActionErrorCodes.WEBHOOK_CHANGED_SINCE_LOAD &&
    body.destination
  ) {
    setResult({ card, text: "", kind: "" });
    renderCard(body.destination);
    openStaleWarning({ card, view: body.destination });
    return;
  }
  if (body.errorCode === AdminActionErrorCodes.WEBHOOK_CHANGED_SINCE_LOAD) {
    // No fresh view in the body: keep the typed URL and re-read the card.
    setResult({
      card,
      text: body.message ?? APP_CONFIG.strings.ADMIN_ACTION_GENERIC_ERROR,
      kind: "error",
    });
    card.result.focus();
    refreshCard({ card, recheck: false });
    return;
  }
  if (body.errorCode === AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED) {
    showLocked(card);
    if (body.destination) renderCard(body.destination);
    else refreshCard({ card, recheck: false });
    return;
  }
  // Generic failure (502, validation, SSRF): keep the typed URL so the admin can fix and retry.
  setResult({
    card,
    text: body.message ?? APP_CONFIG.strings.ADMIN_ACTION_GENERIC_ERROR,
    kind: "error",
  });
  card.result.focus();
}

function showLocked(card: WebhookCard): void {
  setResult({
    card,
    text: APP_CONFIG.strings.WEBHOOK_LOCKED_RESULT,
    kind: "error",
  });
  card.result.focus();
}

function openStaleWarning({
  card,
  view,
}: {
  card: WebhookCard;
  view: WebhookView;
}): void {
  card.staleDetail.textContent = lastChangedText(view) ?? "";
  setStaleOpen({ card, open: true });
  card.stale.focus();
}

function sendTest(card: WebhookCard): void {
  if (card.inFlight || !card.canTest || card.staleOpen) return;
  const token = beginRequest({
    card,
    progressText: APP_CONFIG.strings.WEBHOOK_SENDING_TEST,
  });
  ajaxCall(
    "post",
    requireAdminRoute("adminWebhookTest"),
    { destination: card.name },
    TEST_TIMEOUT_MS,
  )
    .done((response: TestResponse) => {
      if (!isCurrent({ card, token })) return;
      const kinds: Record<TestResponse["outcome"], ResultKind> = {
        delivered: "success",
        queued: "neutral",
        dead: "error",
        none: "error",
      };
      setResult({
        card,
        text: response.message,
        kind: kinds[response.outcome],
      });
      card.result.focus();
      log("test outcome", card.name, response.outcome);
      if (response.outcome === "dead") {
        refreshCard({ card, recheck: true });
        return;
      }
      settle(card);
    })
    .fail((xhr: JQuery.jqXHR) => {
      if (isRateLimited({ card, token, xhr })) return;
      if (!isCurrent({ card, token })) return;
      handleTestFailure({ card, xhr });
    });
}

function handleTestFailure({
  card,
  xhr,
}: {
  card: WebhookCard;
  xhr: JQuery.jqXHR;
}): void {
  const body = failureBody(xhr);
  log("test failed", card.name, xhr.status, body.errorCode);

  if (isHubDown({ xhr, body })) {
    settle(card);
    showHubDown(card);
    return;
  }
  if (body.errorCode === AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED) {
    showLocked(card);
    refreshCard({ card, recheck: false });
    return;
  }
  setResult({
    card,
    text: body.message ?? APP_CONFIG.strings.ADMIN_ACTION_GENERIC_ERROR,
    kind: "error",
  });
  card.result.focus();
  const staleAfter =
    body.errorCode === AdminActionErrorCodes.WEBHOOK_DISABLED ||
    body.errorCode === AdminActionErrorCodes.WEBHOOK_NOT_SET_UP;
  if (staleAfter) {
    refreshCard({ card, recheck: false });
    return;
  }
  settle(card);
}

function reloadCard(card: WebhookCard): void {
  if (card.inFlight) return;
  const token = beginRequest({
    card,
    progressText: APP_CONFIG.strings.WEBHOOK_CHECKING,
  });
  fetchState(card)
    .done((response: StateResponse) => {
      if (!isCurrent({ card, token })) return;
      settle(card);
      card.input.value = "";
      setResult({ card, text: "", kind: "" });
      renderCard(response.destination);
      if (card.input.disabled) card.result.focus();
      else card.input.focus();
    })
    .fail((xhr: JQuery.jqXHR) => {
      if (isRateLimited({ card, token, xhr })) return;
      if (!isCurrent({ card, token })) return;
      settle(card);
      showHubDown(card);
    });
}

function tryAgain(card: WebhookCard): void {
  if (card.inFlight) return;
  const token = beginRequest({
    card,
    progressText: APP_CONFIG.strings.WEBHOOK_CHECKING,
  });
  fetchState(card)
    .done((response: StateResponse) => {
      if (!isCurrent({ card, token })) return;
      settle(card);
      setResult({ card, text: "", kind: "" });
      renderCard(response.destination);
      card.result.focus();
    })
    .fail((xhr: JQuery.jqXHR) => {
      if (isRateLimited({ card, token, xhr })) return;
      if (!isCurrent({ card, token })) return;
      settle(card);
      showHubDown(card);
    });
}
