import { ajaxCall, is429Handled } from "../../lib/ajax.js";
import { AdminActionErrorCodes } from "../../types/error-codes.js";
import { initWebhooks } from "../webhooks.js";

vi.mock("../../lib/ajax.js", () => ({
  ajaxCall: vi.fn(),
  is429Handled: vi.fn(() => false),
}));

const $ = window.jQuery;

const CONTACT = "urls4irl_contact";
const ACTIVITY = "urls4irl_activity";
const LAST_CHANGED = "2026-12-16T10:00:00Z";
const NEWER_CHANGED = "2026-12-16T11:30:00Z";
const WEBHOOK_URL = "https://discord.com/api/webhooks/1/abc";

interface PendingCall {
  type: string;
  url: string;
  data: Record<string, unknown> | null | undefined;
  timeout: number;
  deferred: JQuery.Deferred<unknown>;
}

interface ViewOptions {
  name?: string;
  state?: "not_set_up" | "active" | "disabled" | "unknown";
  pending?: boolean;
  locked?: boolean;
  canReplace?: boolean;
  canTest?: boolean;
  changedAt?: string | null;
}

let calls: PendingCall[];

function makeView(options: ViewOptions = {}) {
  const state = options.state ?? "active";
  const pending = options.pending ?? state === "not_set_up";
  const locked = options.locked ?? state === "unknown";
  return {
    name: options.name ?? CONTACT,
    label: "Contact form",
    display_state: state,
    pending,
    disabled_by: null,
    disabled_reason: null,
    locked,
    can_replace: options.canReplace ?? !locked,
    can_test: options.canTest ?? state === "active",
    last_changed_by: options.changedAt === null ? null : "app",
    last_changed_at:
      options.changedAt === undefined ? LAST_CHANGED : options.changedAt,
  };
}

function cardHtml(view: ReturnType<typeof makeView>): string {
  const name = view.name;
  const unknown = view.display_state === "unknown";
  const pendingAttr = unknown ? "unknown" : String(view.pending);
  return `
    <section id="AdminWebhookCard-${name}" data-destination="${name}"
             data-display-state="${view.display_state}"
             data-last-changed-at="${view.last_changed_at ?? ""}"
             data-pending="${pendingAttr}">
      <span class="admin-webhook-chips">
        <span class="admin-status-badge admin-webhook-chip status-pending">x</span>
      </span>
      <p class="admin-ops-card-desc">Destination <code>${name}</code></p>
      <form id="AdminWebhookForm-${name}" class="admin-webhook-form" novalidate>
        <div class="admin-webhook-field">
          <label for="AdminWebhookUrl-${name}">Label</label>
          <input id="AdminWebhookUrl-${name}" class="admin-webhook-url-input" type="url"
                 ${view.can_replace ? "" : "disabled"}>
        </div>
        <div class="admin-webhook-actions">
          <button id="AdminWebhookSave-${name}" class="admin-webhook-save" type="submit"
                  ${view.can_replace ? "" : "disabled"}>Save</button>
          <button id="AdminWebhookTest-${name}" class="admin-webhook-test" type="button"
                  ${view.can_test ? "" : "disabled"}>Send test</button>
          <button id="AdminWebhookTryAgain-${name}" class="admin-webhook-try-again" type="button"
                  ${unknown ? "" : "hidden"}>Try again</button>
        </div>
      </form>
      <p id="AdminWebhookHint-${name}" class="admin-webhook-hint" hidden></p>
      <p id="AdminWebhookResult-${name}" class="admin-action-inline-result"
         role="status" aria-live="polite" tabindex="-1"></p>
      <div id="AdminWebhookStale-${name}" class="admin-stale-warning" role="alert"
           tabindex="-1" hidden>
        <p><strong>Changed.</strong> <span class="admin-webhook-stale-detail"></span></p>
        <div class="admin-webhook-actions">
          <button id="AdminWebhookReload-${name}" class="admin-webhook-reload" type="button">Reload</button>
          <button id="AdminWebhookReplaceAnyway-${name}" class="admin-webhook-replace-anyway" type="button">Anyway</button>
        </div>
      </div>
    </section>`;
}

function mountPage(views: ReturnType<typeof makeView>[], badge = true): void {
  const pendingCount = views.filter((view) => view.pending).length;
  document.body.innerHTML = `
    <nav>${
      badge
        ? `<a id="AdminNavWebhooks"><span id="AdminNavWebhooksBadge"><span aria-hidden="true">${pendingCount}</span><span class="visually-hidden">(${pendingCount} not set up)</span></span></a>`
        : ""
    }</nav>
    <div id="AdminWebhooks">${views.map(cardHtml).join("")}</div>`;
  initWebhooks();
}

function el<Elem extends HTMLElement>(selector: string): Elem {
  return document.querySelector(selector) as Elem;
}

const input = (name = CONTACT) =>
  el<HTMLInputElement>(`#AdminWebhookUrl-${name}`);
const saveBtn = (name = CONTACT) =>
  el<HTMLButtonElement>(`#AdminWebhookSave-${name}`);
const testBtn = (name = CONTACT) =>
  el<HTMLButtonElement>(`#AdminWebhookTest-${name}`);
const tryAgainBtn = (name = CONTACT) =>
  el<HTMLButtonElement>(`#AdminWebhookTryAgain-${name}`);
const reloadBtn = (name = CONTACT) =>
  el<HTMLButtonElement>(`#AdminWebhookReload-${name}`);
const anywayBtn = (name = CONTACT) =>
  el<HTMLButtonElement>(`#AdminWebhookReplaceAnyway-${name}`);
const result = (name = CONTACT) =>
  el<HTMLElement>(`#AdminWebhookResult-${name}`);
const stale = (name = CONTACT) => el<HTMLElement>(`#AdminWebhookStale-${name}`);
const card = (name = CONTACT) => el<HTMLElement>(`#AdminWebhookCard-${name}`);

function submitForm(name = CONTACT): void {
  el<HTMLFormElement>(`#AdminWebhookForm-${name}`).dispatchEvent(
    new Event("submit", { cancelable: true, bubbles: true }),
  );
}

function typeUrl(value: string, name = CONTACT): void {
  input(name).value = value;
}

function lastCall(): PendingCall {
  return calls[calls.length - 1];
}

function failXhr(status: number, body?: Record<string, unknown>) {
  return { status, responseJSON: body } as unknown as JQuery.jqXHR;
}

function resolveWith(call: PendingCall, response: unknown): void {
  call.deferred.resolve(response, "success", { status: 200 });
}

function rejectWith(call: PendingCall, xhr: JQuery.jqXHR): void {
  call.deferred.reject(xhr, "error", "");
}

function stateResponse(view: ReturnType<typeof makeView>, message?: string) {
  return { status: "Success", destination: view, message: message ?? null };
}

function testResponse(outcome: string, message: string) {
  return { status: "Success", outcome, http_status: null, message };
}

function isFocused(target: HTMLElement): boolean {
  return document.activeElement === target;
}

beforeEach(() => {
  calls = [];
  vi.clearAllMocks();
  vi.mocked(is429Handled).mockReturnValue(false);
  vi.mocked(ajaxCall).mockImplementation(((
    type: string,
    url: string,
    data: Record<string, unknown> | null | undefined,
    timeout: number,
  ) => {
    const deferred = $.Deferred();
    calls.push({ type, url, data, timeout, deferred });
    return deferred as unknown as JQuery.jqXHR;
  }) as typeof ajaxCall);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("initWebhooks", () => {
  it("is a no-op without #AdminWebhooks", () => {
    document.body.innerHTML = "<div></div>";
    expect(() => initWebhooks()).not.toThrow();
    expect(calls.length).toBe(0);
  });
});

describe("submit", () => {
  beforeEach(() => {
    mountPage([
      makeView({ state: "not_set_up", pending: true }),
      makeView({ name: ACTIVITY, state: "not_set_up", pending: true }),
    ]);
  });

  it("blocks empty and whitespace-only input without a request", () => {
    typeUrl("   ");
    submitForm();

    expect(calls.length).toBe(0);
    expect(result().textContent).toBe("Enter a webhook URL.");
    expect(result().classList.contains("is-error")).toBe(true);
    expect(isFocused(result())).toBe(true);
  });

  it("trims the URL and posts the replace contract with a 20 s timeout", () => {
    typeUrl(`  ${WEBHOOK_URL}  `);
    submitForm();

    expect(calls.length).toBe(1);
    expect(lastCall().type).toBe("post");
    expect(lastCall().url).toBe("/admin/webhooks/replace");
    expect(lastCall().timeout).toBe(20000);
    expect(lastCall().data).toEqual({
      destination: CONTACT,
      webhook_url: WEBHOOK_URL,
      expected_last_changed_at: LAST_CHANGED,
      overwrite: false,
    });
  });

  it("sets Saving... and focuses the result before disabling the buttons", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();

    expect(result().textContent).toBe("Saving...");
    expect(isFocused(result())).toBe(true);
    expect(saveBtn().disabled).toBe(true);
  });

  it("disables every button while in flight, keeps the input enabled and blocks a double submit", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();
    submitForm();

    expect(calls.length).toBe(1);
    expect(saveBtn().disabled).toBe(true);
    expect(testBtn().disabled).toBe(true);
    expect(reloadBtn().disabled).toBe(true);
    expect(anywayBtn().disabled).toBe(true);
    expect(tryAgainBtn().disabled).toBe(true);
    expect(input().disabled).toBe(false);
  });

  it("on success re-renders, clears the input, announces the message and updates the badge", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();
    resolveWith(
      lastCall(),
      stateResponse(makeView({ changedAt: NEWER_CHANGED }), "Webhook saved."),
    );

    expect(input().value).toBe("");
    expect(result().textContent).toBe("Webhook saved.");
    expect(result().classList.contains("is-success")).toBe(true);
    expect(isFocused(result())).toBe(true);
    expect(card().dataset.pending).toBe("false");
    expect(card().dataset.lastChangedAt).toBe(NEWER_CHANGED);
    expect(saveBtn().textContent).toBe("Replace");
    expect(saveBtn().disabled).toBe(false);
    expect(testBtn().disabled).toBe(false);
    expect(el("#AdminWebhookHint-" + CONTACT).hasAttribute("hidden")).toBe(
      true,
    );
    expect(card().querySelector(".admin-webhook-has-url")?.textContent).toBe(
      "Discord webhook",
    );
    expect(card().querySelector(".admin-webhook-chip")?.textContent).toBe(
      "Active",
    );
    expect(
      card()
        .querySelector(".admin-webhook-last-changed")
        ?.textContent?.includes("2026-12-16 11:30:00 UTC"),
    ).toBe(true);
    expect(el("#AdminNavWebhooksBadge .visually-hidden").textContent).toBe(
      "(1 not set up)",
    );
  });

  it("removes the nav badge when the last pending card is saved", () => {
    for (const name of [CONTACT, ACTIVITY]) {
      typeUrl(WEBHOOK_URL, name);
      submitForm(name);
      resolveWith(lastCall(), stateResponse(makeView({ name })));
    }

    expect(document.getElementById("AdminNavWebhooksBadge")).toBeNull();
  });

  it("keeps the input and shows the hub-down message when the hub is unavailable", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(
      lastCall(),
      failXhr(503, {
        errorCode: AdminActionErrorCodes.WEBHOOK_HUB_UNAVAILABLE,
        message: "server text",
      }),
    );

    expect(input().value).toBe(WEBHOOK_URL);
    expect(result().textContent).toContain(
      "Could not reach the notification hub",
    );
    expect(result().classList.contains("is-error")).toBe(true);
    expect(isFocused(result())).toBe(true);
    expect(saveBtn().disabled).toBe(false);
  });

  it("treats a network failure or timeout (status 0) as hub-down and keeps the input", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(lastCall(), failXhr(0));

    expect(input().value).toBe(WEBHOOK_URL);
    expect(result().textContent).toContain(
      "Could not reach the notification hub",
    );
  });

  it.each([
    [AdminActionErrorCodes.WEBHOOK_INVALID_URL, "That is not valid."],
    [AdminActionErrorCodes.INVALID_FORM_INPUT, "That request was not valid"],
    [AdminActionErrorCodes.WEBHOOK_HUB_ERROR, "Hub could not do it."],
  ])(
    "keeps the typed URL and shows the curated message for error code %i without re-rendering",
    (errorCode, message) => {
      typeUrl(WEBHOOK_URL);
      submitForm();
      rejectWith(lastCall(), failXhr(400, { errorCode, message }));

      expect(input().value).toBe(WEBHOOK_URL);
      expect(result().textContent).toBe(message);
      expect(isFocused(result())).toBe(true);
      expect(calls.length).toBe(1);
    },
  );

  it("falls back to the generic string when a failure carries no message", () => {
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(lastCall(), failXhr(500));

    expect(result().textContent).toBe("Action failed. Check the server logs.");
  });

  it("shows no message for a 429 the global handler took but re-enables the card", () => {
    vi.mocked(is429Handled).mockReturnValue(true);
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(lastCall(), failXhr(429));

    expect(result().textContent).toBe("Saving...");
    expect(saveBtn().disabled).toBe(false);
    expect(reloadBtn().disabled).toBe(false);
  });
});

describe("stale warning", () => {
  beforeEach(() => {
    mountPage([makeView({ state: "active" })], false);
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(
      lastCall(),
      failXhr(409, {
        errorCode: AdminActionErrorCodes.WEBHOOK_CHANGED_SINCE_LOAD,
        message: "changed",
        destination: makeView({ changedAt: NEWER_CHANGED }),
      }),
    );
  });

  it("clears Saving..., opens the warning, focuses it and keeps the typed URL", () => {
    expect(result().textContent).toBe("");
    expect(stale().hidden).toBe(false);
    expect(isFocused(stale())).toBe(true);
    expect(
      stale().querySelector(".admin-webhook-stale-detail")?.textContent,
    ).toContain("2026-12-16 11:30:00 UTC");
    expect(input().value).toBe(WEBHOOK_URL);
    expect(card().dataset.lastChangedAt).toBe(NEWER_CHANGED);
  });

  it("puts Reload first and disables Save and Send test while open", () => {
    const buttons = Array.from(stale().querySelectorAll("button"));
    expect(buttons[0].id).toBe(reloadBtn().id);
    expect(saveBtn().disabled).toBe(true);
    expect(testBtn().disabled).toBe(true);
    expect(reloadBtn().disabled).toBe(false);
    expect(anywayBtn().disabled).toBe(false);
  });

  it("keeps Save and Send test disabled after an in-flight request settles", () => {
    anywayBtn().click();
    rejectWith(
      lastCall(),
      failXhr(503, {
        errorCode: AdminActionErrorCodes.WEBHOOK_HUB_UNAVAILABLE,
      }),
    );

    expect(stale().hidden).toBe(false);
    expect(saveBtn().disabled).toBe(true);
    expect(testBtn().disabled).toBe(true);
    expect(anywayBtn().disabled).toBe(false);
  });

  it("Replace anyway sends overwrite true exactly once with the new token", () => {
    anywayBtn().click();
    anywayBtn().click();

    expect(calls.length).toBe(2);
    expect(lastCall().timeout).toBe(20000);
    expect(lastCall().data).toEqual({
      destination: CONTACT,
      webhook_url: WEBHOOK_URL,
      expected_last_changed_at: NEWER_CHANGED,
      overwrite: true,
    });
    expect(result().textContent).toBe("Saving...");

    resolveWith(
      lastCall(),
      stateResponse(
        makeView({ changedAt: "2026-12-16T12:00:00Z" }),
        "Webhook saved.",
      ),
    );

    expect(stale().hidden).toBe(true);
    expect(saveBtn().disabled).toBe(false);
    expect(isFocused(result())).toBe(true);
  });

  it("Reload clears the input and result, closes the warning and focuses the input", () => {
    reloadBtn().click();

    expect(result().textContent).toBe("Checking...");
    expect(isFocused(result())).toBe(true);
    expect(lastCall().type).toBe("get");
    expect(lastCall().url).toBe(`/admin/webhooks/state?destination=${CONTACT}`);
    expect(lastCall().timeout).toBe(10000);

    resolveWith(
      lastCall(),
      stateResponse(makeView({ changedAt: NEWER_CHANGED })),
    );

    expect(input().value).toBe("");
    expect(result().textContent).toBe("");
    expect(stale().hidden).toBe(true);
    expect(isFocused(input())).toBe(true);
    expect(saveBtn().disabled).toBe(false);
  });

  it("Reload focuses the result region when the re-rendered input is disabled", () => {
    reloadBtn().click();
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: true })),
    );

    expect(input().disabled).toBe(true);
    expect(isFocused(result())).toBe(true);
  });

  it("a failed Reload keeps the input and the open warning and shows hub-down", () => {
    reloadBtn().click();
    rejectWith(lastCall(), failXhr(0));

    expect(input().value).toBe(WEBHOOK_URL);
    expect(stale().hidden).toBe(false);
    expect(result().textContent).toContain(
      "Could not reach the notification hub",
    );
    expect(isFocused(result())).toBe(true);
    expect(card().dataset.pending).toBe("false");
    expect(reloadBtn().disabled).toBe(false);
  });
});

describe("stale 409 without a view", () => {
  it("keeps the typed URL and re-reads the card", () => {
    mountPage([makeView({ state: "active" })], false);
    typeUrl(WEBHOOK_URL);
    submitForm();
    rejectWith(
      lastCall(),
      failXhr(409, {
        errorCode: AdminActionErrorCodes.WEBHOOK_CHANGED_SINCE_LOAD,
        message: "changed",
      }),
    );

    expect(input().value).toBe(WEBHOOK_URL);
    expect(result().textContent).toBe("changed");
    expect(lastCall().type).toBe("get");
  });
});

describe("timestamps without an offset", () => {
  it("are read as UTC", () => {
    mountPage([makeView({ state: "not_set_up", pending: true })], false);
    typeUrl(WEBHOOK_URL);
    submitForm();
    resolveWith(
      lastCall(),
      stateResponse(makeView({ changedAt: "2026-12-16T11:30:00" })),
    );

    expect(
      card()
        .querySelector(".admin-webhook-last-changed")
        ?.textContent?.includes("2026-12-16 11:30:00 UTC"),
    ).toBe(true);
  });
});

describe("locked replace", () => {
  beforeEach(() => {
    mountPage([makeView({ state: "active" })]);
    typeUrl(WEBHOOK_URL);
    submitForm();
  });

  it("re-renders locked from the response body without a state GET", () => {
    rejectWith(
      lastCall(),
      failXhr(403, {
        errorCode: AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED,
        message: "server text",
        destination: makeView({ state: "disabled", locked: true }),
      }),
    );

    expect(result().textContent).toBe(
      "This destination was disabled by an operator. It cannot be changed here.",
    );
    expect(isFocused(result())).toBe(true);
    expect(calls.length).toBe(1);
    expect(card().querySelector(".admin-locked-badge")?.textContent).toBe(
      "Locked",
    );
    expect(saveBtn().disabled).toBe(true);
    expect(input().disabled).toBe(true);
  });

  it("falls back to a state GET when the body has no destination", () => {
    rejectWith(
      lastCall(),
      failXhr(403, {
        errorCode: AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED,
      }),
    );

    expect(calls.length).toBe(2);
    expect(lastCall().type).toBe("get");
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: true })),
    );

    expect(card().dataset.displayState).toBe("disabled");
    expect(result().textContent).toContain("disabled by an operator");
  });

  it("renders the card unknown when the fallback GET fails", () => {
    rejectWith(
      lastCall(),
      failXhr(403, {
        errorCode: AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED,
      }),
    );
    rejectWith(lastCall(), failXhr(0));

    expect(card().dataset.pending).toBe("unknown");
    expect(result().textContent).toContain("disabled by an operator");
    expect(result().textContent).toContain(
      "Could not refresh this destination",
    );
  });
});

describe("send test", () => {
  beforeEach(() => {
    mountPage([makeView({ state: "active" })], false);
  });

  it("posts the destination with a 30 s timeout and announces progress", () => {
    testBtn().click();

    expect(lastCall().url).toBe("/admin/webhooks/test");
    expect(lastCall().data).toEqual({ destination: CONTACT });
    expect(lastCall().timeout).toBe(30000);
    expect(result().textContent).toBe("Sending test...");
    expect(isFocused(result())).toBe(true);
    expect(testBtn().disabled).toBe(true);
    expect(saveBtn().disabled).toBe(true);
  });

  it.each([
    [
      "delivered",
      "Test message delivered (Discord answered 204).",
      "is-success",
    ],
    [
      "queued",
      "Test message queued. Delivery is still in progress.",
      "is-neutral",
    ],
    ["none", "Test message sent, but no delivery was reported.", "is-error"],
  ])(
    "renders the %s outcome and keeps focus on the region",
    (outcome, message, cssClass) => {
      testBtn().click();
      resolveWith(lastCall(), testResponse(outcome, message));

      expect(result().textContent).toBe(message);
      expect(result().classList.contains(cssClass)).toBe(true);
      expect(result().textContent?.includes("pending")).toBe(false);
      expect(isFocused(result())).toBe(true);
      expect(testBtn().disabled).toBe(false);
      expect(calls.length).toBe(1);
    },
  );

  it("keeps the input on a hub-down failure", () => {
    typeUrl(WEBHOOK_URL);
    testBtn().click();
    rejectWith(lastCall(), failXhr(0));

    expect(input().value).toBe(WEBHOOK_URL);
    expect(result().textContent).toContain(
      "Could not reach the notification hub",
    );
    expect(testBtn().disabled).toBe(false);
  });

  it.each([
    AdminActionErrorCodes.WEBHOOK_DISABLED,
    AdminActionErrorCodes.WEBHOOK_NOT_SET_UP,
  ])(
    "re-reads the card after a 409 with code %i and keeps the message",
    (errorCode) => {
      testBtn().click();
      rejectWith(
        lastCall(),
        failXhr(409, { errorCode, message: "Disabled now." }),
      );

      expect(result().textContent).toBe("Disabled now.");
      expect(calls.length).toBe(2);
      expect(lastCall().type).toBe("get");
      expect(lastCall().timeout).toBe(10000);
      expect(testBtn().disabled).toBe(true);

      resolveWith(
        lastCall(),
        stateResponse(makeView({ state: "disabled", locked: false })),
      );

      expect(result().textContent).toBe("Disabled now.");
      expect(card().querySelector(".admin-webhook-chip")?.textContent).toBe(
        "Disabled",
      );
      expect(testBtn().disabled).toBe(true);
      expect(isFocused(result())).toBe(true);
    },
  );

  it("shows the curated locked message and re-reads the card on a test lock", () => {
    testBtn().click();
    rejectWith(
      lastCall(),
      failXhr(403, {
        errorCode: AdminActionErrorCodes.WEBHOOK_OPERATOR_LOCKED,
      }),
    );

    expect(result().textContent).toContain("disabled by an operator");
    expect(lastCall().type).toBe("get");
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: true })),
    );

    expect(result().textContent).toContain("disabled by an operator");
    expect(saveBtn().disabled).toBe(true);
  });

  it("re-reads after a dead result and keeps the dead message", () => {
    testBtn().click();
    resolveWith(lastCall(), testResponse("dead", "Test failed."));
    expect(lastCall().type).toBe("get");
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: false })),
    );

    expect(result().textContent).toBe("Test failed.");
    expect(card().dataset.displayState).toBe("disabled");
    expect(testBtn().disabled).toBe(true);
    expect(calls.length).toBe(2);
  });

  it("re-checks once after about 2 s when a dead result still reads active", () => {
    vi.useFakeTimers();
    testBtn().click();
    resolveWith(lastCall(), testResponse("dead", "Test failed."));
    const deadTextNode = result().firstChild;
    resolveWith(lastCall(), stateResponse(makeView({ state: "active" })));

    const note = result().querySelector(".admin-webhook-result-note");
    expect(note?.textContent).toContain("still updating this destination");
    expect(result().firstChild === deadTextNode).toBe(true);
    expect(deadTextNode?.textContent).toBe("Test failed.");
    expect(calls.length).toBe(2);

    vi.advanceTimersByTime(2000);

    expect(calls.length).toBe(3);
    expect(lastCall().type).toBe("get");
    expect(lastCall().timeout).toBe(10000);
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: false })),
    );

    expect(result().querySelector(".admin-webhook-result-note")).toBeNull();
    expect(result().firstChild === deadTextNode).toBe(true);
    expect(deadTextNode?.textContent).toBe("Test failed.");
    expect(card().dataset.displayState).toBe("disabled");

    vi.advanceTimersByTime(10000);
    expect(calls.length).toBe(3);
  });

  it("cancels the re-check when a new action starts on the card", () => {
    vi.useFakeTimers();
    testBtn().click();
    resolveWith(lastCall(), testResponse("dead", "Test failed."));
    resolveWith(lastCall(), stateResponse(makeView({ state: "active" })));
    expect(calls.length).toBe(2);

    testBtn().click();
    expect(calls.length).toBe(3);
    vi.advanceTimersByTime(5000);

    expect(calls.length).toBe(3);
  });
});

describe("unknown card", () => {
  it("renders unknown after a failed follow-up read and recovers through Try again", () => {
    mountPage([
      makeView({ state: "not_set_up", pending: true }),
      makeView({ name: ACTIVITY, state: "active" }),
    ]);
    testBtn(ACTIVITY).click();
    rejectWith(
      lastCall(),
      failXhr(409, {
        errorCode: AdminActionErrorCodes.WEBHOOK_DISABLED,
        message: "Disabled now.",
      }),
    );
    rejectWith(lastCall(), failXhr(502));

    expect(result(ACTIVITY).textContent).toContain("Disabled now.");
    expect(result(ACTIVITY).textContent).toContain(
      "Could not refresh this destination",
    );
    expect(card(ACTIVITY).dataset.pending).toBe("unknown");
    expect(
      card(ACTIVITY).querySelector(".admin-webhook-chip")?.textContent,
    ).toBe("Unknown");
    expect(saveBtn(ACTIVITY).disabled).toBe(true);
    expect(testBtn(ACTIVITY).disabled).toBe(true);
    expect(input(ACTIVITY).disabled).toBe(true);
    expect(tryAgainBtn(ACTIVITY).hidden).toBe(false);
    expect(tryAgainBtn(ACTIVITY).disabled).toBe(false);
    expect(document.getElementById("AdminNavWebhooksBadge")).toBeNull();

    tryAgainBtn(ACTIVITY).click();
    expect(result(ACTIVITY).textContent).toBe("Checking...");
    expect(isFocused(result(ACTIVITY))).toBe(true);
    expect(tryAgainBtn(ACTIVITY).disabled).toBe(true);
    rejectWith(lastCall(), failXhr(0));

    expect(card(ACTIVITY).dataset.pending).toBe("unknown");
    expect(result(ACTIVITY).textContent).toContain(
      "Could not reach the notification hub",
    );
    expect(isFocused(result(ACTIVITY))).toBe(true);

    tryAgainBtn(ACTIVITY).click();
    resolveWith(
      lastCall(),
      stateResponse(makeView({ name: ACTIVITY, state: "active" })),
    );

    expect(card(ACTIVITY).dataset.pending).toBe("false");
    expect(result(ACTIVITY).textContent).toBe("");
    expect(isFocused(result(ACTIVITY))).toBe(true);
    expect(tryAgainBtn(ACTIVITY).hidden).toBe(true);
    expect(saveBtn(ACTIVITY).disabled).toBe(false);
    expect(document.getElementById("AdminNavWebhooksBadge")).toBeNull();
  });

  it("starts unknown from the page and clears last-changed data when the view has none", () => {
    mountPage([
      makeView({ state: "unknown", pending: false, changedAt: null }),
    ]);

    expect(tryAgainBtn().hidden).toBe(false);
    expect(saveBtn().disabled).toBe(true);
    tryAgainBtn().click();
    expect(lastCall().timeout).toBe(10000);
    resolveWith(
      lastCall(),
      stateResponse(
        makeView({ state: "unknown", pending: false, changedAt: null }),
      ),
    );

    expect(card().dataset.lastChangedAt).toBe("");
    expect(card().querySelector(".admin-webhook-last-changed")).toBeNull();
    expect(card().dataset.pending).toBe("unknown");
  });
});

describe("renderCard", () => {
  it("keeps the typed value and focus across a re-render", () => {
    mountPage([makeView({ state: "active" })], false);
    typeUrl("typed");
    testBtn().click();
    rejectWith(
      lastCall(),
      failXhr(409, {
        errorCode: AdminActionErrorCodes.WEBHOOK_DISABLED,
        message: "Disabled now.",
      }),
    );
    input().focus();
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: false })),
    );

    expect(input().value).toBe("typed");
    expect(isFocused(input())).toBe(true);
    expect(saveBtn().textContent).toBe("Replace and enable");
    expect(saveBtn().disabled).toBe(false);
    expect(testBtn().disabled).toBe(true);
    expect(el("#AdminWebhookHint-" + CONTACT).textContent).toBe(
      "Test is available once the destination is active",
    );
  });

  it("toggles controls to locked when the view is locked", () => {
    mountPage([makeView({ state: "active" })], false);
    typeUrl("typed");
    testBtn().click();
    resolveWith(lastCall(), testResponse("dead", "Test failed."));
    resolveWith(
      lastCall(),
      stateResponse(makeView({ state: "disabled", locked: true })),
    );

    expect(input().value).toBe("typed");
    expect(input().disabled).toBe(true);
    expect(saveBtn().disabled).toBe(true);
    expect(testBtn().disabled).toBe(true);
    expect(card().querySelector(".admin-webhook-note")?.textContent).toContain(
      "An operator disabled this destination",
    );
    expect(el("#AdminWebhookHint-" + CONTACT).hidden).toBe(false);
  });

  it("renders no empty note when re-rendering to the active state", () => {
    mountPage([makeView({ state: "not_set_up", pending: true })], false);
    typeUrl(WEBHOOK_URL);
    submitForm();
    resolveWith(lastCall(), stateResponse(makeView({ state: "active" })));

    expect(card().dataset.displayState).toBe("active");
    expect(card().querySelectorAll(".admin-webhook-note").length).toBe(0);
  });
});
