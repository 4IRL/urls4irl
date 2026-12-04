import { createMockJqXHRChainable } from "../../../../__tests__/helpers/mock-jquery.js";
import { ajaxCall } from "../../../../lib/ajax.js";
import { APP_CONFIG } from "../../../../lib/config.js";
import { showURLsEmptyState, hideURLsEmptyState } from "../../empty-state.js";
import { showURLSearchIcon } from "../../search.js";
import { STAGED_GET_KEY } from "../../tags/combobox.js";
import { renderAppliedTagsForUrl } from "../../tags/tag-render.js";
import { getNumOfURLs } from "../../utils.js";
import { getState } from "../../../../store/app-store.js";
import { createURLBlock } from "../cards.js";
import { selectURLCard } from "../selection.js";
import { getSchemeSelector } from "../../scheme/scheme-selector.js";
import { TRIM_GET_KEY } from "../../trim/param-trim-block.js";
import {
  clearURLOutcomeBanner,
  showReviveBanner,
  showTrimSavedBanner,
} from "../../outcome-banner.js";
import { checkForStaleDataOn409 } from "../conflict-handler.js";
import { handleTaggingRefusal } from "../../../tags/policy-banner.js";
import {
  URLErrorCodes,
  URLTagErrorCodes,
} from "../../../../types/error-codes.js";
import {
  createURL,
  createURLHideInput,
  createURLShowInput,
  createURLShowInputPrefilled,
  resetCreateURLFailErrors,
  resetNewURLForm,
} from "../create.js";
import { applyDefaultUrlSort } from "../filtering.js";
import { triggerURLSwipeNudgeIfEligible } from "../swipe.js";
import { emit as emitMetric } from "../../../../lib/metrics-client.js";
import { getOpenForm } from "../../../../lib/modal-tracking.js";
import { UI_EVENTS } from "../../../../types/metrics-events.js";
import { refreshTrashCount } from "../../../trash/count.js";
import {
  FORM_CANCEL_TRIGGER,
  HOME_FORM,
} from "../../../../types/metrics-dim-values.js";

const { mockMetricsClient } = await vi.hoisted(
  async () =>
    await import("../../../../__tests__/helpers/mock-metrics-client.js"),
);

vi.mock("../../../trash/count.js", () => ({ refreshTrashCount: vi.fn() }));
vi.mock("../../../../lib/metrics-client.js", () => mockMetricsClient());

vi.mock("../../../../lib/ajax.js", () => ({
  ajaxCall: vi.fn(),
  is429Handled: vi.fn(() => false),
}));

// Partial mock: keep the real AppEvents enum (and any other exports) but spy
// `emit` so the URL_DECK_CHANGED notification fired on a successful create can be
// asserted without a real bus subscriber.
vi.mock("../../../../lib/event-bus.js", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("../../../../lib/event-bus.js")>();
  return {
    ...actual,
    emit: vi.fn(),
  };
});

vi.mock("../cards.js", () => ({
  createURLBlock: vi.fn(() => window.jQuery('<div class="urlRow"></div>')),
  newURLInputAddEventListeners: vi.fn(),
  newURLInputRemoveEventListeners: vi.fn(),
}));

vi.mock("../swipe.js", () => ({
  triggerURLSwipeNudgeIfEligible: vi.fn(),
}));

vi.mock("../selection.js", () => ({
  selectURLCard: vi.fn(),
}));

vi.mock("../../utils.js", () => ({
  getNumOfURLs: vi.fn(() => 0),
  getNumOfVisibleURLs: vi.fn(() => 0),
}));

vi.mock("../conflict-handler.js", () => ({
  checkForStaleDataOn409: vi.fn(),
}));

vi.mock("../../outcome-banner.js", () => ({
  showReviveBanner: vi.fn(),
  showTrimSavedBanner: vi.fn(),
  clearURLOutcomeBanner: vi.fn(),
}));

vi.mock("../../../tags/utils.js", () => ({
  isATagSelected: vi.fn(() => false),
}));

vi.mock("../../search.js", () => ({
  closeURLSearchAndEraseInput: vi.fn(),
  temporarilyHideSearchForEdit: vi.fn(),
  showURLSearchIcon: vi.fn(),
}));

vi.mock("../../empty-state.js", () => ({
  showURLsEmptyState: vi.fn(),
  hideURLsEmptyState: vi.fn(),
}));

vi.mock("../utils.js", () => ({
  isEmptyString: vi.fn((val: string) => val.trim() === ""),
  updateColorOfFollowingURLCardsAfterURLCreated: vi.fn(),
}));

vi.mock("../../../utubs/row-counts.js", () => ({
  applyRowCountDelta: vi.fn(),
}));

vi.mock("../../../../store/app-store.js", () => ({
  getState: vi.fn(() => ({
    isCurrentUserOwner: true,
    urls: [],
    preferences: {
      theme: "system",
      defaultView: "list",
      defaultSort: "newest",
      density: "comfortable",
      dateFormat: "iso",
    },
  })),
  setState: vi.fn(),
}));

vi.mock("../../tags/combobox.js", () => ({
  ComboboxMode: { URL: "url", CREATE: "create" },
  createTagComboboxBlock: vi.fn(() =>
    window.jQuery('<div class="urlTagComboboxWrap"></div>'),
  ),
  STAGED_GET_KEY: "urlTagComboboxGetStaged",
  STAGED_RESET_KEY: "urlTagComboboxResetStaged",
}));

vi.mock("../../../tags/policy-banner.js", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../../tags/policy-banner.js")>()),
  handleTaggingRefusal: vi.fn(),
}));

vi.mock("../../tags/tag-render.js", () => ({
  renderAppliedTagsForUrl: vi.fn(),
}));

vi.mock("../filtering.js", () => ({
  updateURLsAndTagSubheaderWhenTagSelected: vi.fn(),
  applyDefaultUrlSort: vi.fn((urls: unknown[]) => urls),
  reapplyAlternatingURLCardBackgroundAfterFilter: vi.fn(),
}));

const $ = window.jQuery;

const CREATE_URL_FORM_HTML = `
  <div id="createURLWrap"></div>
  <input id="urlStringCreate" />
  <input id="urlTitleCreate" />
  <div id="urlStringCreate-error"></div>
  <div id="urlTitleCreate-error"></div>
  <button id="urlBtnCreate"></button>
  <button id="urlBtnMultiSelect" class="visible"></button>
  <div id="noURLsEmptyState" class="hidden">
    <p id="noURLsSubheader"></p>
    <div id="urlBtnDeckCreateWrap"></div>
  </div>
  <div id="urlCreateDualLoadingRing"></div>
`;

describe("createURL - client-side validation", () => {
  let urlStringInput: JQuery, urlTitleInput: JQuery;

  beforeEach(() => {
    document.body.innerHTML = CREATE_URL_FORM_HTML;
    urlStringInput = $("#urlStringCreate");
    urlTitleInput = $("#urlTitleCreate");
    vi.clearAllMocks();
  });

  describe("invalid URL schemes are blocked before AJAX", () => {
    it.each([
      ["javascript:alert(1)"],
      ["data:text/html,<h1>x</h1>"],
      ["vbscript:msgbox('x')"],
    ])("blocks '%s' and shows error without calling ajaxCall", (invalidUrl) => {
      urlStringInput.val(invalidUrl);
      urlTitleInput.val("My Title");

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      expect($("#urlStringCreate-error").hasClass("visible")).toBe(true);
      expect($("#urlStringCreate-error").text()).toBeTruthy();
      expect($("#urlStringCreate").hasClass("invalid-field")).toBe(true);
      expect(ajaxCall).not.toHaveBeenCalled();
    });
  });

  describe("resetCreateURLFailErrors", () => {
    it("removes invalid-field and visible from both URL fields", () => {
      $("#urlStringCreate").addClass("invalid-field");
      $("#urlStringCreate-error").addClass("visible").text("bad URL");
      $("#urlTitleCreate").addClass("invalid-field");
      $("#urlTitleCreate-error").addClass("visible").text("bad title");

      resetCreateURLFailErrors();

      expect($("#urlStringCreate").hasClass("invalid-field")).toBe(false);
      expect($("#urlStringCreate-error").hasClass("visible")).toBe(false);
      expect($("#urlTitleCreate").hasClass("invalid-field")).toBe(false);
      expect($("#urlTitleCreate-error").hasClass("visible")).toBe(false);
    });

    it("is a no-op when no errors are present", () => {
      resetCreateURLFailErrors();

      expect($("#urlStringCreate").hasClass("invalid-field")).toBe(false);
      expect($("#urlStringCreate-error").hasClass("visible")).toBe(false);
    });

    it("clears the inline combobox message text and warn class", () => {
      $("#createURLWrap").html(
        '<div class="urlTagComboboxWrap"><div class="urlTagComboboxMsg warn">stale tag error</div></div>',
      );
      const comboboxMsg = $(
        "#createURLWrap .urlTagComboboxWrap .urlTagComboboxMsg",
      );

      resetCreateURLFailErrors();

      expect(comboboxMsg.text()).toBe("");
      expect(comboboxMsg.hasClass("warn")).toBe(false);
    });
  });

  describe("createURLHideInput — empty-state branches", () => {
    it("calls showURLsEmptyState when no URLs exist", () => {
      vi.mocked(getNumOfURLs).mockReturnValue(0);

      createURLHideInput();

      expect(showURLsEmptyState).toHaveBeenCalled();
      expect(showURLSearchIcon).not.toHaveBeenCalled();
    });

    it("calls showURLSearchIcon and does not show empty state when URLs exist", () => {
      vi.mocked(getNumOfURLs).mockReturnValue(3);

      createURLHideInput();

      expect(showURLsEmptyState).not.toHaveBeenCalled();
      expect(showURLSearchIcon).toHaveBeenCalled();
    });
  });

  describe("createURLShowInput — empty-state branch", () => {
    it("calls hideURLsEmptyState when no URLs exist", () => {
      vi.mocked(getNumOfURLs).mockReturnValue(0);

      createURLShowInput(1);

      expect(hideURLsEmptyState).toHaveBeenCalled();
    });
  });

  describe("#urlBtnMultiSelect toggle gating around the create-URL form", () => {
    it("hides the multi-select toggle when the create form opens", () => {
      // A form can only be opened from single-select, where a non-empty UTub
      // shows the toggle.
      vi.mocked(getNumOfURLs).mockReturnValue(3);
      $("#urlBtnMultiSelect").showClassNormal();

      createURLShowInput(1);

      expect($("#urlBtnMultiSelect").hasClass("hidden")).toBe(true);
      expect($("#urlBtnMultiSelect").hasClass("visible")).toBe(false);
    });

    it("restores the toggle on close when the UTub still has URLs", () => {
      vi.mocked(getNumOfURLs).mockReturnValue(3);
      $("#urlBtnMultiSelect").hideClass();

      createURLHideInput();

      expect($("#urlBtnMultiSelect").hasClass("hidden")).toBe(false);
      expect($("#urlBtnMultiSelect").hasClass("visible")).toBe(true);
    });

    it("keeps the toggle hidden on close when the UTub has no URLs", () => {
      vi.mocked(getNumOfURLs).mockReturnValue(0);
      $("#urlBtnMultiSelect").hideClass();

      createURLHideInput();

      expect($("#urlBtnMultiSelect").hasClass("hidden")).toBe(true);
      expect($("#urlBtnMultiSelect").hasClass("visible")).toBe(false);
    });
  });

  describe("createURL - tagging refusal (URLErrorCodes.TAGGING_NOT_ALLOWED)", () => {
    function submitWithStatus({
      status,
      errorCode,
    }: {
      status: number;
      errorCode: number;
    }): ReturnType<typeof vi.fn> {
      const resetStaged = vi.fn();
      $("#createURLWrap").html('<div class="urlTagComboboxWrap"></div>');
      $("#createURLWrap .urlTagComboboxWrap").data(
        "urlTagComboboxResetStaged",
        resetStaged,
      );
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Keep me");
      const xhr = {
        status,
        responseJSON: { errorCode, message: "refused" },
      } as unknown as JQuery.jqXHR;
      vi.mocked(ajaxCall).mockReturnValue(
        createMockJqXHRChainable({
          fail: (callback: unknown) =>
            (callback as (xhrArg: JQuery.jqXHR) => void)(xhr),
        }),
      );

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 42,
      });
      return resetStaged;
    }

    it("clears staged tags and the picker, keeps the form, and explains once without a control", () => {
      const locationAssignSpy = vi
        .spyOn(window.location, "assign")
        .mockImplementation(() => {});
      try {
        const resetStaged = submitWithStatus({
          status: 403,
          errorCode: URLErrorCodes.TAGGING_NOT_ALLOWED,
        });

        expect(resetStaged).toHaveBeenCalledTimes(1);
        expect($("#createURLWrap .urlTagComboboxWrap").length).toBe(0);
        expect(urlStringInput.val()).toBe("https://example.com");
        expect(urlTitleInput.val()).toBe("Keep me");
        expect(handleTaggingRefusal).toHaveBeenCalledTimes(1);
        const call = vi.mocked(handleTaggingRefusal).mock.calls[0][0];
        expect(call.message).toBe(APP_CONFIG.strings.TAG_URLS_NOT_ALLOWED);
        expect(call.utubID).toBe(42);
        expect(call.focusTarget).toBe(urlStringInput[0]);
        expect(call.control).toBeUndefined();
        expect(locationAssignSpy).not.toHaveBeenCalled();
      } finally {
        locationAssignSpy.mockRestore();
      }
    });

    it("keeps the redirect for a 403 carrying the tag enums' tagging code", () => {
      const locationAssignSpy = vi
        .spyOn(window.location, "assign")
        .mockImplementation(() => {});
      try {
        submitWithStatus({
          status: 403,
          errorCode: URLTagErrorCodes.TAGGING_NOT_ALLOWED,
        });

        expect(handleTaggingRefusal).not.toHaveBeenCalled();
        expect(locationAssignSpy).toHaveBeenCalledWith(
          APP_CONFIG.routes.errorPage,
        );
      } finally {
        locationAssignSpy.mockRestore();
      }
    });

    it("keeps today's redirect for a 403 with another code", () => {
      const locationAssignSpy = vi
        .spyOn(window.location, "assign")
        .mockImplementation(() => {});
      try {
        submitWithStatus({ status: 403, errorCode: 99 });

        expect(handleTaggingRefusal).not.toHaveBeenCalled();
        expect(locationAssignSpy).toHaveBeenCalledWith(
          APP_CONFIG.routes.errorPage,
        );
      } finally {
        locationAssignSpy.mockRestore();
      }
    });
  });

  describe("createURL - 409 conflict delegates to checkForStaleDataOn409", () => {
    it("calls checkForStaleDataOn409 with utubID when ajaxCall fails with status 409", () => {
      urlStringInput.val("https://duplicate.example.com");
      urlTitleInput.val("Some Title");

      const responseJSON = {
        status: "Failure",
        message: "URL already in UTub",
        errorCode: null,
        errors: null,
        details: null,
        urlString: "https://duplicate.example.com",
      };
      const xhr = {
        status: 409,
        responseJSON,
      } as unknown as JQuery.jqXHR;

      const chainable = createMockJqXHRChainable({
        fail: (callback: unknown) =>
          (callback as (xhrArg: JQuery.jqXHR) => void)(xhr),
      });
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 99,
      });

      expect(checkForStaleDataOn409).toHaveBeenCalledTimes(1);
      expect(checkForStaleDataOn409).toHaveBeenCalledWith(responseJSON, 99);
      expect(refreshTrashCount).not.toHaveBeenCalled();
    });
  });

  describe("createURL - staged tags folded into request", () => {
    it("includes tagStrings from the combobox getter in the POST body", () => {
      $("#createURLWrap").append('<div class="urlTagComboboxWrap"></div>');
      const wrap = $("#createURLWrap").find(".urlTagComboboxWrap");
      wrap.data(STAGED_GET_KEY, () => ["python", "web"]);
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Example");

      const chainable = createMockJqXHRChainable();
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      expect(ajaxCall).toHaveBeenCalledTimes(1);
      const postData = vi.mocked(ajaxCall).mock.calls[0][2] as {
        urlString: string;
        urlTitle: string;
        tagStrings: string[];
      };
      expect(postData.tagStrings).toEqual(["python", "web"]);
    });

    it("defaults tagStrings to [] when no combobox is mounted", () => {
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Example");

      const chainable = createMockJqXHRChainable();
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      const postData = vi.mocked(ajaxCall).mock.calls[0][2] as {
        tagStrings: string[];
      };
      expect(postData.tagStrings).toEqual([]);
    });
  });

  describe("createURLSuccess - renders applied tags", () => {
    it("merges the new URL into the store and delegates tag rendering on 200", () => {
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Example");

      const response = {
        utubID: 1,
        addedByUserID: 1,
        URL: {
          utubUrlID: 42,
          urlString: "https://example.com",
          urlTitle: "Example",
          utubUrlTagIDs: [5, 6],
        },
        appliedTags: [
          { id: 5, tagString: "python", tagApplied: 1 },
          { id: 6, tagString: "web", tagApplied: 1 },
        ],
      };
      const xhr = { status: 200 } as JQuery.jqXHR;

      const chainable = createMockJqXHRChainable({
        done: (callback: unknown) =>
          (callback as (r: unknown, t: unknown, x: unknown) => void)(
            response,
            "success",
            xhr,
          ),
      });
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      expect(renderAppliedTagsForUrl).toHaveBeenCalledTimes(1);
      const renderArgs = vi.mocked(renderAppliedTagsForUrl).mock.calls[0][0];
      expect(renderArgs.appliedTags).toEqual(response.appliedTags);
      expect(renderArgs.utubUrlTagIDs).toEqual([5, 6]);
      expect(renderArgs.utubID).toBe(1);

      // The server's TOP-LEVEL addedByUserID must reach the constructed URL
      // object handed to createURLBlock (it drives the "Added by <user>"
      // attribution badge). Guards against a regression that reads the
      // nonexistent response.URL.addedByUserID instead of response.addedByUserID.
      expect(vi.mocked(createURLBlock).mock.calls[0][0].url).toEqual(
        expect.objectContaining({ addedByUserID: response.addedByUserID }),
      );
      // A freshly created card never carries a short link.
      expect(vi.mocked(createURLBlock).mock.calls[0][0].url).toEqual(
        expect.objectContaining({
          shortLinkExpiresAt: null,
          canRevokeShortLink: false,
        }),
      );

      expect(vi.mocked(triggerURLSwipeNudgeIfEligible)).toHaveBeenCalledTimes(
        1,
      );
      const createdRow = vi.mocked(createURLBlock).mock.results[0]
        .value as JQuery;
      expect(vi.mocked(triggerURLSwipeNudgeIfEligible)).toHaveBeenCalledWith({
        urlRow: createdRow,
      });
    });
  });

  describe("createURLSuccess - notifies the onboarding nudge system", () => {
    it("emits AppEvents.URL_DECK_CHANGED after a successful create", async () => {
      const { emit, AppEvents } = await import("../../../../lib/event-bus.js");
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Example");

      const response = {
        utubID: 1,
        addedByUserID: 1,
        URL: {
          utubUrlID: 42,
          urlString: "https://example.com",
          urlTitle: "Example",
          utubUrlTagIDs: [],
        },
        appliedTags: [],
      };
      const xhr = { status: 200 } as JQuery.jqXHR;
      const chainable = createMockJqXHRChainable({
        done: (callback: unknown) =>
          (callback as (r: unknown, t: unknown, x: unknown) => void)(
            response,
            "success",
            xhr,
          ),
      });
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      expect(emit).toHaveBeenCalledWith(AppEvents.URL_DECK_CHANGED);
    });
  });

  describe("createURLSuccess - create-time re-sort, scroll, and highlight", () => {
    beforeEach(() => {
      vi.useFakeTimers();
      document.body.innerHTML = `
        <div id="listURLs">
          <div id="createURLWrap"></div>
          <div class="urlRow" utuburlid="10"></div>
          <div class="urlRow" utuburlid="11"></div>
        </div>
        <input id="urlStringCreate" />
        <input id="urlTitleCreate" />
        <button id="urlBtnCreate"></button>
        <div id="urlCreateDualLoadingRing"></div>
        <span id="fieldSavedAnnouncement"></span>
      `;
      vi.mocked(getState).mockReturnValue({
        isCurrentUserOwner: true,
        urls: [{ utubUrlID: 10 }, { utubUrlID: 11 }, { utubUrlID: 42 }],
        preferences: {
          theme: "system",
          defaultView: "list",
          defaultSort: "oldest",
          density: "comfortable",
          dateFormat: "iso",
        },
      } as unknown as ReturnType<typeof getState>);
      // A non-append order that places the new card (42) last, forcing a move
      // away from its top-of-list insertion point.
      vi.mocked(applyDefaultUrlSort).mockReturnValue([
        { utubUrlID: 10 },
        { utubUrlID: 11 },
        { utubUrlID: 42 },
      ] as unknown as ReturnType<typeof applyDefaultUrlSort>);
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it("re-sorts the new card to its sorted DOM position, scrolls it into view, and flashes a transient highlight", () => {
      const newCard = $('<div class="urlRow" utuburlid="42"></div>');
      const scrollSpy = vi.fn();
      (newCard[0] as HTMLElement).scrollIntoView = scrollSpy;
      vi.mocked(createURLBlock).mockReturnValue(newCard);

      $("#urlStringCreate").val("https://example.com");
      $("#urlTitleCreate").val("Example");

      const response = {
        utubID: 1,
        addedByUserID: 1,
        URL: {
          utubUrlID: 42,
          urlString: "https://example.com",
          urlTitle: "Example",
          utubUrlTagIDs: [],
          addedAt: "2024-03-09T12:00:00+00:00",
        },
        appliedTags: [],
      };
      const xhr = { status: 200 } as JQuery.jqXHR;
      const chainable = createMockJqXHRChainable({
        done: (callback: unknown) =>
          (callback as (r: unknown, t: unknown, x: unknown) => void)(
            response,
            "success",
            xhr,
          ),
      });
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: $("#urlTitleCreate"),
        createURLInput: $("#urlStringCreate"),
        utubID: 1,
      });

      // (1) The new card lands at its sorted DOM position (last), via the
      // detach/re-append reorder into #listURLs.
      const orderedIDs = $("#listURLs .urlRow")
        .toArray()
        .map((el) => el.getAttribute("utuburlid"));
      expect(orderedIDs).toEqual(["10", "11", "42"]);

      // (2) The moved card is scrolled into view, centered.
      expect(scrollSpy).toHaveBeenCalledTimes(1);
      expect(scrollSpy).toHaveBeenCalledWith(
        expect.objectContaining({ block: "center" }),
      );

      // Aria-live announcement fires on a non-no-op reorder.
      expect($("#fieldSavedAnnouncement").text()).toBe("URL added");

      // (3) Highlight class added synchronously, removed only after ~0.7s.
      expect(newCard.hasClass("url-card-created-highlight")).toBe(true);
      vi.advanceTimersByTime(700);
      expect(newCard.hasClass("url-card-created-highlight")).toBe(false);

      // Swipe-nudge fires last, against the final position.
      expect(triggerURLSwipeNudgeIfEligible).toHaveBeenCalledWith({
        urlRow: newCard,
      });
    });
  });

  describe("createURLSuccess revive feedback", () => {
    let newCard: JQuery;

    beforeEach(() => {
      vi.useFakeTimers();
      document.body.innerHTML = `
        <div id="listURLs">
          <div id="createURLWrap"></div>
          <div class="urlRow" utuburlid="10"></div>
          <div class="urlRow" utuburlid="11"></div>
        </div>
        <input id="urlStringCreate" />
        <input id="urlTitleCreate" />
        <button id="urlBtnCreate"></button>
        <div id="urlCreateDualLoadingRing"></div>
        <span id="fieldSavedAnnouncement"></span>
      `;
      vi.mocked(getState).mockReturnValue({
        isCurrentUserOwner: true,
        urls: [{ utubUrlID: 10 }, { utubUrlID: 11 }, { utubUrlID: 42 }],
        preferences: {
          theme: "system",
          defaultView: "list",
          defaultSort: "oldest",
          density: "comfortable",
          dateFormat: "iso",
        },
      } as unknown as ReturnType<typeof getState>);
      newCard = $('<div class="urlRow" utuburlid="42"></div>');
      (newCard[0] as HTMLElement).scrollIntoView = vi.fn();
      vi.mocked(createURLBlock).mockReturnValue(newCard);
      // Default: the new card sorts first, so the reorder is a no-op.
      sortNewCardFirst();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    function sortNewCardFirst(): void {
      vi.mocked(applyDefaultUrlSort).mockReturnValue([
        { utubUrlID: 42 },
        { utubUrlID: 10 },
        { utubUrlID: 11 },
      ] as unknown as ReturnType<typeof applyDefaultUrlSort>);
    }

    function sortNewCardLast(): void {
      vi.mocked(applyDefaultUrlSort).mockReturnValue([
        { utubUrlID: 10 },
        { utubUrlID: 11 },
        { utubUrlID: 42 },
      ] as unknown as ReturnType<typeof applyDefaultUrlSort>);
    }

    function addWith(extra: Record<string, unknown>): void {
      $("#urlStringCreate").val("https://example.com");
      $("#urlTitleCreate").val("Example");
      const response = {
        utubID: 1,
        addedByUserID: 1,
        URL: {
          utubUrlID: 42,
          urlString: "https://example.com",
          urlTitle: "Example",
          utubUrlTagIDs: [],
          addedAt: "2024-03-09T12:00:00+00:00",
        },
        appliedTags: [],
        ...extra,
      };
      vi.mocked(ajaxCall).mockReturnValue(
        createMockJqXHRChainable({
          done: (callback: unknown) =>
            (callback as (r: unknown, t: unknown, x: unknown) => void)(
              response,
              "success",
              { status: 200 },
            ),
        }),
      );
      createURL({
        createURLTitleInput: $("#urlTitleCreate"),
        createURLInput: $("#urlStringCreate"),
        utubID: 1,
      });
    }

    it("shows the revive banner with no lost tags and stays silent for screen readers on a no-op reorder", () => {
      addWith({ revivedFromTrash: true, lostTagCount: 0 });

      expect(showReviveBanner).toHaveBeenCalledTimes(1);
      expect(showReviveBanner).toHaveBeenCalledWith({
        lostTagCount: 0,
        lostTagNames: [],
        utubUrlID: 42,
      });
      expect($("#fieldSavedAnnouncement").text()).toBe("");
      expect(refreshTrashCount).toHaveBeenCalledTimes(1);
    });

    it.each([1, 2])(
      "passes lostTagCount %i through to the revive banner",
      (lostTagCount) => {
        addWith({ revivedFromTrash: true, lostTagCount });

        expect(showReviveBanner).toHaveBeenCalledTimes(1);
        expect(showReviveBanner).toHaveBeenCalledWith({
          lostTagCount,
          lostTagNames: [],
          utubUrlID: 42,
        });
      },
    );

    it("builds a revived card with no short link", () => {
      addWith({ revivedFromTrash: true, lostTagCount: 0 });

      expect(vi.mocked(createURLBlock).mock.calls[0][0].url).toEqual(
        expect.objectContaining({
          shortLinkExpiresAt: null,
          canRevokeShortLink: false,
        }),
      );
    });

    it("passes the lost tag names through to the revive banner", () => {
      addWith({
        revivedFromTrash: true,
        lostTagCount: 2,
        lostTagNames: ["Tool", "Art"],
      });

      expect(showReviveBanner).toHaveBeenCalledWith({
        lostTagCount: 2,
        lostTagNames: ["Tool", "Art"],
        utubUrlID: 42,
      });
    });

    it("does not write the URL added announcement when the reorder moves a revived card", () => {
      sortNewCardLast();

      addWith({ revivedFromTrash: true, lostTagCount: 0 });

      expect(showReviveBanner).toHaveBeenCalledTimes(1);
      expect((newCard[0] as HTMLElement).scrollIntoView).toHaveBeenCalledTimes(
        1,
      );
      expect($("#fieldSavedAnnouncement").text()).toBe("");
    });

    it("keeps the URL added announcement and shows no revive banner for a plain add", () => {
      sortNewCardLast();

      addWith({ revivedFromTrash: false, lostTagCount: 0 });

      expect(showReviveBanner).not.toHaveBeenCalled();
      expect(refreshTrashCount).not.toHaveBeenCalled();
      expect($("#fieldSavedAnnouncement").text()).toBe(
        APP_CONFIG.strings.URL_ADDED_ANNOUNCEMENT,
      );
    });

    it("treats a payload without the revive fields as a plain add", () => {
      sortNewCardLast();

      addWith({});

      expect(showReviveBanner).not.toHaveBeenCalled();
      expect($("#fieldSavedAnnouncement").text()).toBe(
        APP_CONFIG.strings.URL_ADDED_ANNOUNCEMENT,
      );
    });
  });

  describe("createURLFail - tagStrings error routes to combobox message", () => {
    it("writes the tagStrings error into the inline combobox message element", () => {
      $("#createURLWrap").append(
        '<div class="urlTagComboboxWrap"><div class="urlTagComboboxMsg"></div></div>',
      );
      urlStringInput.val("https://example.com");
      urlTitleInput.val("Example");

      const responseJSON = {
        status: "Failure",
        message: "Validation failed",
        errors: { tagStrings: ["Tag is too long"] },
      };
      const xhr = {
        status: 400,
        responseJSON,
      } as unknown as JQuery.jqXHR;

      const chainable = createMockJqXHRChainable({
        fail: (callback: unknown) =>
          (callback as (xhrArg: JQuery.jqXHR) => void)(xhr),
      });
      vi.mocked(ajaxCall).mockReturnValue(chainable);

      createURL({
        createURLTitleInput: urlTitleInput,
        createURLInput: urlStringInput,
        utubID: 1,
      });

      const msg = $("#createURLWrap .urlTagComboboxMsg");
      expect(msg.text()).toBe("Tag is too long");
      expect(msg.hasClass("warn")).toBe(true);
    });
  });
});

describe("createURL - query-parameter trim block", () => {
  const QUERY_URL = "https://example.com/p?a=1&b=2&c=3";
  let urlStringInput: JQuery, urlTitleInput: JQuery;

  function typeURL(value: string): void {
    urlStringInput.val(value);
    urlStringInput.trigger("input");
  }

  function trimWrap(): JQuery {
    return $("#createURLWrap").find(".urlParamTrimWrap");
  }

  function mockCreateRequest(
    handlers: Parameters<typeof createMockJqXHRChainable>[0] = {},
  ): void {
    vi.mocked(ajaxCall).mockReturnValue(createMockJqXHRChainable(handlers));
  }

  function submittedURLString(): string {
    return (vi.mocked(ajaxCall).mock.calls[0][2] as { urlString: string })
      .urlString;
  }

  function submit(): void {
    createURL({
      createURLTitleInput: urlTitleInput,
      createURLInput: urlStringInput,
      utubID: 1,
    });
  }

  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    document.body.innerHTML = `
      <div id="createURLWrap">
        <div class="flex-row"><button id="urlSubmitBtnCreate"></button></div>
      </div>
      <input id="urlStringCreate" />
      <input id="urlTitleCreate" />
      <div id="urlStringCreate-error"></div>
      <div id="urlTitleCreate-error"></div>
      <button id="urlBtnCreate"></button>
      <button id="urlBtnMultiSelect" class="visible"></button>
      <div id="urlCreateDualLoadingRing"></div>
    `;
    urlStringInput = $("#urlStringCreate");
    urlTitleInput = $("#urlTitleCreate");
    createURLShowInput(1);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("mounts the block before the action row and tag combobox", () => {
    expect(trimWrap()).toHaveLength(1);
    const order = $("#createURLWrap")
      .children()
      .toArray()
      .map((el) => el.className);
    expect(order[0]).toContain("urlParamTrimWrap");
    expect(order[1]).toContain("urlTagComboboxWrap");
    expect(order[2]).toContain("flex-row");
  });

  it("stays hidden for a query-less URL", () => {
    typeURL("https://example.com/p");
    vi.advanceTimersByTime(200);

    expect(trimWrap().hasClass("hidden")).toBe(true);
  });

  it("appears collapsed after a debounced input with a query", () => {
    typeURL(QUERY_URL);
    expect(trimWrap().hasClass("hidden")).toBe(true);

    vi.advanceTimersByTime(200);

    expect(trimWrap().hasClass("hidden")).toBe(false);
    expect(trimWrap().hasClass("collapsed")).toBe(true);
    expect(trimWrap().find(".urlParamTrimHeader").attr("aria-expanded")).toBe(
      "false",
    );
  });

  it("preserves the user's expanded choice across a re-parse", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    trimWrap().find(".urlParamTrimHeader").trigger("click");
    expect(trimWrap().hasClass("collapsed")).toBe(false);

    typeURL(`${QUERY_URL}&d=4`);
    vi.advanceTimersByTime(200);

    expect(trimWrap().hasClass("collapsed")).toBe(false);
    expect(trimWrap().find(".urlParamTrimHeader").attr("aria-expanded")).toBe(
      "true",
    );
  });

  it("does not steal focus or flag the URL input when it appears", () => {
    urlStringInput.trigger("focus");
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);

    expect(document.activeElement).toBe(urlStringInput[0]);
    expect(urlStringInput.hasClass("invalid-field")).toBe(false);
    expect($("#urlStringCreate-error").hasClass("visible")).toBe(false);
  });

  it("keeps listening after the URL input blurs and refocuses", () => {
    urlStringInput.trigger("blur");
    urlStringInput.trigger("focus");
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);

    expect(trimWrap().hasClass("hidden")).toBe(false);
  });

  it("submits the typed value byte-for-byte when nothing is dropped", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    mockCreateRequest();

    submit();

    expect(submittedURLString()).toBe(QUERY_URL);
  });

  it("submits a urlString with the dropped segments removed", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
    mockCreateRequest();

    submit();

    expect(submittedURLString()).toBe("https://example.com/p?a=1&c=3");
  });

  it("flushes a pending debounce so a fast submit trims the current value", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    trimWrap().find(".urlParamTrimChip").eq(0).trigger("click");
    // Edit then submit before the block's 200ms debounce fires. The edit resets
    // all drops, so the stale parse (with `a` dropped) must not be used.
    typeURL("https://example.com/p?x=9&y=8");
    mockCreateRequest();

    submit();

    expect(submittedURLString()).toBe("https://example.com/p?x=9&y=8");
  });

  describe("409 conflict", () => {
    function failWith409(): void {
      const xhr = {
        status: 409,
        responseJSON: {
          status: "Failure",
          message: "URL already in UTub",
          errorCode: null,
          errors: null,
          details: null,
          urlString: "https://example.com/p?a=1",
        },
      } as unknown as JQuery.jqXHR;
      mockCreateRequest({
        fail: (callback: unknown) =>
          (callback as (xhrArg: JQuery.jqXHR) => void)(xhr),
      });
    }

    it("substitutes the trim message and expands the section when params were dropped", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      failWith409();

      submit();

      expect($("#urlStringCreate-error").text()).toBe(
        APP_CONFIG.strings.URL_TRIM_CONFLICT,
      );
      expect(trimWrap().hasClass("collapsed")).toBe(false);
      expect(trimWrap().find(".title-caret").hasClass("closed")).toBe(false);
      expect(trimWrap().find(".urlParamTrimHeader").attr("aria-expanded")).toBe(
        "true",
      );
      expect(checkForStaleDataOn409).toHaveBeenCalledTimes(1);
    });

    it("keeps the server message and stays collapsed when nothing was dropped", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      failWith409();

      submit();

      expect($("#urlStringCreate-error").text()).toBe("URL already in UTub");
      expect(trimWrap().hasClass("collapsed")).toBe(true);
    });

    it("keeps the server message when a drop was toggled back to zero", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      failWith409();

      submit();

      expect($("#urlStringCreate-error").text()).toBe("URL already in UTub");
      expect(trimWrap().hasClass("collapsed")).toBe(true);
    });

    // A removed block yields a null trimSubmission.
    it("keeps the server message when the block is absent", () => {
      trimWrap().remove();
      urlStringInput.val(QUERY_URL);
      failWith409();

      submit();

      expect($("#urlStringCreate-error").text()).toBe("URL already in UTub");
    });
  });

  it("creates the card with the trimmed URL and removes the block on success", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
    const trimmed = "https://example.com/p?a=1&c=3";
    const response = {
      utubID: 1,
      addedByUserID: 1,
      URL: {
        utubUrlID: 42,
        urlString: trimmed,
        urlTitle: "T",
        utubUrlTagIDs: [],
        addedAt: "2024-03-09T12:00:00+00:00",
      },
      appliedTags: [],
    };
    mockCreateRequest({
      done: (callback: unknown) =>
        (callback as (r: unknown, t: unknown, x: unknown) => void)(
          response,
          "success",
          { status: 200 },
        ),
    });

    submit();

    expect(submittedURLString()).toBe(trimmed);
    expect(createURLBlock).toHaveBeenCalledTimes(1);
    expect(trimWrap()).toHaveLength(0);
  });

  describe("outcome banner", () => {
    function succeedWith(
      urlString: string,
      extra: Record<string, unknown> = {},
    ): void {
      const response = {
        utubID: 1,
        addedByUserID: 1,
        URL: {
          utubUrlID: 42,
          urlString,
          urlTitle: "T",
          utubUrlTagIDs: [],
          addedAt: "2024-03-09T12:00:00+00:00",
        },
        appliedTags: [],
        ...extra,
      };
      mockCreateRequest({
        done: (callback: unknown) =>
          (callback as (r: unknown, t: unknown, x: unknown) => void)(
            response,
            "success",
            { status: 200 },
          ),
      });
    }

    it("shows the Undo banner with the untrimmed original after a trim-and-save", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      succeedWith("https://example.com/p?a=1&c=3");

      submit();

      expect(showTrimSavedBanner).toHaveBeenCalledTimes(1);
      const args = vi.mocked(showTrimSavedBanner).mock.calls[0][0];
      expect(args.trimSubmission).toEqual({
        originalUrlString: QUERY_URL,
        droppedSegments: ["b=2"],
        droppedCount: 1,
      });
      expect(args.utubID).toBe(1);
      expect(args.utubUrlID).toBe(42);
      expect(args.form).toBe("url_create");
      expect(args.urlCard[0]).toBe(
        vi.mocked(createURLBlock).mock.results[0].value[0],
      );
    });

    it("shows no banner, and the form reset clears a stale one, when nothing was dropped", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      succeedWith(QUERY_URL);
      vi.mocked(clearURLOutcomeBanner).mockClear();

      submit();

      expect(showTrimSavedBanner).not.toHaveBeenCalled();
      expect(clearURLOutcomeBanner).toHaveBeenCalledTimes(1);
    });

    it("shows the banner after the reset and selection that clear it", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      succeedWith("https://example.com/p?a=1&c=3");
      vi.mocked(selectURLCard).mockImplementationOnce(() =>
        clearURLOutcomeBanner(),
      );

      submit();

      const clearOrders = vi
        .mocked(clearURLOutcomeBanner)
        .mock.invocationCallOrder.slice();
      const showOrder =
        vi.mocked(showTrimSavedBanner).mock.invocationCallOrder[0];
      expect(Math.max(...clearOrders)).toBeLessThan(showOrder);
    });

    it("folds a revive into the trim banner instead of showing a second banner", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      succeedWith("https://example.com/p?a=1&c=3", {
        revivedFromTrash: true,
        lostTagCount: 2,
        lostTagNames: ["Tool", "Art"],
      });

      submit();

      expect(showTrimSavedBanner).toHaveBeenCalledTimes(1);
      expect(vi.mocked(showTrimSavedBanner).mock.calls[0][0].revive).toEqual({
        lostTagCount: 2,
        lostTagNames: ["Tool", "Art"],
      });
      expect(showReviveBanner).not.toHaveBeenCalled();
    });

    it("passes no revive to the trim banner for a plain add", () => {
      typeURL(QUERY_URL);
      vi.advanceTimersByTime(200);
      trimWrap().find(".urlParamTrimChip").eq(1).trigger("click");
      succeedWith("https://example.com/p?a=1&c=3");

      submit();

      expect(
        vi.mocked(showTrimSavedBanner).mock.calls[0][0].revive,
      ).toBeUndefined();
    });

    it("shows no banner when the trim block is absent", () => {
      trimWrap().remove();
      urlStringInput.val(QUERY_URL);
      succeedWith(QUERY_URL);

      submit();

      expect(showTrimSavedBanner).not.toHaveBeenCalled();
    });

    it("clears the banner when the create form is reset", () => {
      vi.mocked(clearURLOutcomeBanner).mockClear();

      createURLHideInput();

      expect(clearURLOutcomeBanner).toHaveBeenCalled();
    });
  });

  it("removes the block and its input listener when the form resets", () => {
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);

    createURLHideInput();

    expect(trimWrap()).toHaveLength(0);
    typeURL(QUERY_URL);
    vi.advanceTimersByTime(200);
    expect(trimWrap()).toHaveLength(0);
  });
});

describe("createURL - scheme selector", () => {
  const SCHEME_FORM_HTML = `
    <div id="createURLWrap">
      <div class="text-input-container">
        <div class="text-input-inner-container">
          <input class="text-input" type="text" id="urlTitleCreate" />
        </div>
        <span id="urlTitleCreate-error"></span>
      </div>
      <div class="text-input-container">
        <div class="text-input-inner-container">
          <input class="text-input" type="text" id="urlStringCreate" />
        </div>
        <span id="urlStringCreate-error"></span>
      </div>
      <div class="flex-row"><button id="urlSubmitBtnCreate"></button></div>
    </div>
    <button id="urlBtnCreate"></button>
    <button id="urlBtnMultiSelect" class="visible"></button>
    <div id="urlCreateDualLoadingRing"></div>
  `;
  const QUERY_TEXT = "example.com/p?a=1&b=2&c=3";
  let urlStringInput: JQuery, urlTitleInput: JQuery;

  function selector(): ReturnType<typeof getSchemeSelector> {
    return getSchemeSelector({
      container: $("#urlStringCreate").closest(".text-input-container"),
    });
  }

  function typeText(value: string): void {
    urlStringInput.val(value);
    urlStringInput.trigger("input");
  }

  function pickScheme(scheme: string): void {
    $(".urlSchemeToggle").trigger("click");
    $(`.urlSchemeOption[data-scheme="${scheme}"]`).trigger("click");
    vi.advanceTimersByTime(0);
  }

  function mockCreateRequest(): void {
    vi.mocked(ajaxCall).mockReturnValue(createMockJqXHRChainable());
  }

  function submittedURLString(): string {
    return (vi.mocked(ajaxCall).mock.calls[0][2] as { urlString: string })
      .urlString;
  }

  function submit(): void {
    createURL({
      createURLTitleInput: urlTitleInput,
      createURLInput: urlStringInput,
      utubID: 1,
    });
  }

  function trimmedValue(): string {
    const wrap = $("#createURLWrap").find(".urlParamTrimWrap");
    return (wrap.data(TRIM_GET_KEY) as () => string)();
  }

  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    document.body.innerHTML = SCHEME_FORM_HTML;
    urlStringInput = $("#urlStringCreate");
    urlTitleInput = $("#urlTitleCreate");
    createURLShowInput(1);
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  describe("mount", () => {
    it("mounts a selector on the URL input's container, defaulting to https", () => {
      const handle = selector();
      expect(handle).not.toBeNull();
      expect(handle?.getScheme()).toBe("https");
      expect(handle?.isExplicit()).toBe(false);
      expect($("#urlStringCreate").closest(".urlSchemeSelector")).toHaveLength(
        1,
      );
    });

    it("keeps tab order title, scheme toggle, URL input", () => {
      const order = $("#createURLWrap")
        .find("input, button")
        .toArray()
        .map((el) => el.id || el.className);
      const titleAt = order.indexOf("urlTitleCreate");
      const toggleAt = order.findIndex((entry) =>
        entry.includes("urlSchemeToggle"),
      );
      const urlAt = order.indexOf("urlStringCreate");
      expect(titleAt).toBeLessThan(toggleAt);
      expect(toggleAt).toBeLessThan(urlAt);
    });

    it("leaves initial focus on the URL title input", () => {
      expect(document.activeElement).toBe(urlTitleInput[0]);
    });

    it("a second Escape on the closed toggle closes the create form", () => {
      expect(getOpenForm()).toBe(HOME_FORM.URL_CREATE);
      // Drop the form-open event emitted by createURLShowInput in beforeEach.
      vi.mocked(emitMetric).mockClear();

      $(".urlSchemeToggle").trigger(
        $.Event("keydown", { key: "Escape" }) as JQuery.TriggeredEvent,
      );

      expect(emitMetric).toHaveBeenCalledTimes(1);
      expect(emitMetric).toHaveBeenCalledWith({
        event: UI_EVENTS.UI_FORM_CANCEL,
        form: HOME_FORM.URL_CREATE,
        trigger: FORM_CANCEL_TRIGGER.ESCAPE_KEY,
      });
      expect(getOpenForm()).toBeNull();
      expect($("#createURLWrap").hasClass("hidden")).toBe(true);
      expect(selector()).toBeNull();
    });
  });

  describe("composing the submitted URL", () => {
    it("defaults to https for scheme-less text", () => {
      typeText("example.com/a");
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe("https://example.com/a");
    });

    it.each([
      ["mailto", "a@b.com", "mailto:a@b.com"],
      ["ssh", "host/p", "ssh://host/p"],
    ])("selector %s + '%s' submits %s", (scheme, text, expected) => {
      pickScheme(scheme);
      typeText(text);
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe(expected);
    });

    it("never submits a bare scheme for empty text", () => {
      typeText("");
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe("");
      expect(submittedURLString()).not.toBe("https://");
    });
  });

  describe("pasted or typed scheme prefix", () => {
    it("strips http:// into the selector as an explicit choice and announces it", () => {
      typeText("http://example.com/a?x=1");

      expect(urlStringInput.val()).toBe("example.com/a?x=1");
      expect(selector()?.getScheme()).toBe("http");
      expect(selector()?.isExplicit()).toBe(true);
      // The announcement lands on a deferred tick (cleared first, then set).
      vi.advanceTimersByTime(0);
      expect($(".urlSchemeAnnounce").text()).toBe("Scheme set to http");
    });

    it("does not strip host:port text such as localhost:3000", () => {
      typeText("localhost:3000");

      expect(urlStringInput.val()).toBe("localhost:3000");
      expect(selector()?.isExplicit()).toBe(false);
    });

    it("an unrecognised prefix is left in the input", () => {
      typeText("foo://example.com");

      expect(urlStringInput.val()).toBe("foo://example.com");
    });
  });

  describe("dev host auto-flip", () => {
    it("flips the non-explicit display to http for a dev host and submits http", () => {
      typeText("localhost:8080");

      expect(selector()?.getScheme()).toBe("http");
      expect(selector()?.isExplicit()).toBe(false);
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe("http://localhost:8080");
    });

    it("restores https when the text is cleared", () => {
      typeText("localhost:8080");
      typeText("");

      expect(selector()?.getScheme()).toBe("https");
    });

    it("never overrides an explicitly chosen scheme", () => {
      pickScheme("https");
      typeText("localhost:8080");

      expect(selector()?.getScheme()).toBe("https");
      expect(selector()?.isExplicit()).toBe(true);
    });
  });

  describe("client-side validation with the selector mounted", () => {
    it.each([
      ["foo://example.com"],
      ["javascript:alert(1)"],
      ["data:text/html,<h1>x</h1>"],
      ["vbscript:msgbox('x')"],
    ])(
      "blocks '%s', flags the input and the toggle, and skips ajaxCall",
      (invalidUrl) => {
        typeText(invalidUrl);

        submit();

        expect($("#urlStringCreate-error").text()).toBe(
          APP_CONFIG.strings.INVALID_URL,
        );
        expect($("#urlStringCreate-error").hasClass("visible")).toBe(true);
        expect($("#urlStringCreate").hasClass("invalid-field")).toBe(true);
        expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(true);
        expect(ajaxCall).not.toHaveBeenCalled();
      },
    );

    it("clears the error and the toggle flag when the text changes", () => {
      typeText("foo://example.com");
      submit();
      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(true);

      typeText("example.com");

      expect($("#urlStringCreate-error").hasClass("visible")).toBe(false);
      expect($("#urlStringCreate").hasClass("invalid-field")).toBe(false);
      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(false);
    });

    it("clears the error and the toggle flag when the selector changes", () => {
      typeText("foo://example.com");
      submit();
      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(true);

      pickScheme("http");

      expect($("#urlStringCreate-error").hasClass("visible")).toBe(false);
      expect($("#urlStringCreate").hasClass("invalid-field")).toBe(false);
      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(false);
    });

    it("resetCreateURLFailErrors clears the toggle flag", () => {
      selector()?.setInvalid({ invalid: true });
      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(true);

      resetCreateURLFailErrors();

      expect($(".urlSchemeToggle").hasClass("invalid-field")).toBe(false);
    });
  });

  describe("query-parameter trim with a scheme", () => {
    it("trims against the composed URL when the selector is at its default", () => {
      typeText(QUERY_TEXT);
      vi.advanceTimersByTime(200);
      $("#createURLWrap").find(".urlParamTrimChip").eq(1).trigger("click");
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe("https://example.com/p?a=1&c=3");
    });

    it("live preview tracks the scheme on each keystroke", () => {
      typeText(QUERY_TEXT);
      vi.advanceTimersByTime(200);

      expect(trimmedValue()).toBe(`https://${QUERY_TEXT}`);
    });

    it("re-runs the trim parse with the new scheme when the selector changes", () => {
      typeText(QUERY_TEXT);
      vi.advanceTimersByTime(200);
      $("#createURLWrap").find(".urlParamTrimChip").eq(1).trigger("click");
      expect(trimmedValue()).toBe("https://example.com/p?a=1&c=3");

      pickScheme("mailto");
      vi.advanceTimersByTime(200);

      expect(trimmedValue()).toBe(`mailto:${QUERY_TEXT}`);
    });

    // Pins the bind order in mountCreateSchemeSelector: the prefix handler must
    // run before the trim handler. The trim handler reads the input text and the
    // selector scheme synchronously, so if it ran first it would see
    // "http://<query>" with the "ftp" scheme still selected and compose a stale
    // pair. An authority scheme is picked because an explicit opaque pick (e.g.
    // "mailto") deliberately keeps a typed prefix verbatim and never splits it.
    it("strips a typed prefix before the trim handler reads text and scheme", () => {
      pickScheme("ftp");

      typeText(`http://${QUERY_TEXT}`);
      vi.advanceTimersByTime(200);

      expect(selector()?.getScheme()).toBe("http");
      expect(selector()?.isExplicit()).toBe(true);
      expect(urlStringInput.val()).toBe(QUERY_TEXT);
      expect(trimmedValue()).toBe(`http://${QUERY_TEXT}`);
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe(`http://${QUERY_TEXT}`);
    });
  });

  describe("teardown", () => {
    function hasDocumentSchemeClickHandler(): boolean {
      const jq = window.jQuery as unknown as {
        _data: (
          element: Document,
          key: string,
        ) => Record<string, { namespace: string }[]> | undefined;
      };
      const clicks = jq._data(document, "events")?.click ?? [];
      return clicks.some((entry) =>
        entry.namespace.startsWith("urlSchemeSelector"),
      );
    }

    it.each([
      ["createURLHideInput", () => createURLHideInput()],
      ["resetNewURLForm", () => resetNewURLForm()],
    ])("%s destroys the selector and its handlers", (_label, hide) => {
      $(".urlSchemeToggle").trigger("click");
      expect(hasDocumentSchemeClickHandler()).toBe(true);

      hide();

      expect($(".urlSchemeSelector")).toHaveLength(0);
      expect($(".urlSchemeToggle")).toHaveLength(0);
      expect(selector()).toBeNull();
      expect(hasDocumentSchemeClickHandler()).toBe(false);
      expect(
        $("#urlStringCreate").closest(".text-input-container"),
      ).toHaveLength(1);
    });

    it("the next open starts at https, non-explicit", () => {
      pickScheme("mailto");
      expect(selector()?.isExplicit()).toBe(true);

      createURLHideInput();
      createURLShowInput(1);

      expect(selector()?.getScheme()).toBe("https");
      expect(selector()?.isExplicit()).toBe(false);
    });

    it("stops stripping prefixes once the form is closed", () => {
      createURLHideInput();

      typeText("http://example.com/a");

      expect(urlStringInput.val()).toBe("http://example.com/a");
    });
  });

  // The no-`.text-input-container` degrade path (older markup) is covered by
  // the older describes above, whose form HTML has no container; this one
  // covers a container whose selector was destroyed.
  describe("without a mounted selector", () => {
    it("submits the typed text as is", () => {
      selector()?.destroy();
      typeText("https://example.com/a");
      mockCreateRequest();

      submit();

      expect(submittedURLString()).toBe("https://example.com/a");
    });
  });

  describe("createURLShowInputPrefilled", () => {
    it("fills both fields, fires input on the URL field and focuses the title", () => {
      const inputSpy = vi.fn();
      const titleInputSpy = vi.fn();
      urlStringInput.on("input", inputSpy);
      urlTitleInput.on("input", titleInputSpy);
      createURLShowInputPrefilled({
        utubID: 1,
        urlString: "https://example.com/p",
        urlTitle: "Shared title",
      });

      expect(urlStringInput.val()).toContain("example.com/p");
      expect(urlTitleInput.val()).toBe("Shared title");
      expect(inputSpy).toHaveBeenCalled();
      expect(titleInputSpy).toHaveBeenCalled();
      expect(document.activeElement === urlTitleInput[0]).toBe(true);
    });

    it("leaves an empty title empty and focused", () => {
      createURLShowInputPrefilled({
        utubID: 1,
        urlString: "https://example.com/p",
        urlTitle: "",
      });
      expect(urlTitleInput.val()).toBe("");
      expect(document.activeElement === urlTitleInput[0]).toBe(true);
    });

    it("does nothing when the UTub is locked", () => {
      const originalGetState = vi.mocked(getState).getMockImplementation();
      vi.mocked(getState).mockReturnValue({
        isCurrentUserOwner: true,
        isCurrentUTubLocked: true,
        urls: [],
      } as unknown as ReturnType<typeof getState>);
      vi.mocked(emitMetric).mockClear();
      try {
        createURLShowInputPrefilled({
          utubID: 1,
          urlString: "https://example.com/p",
          urlTitle: "T",
        });
      } finally {
        vi.mocked(getState).mockReset();
        if (originalGetState) {
          vi.mocked(getState).mockImplementation(originalGetState);
        }
      }
      expect(urlStringInput.val()).toBe("");
      expect(urlTitleInput.val()).toBe("");
      expect(emitMetric).not.toHaveBeenCalled();
    });
  });
});
