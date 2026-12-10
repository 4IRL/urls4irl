import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { APP_CONFIG } from "../../../lib/config.js";
import { UI_EVENTS } from "../../../types/metrics-events.js";
import {
  isOptionsEntryActive,
  resetSearchEntryState,
} from "../search-entry.js";
import {
  CROSS_UTUB_SEARCH_CLOSE_TARGET,
  CROSS_UTUB_SEARCH_CLOSE_TRIGGER,
  CROSS_UTUB_SEARCH_OPEN_TARGET,
  CROSS_UTUB_SEARCH_REFRESH_TARGET,
  CROSS_UTUB_SEARCH_RESULT_ACCESS_TARGET,
  CROSS_UTUB_SEARCH_RESULT_ACCESS_TRIGGER,
} from "../../../types/metrics-dim-values.js";

const { mockMetricsClient } = await vi.hoisted(
  async () => await import("../../../__tests__/helpers/mock-metrics-client.js"),
);

vi.mock("../../../lib/metrics-client.js", () => mockMetricsClient());

vi.mock("../../../lib/ajax.js", () => ({
  ajaxCall: vi.fn(),
  is429Handled: vi.fn(() => false),
}));

vi.mock("../render.js", () => ({
  renderSearchResults: vi.fn(),
}));

vi.mock("../../../store/app-store.js", () => ({
  getState: vi.fn(() => ({ utubs: [{ id: 1 }], activeUTubID: null })),
  setState: vi.fn(),
}));

vi.mock("../../mobile.js", () => ({
  isMobile: vi.fn(() => false),
  setMobileUIWhenUTubSelectedOrURLNavSelected: vi.fn(),
  setMobileUIWhenUTubNotSelectedOrUTubDeleted: vi.fn(),
}));

vi.mock("../../utubs/search.js", () => ({
  resetUTubSearch: vi.fn(),
}));

vi.mock("../../utubs/selectors.js", () => ({
  selectUTub: vi.fn(),
  getSelectedUTubInfo: vi.fn(),
  pushUTubHistoryState: vi.fn(),
}));

vi.mock("../../urls/cards/selection.js", () => ({
  selectURLCard: vi.fn(),
}));

vi.mock("../../utubs/utils.js", () => ({
  getAllUTubs: vi.fn(),
}));

vi.mock("../../utubs/deck.js", () => ({
  buildUTubDeck: vi.fn(),
}));

vi.mock("../../utubs/list-preferences.js", () => ({
  getPrefsVersion: vi.fn(() => 0),
  reseedListPreferences: vi.fn(),
  syncDeckOrderToStoreSort: vi.fn(),
}));

const $ = window.jQuery;

const SEARCH_MODE_HTML = `
  <button id="toCrossUtubSearch" class="hidden" aria-label="Search all UTubs" aria-expanded="false">
    <span id="crossSearchTriggerOpenIcon"></span>
  </button>
  <button id="navReturnHome" class="hidden"></button>
  <div id="leftPanel" class="panel"></div>
  <button id="toUTubs"></button>
  <button id="toURLs"></button>
  <button id="toMembers"></button>
  <button id="toTags"></button>
  <div id="crossUtubSearchMode" class="cross-search-hidden">
    <button id="crossUtubSearchBack" type="button"></button>
    <div id="crossUtubSearchInputWrap"><input id="crossUtubSearchInput" type="search" /><button id="crossUtubSearchClear" class="hidden"></button></div>
    <button id="crossUtubSearchSubmit" disabled><span class="crossSearchSubmitIcon"></span><span class="crossSearchRefreshIcon hidden"></span></button>
    <div id="crossUtubSearchFieldControls"></div>
    <span id="crossUtubSearchAnnouncement"></span>
    <div id="crossUtubSearchResults"></div>
    <p id="crossUtubSearchNoResults" class="hidden"></p>
    <p id="crossUtubSearchShortQuery" class="hidden"></p>
  </div>
  <div id="crossUtubSearchSettingsModal"></div>
`;

function buildDoneXhr(results: unknown[]): JQuery.jqXHR {
  return {
    done: vi.fn(function (
      this: JQuery.jqXHR,
      cb: (data: { results: unknown[] }) => void,
    ) {
      cb({ results });
      return this;
    }),
    fail: vi.fn().mockReturnThis(),
    always: vi.fn().mockReturnThis(),
    abort: vi.fn(),
  } as unknown as JQuery.jqXHR;
}

function buildFailXhr(status: number): JQuery.jqXHR {
  return {
    done: vi.fn().mockReturnThis(),
    fail: vi.fn(function (
      this: JQuery.jqXHR,
      cb: (xhr: { status: number; responseJSON?: unknown }) => void,
    ) {
      cb({ status });
      return this;
    }),
    always: vi.fn().mockReturnThis(),
    abort: vi.fn(),
  } as unknown as JQuery.jqXHR;
}

describe("cross-utub-search — mode mechanics", () => {
  beforeEach(async () => {
    document.body.innerHTML = SEARCH_MODE_HTML;
    vi.clearAllMocks();
    // Reset module-scoped search-mode state between tests.
    const { exitCrossUtubSearchMode } = await import("../cross-utub-search.js");
    exitCrossUtubSearchMode({
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.HISTORY_NAV,
    });
    history.replaceState(null, "", "/");
    resetSearchEntryState();
  });

  afterEach(() => {
    document.body.innerHTML = "";
    vi.useRealTimers();
  });

  it("(a) Cmd/Ctrl+K opens search mode, focuses input, emits OPEN", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { initCrossUtubSearch } = await import("../cross-utub-search.js");
    initCrossUtubSearch();

    const event = $.Event("keydown.crossSearchOpen", {
      key: "k",
      metaKey: true,
    });
    $(document).trigger(event);

    const mode = $("#crossUtubSearchMode");
    expect(mode.hasClass("cross-search-visible")).toBe(true);
    expect(mode.hasClass("cross-search-hidden")).toBe(false);
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_OPEN,
      target: CROSS_UTUB_SEARCH_OPEN_TARGET.CROSS_UTUB,
    });
  });

  it("(b) typing does NOT fetch; clicking submit fetches once with the right URL and renders results", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([{ utubID: 1, utubName: "A", urls: [] }]),
    );
    const { renderSearchResults } = await import("../render.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    // Typing alone never fires a request (the per-keystroke debounce is gone).
    $("#crossUtubSearchInput").val("alpha").trigger("input");
    expect(ajaxCall).not.toHaveBeenCalled();

    $("#crossUtubSearchSubmit").trigger("click");

    expect(ajaxCall).toHaveBeenCalledTimes(1);
    const calledUrl = (ajaxCall as unknown as ReturnType<typeof vi.fn>).mock
      .calls[0][1] as string;
    expect(calledUrl).toBe(`${APP_CONFIG.routes.crossUtubSearch}?q=alpha`);
    expect(renderSearchResults).toHaveBeenCalledWith({
      results: [{ utubID: 1, utubName: "A", urls: [] }],
      query: "alpha",
    });
  });

  it("(b1) pressing Enter in the input fetches once", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([]),
    );
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);

    expect(ajaxCall).toHaveBeenCalledTimes(1);
    const calledUrl = (ajaxCall as unknown as ReturnType<typeof vi.fn>).mock
      .calls[0][1] as string;
    expect(calledUrl).toBe(`${APP_CONFIG.routes.crossUtubSearch}?q=alpha`);
  });

  it("(b1a) spamming Enter aborts each in-flight request so only the last survives", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    const xhr1 = buildDoneXhr([]);
    const xhr2 = buildDoneXhr([]);
    const xhr3 = buildDoneXhr([]);
    (ajaxCall as unknown as ReturnType<typeof vi.fn>)
      .mockReturnValueOnce(xhr1)
      .mockReturnValueOnce(xhr2)
      .mockReturnValueOnce(xhr3);
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);
    $("#crossUtubSearchInput").trigger(enter);
    $("#crossUtubSearchInput").trigger(enter);

    // Each press starts a request, but every predecessor is aborted; only the
    // final request is left running.
    expect(ajaxCall).toHaveBeenCalledTimes(3);
    expect(xhr1.abort).toHaveBeenCalledTimes(1);
    expect(xhr2.abort).toHaveBeenCalledTimes(1);
    expect(xhr3.abort).not.toHaveBeenCalled();
  });

  it("(b1b) an aborted request (status 0) renders nothing and shows no error", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildFailXhr(0),
    );
    const { renderSearchResults } = await import("../render.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);

    expect(renderSearchResults).not.toHaveBeenCalled();
    expect($("#crossUtubSearchNoResults").hasClass("hidden")).toBe(true);
  });

  it("(b1c) exiting search mode aborts the in-flight request", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    const xhr = buildDoneXhr([]);
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(xhr);
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      exitCrossUtubSearchMode,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);

    exitCrossUtubSearchMode({
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.ESCAPE_KEY,
    });

    expect(xhr.abort).toHaveBeenCalledTimes(1);
  });

  it("(b1d) a completed request clears _inFlight via .always, so the next submit does NOT abort it", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    // jQuery fires .always AFTER the request settles, not during chaining, so
    // capture the production callback and invoke it once the first submit has
    // assigned _inFlight — mirroring a real async completion. (buildDoneXhr's
    // .always only returns this and never nulls _inFlight.)
    let firstAlwaysCallback: (() => void) | null = null;
    function buildSettlingXhr(
      onAlways: (cb: () => void) => void,
    ): JQuery.jqXHR {
      return {
        done: vi.fn().mockReturnThis(),
        fail: vi.fn().mockReturnThis(),
        always: vi.fn(function (this: JQuery.jqXHR, cb: () => void) {
          onAlways(cb);
          return this;
        }),
        abort: vi.fn(),
      } as unknown as JQuery.jqXHR;
    }
    const xhr1 = buildSettlingXhr((cb) => {
      firstAlwaysCallback = cb;
    });
    const xhr2 = buildSettlingXhr(() => {});
    (ajaxCall as unknown as ReturnType<typeof vi.fn>)
      .mockReturnValueOnce(xhr1)
      .mockReturnValueOnce(xhr2);
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);

    // The first request settles (its .always runs, nulling _inFlight) before
    // the second submit fires.
    firstAlwaysCallback!();
    $("#crossUtubSearchInput").trigger(enter);

    // _inFlight was already null when the second submit ran, so the first
    // request's abort was never called.
    expect(ajaxCall).toHaveBeenCalledTimes(2);
    expect(xhr1.abort).not.toHaveBeenCalled();
    expect(xhr2.abort).not.toHaveBeenCalled();
  });

  it("(b1e) the initCrossUtubSearch viewport-reset closure aborts the in-flight request", async () => {
    // initCrossUtubSearch binds a breakpoint `change` listener that resets
    // search-mode state directly (it does NOT call exitCrossUtubSearchMode, to
    // avoid listener registration-order coupling with mobile.ts). Capture that
    // reset closure off matchMedia, fire a request via Enter, then invoke the
    // closure and assert it aborts the in-flight request exactly once.
    let resetClosure: (() => void) | null = null;
    const matchMediaSpy = vi.spyOn(window, "matchMedia").mockReturnValue({
      addEventListener: (
        _event: string,
        listener: EventListenerOrEventListenerObject,
      ) => {
        resetClosure = listener as () => void;
      },
      removeEventListener: vi.fn(),
    } as unknown as MediaQueryList);

    const { ajaxCall } = await import("../../../lib/ajax.js");
    const xhr = buildDoneXhr([]);
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(xhr);
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    const enter = $.Event("keydown.crossSearchSubmit", { key: "Enter" });
    $("#crossUtubSearchInput").trigger(enter);

    resetClosure!();

    expect(xhr.abort).toHaveBeenCalledTimes(1);

    matchMediaSpy.mockRestore();
  });

  it("(b1f) entering search mode emits CROSS_UTUB_SEARCH_VISIBILITY_CHANGED with active:true", async () => {
    const { AppEvents, on } = await import("../../../lib/event-bus.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();

    const handler = vi.fn();
    const unsubscribe = on(
      AppEvents.CROSS_UTUB_SEARCH_VISIBILITY_CHANGED,
      handler,
    );
    enterCrossUtubSearchMode();
    unsubscribe();

    expect(handler).toHaveBeenCalledWith({ active: true });
  });

  it("(b1g) exiting search mode emits CROSS_UTUB_SEARCH_VISIBILITY_CHANGED with active:false", async () => {
    const { AppEvents, on } = await import("../../../lib/event-bus.js");
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      exitCrossUtubSearchMode,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const handler = vi.fn();
    const unsubscribe = on(
      AppEvents.CROSS_UTUB_SEARCH_VISIBILITY_CHANGED,
      handler,
    );
    exitCrossUtubSearchMode({
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.ESCAPE_KEY,
    });
    unsubscribe();

    expect(handler).toHaveBeenCalledWith({ active: false });
  });

  it("(b1h) the breakpoint-change closure emits CROSS_UTUB_SEARCH_VISIBILITY_CHANGED with active:false", async () => {
    let resetClosure: (() => void) | null = null;
    const matchMediaSpy = vi.spyOn(window, "matchMedia").mockReturnValue({
      addEventListener: (
        _event: string,
        listener: EventListenerOrEventListenerObject,
      ) => {
        resetClosure = listener as () => void;
      },
      removeEventListener: vi.fn(),
    } as unknown as MediaQueryList);

    const { AppEvents, on } = await import("../../../lib/event-bus.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const handler = vi.fn();
    const unsubscribe = on(
      AppEvents.CROSS_UTUB_SEARCH_VISIBILITY_CHANGED,
      handler,
    );
    resetClosure!();
    unsubscribe();

    expect(handler).toHaveBeenCalledWith({ active: false });

    matchMediaSpy.mockRestore();
  });

  it("(b2) a non-default field selection appends the &fields= query param", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([{ utubID: 1, utubName: "A", urls: [] }]),
    );
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      performCrossUtubSearch,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    performCrossUtubSearch({ query: "alpha", fields: ["title"] });

    expect(ajaxCall).toHaveBeenCalledTimes(1);
    const calledUrl = (ajaxCall as unknown as ReturnType<typeof vi.fn>).mock
      .calls[0][1] as string;
    expect(calledUrl).toBe(
      `${APP_CONFIG.routes.crossUtubSearch}?q=alpha&fields=title`,
    );
  });

  it("(c) empty result set shows the no-results state", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([]),
    );
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("zzz").trigger("input");
    $("#crossUtubSearchSubmit").trigger("click");

    expect($("#crossUtubSearchNoResults").hasClass("hidden")).toBe(false);
  });

  it("(d) is429Handled true early-returns without rendering", async () => {
    vi.useFakeTimers();
    const ajaxModule = await import("../../../lib/ajax.js");
    (
      ajaxModule.is429Handled as unknown as ReturnType<typeof vi.fn>
    ).mockReturnValue(true);
    (
      ajaxModule.ajaxCall as unknown as ReturnType<typeof vi.fn>
    ).mockReturnValue(buildFailXhr(429));
    const { renderSearchResults } = await import("../render.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    $("#crossUtubSearchSubmit").trigger("click");

    expect(renderSearchResults).not.toHaveBeenCalled();
    expect($("#crossUtubSearchNoResults").hasClass("hidden")).toBe(true);
  });

  it("(d2) a 400 error response shows the no-results state", async () => {
    const ajaxModule = await import("../../../lib/ajax.js");
    (
      ajaxModule.is429Handled as unknown as ReturnType<typeof vi.fn>
    ).mockReturnValue(false);
    (
      ajaxModule.ajaxCall as unknown as ReturnType<typeof vi.fn>
    ).mockReturnValue(buildFailXhr(400));
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    $("#crossUtubSearchSubmit").trigger("click");

    expect($("#crossUtubSearchNoResults").hasClass("hidden")).toBe(false);
  });

  it("(e) ESC closes the mode and emits CLOSE", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    const event = $.Event("keydown.crossSearchEsc", { key: "Escape" });
    $(document).trigger(event);

    const mode = $("#crossUtubSearchMode");
    expect(mode.hasClass("cross-search-hidden")).toBe(true);
    expect(mode.hasClass("cross-search-visible")).toBe(false);
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_CLOSE,
      target: CROSS_UTUB_SEARCH_CLOSE_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.ESCAPE_KEY,
    });
  });

  it("(e2) ESC does not close the mode while the panel settings popover is open", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    const { setPanelSettingsOpen } =
      await import("../../panel-settings/state.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    setPanelSettingsOpen({ open: true });
    try {
      $(document).trigger($.Event("keydown.crossSearchEsc", { key: "Escape" }));
    } finally {
      setPanelSettingsOpen({ open: false });
    }

    expect($("#crossUtubSearchMode").hasClass("cross-search-visible")).toBe(
      true,
    );
  });

  it("(f) the navbar trigger stays a plain magnifier and only aria-expanded tracks open/close", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();

    const trigger = $("#toCrossUtubSearch");
    expect(trigger.attr("aria-expanded")).toBe("false");

    enterCrossUtubSearchMode();
    expect(trigger.attr("aria-expanded")).toBe("true");
    expect($("#crossSearchTriggerOpenIcon").hasClass("hidden")).toBe(false);

    const event = $.Event("keydown.crossSearchEsc", { key: "Escape" });
    $(document).trigger(event);
    expect(trigger.attr("aria-expanded")).toBe("false");
  });

  it("(f1) the back arrow closes search with the back_arrow trigger and returns focus to the trigger", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    $("#crossUtubSearchBack").trigger("click");

    expect($("#crossUtubSearchMode").hasClass("cross-search-hidden")).toBe(
      true,
    );
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_CLOSE,
      target: CROSS_UTUB_SEARCH_CLOSE_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.BACK_ARROW,
    });
    expect(document.activeElement === $("#toCrossUtubSearch")[0]).toBe(true);
  });

  it("(f2) the submit button is disabled when empty and enabled once text is typed", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const submit = $("#crossUtubSearchSubmit");
    expect(submit.prop("disabled")).toBe(true);

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    expect(submit.prop("disabled")).toBe(false);

    $("#crossUtubSearchInput").val("").trigger("input");
    expect(submit.prop("disabled")).toBe(true);
  });

  it("(f3) after a search the submit button morphs to Refresh; re-submitting re-runs the query and emits REFRESH; editing flips back to Search", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([]),
    );
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    $("#crossUtubSearchSubmit").trigger("click");

    // Now in Refresh state: refresh glyph shown, search glyph hidden.
    const submit = $("#crossUtubSearchSubmit");
    expect(submit.find(".crossSearchRefreshIcon").hasClass("hidden")).toBe(
      false,
    );
    expect(submit.find(".crossSearchSubmitIcon").hasClass("hidden")).toBe(true);
    expect(submit.attr("aria-label")).toBe(
      APP_CONFIG.strings.CROSS_SEARCH_REFRESH_LABEL,
    );

    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();
    submit.trigger("click");

    // Re-running the identical query fires a second request and records REFRESH.
    expect(ajaxCall).toHaveBeenCalledTimes(2);
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_REFRESH,
      target: CROSS_UTUB_SEARCH_REFRESH_TARGET.CROSS_UTUB,
    });

    // Editing the query away from the last-submitted value flips back to Search.
    $("#crossUtubSearchInput").val("alphab").trigger("input");
    expect(submit.find(".crossSearchSubmitIcon").hasClass("hidden")).toBe(
      false,
    );
    expect(submit.find(".crossSearchRefreshIcon").hasClass("hidden")).toBe(
      true,
    );
  });

  it("(h) clicking the navbar trigger while open toggles the mode closed and emits CLOSE with the trigger_icon trigger", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    $("#toCrossUtubSearch").trigger("click");

    const mode = $("#crossUtubSearchMode");
    expect(mode.hasClass("cross-search-hidden")).toBe(true);
    expect(mode.hasClass("cross-search-visible")).toBe(false);
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_CLOSE,
      target: CROSS_UTUB_SEARCH_CLOSE_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.TRIGGER_ICON,
    });
  });

  it("(h2) opening search reveals the hamburger Return Home item; closing hides it", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();

    expect($("#navReturnHome").hasClass("hidden")).toBe(true);
    enterCrossUtubSearchMode();
    expect($("#navReturnHome").hasClass("hidden")).toBe(false);

    const event = $.Event("keydown.crossSearchEsc", { key: "Escape" });
    $(document).trigger(event);
    expect($("#navReturnHome").hasClass("hidden")).toBe(true);
  });

  it("(i) typing shows the clear button; clicking it clears the input and re-hides the button", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const clearButton = $("#crossUtubSearchClear");
    expect(clearButton.hasClass("hidden")).toBe(true);

    $("#crossUtubSearchInput").val("alpha").trigger("input");
    expect(clearButton.hasClass("hidden")).toBe(false);

    clearButton.trigger("click");

    expect($("#crossUtubSearchInput").val()).toBe("");
    expect($("#crossUtubSearchClear").hasClass("hidden")).toBe(true);
  });

  it("(g) clicking a result card exits mode, selects the UTub, and selects the URL card after UTUB_SELECTED", async () => {
    // Partial-mock the event bus: keep the real on/emit so the one-shot
    // subscription wired by the click handler actually fires, but the rest of
    // the module is shared with cross-utub-search.ts via importActual.
    const eventBus = await vi.importActual<
      typeof import("../../../lib/event-bus.js")
    >("../../../lib/event-bus.js");
    const { selectUTub } = await import("../../utubs/selectors.js");
    const { selectURLCard } = await import("../../urls/cards/selection.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    // A rendered result card plus the UTub selector the click handler locates,
    // and the target .urlRow the URL deck would render once UTUB_SELECTED fires.
    const targetUtubID = 7;
    const targetUrlID = 42;
    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="${targetUtubID}" data-utub-url-id="${targetUrlID}"></div>`,
    );
    $(document.body).append(
      `<div class="UTubSelector" utubid="${targetUtubID}"></div>` +
        `<div class="urlRow" utuburlid="${targetUrlID}"></div>`,
    );

    $(`.crossSearchHitCard[data-utub-id="${targetUtubID}"]`).trigger("click");

    // Mode exits and the source UTub is selected via its selector element.
    expect($("#crossUtubSearchMode").hasClass("cross-search-hidden")).toBe(
      true,
    );
    expect(selectUTub).toHaveBeenCalledTimes(1);
    const selectUTubCall = (selectUTub as unknown as ReturnType<typeof vi.fn>)
      .mock.calls[0];
    expect(selectUTubCall[0]).toBe(targetUtubID);

    // The URL card is NOT selected synchronously — only after UTUB_SELECTED.
    expect(selectURLCard).not.toHaveBeenCalled();

    eventBus.emit(eventBus.AppEvents.UTUB_SELECTED, {
      utubID: targetUtubID,
      utubName: "Seven",
      urls: [],
      tags: [],
      members: [],
      utubOwnerID: 1,
      isCurrentUserOwner: true,
      currentUserID: 1,
    });

    expect(selectURLCard).toHaveBeenCalledTimes(1);
    const selectedCard = (selectURLCard as unknown as ReturnType<typeof vi.fn>)
      .mock.calls[0][0] as JQuery;
    expect(selectedCard.attr("utuburlid")).toBe(String(targetUrlID));
  });

  it("(g1) a result card whose UTub row is missing rebuilds the deck: captures the prefs version first, reseeds before the build, syncs the order after", async () => {
    const { getAllUTubs } = await import("../../utubs/utils.js");
    const { buildUTubDeck } = await import("../../utubs/deck.js");
    const { getPrefsVersion, reseedListPreferences, syncDeckOrderToStoreSort } =
      await import("../../utubs/list-preferences.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const preferences = { utubSort: "name_az" };
    vi.mocked(getPrefsVersion).mockReturnValue(5);
    vi.mocked(getAllUTubs).mockReturnValue(
      Promise.resolve({ utubs: [], preferences }) as never,
    );

    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="9" data-utub-url-id="1"></div>`,
    );
    $(`.crossSearchHitCard[data-utub-id="9"]`).trigger("click");

    await vi.waitFor(() => expect(syncDeckOrderToStoreSort).toHaveBeenCalled());

    expect(vi.mocked(getPrefsVersion).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(getAllUTubs).mock.invocationCallOrder[0],
    );
    expect(reseedListPreferences).toHaveBeenCalledWith({
      preferences,
      capturedVersion: 5,
    });
    expect(
      vi.mocked(reseedListPreferences).mock.invocationCallOrder[0],
    ).toBeLessThan(vi.mocked(buildUTubDeck).mock.invocationCallOrder[0]);
    expect(vi.mocked(buildUTubDeck).mock.invocationCallOrder[0]).toBeLessThan(
      vi.mocked(syncDeckOrderToStoreSort).mock.invocationCallOrder[0],
    );
    expect(syncDeckOrderToStoreSort).toHaveBeenCalledWith({
      responseSort: "name_az",
    });
  });

  it("(g2) clicking a result card whose UTub is already active selects the URL card synchronously without selecting the UTub", async () => {
    const { getState } = await import("../../../store/app-store.js");
    const { selectUTub } = await import("../../utubs/selectors.js");
    const { selectURLCard } = await import("../../urls/cards/selection.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    // The deck is already built for the hit card's UTub: activeUTubID matches.
    const targetUtubID = 7;
    const targetUrlID = 42;
    (getState as unknown as ReturnType<typeof vi.fn>).mockReturnValueOnce({
      utubs: [{ id: targetUtubID }],
      activeUTubID: targetUtubID,
    });

    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="${targetUtubID}" data-utub-url-id="${targetUrlID}"></div>`,
    );
    $(document.body).append(
      `<div class="urlRow" utuburlid="${targetUrlID}"></div>`,
    );

    $(`.crossSearchHitCard[data-utub-id="${targetUtubID}"]`).trigger("click");

    // Mode exits and the URL card is selected synchronously — no UTUB_SELECTED
    // emission is awaited and the already-active UTub is not re-selected.
    expect($("#crossUtubSearchMode").hasClass("cross-search-hidden")).toBe(
      true,
    );
    expect(selectUTub).not.toHaveBeenCalled();
    expect(selectURLCard).toHaveBeenCalledTimes(1);
    const selectedCard = (selectURLCard as unknown as ReturnType<typeof vi.fn>)
      .mock.calls[0][0] as JQuery;
    expect(selectedCard.attr("utuburlid")).toBe(String(targetUrlID));
  });

  it("(g3) clicking a result card records the search in browser history before navigating", async () => {
    const replaceStateSpy = vi.spyOn(window.history, "replaceState");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const targetUtubID = 7;
    const targetUrlID = 42;
    $("#crossUtubSearchInput").val("cats");
    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="${targetUtubID}" data-utub-url-id="${targetUrlID}"></div>`,
    );
    $(document.body).append(
      `<div class="UTubSelector" utubid="${targetUtubID}"></div>` +
        `<div class="urlRow" utuburlid="${targetUrlID}"></div>`,
    );

    $(`.crossSearchHitCard[data-utub-id="${targetUtubID}"]`).trigger("click");

    // The overlay's own entry becomes a crossSearch entry carrying the query +
    // current field order so popstate can re-run it on Back (no extra entry).
    expect(replaceStateSpy).toHaveBeenCalledWith(
      { crossSearch: { query: "cats", fields: ["url", "title", "tag"] } },
      "",
      "/home",
    );

    replaceStateSpy.mockRestore();
  });

  it("(g4) the already-active fast-path also pushes a UTub entry so Back lands on the search entry", async () => {
    const replaceStateSpy = vi.spyOn(window.history, "replaceState");
    const { getState } = await import("../../../store/app-store.js");
    const { pushUTubHistoryState } = await import("../../utubs/selectors.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const targetUtubID = 7;
    const targetUrlID = 42;
    (getState as unknown as ReturnType<typeof vi.fn>).mockReturnValueOnce({
      utubs: [{ id: targetUtubID }],
      activeUTubID: targetUtubID,
    });
    $("#crossUtubSearchInput").val("cats");
    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="${targetUtubID}" data-utub-url-id="${targetUrlID}"></div>`,
    );
    $(document.body).append(
      `<div class="urlRow" utuburlid="${targetUrlID}"></div>`,
    );

    $(`.crossSearchHitCard[data-utub-id="${targetUtubID}"]`).trigger("click");

    expect(replaceStateSpy).toHaveBeenCalledWith(
      { crossSearch: { query: "cats", fields: ["url", "title", "tag"] } },
      "",
      "/home",
    );
    expect(pushUTubHistoryState).toHaveBeenCalledWith(targetUtubID);

    replaceStateSpy.mockRestore();
  });

  it("(g5) restoreCrossUtubSearchFromHistory re-opens the mode and re-runs the saved query with its fields", async () => {
    const { ajaxCall } = await import("../../../lib/ajax.js");
    (ajaxCall as unknown as ReturnType<typeof vi.fn>).mockReturnValue(
      buildDoneXhr([]),
    );
    const { initCrossUtubSearch, restoreCrossUtubSearchFromHistory } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();

    restoreCrossUtubSearchFromHistory({ query: "dogs", fields: ["title"] });

    // Mode is visible, the input carries the restored query, and the query is
    // re-fetched immediately with the saved (non-default) field order applied.
    expect($("#crossUtubSearchMode").hasClass("cross-search-visible")).toBe(
      true,
    );
    expect($("#crossUtubSearchInput").val()).toBe("dogs");
    expect(ajaxCall).toHaveBeenCalledTimes(1);
    const calledUrl = (ajaxCall as unknown as ReturnType<typeof vi.fn>).mock
      .calls[0][1] as string;
    expect(calledUrl).toContain("q=dogs");
    expect(calledUrl).toContain("fields=title");
  });

  // render.js is mocked, so each result-access test builds the card DOM by
  // hand: a live URL text link (.crossSearchUrl) and the corner go-to icon
  // (.crossSearchGoTo), both http hrefs, nested inside a result card.
  function buildResultCardWithLinks(): void {
    $("#crossUtubSearchResults").html(
      `<div class="crossSearchHitCard" data-utub-id="7" data-utub-url-id="42">` +
        `<a class="crossSearchUrl" href="https://example.com" target="_blank" rel="noopener noreferrer">https://example.com</a>` +
        `<a class="crossSearchGoTo" href="https://example.com" target="_blank" rel="noopener noreferrer" aria-label="Open this URL in a new tab"></a>` +
        `</div>`,
    );
  }

  it("(j) clicking the result URL text emits RESULT_ACCESS with the url_text trigger and does not navigate", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { selectUTub } = await import("../../utubs/selectors.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    buildResultCardWithLinks();
    $(".crossSearchUrl").trigger("click");

    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_RESULT_ACCESS,
      target: CROSS_UTUB_SEARCH_RESULT_ACCESS_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_RESULT_ACCESS_TRIGGER.URL_TEXT,
    });
    // The URL handler stops propagation, so the card's navigate handler never
    // runs and the source UTub is not selected.
    expect(selectUTub).not.toHaveBeenCalled();
  });

  it("(k) clicking the corner go-to icon emits RESULT_ACCESS with the corner_button trigger and does not navigate", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const { selectUTub } = await import("../../utubs/selectors.js");
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    buildResultCardWithLinks();
    $(".crossSearchGoTo").trigger("click");

    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_RESULT_ACCESS,
      target: CROSS_UTUB_SEARCH_RESULT_ACCESS_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_RESULT_ACCESS_TRIGGER.CORNER_BUTTON,
    });
    // The corner-icon handler stops propagation, so the card's navigate handler
    // never runs and the source UTub is not selected.
    expect(selectUTub).not.toHaveBeenCalled();
  });
});

describe("cross-utub-search — browser history entry", () => {
  let pushSpy: ReturnType<typeof vi.spyOn>;
  let backSpy: ReturnType<typeof vi.spyOn>;
  let modalStub: ReturnType<typeof vi.fn>;

  beforeEach(async () => {
    document.body.innerHTML = SEARCH_MODE_HTML;
    vi.clearAllMocks();
    const { exitCrossUtubSearchMode } = await import("../cross-utub-search.js");
    exitCrossUtubSearchMode({
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.HISTORY_NAV,
    });
    resetSearchEntryState();
    history.replaceState({ UTubID: 4, mobilePanel: "urls" }, "", "/home");
    pushSpy = vi.spyOn(window.history, "pushState");
    backSpy = vi.spyOn(window.history, "back").mockImplementation(() => {});
    modalStub = vi.fn();
    ($.fn as unknown as Record<string, unknown>).modal = modalStub;
  });

  afterEach(() => {
    pushSpy.mockRestore();
    backSpy.mockRestore();
    document.body.innerHTML = "";
  });

  it("opening pushes exactly one entry; the back arrow pops it exactly once", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();

    enterCrossUtubSearchMode();
    expect(pushSpy).toHaveBeenCalledTimes(1);
    expect(history.state.crossSearchOpen).toBe(true);

    $("#crossUtubSearchBack").trigger("click");
    expect(backSpy).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["Escape key", "escape"],
    ["navbar trigger", "trigger"],
    ["Return Home", "home"],
  ])("closing via the %s pops the entry once", async (_label, how) => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      exitCrossUtubSearchMode,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    if (how === "escape") {
      $(document).trigger($.Event("keydown.crossSearchEsc", { key: "Escape" }));
    } else if (how === "trigger") {
      $("#toCrossUtubSearch").trigger("click");
    } else {
      exitCrossUtubSearchMode({
        trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.RETURN_HOME,
      });
    }

    expect(backSpy).toHaveBeenCalledTimes(1);
    expect($("#crossUtubSearchMode").hasClass("cross-search-hidden")).toBe(
      true,
    );
  });

  it("deck-switch and result-nav closes strip the marker in place and never call back()", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      exitCrossUtubSearchMode,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();

    for (const trigger of [
      CROSS_UTUB_SEARCH_CLOSE_TRIGGER.DECK_SWITCH,
      CROSS_UTUB_SEARCH_CLOSE_TRIGGER.RESULT_NAV,
    ]) {
      enterCrossUtubSearchMode();
      exitCrossUtubSearchMode({ trigger });
      expect("crossSearchOpen" in history.state).toBe(false);
    }
    expect(backSpy).not.toHaveBeenCalled();
  });

  it("a browser Back past the overlay closes it with history_nav and does not pop again", async () => {
    const { emit } = await import("../../../lib/metrics-client.js");
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    (emit as unknown as ReturnType<typeof vi.fn>).mockClear();

    const result = handleCrossSearchPopstate({
      state: { UTubID: 4, mobilePanel: "urls" },
    });

    expect(result.outcome).toBe("closed");
    expect(backSpy).not.toHaveBeenCalled();
    expect($("#crossUtubSearchMode").hasClass("cross-search-hidden")).toBe(
      true,
    );
    expect(emit).toHaveBeenCalledWith({
      event: UI_EVENTS.UI_CROSS_UTUB_SEARCH_CLOSE,
      target: CROSS_UTUB_SEARCH_CLOSE_TARGET.CROSS_UTUB,
      trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.HISTORY_NAV,
    });
  });

  it("the popstate from our own back() is swallowed once, then normal handling resumes", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    $("#crossUtubSearchBack").trigger("click");

    const first = handleCrossSearchPopstate({
      state: { UTubID: 4, mobilePanel: "urls" },
    });
    const second = handleCrossSearchPopstate({
      state: { UTubID: 4, mobilePanel: "urls" },
    });

    expect(first.outcome).toBe("handled");
    expect(second.outcome).toBe("ignored");
  });

  it("Back from the options modal closes only the modal; the next Back closes the overlay", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
      isCrossUtubSearchActive,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    const overlayState = history.state;
    $("#crossUtubSearchSettingsModal").trigger("show.bs.modal");
    expect(history.state.crossSearchOptionsOpen).toBe(true);
    expect(pushSpy).toHaveBeenCalledTimes(2);

    const modalPop = handleCrossSearchPopstate({ state: overlayState });
    expect(modalPop.outcome).toBe("handled");
    expect(modalStub).toHaveBeenCalledWith("hide");
    expect(isCrossUtubSearchActive()).toBe(true);
    // The hide the pop triggered finds its entry already released.
    $("#crossUtubSearchSettingsModal").trigger("hide.bs.modal");
    expect(backSpy).not.toHaveBeenCalled();

    const overlayPop = handleCrossSearchPopstate({
      state: { UTubID: 4, mobilePanel: "urls" },
    });
    expect(overlayPop.outcome).toBe("closed");
    expect(isCrossUtubSearchActive()).toBe(false);
  });

  it("closing the options modal in-page pops its entry once and leaves the overlay open", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
      isCrossUtubSearchActive,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    const overlayState = history.state;
    $("#crossUtubSearchSettingsModal").trigger("show.bs.modal");

    $("#crossUtubSearchSettingsModal").trigger("hide.bs.modal");
    expect(backSpy).toHaveBeenCalledTimes(1);

    const swallowed = handleCrossSearchPopstate({ state: overlayState });
    expect(swallowed.outcome).toBe("handled");
    expect(isCrossUtubSearchActive()).toBe(true);
  });

  it("a breakpoint change while open pops the search entry exactly once", async () => {
    let changeClosure: (() => void) | null = null;
    const matchMediaSpy = vi.spyOn(window, "matchMedia").mockReturnValue({
      addEventListener: (
        _event: string,
        listener: EventListenerOrEventListenerObject,
      ) => {
        changeClosure = listener as () => void;
      },
      removeEventListener: vi.fn(),
    } as unknown as MediaQueryList);
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    changeClosure!();

    expect(backSpy).toHaveBeenCalledTimes(1);
    matchMediaSpy.mockRestore();
  });

  it("a breakpoint change with the options modal open releases both entries", async () => {
    let changeClosure: (() => void) | null = null;
    const matchMediaSpy = vi.spyOn(window, "matchMedia").mockReturnValue({
      addEventListener: (
        _event: string,
        listener: EventListenerOrEventListenerObject,
      ) => {
        changeClosure = listener as () => void;
      },
      removeEventListener: vi.fn(),
    } as unknown as MediaQueryList);
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      isCrossUtubSearchActive,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    $("#crossUtubSearchSettingsModal").trigger("show.bs.modal");
    expect(isOptionsEntryActive()).toBe(true);

    changeClosure!();

    expect(isOptionsEntryActive()).toBe(false);
    expect(isCrossUtubSearchActive()).toBe(false);
    expect(backSpy).toHaveBeenCalledTimes(2);
    matchMediaSpy.mockRestore();
  });

  it("popping off the options entry while the modal still fades in defers the hide until shown", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    const overlayState = history.state;
    $("#crossUtubSearchSettingsModal").trigger("show.bs.modal");
    $("#crossUtubSearchSettingsModal").addClass("show");
    modalStub.mockClear();

    handleCrossSearchPopstate({ state: overlayState });
    expect(modalStub).toHaveBeenCalledTimes(1);

    $("#crossUtubSearchSettingsModal").trigger("shown.bs.modal");
    expect(modalStub).toHaveBeenCalledTimes(2);
    expect(modalStub).toHaveBeenLastCalledWith("hide");
  });

  it("popping onto a results entry while open is ignored (left to the restore path)", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      handleCrossSearchPopstate,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const result = handleCrossSearchPopstate({
      state: { crossSearch: { query: "cats", fields: ["url"] } },
    });

    expect(result.outcome).toBe("ignored");
  });

  it("Escape that a modal already consumed (default prevented) does not close the search", async () => {
    const {
      initCrossUtubSearch,
      enterCrossUtubSearchMode,
      isCrossUtubSearchActive,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();

    const escape = $.Event("keydown.crossSearchEsc", { key: "Escape" });
    escape.preventDefault();
    $(document).trigger(escape);

    expect(isCrossUtubSearchActive()).toBe(true);
    expect(backSpy).not.toHaveBeenCalled();
  });

  it("Forward onto the overlay's own entry reopens it without pushing", async () => {
    const {
      initCrossUtubSearch,
      handleCrossSearchPopstate,
      isCrossUtubSearchActive,
    } = await import("../cross-utub-search.js");
    initCrossUtubSearch();
    history.replaceState(
      { UTubID: 4, mobilePanel: "urls", crossSearchOpen: true },
      "",
      "/home",
    );
    pushSpy.mockClear();

    const result = handleCrossSearchPopstate({ state: history.state });

    expect(result.outcome).toBe("handled");
    expect(isCrossUtubSearchActive()).toBe(true);
    expect(pushSpy).not.toHaveBeenCalled();
  });

  it("a result click turns the overlay entry into the results entry (no back, no extra push)", async () => {
    const { initCrossUtubSearch, enterCrossUtubSearchMode } =
      await import("../cross-utub-search.js");
    initCrossUtubSearch();
    enterCrossUtubSearchMode();
    pushSpy.mockClear();

    $("#crossUtubSearchInput").val("cats");
    $("#crossUtubSearchResults").html(
      '<div class="crossSearchHitCard" data-utub-id="7" data-utub-url-id="42"></div>',
    );
    $(document.body).append(
      '<div class="UTubSelector" utubid="7"></div><div class="urlRow" utuburlid="42"></div>',
    );
    $('.crossSearchHitCard[data-utub-id="7"]').trigger("click");

    expect(history.state.crossSearch.query).toBe("cats");
    expect(backSpy).not.toHaveBeenCalled();
    expect(pushSpy).not.toHaveBeenCalled();
  });
});
