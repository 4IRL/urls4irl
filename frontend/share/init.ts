import { ajaxCall, ajaxCallWithHeaders, is429Handled } from "../lib/ajax.js";
import { APP_CONFIG } from "../lib/config.js";
import { debug } from "../lib/debug.js";
import { isAcceptableURL } from "../home/urls/validation.js";
import { URLErrorCodes } from "../types/error-codes.js";
import type { Schema } from "../types/api-helpers.js";
import { announce, fmt } from "./announce.js";
import { clearShare } from "./clear.js";
import { initPicker, scrollBehavior } from "./picker.js";
import type { Picker, PickKind, ShareUtub } from "./picker.js";
import { initTagChips } from "./tags.js";
import type { TagChips } from "./tags.js";

const log = debug("share");

// Mirrors backend/share_target/constants.py (SHARE_TARGET_SHARE_CLIENT_HEADER/VALUE).
const SHARE_CLIENT_HEADER = "X-U4I-Share-Client";
const SHARE_CLIENT_VALUE = "1";

const SAVE_TIMEOUT_MS = 10_000;
const REFETCH_TIMEOUT_MS = 10_000;

type CreateResponse = Schema<"UrlCreatedResponseSchema">;

interface ErrorBody {
  message?: string;
  details?: string;
  errorCode?: number;
  errors?: Record<string, string[]>;
}

const INVALID_URL_CODES: readonly number[] = [
  URLErrorCodes.INVALID_URL_ERROR,
  URLErrorCodes.URL_WITH_CREDENTIALS_ERROR,
  URLErrorCodes.EMPTY_URL,
  URLErrorCodes.UNEXPECTED_VALIDATION_ERROR,
];

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function byId<Elem extends HTMLElement>(id: string): Elem {
  return document.getElementById(id) as Elem;
}

function homeLink(utubId: number): string {
  return `/home?${APP_CONFIG.strings.UTUB_QUERY_PARAM}=${utubId}`;
}

export function initShare(): void {
  const form = document.getElementById("ShareForm") as HTMLFormElement | null;
  const dataEl = document.getElementById("share-utubs-data");
  if (!form || !dataEl) return;

  const heading = byId("ShareHeading");
  const pickerSection = byId("SharePicker");
  const titleInput = byId<HTMLInputElement>("ShareTitle");
  const tagsInput = byId<HTMLInputElement>("ShareTags");
  const note = byId("ShareFormNote");
  const saveButton = byId<HTMLButtonElement>("ShareSave");
  const linkUrl = byId("ShareLinkUrl").textContent ?? "";

  const utubs = JSON.parse(dataEl.textContent ?? "[]") as ShareUtub[];

  let announcedReveal = false;
  let saving = false;
  let invalidUrl = false;

  const tags: TagChips = initTagChips({
    input: tagsInput,
    container: byId("ShareTagChips"),
  });

  const picker: Picker = initPicker({ utubs, onPick });

  // ---- save button ----
  function updateSave(): void {
    const picked = picker.getPicked();
    saveButton.textContent = picked
      ? fmt(APP_CONFIG.strings.SHARE_TARGET_SAVE_TO)({ name: picked.name })
      : APP_CONFIG.strings.SHARE_TARGET_CHOOSE_UTUB;
    saveButton.setAttribute(
      "aria-disabled",
      String(picked === null || invalidUrl),
    );
  }

  // ---- notes and field errors ----
  function hideNote(): void {
    note.hidden = true;
    note.replaceChildren();
  }

  function showNote({
    text,
    focus = true,
    link,
    retry,
  }: {
    text: string;
    focus?: boolean;
    link?: { href: string; label: string };
    retry?: () => void;
  }): void {
    note.replaceChildren(document.createTextNode(text));
    if (link) {
      const anchor = document.createElement("a");
      anchor.href = link.href;
      anchor.textContent = link.label;
      anchor.addEventListener("click", () => clearShare());
      note.append(" ", anchor);
    }
    if (retry) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = APP_CONFIG.strings.SHARE_TARGET_RETRY;
      button.addEventListener("click", retry);
      note.append(" ", button);
    }
    note.hidden = false;
    if (focus) note.focus();
  }

  function setFieldError({
    input,
    message,
  }: {
    input: HTMLInputElement;
    message: string;
  }): void {
    const errorId = `${input.id}Error`;
    let error = document.getElementById(errorId);
    if (!error) {
      error = document.createElement("p");
      error.id = errorId;
      error.className = "share-field-error";
      input.after(error);
    }
    error.textContent = message;
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", errorId);
  }

  function clearFieldErrors(): void {
    for (const input of [titleInput, tagsInput]) {
      document.getElementById(`${input.id}Error`)?.remove();
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
    }
  }

  // ---- form reveal / collapse ----
  function collapseForm(): void {
    form!.hidden = true;
    announcedReveal = false;
    updateSave();
  }

  function onPick({ kind }: { utub: ShareUtub; kind: PickKind }): void {
    form!.hidden = false;
    updateSave();
    if (kind === "mouse") {
      titleInput.focus();
      return;
    }
    if (!announcedReveal) {
      announcedReveal = true;
      announce(APP_CONFIG.strings.SHARE_TARGET_ADD_DETAILS);
    }
    if (typeof form!.scrollIntoView === "function") {
      form!.scrollIntoView({ block: "nearest", behavior: scrollBehavior() });
    }
  }

  // ---- saving state ----
  function startSaving(): void {
    saving = true;
    titleInput.readOnly = true;
    tagsInput.readOnly = true;
    saveButton.setAttribute("aria-busy", "true");
    picker.setInert(true);
    announce(APP_CONFIG.strings.SHARE_TARGET_SAVING);
  }

  function endSaving(): void {
    saving = false;
    titleInput.readOnly = false;
    tagsInput.readOnly = false;
    saveButton.removeAttribute("aria-busy");
    picker.setInert(false);
  }

  // ---- end states ----
  function showSignedOut(): void {
    endSaving();
    pickerSection.hidden = true;
    form!.hidden = true;
    byId("ShareSaved").hidden = true;
    byId("ShareExpired").hidden = false;
    byId("ShareExpiredHeading").focus();
  }

  function showSaved({
    response,
    utub,
    chosenTags,
  }: {
    response: CreateResponse;
    utub: ShareUtub;
    chosenTags: string[];
  }): void {
    const revived = response.revivedFromTrash === true;
    pickerSection.hidden = true;
    form!.hidden = true;
    hideNote();
    heading.textContent = fmt(
      revived
        ? APP_CONFIG.strings.SHARE_TARGET_RESTORED_HEADING
        : APP_CONFIG.strings.SHARE_TARGET_SAVED_HEADING,
    )({ name: utub.name });

    const lost = byId("ShareSavedLost");
    const lostCount = response.lostTagCount ?? 0;
    lost.hidden = !(revived && lostCount > 0);
    lost.textContent = lost.hidden
      ? ""
      : fmt(APP_CONFIG.strings.SHARE_TARGET_LOST_TAGS)({ n: lostCount });

    byId("ShareSavedTags").replaceChildren(
      ...chosenTags.map((tag) => {
        const item = document.createElement("li");
        item.className = "share-chip";
        item.textContent = tag;
        return item;
      }),
    );

    const open = byId<HTMLAnchorElement>("ShareOpen");
    open.href = homeLink(utub.id);
    open.addEventListener("click", () => clearShare());

    byId("ShareDone").addEventListener("click", () => {
      clearShare();
      window.close();
      if (window.closed || document.visibilityState === "hidden") return;
      const hint = byId("ShareCloseHint");
      hint.textContent = APP_CONFIG.strings.SHARE_TARGET_CLOSE_HINT;
      hint.hidden = false;
      announce(APP_CONFIG.strings.SHARE_TARGET_CLOSE_HINT);
    });

    byId("ShareSaved").hidden = false;
    heading.focus();
    announce(APP_CONFIG.strings.SHARE_TARGET_SAVED_INSTRUCTION);
  }

  // ---- error mapping ----
  function showRetry(): void {
    showNote({ text: APP_CONFIG.strings.SHARE_TARGET_RETRY_NOTE });
  }

  function refetchUtubs(): void {
    ajaxCall("get", APP_CONFIG.routes.getUTubs, null, REFETCH_TIMEOUT_MS)
      .done((response: unknown) => {
        if (!isObject(response) || !Array.isArray(response.utubs)) {
          showSignedOut();
          return;
        }
        picker.replaceUtubs(response.utubs as ShareUtub[]);
      })
      .fail(() => {
        showNote({
          text: APP_CONFIG.strings.SHARE_TARGET_REFRESH_FAILED,
          focus: false,
          retry: refetchUtubs,
        });
      });
  }

  function handle400(body: ErrorBody | null): void {
    if (body === null) {
      showRetry();
      return;
    }
    const errors = isObject(body.errors) ? body.errors : null;
    if (errors) {
      let firstInvalid: HTMLInputElement | null = null;
      let firstNoteMessage: string | null = null;
      for (const [key, messages] of Object.entries(errors)) {
        const candidate = Array.isArray(messages) ? messages[0] : messages;
        const message =
          typeof candidate === "string" && candidate !== ""
            ? candidate
            : APP_CONFIG.strings.SHARE_TARGET_RETRY_NOTE;
        if (key === "urlTitle") {
          setFieldError({ input: titleInput, message });
          firstInvalid ??= titleInput;
        } else if (key === "tagStrings") {
          setFieldError({ input: tagsInput, message });
          firstInvalid ??= tagsInput;
        } else {
          invalidUrl = key === "urlString" || invalidUrl;
          firstNoteMessage ??= message;
        }
      }
      if (firstNoteMessage !== null) {
        showNote({ text: firstNoteMessage, focus: false });
      }
      updateSave();
      if (firstInvalid) firstInvalid.focus();
      else note.focus();
      return;
    }
    const message = body.message ?? "";
    if (
      body.details !== undefined ||
      (body.errorCode !== undefined &&
        INVALID_URL_CODES.includes(body.errorCode))
    ) {
      invalidUrl = true;
      updateSave();
      showNote({
        text: body.details ? `${message} ${body.details}`.trim() : message,
      });
      return;
    }
    if (message === "") {
      showRetry();
      return;
    }
    // Message-only 400 (tag limit): the note carries the text, the tags field is flagged.
    tagsInput.setAttribute("aria-invalid", "true");
    tagsInput.setAttribute("aria-describedby", note.id);
    showNote({ text: message });
  }

  function handleFail({
    xhr,
    textStatus,
  }: {
    xhr: JQuery.jqXHR;
    textStatus: string;
  }): void {
    endSaving();
    if (is429Handled(xhr)) return;
    const picked = picker.getPicked();
    const rawBody: unknown = xhr.responseJSON;
    const body = isObject(rawBody) ? (rawBody as ErrorBody) : null;

    if (xhr.status === 0 || textStatus === "timeout") {
      showRetry();
    } else if (xhr.status === 429) {
      showNote({ text: APP_CONFIG.strings.SHARE_TARGET_RATE_LIMIT_NOTE });
    } else if (xhr.status === 400) {
      handle400(body);
    } else if (xhr.status === 403) {
      if (body === null) {
        showSignedOut();
      } else if (body.errorCode === URLErrorCodes.UTUB_IS_LOCKED) {
        if (picked) picker.lockUtub(picked.id);
        collapseForm();
        showNote({ text: APP_CONFIG.strings.SHARE_TARGET_LOCKED_NOTICE });
      } else if (body.errorCode === URLErrorCodes.TAGGING_NOT_ALLOWED) {
        tags.clear();
        showNote({ text: APP_CONFIG.strings.SHARE_TARGET_TAGGING_NOT_ALLOWED });
      } else {
        showRetry();
      }
    } else if (xhr.status === 404) {
      if (picked) picker.markUnavailable(picked.id);
      collapseForm();
      showNote({ text: APP_CONFIG.strings.UTUB_NO_LONGER_AVAILABLE });
      refetchUtubs();
    } else if (xhr.status === 409) {
      showNote({
        text: body?.message ?? APP_CONFIG.strings.SHARE_TARGET_DUPLICATE_NOTE,
        link: picked
          ? {
              href: homeLink(picked.id),
              label: fmt(APP_CONFIG.strings.SHARE_TARGET_OPEN_IN)({
                name: picked.name,
              }),
            }
          : undefined,
      });
    } else {
      showRetry();
    }
  }

  // ---- submit ----
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (saving) return;
    const picked = picker.getPicked();
    if (!picked || invalidUrl) return;

    hideNote();
    clearFieldErrors();

    const title = titleInput.value.trim();
    if (title === "") {
      setFieldError({
        input: titleInput,
        message: APP_CONFIG.strings.SHARE_TARGET_TITLE_REQUIRED,
      });
      titleInput.focus();
      return;
    }
    if (tags.stageRemaining() === "over") {
      setFieldError({
        input: tagsInput,
        message: fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_LIMIT)({
          n: APP_CONFIG.constants.TAGS_MAX_ON_URLS,
        }),
      });
      tagsInput.focus();
      return;
    }
    if (!isAcceptableURL({ urlString: linkUrl })) {
      invalidUrl = true;
      updateSave();
      showNote({ text: APP_CONFIG.strings.INVALID_URL });
      return;
    }

    const chosenTags = tags.getTags();
    startSaving();
    ajaxCallWithHeaders({
      type: "post",
      url: APP_CONFIG.routes.createURL(picked.id),
      data: { urlString: linkUrl, urlTitle: title, tagStrings: chosenTags },
      headers: { [SHARE_CLIENT_HEADER]: SHARE_CLIENT_VALUE },
      timeout: SAVE_TIMEOUT_MS,
    })
      .done((response: unknown) => {
        if (!isObject(response) || typeof response.utubID !== "number") {
          showSignedOut();
          return;
        }
        endSaving();
        showSaved({
          response: response as unknown as CreateResponse,
          utub: picked,
          chosenTags,
        });
      })
      .fail((xhr: JQuery.jqXHR, textStatus: string) => {
        log("save failed", xhr.status);
        handleFail({ xhr, textStatus });
      });
  });

  updateSave();
}
