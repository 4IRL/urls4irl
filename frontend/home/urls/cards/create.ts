import type { Schema, SuccessResponse } from "../../../types/api-helpers.d.ts";
import type { UtubUrlItem } from "../../../types/url.js";

import { $, getInputValue } from "../../../lib/globals.js";
import { APP_CONFIG } from "../../../lib/config.js";
import { KEYS, SHOW_LOADING_ICON_AFTER_MS } from "../../../lib/constants.js";
import { ajaxCall, is429Handled } from "../../../lib/ajax.js";
import { emit } from "../../../lib/metrics-client.js";
import { clearOpenForm, setOpenForm } from "../../../lib/modal-tracking.js";
import { UI_EVENTS } from "../../../types/metrics-events.js";
import {
  getForbiddenErrorCode,
  getRefusalOwnedMessage,
  handleTaggingRefusal,
  showPolicyBanner,
} from "../../tags/policy-banner.js";
import { URLErrorCodes } from "../../../types/error-codes.js";
import { getState, subscribe } from "../../../store/app-store.js";
import { canTag } from "../../utubs/policy.js";
import { isEmptyString } from "./utils.js";
import { isAcceptableURL } from "../validation.js";
import {
  getSchemeSelector,
  mountSchemeSelector,
  type SchemeSelectorHandle,
} from "../scheme/scheme-selector.js";
import { isSchemeSelectorHidden } from "../scheme/scheme-default.js";
import { handleSchemePrefixInput } from "../scheme/scheme-prefix-handler.js";
import { getNumOfURLs } from "../utils.js";
import {
  newURLInputRemoveEventListeners,
  newURLInputAddEventListeners,
} from "./cards.js";
import { insertURLCardIntoDeck } from "./card-deck.js";
import { refreshMultiSelectToggleVisibility } from "../bulk-actions/bulk-mode.js";
import {
  ComboboxMode,
  createTagComboboxBlock,
  STAGED_GET_KEY,
  STAGED_RESET_KEY,
} from "../tags/combobox.js";
import {
  TrimMode,
  createParamTrimBlock,
  expandParamTrimBlock,
  readTrimSubmit,
  resetParamTrim,
  syncParamTrim,
  type TrimSubmission,
} from "../trim/param-trim-block.js";
import { checkForStaleDataOn409 } from "./conflict-handler.js";
import {
  clearURLOutcomeBanner,
  showReviveBanner,
  showTrimSavedBanner,
} from "../outcome-banner.js";
import { isATagSelected } from "../../tags/utils.js";
import { temporarilyHideSearchForEdit, showURLSearchIcon } from "../search.js";
import { showURLsEmptyState, hideURLsEmptyState } from "../empty-state.js";
import {
  FORM_CANCEL_TRIGGER,
  FORM_SUBMIT_TRIGGER,
  HOME_FORM,
  URL_PARAMS_TRIMMED_FORM,
  VALIDATION_FORM,
} from "../../../types/metrics-dim-values.js";
import { debug } from "../../../lib/debug.js";
import { refreshTrashCount } from "../../trash/count.js";

const log = debug("urls:cards");

type CreateUrlRequest = Schema<"CreateURLRequest">;
type CreateUrlResponse = SuccessResponse<"createUrl">;
type CreateUrlError = Schema<"ErrorResponse_URLErrorCodes">;

const CREATE_URL_FIELD_NAMES = ["urlString", "urlTitle"] as const;

type CreateUrlFieldName = (typeof CREATE_URL_FIELD_NAMES)[number];

const TRIM_INPUT_EVENT = "input.createURLTrim";
const SCHEME_PREFIX_EVENT = "input.urlSchemePrefix";

function isCreateUrlFieldName(key: string): key is CreateUrlFieldName {
  return (CREATE_URL_FIELD_NAMES as readonly string[]).includes(key);
}

export function bindCreateURLFocusEventListeners(
  inputElem: JQuery,
  createURLInput: JQuery,
  createURLTitleInput: JQuery,
  utubID: number,
): void {
  $(inputElem).on("keydown.createURL", function (event: JQuery.TriggeredEvent) {
    if ((event.originalEvent as KeyboardEvent).repeat) return;
    switch (event.key) {
      case KEYS.ENTER:
        // Handle enter key pressed
        emit({
          event: UI_EVENTS.UI_FORM_SUBMIT,
          form: HOME_FORM.URL_CREATE,
          trigger: FORM_SUBMIT_TRIGGER.ENTER_KEY,
        });
        clearOpenForm();
        createURL({ createURLTitleInput, createURLInput, utubID });
        break;
      case KEYS.ESCAPE:
        // Handle escape key pressed
        cancelCreateURLViaEscape();
        break;
      default:
      /* no-op */
    }
  });
}

// Closes the create-URL form and emits the cancel metric.
function cancelCreateURLViaEscape(): void {
  emit({
    event: UI_EVENTS.UI_FORM_CANCEL,
    form: HOME_FORM.URL_CREATE,
    trigger: FORM_CANCEL_TRIGGER.ESCAPE_KEY,
  });
  clearOpenForm();
  createURLHideInput();
}

export function unbindCreateURLFocusEventListeners(inputElem: JQuery): void {
  $(inputElem).off(".createURL");
}

// Clear new URL Form
export function resetNewURLForm(): void {
  $("#urlTitleCreate").val("");
  $("#urlStringCreate").val("");
  $("#createURLWrap").hideClass();
  newURLInputRemoveEventListeners();
  resetCreateSchemeSelector();
  resetCreateURLParamTrim();
  resetCreateURLTagCombobox();
  clearURLOutcomeBanner();
  $("#urlBtnCreate").showClassNormal();
  // Restore the multi-select toggle (guarded on the UTub still having URLs).
  refreshMultiSelectToggleVisibility();
}

function getCreateSchemeSelector(): SchemeSelectorHandle | null {
  return getSchemeSelector({
    container: $("#urlStringCreate").closest(".text-input-container"),
  });
}

// Empty when no selector is mounted, so the typed text is submitted as is.
function currentCreateScheme(): string {
  return getCreateSchemeSelector()?.getScheme() ?? "";
}

function resetCreateSchemeSelector(): void {
  $("#urlStringCreate").off(SCHEME_PREFIX_EVENT);
  getCreateSchemeSelector()?.destroy();
}

// Mounts the scheme selector on the URL input's container. A page without that
// container (older markup) degrades to the plain text input.
function mountCreateSchemeSelector(): void {
  const urlInput = $("#urlStringCreate");
  const inputContainer = urlInput.closest(".text-input-container");
  if (inputContainer.length === 0) return;
  mountSchemeSelector({
    inputContainer,
    urlInput,
    idPrefix: "create",
    hidden: isSchemeSelectorHidden(),
    onChange: () => {
      clearCreateURLStringError();
      urlInput.trigger(TRIM_INPUT_EVENT);
    },
    onEscapeWhenClosed: cancelCreateURLViaEscape,
  });
  // Bound before the trim handler so the trim block reads the stripped text.
  urlInput.offAndOnExact(SCHEME_PREFIX_EVENT, handleCreateURLInput);
}

// Runs on every URL input (see handleSchemePrefixInput).
function handleCreateURLInput(): void {
  const selector = getCreateSchemeSelector();
  if (!selector) return;
  handleSchemePrefixInput({
    input: $("#urlStringCreate"),
    selector,
    onChange: clearCreateURLStringError,
  });
}

// Cancels any pending debounced re-parse (via the block's reset callback) and
// removes the mounted trim block. The block is destroyed and rebuilt on every
// open, so it always starts hidden and collapsed; no collapse reset is needed.
function resetCreateURLParamTrim(): void {
  const trimWrap = $("#createURLWrap").find(".urlParamTrimWrap");
  resetParamTrim({ trimWrap });
  trimWrap.remove();
  $("#urlStringCreate").off(TRIM_INPUT_EVENT);
}

// Clears the staged-tags backing state (via the combobox's exposed reset
// callback) and removes the mounted block from the create form.
function resetCreateURLTagCombobox(): void {
  const comboboxWrap = $("#createURLWrap").find(".urlTagComboboxWrap");
  (comboboxWrap.data(STAGED_RESET_KEY) as (() => void) | undefined)?.();
  comboboxWrap.remove();
}
// Displays new URL input prompt
export function createURLHideInput(): void {
  resetNewURLForm();
  if (!getNumOfURLs()) {
    showURLsEmptyState();
  } else {
    showURLSearchIcon();
  }
}

// Hides new URL input prompt
export function createURLShowInput(utubID: number): void {
  emit({ event: UI_EVENTS.UI_URL_CREATE_OPEN });
  setOpenForm(HOME_FORM.URL_CREATE);
  if (!getNumOfURLs()) {
    hideURLsEmptyState();
  }
  const createURLInputForm = $("#createURLWrap");
  createURLInputForm.showClassFlex();
  newURLInputAddEventListeners(createURLInputForm, utubID);
  // The selector moves the URL input into its row, which drops the input's
  // focus, so it mounts before the title input takes the initial focus below.
  mountCreateSchemeSelector();
  // Param trim mounts first so tab order is title, URL, params, tags, Add URL.
  mountCreateURLParamTrim();
  mountCreateURLTagCombobox(utubID);
  // Keep initial focus on the URL Title input — the combobox must NOT steal focus
  // on form-open (it is a staging-only sub-control of the create form).
  $("#urlTitleCreate").trigger("focus");
  $("#urlBtnCreate").hideClass();
  $("#urlBtnMultiSelect").hideClass();
  temporarilyHideSearchForEdit();
}

// Opens the add-URL form with a shared link and title filled in. A locked UTub
// is a silent no-op (the share chooser already refuses locked targets).
export function createURLShowInputPrefilled({
  utubID,
  urlString,
  urlTitle,
}: {
  utubID: number;
  urlString: string;
  urlTitle: string;
}): void {
  if (getState().isCurrentUTubLocked) return;
  createURLShowInput(utubID);
  const urlInput = $("#urlStringCreate");
  const titleInput = $("#urlTitleCreate");
  urlInput.val(urlString).trigger("input");
  titleInput.val(urlTitle).trigger("input");
  titleInput.trigger("focus");
}

// Mounts the opt-in query-parameter trim block between the URL input and the
// tag combobox. Removes any stale block first so re-opening the form does not
// stack duplicates. Never focuses the block: it appears mid-typing and must not
// steal focus from the URL input.
function mountCreateURLParamTrim(): void {
  const createURLInputForm = $("#createURLWrap");
  createURLInputForm.find(".urlParamTrimWrap").remove();
  const trimWrap = createParamTrimBlock({
    mode: TrimMode.CREATE,
    urlCard: null,
  });
  $("#urlSubmitBtnCreate").closest(".flex-row").before(trimWrap);

  // The block owns the debounce, so this handler is a direct call. It uses its
  // own namespace rather than `.createURL`: the URL input's blur handler runs
  // `.off(".createURL")` on that element, which would drop this listener the
  // first time focus moved to a chip. resetCreateURLParamTrim removes it.
  $("#urlStringCreate")
    .off(TRIM_INPUT_EVENT)
    .on(TRIM_INPUT_EVENT, function () {
      syncParamTrim({
        trimWrap,
        text: getInputValue($("#urlStringCreate")),
        scheme: currentCreateScheme(),
      });
    });
}

// Mounts the staging-only tag combobox inline in the Create URL form, between
// the URL-string container and the action row, matching the mockup. Removes any
// stale block first so re-opening the form does not stack duplicates.
function mountCreateURLTagCombobox(utubID: number): void {
  const createURLInputForm = $("#createURLWrap");
  createURLInputForm.find(".urlTagComboboxWrap").remove();
  // A member who may not tag gets no picker, so the create request sends no tags.
  if (!canTag(getState())) return;
  const comboboxWrap = createTagComboboxBlock({
    mode: ComboboxMode.CREATE,
    urlCard: null,
    utubID,
    onSecondEscape: createURLHideInput,
  });
  comboboxWrap.removeClass("hidden");
  // Inject before the action row (the row holding the submit button).
  $("#urlSubmitBtnCreate").closest(".flex-row").before(comboboxWrap);
}

// Prepares post request inputs for addition of a new URL
function createURLSetup({
  createURLTitleInput,
  createURLInput,
  utubID,
}: {
  createURLTitleInput: JQuery;
  createURLInput: JQuery;
  utubID: number;
}): [string, CreateUrlRequest, TrimSubmission | null] {
  // Assemble post request route
  const postURL = APP_CONFIG.routes.createURL(utubID);

  // Assemble submission data
  const urlTitle = getInputValue(createURLTitleInput);

  // Flushes the trim block's pending debounce so a submit within 200ms of the
  // last keystroke trims against the input's current value, not a stale parse.
  const { urlString, trimSubmission } = readTrimSubmit({
    trimWrap: $("#createURLWrap").find(".urlParamTrimWrap"),
    text: getInputValue(createURLInput),
    scheme: currentCreateScheme(),
  });

  // Fold any staged tags from the inline combobox into the create request. The
  // getter returns a defensive copy; defaults to [] when the combobox is absent.
  const comboboxWrap = $("#createURLWrap").find(".urlTagComboboxWrap");
  const getStaged = comboboxWrap.data(STAGED_GET_KEY) as
    | (() => string[])
    | undefined;
  const tagStrings = getStaged ? getStaged() : [];

  const data: CreateUrlRequest = {
    urlString,
    urlTitle,
    tagStrings,
  };

  return [postURL, data, trimSubmission];
}

// Handles addition of new URL after user submission
export function createURL({
  createURLTitleInput,
  createURLInput,
  utubID,
}: {
  createURLTitleInput: JQuery;
  createURLInput: JQuery;
  utubID: number;
}): void {
  // Extract data to submit in POST request
  const [postURL, data, trimSubmission] = createURLSetup({
    createURLTitleInput,
    createURLInput,
    utubID,
  });

  if (
    !isEmptyString(data.urlString) &&
    !isAcceptableURL({ urlString: data.urlString })
  ) {
    log("createURL rejected by client-side validation", {
      urlStringLength: data.urlString.length,
    });
    emit({
      event: UI_EVENTS.UI_VALIDATION_ERROR,
      form: VALIDATION_FORM.URL_CREATE,
    });
    createURLShowFormErrors({
      urlString: [APP_CONFIG.strings.INVALID_URL],
    });
    return;
  }

  // Show loading icon when creating a URL
  const timeoutId = setTimeout(function () {
    $("#urlCreateDualLoadingRing").addClass("dual-loading-ring");
  }, SHOW_LOADING_ICON_AFTER_MS);
  const request = ajaxCall("post", postURL, data, 35000);

  request.done(function (
    response: CreateUrlResponse,
    _: JQuery.Ajax.SuccessTextStatus,
    xhr: JQuery.jqXHR,
  ) {
    if (xhr.status === 200) {
      createURLSuccess({ response, utubID, trimSubmission });
    }
  });

  request.fail(function (xhr: JQuery.jqXHR) {
    resetCreateURLFailErrors();
    createURLFail({ xhr, utubID, trimSubmission });
  });

  request.always(function () {
    // Icon is only shown after 25ms - if <25ms, the timeout and callback function are cleared
    clearTimeout(timeoutId);
    $("#urlCreateDualLoadingRing").removeClass("dual-loading-ring");
  });
}

// Displays changes related to a successful addition of a new URL
function createURLSuccess({
  response,
  utubID,
  trimSubmission,
}: {
  response: CreateUrlResponse;
  utubID: number;
  trimSubmission: TrimSubmission | null;
}): void {
  // Resets and hides the form and combobox (clears staged tags via STAGED_RESET_KEY)
  resetNewURLForm();
  const url = response.URL;
  log("createURL success — appending new card", {
    utubUrlID: url.utubUrlID,
    hiddenByTagFilter: isATagSelected(),
  });
  const utubUrlTagIDs = url.utubUrlTagIDs ?? [];
  // Absent on a payload from before the revive fields existed: treat as a plain add.
  const revivedFromTrash = response.revivedFromTrash ?? false;
  const lostTagCount = response.lostTagCount ?? 0;
  const lostTagNames = response.lostTagNames ?? [];
  if (revivedFromTrash) void refreshTrashCount();

  const newUrl: UtubUrlItem = {
    utubUrlID: url.utubUrlID,
    urlString: url.urlString,
    urlTitle: url.urlTitle,
    utubUrlTagIDs,
    canDelete: true,
    // Server-returned timestamp is the sole source of truth for the card's
    // addedAt (never a client-side Date.now()), so the create-time re-sort
    // below places a freshly-created card correctly on the very insert.
    addedAt: url.addedAt,
    // Server-returned adder id (the current user for a create) — drives the
    // "Added by <username> · <date>" attribution badge, resolved to a name
    // from the UTub member list at render time.
    addedByUserID: response.addedByUserID,
    // A new (or revived) card has no active share link; real state arrives on the
    // next UTub refresh.
    shortLinkExpiresAt: null,
    canRevokeShortLink: false,
  };

  // A revive is announced by the visible outcome banner below (role=status), so
  // the "URL added" live-region write is skipped to avoid a double announcement.
  const newUrlCard = insertURLCardIntoDeck({
    newUrl,
    utubID,
    appliedTags: response.appliedTags ?? [],
    announce: !revivedFromTrash,
  });

  // Last, so the form reset and card selection above (which clear any banner)
  // cannot wipe it. A save with nothing dropped relies on that same reset to
  // clear a stale banner. A revive that also trimmed params folds into the trim
  // banner (which carries Undo) so there is never a second banner.
  if (trimSubmission !== null && trimSubmission.droppedCount > 0) {
    showTrimSavedBanner({
      trimSubmission,
      utubID,
      utubUrlID: url.utubUrlID,
      urlCard: newUrlCard,
      form: URL_PARAMS_TRIMMED_FORM.URL_CREATE,
      revive: revivedFromTrash ? { lostTagCount, lostTagNames } : undefined,
    });
  } else if (revivedFromTrash) {
    showReviveBanner({ lostTagCount, lostTagNames, utubUrlID: url.utubUrlID });
  }
}

// Displays appropriate prompts and options to user following a failed addition of a new URL
function createURLFail({
  xhr,
  utubID,
  trimSubmission,
}: {
  xhr: JQuery.jqXHR;
  utubID: number;
  trimSubmission: TrimSubmission | null;
}): void {
  if (is429Handled(xhr)) return;

  if (getForbiddenErrorCode(xhr) === URLErrorCodes.TAGGING_NOT_ALLOWED) {
    // A manager turned tagging off while this tab still showed the tag picker. The
    // server refused the whole create, so nothing was saved. Drop the staged tags
    // and the picker so a resubmit cannot hit the same 403, keep the form and the
    // typed title and URL, and explain once. The banner has no `control`: the Add
    // URL input is not a blocked control.
    resetCreateURLTagCombobox();
    handleTaggingRefusal({
      message: APP_CONFIG.strings.TAG_URLS_NOT_ALLOWED,
      utubID,
      focusTarget: $("#urlStringCreate")[0] as HTMLElement | undefined,
    });
    return;
  }

  if (!("responseJSON" in xhr)) {
    if (
      xhr.status === 403 &&
      xhr.getResponseHeader("Content-Type") === "text/html; charset=utf-8"
    ) {
      // Handle invalid CSRF token error response
      $("body").html(xhr.responseText);
      return;
    }
    log("createURL failed with non-JSON response (likely timeout)", {
      status: xhr.status,
    });
    displayCreateUrlFailErrors({
      key: "urlString",
      errorMessage: "Server timed out while validating URL. Try again later.",
    });
    return;
  }
  const responseJSON = xhr.responseJSON as CreateUrlError;
  switch (xhr.status) {
    case 400:
      if (responseJSON.message) {
        if (responseJSON.errors) {
          const errors = responseJSON.errors as Partial<
            Record<string, string[]>
          >;
          // `tagStrings` has no `#tagStringsCreate` input — route its error to
          // the inline combobox message element instead, then strip it before
          // the field-name dispatch loop handles the remaining errors.
          if (errors.tagStrings) {
            displayCreateUrlFailErrors({
              key: "tagStrings",
              errorMessage: errors.tagStrings[0],
              domTarget: $(
                ".urlTagComboboxWrap .urlTagComboboxMsg",
                "#createURLWrap",
              ),
            });
            delete errors.tagStrings;
          }
          createURLShowFormErrors(
            errors as Partial<Record<CreateUrlFieldName, string[]>>,
          );
        } else {
          displayCreateUrlFailErrors({
            key: "urlString",
            errorMessage: responseJSON.message as string,
          });
        }
      }
      break;
    case 409:
      log("createURL conflict (409) — checking for stale local data", {
        utubID,
        conflictMessage: responseJSON.message,
      });
      checkForStaleDataOn409(responseJSON, utubID);
      if ((trimSubmission?.droppedCount ?? 0) > 0) {
        // The collision is caused by the user's trim: say so, and expand the
        // section (same three-part move as the header toggle) so the cause is
        // on screen.
        expandParamTrimBlock({
          trimWrap: $("#createURLWrap").find(".urlParamTrimWrap"),
        });
      }
      displayCreateUrlFailErrors({
        key: "urlString",
        errorMessage:
          (trimSubmission?.droppedCount ?? 0) > 0
            ? APP_CONFIG.strings.URL_TRIM_CONFLICT
            : (responseJSON.message as string),
      });
      break;
    case 403:
    case 404:
    default:
      window.location.assign(APP_CONFIG.routes.errorPage);
  }
}

function createURLShowFormErrors(
  errors: Partial<Record<CreateUrlFieldName, string[]>>,
): void {
  for (const key in errors) {
    if (isCreateUrlFieldName(key)) {
      const errorMessage = errors[key]![0];
      displayCreateUrlFailErrors({ key, errorMessage });
    }
  }
}

// Show the error message and highlight the input box border red on error of field.
// When `domTarget` is provided (e.g. the combobox message element for tagStrings),
// the error is written there instead of the per-field `#<key>Create-error` element.
function displayCreateUrlFailErrors({
  key,
  errorMessage,
  domTarget,
}: {
  key: string;
  errorMessage: string;
  domTarget?: JQuery;
}): void {
  if (domTarget) {
    domTarget.addClass("warn").text(errorMessage);
    return;
  }
  $("#" + key + "Create-error")
    .addClass("visible")
    .text(errorMessage);
  $("#" + key + "Create").addClass("invalid-field");
  if (key === "urlString") {
    getCreateSchemeSelector()?.setInvalid({ invalid: true });
  }
}

// Clears only the URL string error, for the handlers that fire on every
// keystroke or scheme change (the title error is not theirs to clear).
function clearCreateURLStringError(): void {
  $("#urlStringCreate").removeClass("invalid-field");
  $("#urlStringCreate-error").removeClass("visible");
  getCreateSchemeSelector()?.setInvalid({ invalid: false });
}

export function resetCreateURLFailErrors(): void {
  const newUrlFields = ["urlString", "urlTitle"];
  newUrlFields.forEach((fieldName) => {
    $("#" + fieldName + "Create").removeClass("invalid-field");
    $("#" + fieldName + "Create-error").removeClass("visible");
  });
  getCreateSchemeSelector()?.setInvalid({ invalid: false });
  // Clear any stale tagStrings error rendered in the inline combobox message
  // (mirrors the combobox message reset in hideAndResetTagCombobox).
  $("#createURLWrap .urlTagComboboxWrap .urlTagComboboxMsg")
    .text("")
    .removeClass("warn");
}

const CREATE_TAG_POLICY_KEYS = [
  "settings",
  "activeUTubID",
  "isCurrentUserOwner",
  "isCoCreator",
] as const;

// Removes the tag picker from an open Add URL form once tagging is turned off,
// dropping any staged tags. Returns how many staged tags were dropped.
function dropCreateURLTagPicker(): number {
  const comboboxWrap = $("#createURLWrap").find(".urlTagComboboxWrap");
  if (comboboxWrap.length === 0) return 0;
  const getStaged = comboboxWrap.data(STAGED_GET_KEY) as
    | (() => string[])
    | undefined;
  const droppedCount = getStaged ? getStaged().length : 0;
  const focusWasInside = comboboxWrap[0].contains(document.activeElement);
  resetCreateURLTagCombobox();
  if (focusWasInside) $("#urlStringCreate")[0]?.focus();
  return droppedCount;
}

/**
 * Keeps an open Add URL form honest when tagging turns off under it: the picker is
 * removed and staged tags are dropped, and when tags were dropped the user is told
 * once (`TAG_URLS_NOT_ALLOWED` in the URL deck banner, no focus taken). When a
 * refusal handler already shows that same text the observer stays silent; when a
 * handler owns a different message the observer's banner is deferred so it is the
 * text left visible; with no handler it shows immediately.
 */
export function initCreateURLTagPolicyObserver(): () => void {
  let previouslyCanTag = canTag(getState());
  return subscribe((changedKeys) => {
    if (!CREATE_TAG_POLICY_KEYS.some((key) => changedKeys.includes(key))) {
      return;
    }
    const nowCanTag = canTag(getState());
    const flippedOff = previouslyCanTag && !nowCanTag;
    previouslyCanTag = nowCanTag;
    if (!flippedOff) return;

    const droppedCount = dropCreateURLTagPicker();
    if (droppedCount === 0) return;

    const message = APP_CONFIG.strings.TAG_URLS_NOT_ALLOWED;
    const ownedMessage = getRefusalOwnedMessage();
    if (ownedMessage === message) return;
    if (ownedMessage === null) {
      showPolicyBanner({ message });
      return;
    }
    // The handler's own banner runs after its learn step; land after it.
    queueMicrotask(() => showPolicyBanner({ message }));
  });
}
