import {
  CROSS_UTUB_SEARCH_CLOSE_TRIGGER,
  MOBILE_NAV_TRIGGER,
  TAG_SHEET_TOGGLE_TRIGGER,
} from "../../types/metrics-dim-values.js";
import { UI_EVENTS } from "../../types/metrics-events.js";
import { initWindowEvents } from "../window-events.js";

const mockResetHomePageToInitialState = vi.fn();
const mockSetUIWhenNoUTubSelected = vi.fn();
const mockSetMobileUIWhenUTubSelectedOrURLNavSelected = vi.fn();
const mockSetMobileUIWhenUTubDeckSelected = vi.fn();
const mockSetMobileUIWhenMemberDeckSelected = vi.fn();
const mockSetCurrentMobilePanel = vi.fn();
const mockSetUTubEventListenersOnInitialPageLoad = vi.fn();
const mockSetCreateUTubEventListeners = vi.fn();
const mockGetUTubInfo = vi.fn();
const mockBuildSelectedUTub = vi.fn();
const KEEP_NONE = {
  keepSettings: false,
  keepMemberSettings: false,
  keepMemberSort: false,
  keepTagDisplay: false,
  forceOffKeys: [] as string[],
};
const mockShouldKeepSettings = vi.fn((..._args: unknown[]) => KEEP_NONE);
const mockCaptureSettingsVersions = vi.fn(() => ({
  settingsVersion: 0,
  memberSettingsVersion: 0,
  memberSortVersion: 0,
  tagDisplayVersion: 0,
  policyLearnedVersion: 0,
}));
const mockIsValidUTubID = vi.fn();
const mockIsUtubIdValidOnPageLoad = vi.fn();
const mockIsUtubIdValidFromStateAccess = vi.fn();
const mockSetMemberDeckWhenNoUTubSelected = vi.fn();
const mockSetTagDeckSubheaderWhenNoUTubSelected = vi.fn();
const mockExitCrossUtubSearchMode = vi.fn();
const mockIsCrossUtubSearchActive = vi.fn(() => false);
const mockHandleCrossSearchPopstate = vi.fn((): unknown => ({
  outcome: "ignored",
}));
const mockRestoreCrossUtubSearchFromHistory = vi.fn();
const mockStripStaleSearchMarkers = vi.fn();
const mockEmit = vi.fn();
const mockOpenTagSheet = vi.fn();
const mockCloseTagSheet = vi.fn();
const mockIsTagSheetOpen = vi.fn(() => false);
const mockGetTagSheetOriginPanel = vi.fn<() => string | null>(() => null);
const mockBeginPopstateClose = vi.fn();
const mockEndPopstateClose = vi.fn();
const mockConsumeTagSheetSelfBackClose = vi.fn(() => false);
const mockShowURLDeckBannerError = vi.fn();
const mockSetMobileUIWhenTrashSelected = vi.fn();
const mockOpenTrash = vi.fn();
const mockCloseTrash = vi.fn();
const mockIsTrashOpen = vi.fn(() => false);
const mockConsumeSettingsSelfBackClose = vi.fn(() => false);
const mockIsSettingsSheetOpen = vi.fn(() => false);
const mockGetSettingsSheetBaseState = vi.fn<() => unknown>(() => null);
const mockCloseSettingsSheetFromPopstate = vi.fn();

vi.mock("../../lib/config.js", () => ({
  APP_CONFIG: {
    debugEnabled: true,
    routes: { errorPage: "/error" },
    strings: {
      UTUB_QUERY_PARAM: "UTubID",
      MOBILE_PANEL_QUERY_PARAM: "panel",
      EMAIL_CHANGE_STATUS_QUERY_PARAM: "email_change_status",
      TRASH_VIEW_QUERY_PARAM: "view",
      TRASH_VIEW: "trash",
      MOBILE_PANEL_ANNOUNCEMENT_UTUBS: "Now showing UTub list",
      MOBILE_PANEL_ANNOUNCEMENT_URLS: "Now showing URLs",
      MOBILE_PANEL_ANNOUNCEMENT_MEMBERS: "Now showing Members",
      MOBILE_PANEL_ANNOUNCEMENT_TRASH: "Now showing Trash",
      UTUB_NO_LONGER_AVAILABLE:
        "The UTub you tried to open is no longer available",
    },
  },
}));
vi.mock("../../lib/constants.js", () => ({
  TABLET_WIDTH: 992,
}));
vi.mock("../../lib/metrics-client.js", () => ({
  emit: (...args: unknown[]) => mockEmit(...args),
}));
vi.mock("../mobile.js", () => ({
  setMobileUIWhenUTubSelectedOrURLNavSelected: (...args: unknown[]) =>
    mockSetMobileUIWhenUTubSelectedOrURLNavSelected(...args),
  setMobileUIWhenUTubDeckSelected: (...args: unknown[]) =>
    mockSetMobileUIWhenUTubDeckSelected(...args),
  setMobileUIWhenMemberDeckSelected: (...args: unknown[]) =>
    mockSetMobileUIWhenMemberDeckSelected(...args),
  setMobileUIWhenTrashSelected: (...args: unknown[]) =>
    mockSetMobileUIWhenTrashSelected(...args),
  setCurrentMobilePanel: (...args: unknown[]) =>
    mockSetCurrentMobilePanel(...args),
}));
vi.mock("../init.js", () => ({
  resetHomePageToInitialState: (...args: unknown[]) =>
    mockResetHomePageToInitialState(...args),
  setUIWhenNoUTubSelected: (...args: unknown[]) =>
    mockSetUIWhenNoUTubSelected(...args),
}));
vi.mock("../utubs/deck.js", () => ({
  setUTubEventListenersOnInitialPageLoad: (...args: unknown[]) =>
    mockSetUTubEventListenersOnInitialPageLoad(...args),
}));
vi.mock("../utubs/create.js", () => ({
  setCreateUTubEventListeners: (...args: unknown[]) =>
    mockSetCreateUTubEventListeners(...args),
}));
vi.mock("../utubs/selectors.js", () => ({
  getUTubInfo: (...args: unknown[]) => mockGetUTubInfo(...args),
  buildSelectedUTub: (...args: unknown[]) => mockBuildSelectedUTub(...args),
  shouldKeepSettings: (...args: unknown[]) => mockShouldKeepSettings(...args),
  captureSettingsVersions: () => mockCaptureSettingsVersions(),
}));
vi.mock("../utubs/utils.js", () => ({
  isValidUTubID: (...args: unknown[]) => mockIsValidUTubID(...args),
  isUtubIdValidOnPageLoad: (...args: unknown[]) =>
    mockIsUtubIdValidOnPageLoad(...args),
  isUtubIdValidFromStateAccess: (...args: unknown[]) =>
    mockIsUtubIdValidFromStateAccess(...args),
}));
vi.mock("../members/deck.js", () => ({
  setMemberDeckWhenNoUTubSelected: (...args: unknown[]) =>
    mockSetMemberDeckWhenNoUTubSelected(...args),
}));
vi.mock("../tags/deck.js", () => ({
  setTagDeckSubheaderWhenNoUTubSelected: (...args: unknown[]) =>
    mockSetTagDeckSubheaderWhenNoUTubSelected(...args),
}));
vi.mock("../urls/deck.js", () => ({
  showURLDeckBannerError: (...args: unknown[]) =>
    mockShowURLDeckBannerError(...args),
}));
vi.mock("../search/cross-utub-search.js", () => ({
  exitCrossUtubSearchMode: (...args: unknown[]) =>
    mockExitCrossUtubSearchMode(...args),
  isCrossUtubSearchActive: () => mockIsCrossUtubSearchActive(),
  handleCrossSearchPopstate: () => mockHandleCrossSearchPopstate(),
  restoreCrossUtubSearchFromHistory: (...args: unknown[]) =>
    mockRestoreCrossUtubSearchFromHistory(...args),
}));
vi.mock("../search/search-entry.js", () => ({
  stripStaleSearchMarkers: () => mockStripStaleSearchMarkers(),
}));
vi.mock("../trash/panel.js", () => ({
  openTrash: (...args: unknown[]) => mockOpenTrash(...args),
  closeTrash: (...args: unknown[]) => mockCloseTrash(...args),
  isTrashOpen: () => mockIsTrashOpen(),
}));
vi.mock("../tags/sheet.js", () => ({
  openTagSheet: (...args: unknown[]) => mockOpenTagSheet(...args),
  closeTagSheet: (...args: unknown[]) => mockCloseTagSheet(...args),
  isTagSheetOpen: () => mockIsTagSheetOpen(),
  getTagSheetOriginPanel: () => mockGetTagSheetOriginPanel(),
  beginPopstateClose: (...args: unknown[]) => mockBeginPopstateClose(...args),
  endPopstateClose: (...args: unknown[]) => mockEndPopstateClose(...args),
  consumeTagSheetSelfBackClose: () => mockConsumeTagSheetSelfBackClose(),
}));

vi.mock("../panel-settings/sheet.js", () => ({
  consumePanelSettingsSheetSelfBackClose: () =>
    mockConsumeSettingsSelfBackClose(),
  isSettingsSheetOpen: () => mockIsSettingsSheetOpen(),
  getSettingsSheetBaseState: () => mockGetSettingsSheetBaseState(),
  closeSettingsSheetFromPopstate: (...args: unknown[]) =>
    mockCloseSettingsSheetFromPopstate(...args),
}));

const $ = window.jQuery;

describe("window-events", () => {
  let addEventListenerSpy: ReturnType<typeof vi.spyOn>;
  let popstateHandler: ((event: PopStateEvent) => void) | undefined;
  let pageshowHandler: ((event: PageTransitionEvent) => void) | undefined;

  beforeEach(() => {
    vi.clearAllMocks();
    // clearAllMocks does not reset implementations set via vi.fn(impl), but it
    // also does not reset a later .mockReturnValue — pin the default each test.
    mockIsCrossUtubSearchActive.mockReturnValue(false);
    mockHandleCrossSearchPopstate.mockReturnValue({ outcome: "ignored" });
    mockIsTagSheetOpen.mockReturnValue(false);
    mockGetTagSheetOriginPanel.mockReturnValue(null);
    mockConsumeTagSheetSelfBackClose.mockReturnValue(false);
    mockIsTrashOpen.mockReturnValue(false);
    mockConsumeSettingsSelfBackClose.mockReturnValue(false);
    mockIsSettingsSheetOpen.mockReturnValue(false);
    mockGetSettingsSheetBaseState.mockReturnValue(null);
    popstateHandler = undefined;
    pageshowHandler = undefined;

    addEventListenerSpy = vi
      .spyOn(window, "addEventListener")
      .mockImplementation((type: string, listener: unknown) => {
        if (type === "popstate") {
          popstateHandler = listener as (event: PopStateEvent) => void;
        }
        if (type === "pageshow") {
          pageshowHandler = listener as (event: PageTransitionEvent) => void;
        }
      });
  });

  afterEach(() => {
    addEventListenerSpy.mockRestore();
  });

  describe("initWindowEvents", () => {
    it("registers popstate and pageshow event listeners", () => {
      initWindowEvents();

      expect(addEventListenerSpy).toHaveBeenCalledWith(
        "popstate",
        expect.any(Function),
      );
      expect(addEventListenerSpy).toHaveBeenCalledWith(
        "pageshow",
        expect.any(Function),
      );
    });
  });

  describe("handlePopState", () => {
    beforeEach(() => {
      document.body.innerHTML = '<span id="MobilePanelAnnouncement"></span>';
      initWindowEvents();
    });

    describe("settings sheet layer", () => {
      const BASE = { UTubID: 5, mobilePanel: "urls" };

      function pop(state: unknown): void {
        popstateHandler!(new PopStateEvent("popstate", { state }));
      }

      it("returns early on the settings self-back consume", () => {
        mockConsumeSettingsSelfBackClose.mockReturnValue(true);
        mockConsumeTagSheetSelfBackClose.mockReturnValue(true);

        pop(null);

        expect(mockConsumeTagSheetSelfBackClose).not.toHaveBeenCalled();
        expect(mockBeginPopstateClose).not.toHaveBeenCalled();
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
      });

      it("closes once and does nothing else when landing on the base state", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(BASE);

        pop({ ...BASE });

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockBeginPopstateClose).not.toHaveBeenCalled();
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
        expect(mockCloseTagSheet).not.toHaveBeenCalled();
      });

      it("matches a null base with a null destination", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(null);

        pop(null);

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
      });

      it("closes then runs the existing branch for a non-base destination", async () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(BASE);
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 9, name: "Nine" });

        pop({ UTubID: 9, mobilePanel: "urls" });
        await Promise.resolve();

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockGetUTubInfo).toHaveBeenCalledTimes(1);
      });

      it("falls through when the destination differs only in trash", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(BASE);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        pop({ ...BASE, trash: true });

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        widthSpy.mockRestore();
      });

      it("falls through to cross-search when only the destination has crossSearch", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(BASE);

        pop({ crossSearch: { query: "q", fields: [] } });

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockRestoreCrossUtubSearchFromHistory).toHaveBeenCalledTimes(1);
      });

      it("compares crossSearch by presence only", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue({
          crossSearch: { query: "a", fields: [] },
        });

        pop({ crossSearch: { query: "b", fields: [] } });

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockRestoreCrossUtubSearchFromHistory).not.toHaveBeenCalled();
        expect(mockBeginPopstateClose).not.toHaveBeenCalled();
      });

      it("treats a non-object destination as not equal (fail closed)", () => {
        mockIsSettingsSheetOpen.mockReturnValue(true);
        mockGetSettingsSheetBaseState.mockReturnValue(BASE);

        pop(null);

        expect(mockCloseSettingsSheetFromPopstate).toHaveBeenCalledTimes(1);
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
      });

      it("takes the tagSheetOpen path for a keyed state while the sheet is closed", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 5, name: "Five" });

        pop({
          UTubID: 5,
          mobilePanel: "urls",
          tagSheetOpen: true,
          panelSettingsSheetOpen: true,
        });

        expect(mockCloseSettingsSheetFromPopstate).not.toHaveBeenCalled();
        expect(mockBeginPopstateClose).toHaveBeenCalled();
      });

      it("consumes the settings flag first and leaves the Tag flag", () => {
        mockConsumeSettingsSelfBackClose.mockReturnValue(true);
        mockConsumeTagSheetSelfBackClose.mockReturnValue(true);

        pop(null);

        expect(mockConsumeTagSheetSelfBackClose).not.toHaveBeenCalled();
      });
    });

    describe("cross-UTub search layer", () => {
      it("stops when the search layer handled the pop", () => {
        mockHandleCrossSearchPopstate.mockReturnValue({ outcome: "handled" });

        popstateHandler!(new PopStateEvent("popstate", { state: null }));

        expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
        expect(mockBeginPopstateClose).not.toHaveBeenCalled();
      });

      it("stops when the pop closed the overlay and landed on its base entry", () => {
        mockHandleCrossSearchPopstate.mockReturnValue({
          outcome: "closed",
          baseState: { UTubID: 4, mobilePanel: "urls" },
        });

        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 4, mobilePanel: "urls" },
          }),
        );

        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(mockBeginPopstateClose).not.toHaveBeenCalled();
      });

      it("keeps handling when the pop closed the overlay but landed elsewhere", () => {
        mockHandleCrossSearchPopstate.mockReturnValue({
          outcome: "closed",
          baseState: { UTubID: 4, mobilePanel: "urls" },
        });

        popstateHandler!(new PopStateEvent("popstate", { state: null }));

        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
      });
    });

    it("resets to initial state when state is null", () => {
      const event = new PopStateEvent("popstate", { state: null });
      popstateHandler!(event);

      expect(mockResetHomePageToInitialState).toHaveBeenCalled();
    });

    it("opens Trash from history when state is { trash: true }", () => {
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      popstateHandler!(
        new PopStateEvent("popstate", { state: { trash: true } }),
      );

      expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
      expect(mockGetUTubInfo).not.toHaveBeenCalled();
      expect(mockEndPopstateClose).toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("opens Trash and announces it below the desktop breakpoint", () => {
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      popstateHandler!(
        new PopStateEvent("popstate", { state: { trash: true } }),
      );

      expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
      expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
      expect($("#MobilePanelAnnouncement").text()).toBe("Now showing Trash");

      widthSpy.mockRestore();
    });

    it("does not announce Trash on desktop", () => {
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      popstateHandler!(
        new PopStateEvent("popstate", { state: { trash: true } }),
      );

      expect($("#MobilePanelAnnouncement").text()).toBe("");

      widthSpy.mockRestore();
    });

    it("normalizes { UTubID, mobilePanel: trash } to Trash with no tag-sheet close, validation or fetch", () => {
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);
      mockIsTagSheetOpen.mockReturnValue(true);
      const replaceStateSpy = vi.spyOn(window.history, "replaceState");

      popstateHandler!(
        new PopStateEvent("popstate", {
          state: { UTubID: 5, mobilePanel: "trash" },
        }),
      );

      expect(replaceStateSpy).toHaveBeenCalledWith(
        { trash: true },
        "",
        "/home?view=trash",
      );
      expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
      expect(mockCloseTagSheet).not.toHaveBeenCalled();
      expect(mockIsUtubIdValidFromStateAccess).not.toHaveBeenCalled();
      expect(mockGetUTubInfo).not.toHaveBeenCalled();
      expect(mockEmit).not.toHaveBeenCalledWith(
        expect.objectContaining({ event: UI_EVENTS.UI_MOBILE_NAV }),
      );

      replaceStateSpy.mockRestore();
      widthSpy.mockRestore();
    });

    it.each([
      ["tagSheetOpen", { UTubID: 5, mobilePanel: "urls", tagSheetOpen: true }],
      ["mobilePanel", { UTubID: 5, mobilePanel: "members" }],
      ["bare UTubID", { UTubID: 5 }],
    ])(
      "closes an open Trash when the %s entry's UTubID is inaccessible",
      (_label, state) => {
        mockIsTrashOpen.mockReturnValue(true);
        mockIsUtubIdValidFromStateAccess.mockReturnValue(false);

        popstateHandler!(new PopStateEvent("popstate", { state }));

        expect(mockCloseTrash).toHaveBeenCalled();
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
      },
    );

    it.each([
      ["tagSheetOpen", { UTubID: 5, mobilePanel: "urls", tagSheetOpen: true }],
      ["mobilePanel", { UTubID: 5, mobilePanel: "members" }],
      ["bare UTubID", { UTubID: 5 }],
    ])(
      "closes an open Trash when the %s entry's getUTubInfo rejects",
      async (_label, state) => {
        mockIsTrashOpen.mockReturnValue(true);
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockRejectedValue(new Error("nope"));

        popstateHandler!(new PopStateEvent("popstate", { state }));

        await vi.waitFor(() => {
          expect(mockResetHomePageToInitialState).toHaveBeenCalled();
        });
        expect(mockCloseTrash).toHaveBeenCalled();
      },
    );

    it("closes Trash when Back lands on /home (null state) while Trash is open", () => {
      mockIsTrashOpen.mockReturnValue(true);

      popstateHandler!(new PopStateEvent("popstate", { state: null }));

      expect(mockCloseTrash).toHaveBeenCalled();
      expect(mockResetHomePageToInitialState).toHaveBeenCalled();
    });

    it("selects the UTub when popping to a { UTubID } state while Trash is open", async () => {
      const fakeUTub = { id: 7, name: "Back To UTub" };
      mockIsTrashOpen.mockReturnValue(true);
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      popstateHandler!(new PopStateEvent("popstate", { state: { UTubID: 7 } }));

      // Trash closes through the UTUB_SELECTED path inside buildSelectedUTub,
      // not via an explicit closeTrash() call here.
      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      expect(mockOpenTrash).not.toHaveBeenCalled();
      expect(mockCloseTrash).not.toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("swallows the self-initiated tag-sheet back-close popstate without rebuilding", () => {
      // The tap-close's own history.back() arms the self-close flag; the
      // resulting popstate must be a no-op — no UTub rebuild (which would reset
      // selectedTagIDs and wipe the active tag filter), no bracket, no reset.
      mockConsumeTagSheetSelfBackClose.mockReturnValue(true);
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue({ id: 5, name: "Filtered UTub" });

      const event = new PopStateEvent("popstate", {
        state: { UTubID: 5, mobilePanel: "urls" },
      });
      popstateHandler!(event);

      expect(mockBuildSelectedUTub).not.toHaveBeenCalled();
      expect(mockGetUTubInfo).not.toHaveBeenCalled();
      expect(mockBeginPopstateClose).not.toHaveBeenCalled();
      expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
    });

    it("passes keepSettings when a settings save landed during the fetch", async () => {
      const fakeUTub = { id: 5, name: "Test UTub" };
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      mockShouldKeepSettings.mockReturnValue({
        keepSettings: true,
        keepMemberSettings: true,
        keepMemberSort: true,
        keepTagDisplay: true,
        forceOffKeys: ["urls.allow_short_links"],
      });
      vi.spyOn($.fn, "width").mockReturnValue(1200);

      popstateHandler!(
        new PopStateEvent("popstate", {
          state: { UTubID: 5 },
        }),
      );

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: true,
          keepMemberSettings: true,
          keepMemberSort: true,
          keepTagDisplay: true,
          forceOffKeys: ["urls.allow_short_links"],
        });
      });
      expect(mockShouldKeepSettings).toHaveBeenCalledWith({
        selectedUTub: fakeUTub,
        captured: {
          settingsVersion: 0,
          memberSettingsVersion: 0,
          memberSortVersion: 0,
          tagDisplayVersion: 0,
          policyLearnedVersion: 0,
        },
      });
      mockShouldKeepSettings.mockReturnValue(KEEP_NONE);
    });

    it("fetches and builds UTub when state has a valid UTubID", async () => {
      const fakeUTub = { id: 5, name: "Test UTub" };
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue(fakeUTub);

      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      const event = new PopStateEvent("popstate", {
        state: { UTubID: 5 },
      });
      popstateHandler!(event);

      expect(mockIsUtubIdValidFromStateAccess).toHaveBeenCalledWith(5);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });

      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).not.toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("replaces state and resets when UTubID is invalid (deleted UTub)", () => {
      mockIsUtubIdValidFromStateAccess.mockReturnValue(false);

      const replaceStateSpy = vi.spyOn(window.history, "replaceState");

      const event = new PopStateEvent("popstate", {
        state: { UTubID: 999 },
      });
      popstateHandler!(event);

      expect(replaceStateSpy).toHaveBeenCalledWith(null, "", "/home");
      expect(mockResetHomePageToInitialState).toHaveBeenCalled();

      replaceStateSpy.mockRestore();
    });

    it("restores cross-UTub search when state carries a crossSearch payload", () => {
      const crossSearch = { query: "cats", fields: ["url", "title", "tag"] };
      const event = new PopStateEvent("popstate", { state: { crossSearch } });
      popstateHandler!(event);

      expect(mockRestoreCrossUtubSearchFromHistory).toHaveBeenCalledWith(
        crossSearch,
      );
      // The crossSearch branch returns early — no UTub rebuild or home reset.
      expect(mockResetHomePageToInitialState).not.toHaveBeenCalled();
      expect(mockIsUtubIdValidFromStateAccess).not.toHaveBeenCalled();
    });

    it("exits search mode when popping to a UTub entry while search is open", async () => {
      mockIsCrossUtubSearchActive.mockReturnValue(true);
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue({ id: 5, name: "Test UTub" });
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      const event = new PopStateEvent("popstate", { state: { UTubID: 5 } });
      popstateHandler!(event);

      expect(mockExitCrossUtubSearchMode).toHaveBeenCalledWith({
        trigger: CROSS_UTUB_SEARCH_CLOSE_TRIGGER.HISTORY_NAV,
      });
      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalled();
      });

      widthSpy.mockRestore();
    });

    it("does not exit search mode when popping to a UTub entry and search is closed", () => {
      mockIsCrossUtubSearchActive.mockReturnValue(false);
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue({ id: 5, name: "Test UTub" });

      const event = new PopStateEvent("popstate", { state: { UTubID: 5 } });
      popstateHandler!(event);

      expect(mockExitCrossUtubSearchMode).not.toHaveBeenCalled();
    });

    it("resets to initial state when state has no UTubID property (non-UTub state)", () => {
      const event = new PopStateEvent("popstate", {
        state: { someOtherProp: "value" },
      });
      popstateHandler!(event);

      expect(mockResetHomePageToInitialState).toHaveBeenCalled();
      expect(mockIsUtubIdValidFromStateAccess).not.toHaveBeenCalled();
    });

    it("triggers mobile UI when on mobile viewport after valid UTub navigation", async () => {
      const fakeUTub = { id: 3, name: "Mobile UTub" };
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockResolvedValue(fakeUTub);

      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      const event = new PopStateEvent("popstate", {
        state: { UTubID: 3 },
      });
      popstateHandler!(event);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });

      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("resets when getUTubInfo rejects (error fetching UTub)", async () => {
      mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
      mockGetUTubInfo.mockRejectedValue(new Error("fetch failed"));

      const event = new PopStateEvent("popstate", {
        state: { UTubID: 7 },
      });
      popstateHandler!(event);

      await vi.waitFor(() => {
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
      });
    });

    describe("{ UTubID, mobilePanel } branch", () => {
      it("routes to the UTub deck and announces on a `utubs` panel popstate (mobile)", async () => {
        const fakeUTub = { id: 5, name: "Panel UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 5, mobilePanel: "utubs" },
        });
        popstateHandler!(event);

        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(mockSetMobileUIWhenUTubDeckSelected).toHaveBeenCalled();
        expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
          mobilePanel: "utubs",
        });
        expect($("#MobilePanelAnnouncement").text()).toBe(
          "Now showing UTub list",
        );
        expect(mockEmit).toHaveBeenCalledWith({
          event: UI_EVENTS.UI_MOBILE_NAV,
          target: "utubs",
          trigger: MOBILE_NAV_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("routes to the URL deck and announces on a `urls` panel popstate (mobile)", async () => {
        const fakeUTub = { id: 6, name: "Panel UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 6, mobilePanel: "urls" },
        });
        popstateHandler!(event);

        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(
          mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
        ).toHaveBeenCalled();
        expect($("#MobilePanelAnnouncement").text()).toBe("Now showing URLs");
        expect(mockEmit).toHaveBeenCalledWith({
          event: UI_EVENTS.UI_MOBILE_NAV,
          target: "urls",
          trigger: MOBILE_NAV_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("routes to the Member deck and announces on a `members` panel popstate (mobile)", async () => {
        const fakeUTub = { id: 7, name: "Panel UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 7, mobilePanel: "members" },
        });
        popstateHandler!(event);

        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(mockSetMobileUIWhenMemberDeckSelected).toHaveBeenCalled();
        expect($("#MobilePanelAnnouncement").text()).toBe(
          "Now showing Members",
        );
        expect(mockEmit).toHaveBeenCalledWith({
          event: UI_EVENTS.UI_MOBILE_NAV,
          target: "members",
          trigger: MOBILE_NAV_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("replaces state and resets when the panel entry's UTubID is invalid", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(false);
        const replaceStateSpy = vi.spyOn(window.history, "replaceState");

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 999, mobilePanel: "urls" },
        });
        popstateHandler!(event);

        expect(replaceStateSpy).toHaveBeenCalledWith(null, "", "/home");
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();

        replaceStateSpy.mockRestore();
      });

      it("rebuilds the UTub but does not route/announce on desktop", async () => {
        const fakeUTub = { id: 8, name: "Panel UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 8, mobilePanel: "members" },
        });
        popstateHandler!(event);

        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(mockSetMobileUIWhenMemberDeckSelected).not.toHaveBeenCalled();
        expect(mockEmit).not.toHaveBeenCalled();
        expect($("#MobilePanelAnnouncement").text()).toBe("");

        widthSpy.mockRestore();
      });

      it("stale-guard: an out-of-order older popstate resolution does not apply", async () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const olderUTub = { id: 5, name: "Older" };
        const newerUTub = { id: 6, name: "Newer" };
        let resolveOlder!: (value: unknown) => void;
        let resolveNewer!: (value: unknown) => void;
        const olderPromise = new Promise((resolve) => {
          resolveOlder = resolve;
        });
        const newerPromise = new Promise((resolve) => {
          resolveNewer = resolve;
        });
        mockGetUTubInfo
          .mockReturnValueOnce(olderPromise)
          .mockReturnValueOnce(newerPromise);

        // Fire two overlapping popstates (older then newer), both still pending.
        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 5, mobilePanel: "utubs" },
          }),
        );
        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 6, mobilePanel: "members" },
          }),
        );

        // Resolve the newer one first, then the (superseded) older one.
        resolveNewer(newerUTub);
        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: newerUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        resolveOlder(olderUTub);
        await Promise.resolve();
        await Promise.resolve();

        // Only the newer popstate's effects applied — the older is stale-gated.
        expect(mockBuildSelectedUTub).not.toHaveBeenCalledWith(
          expect.objectContaining({ selectedUTub: olderUTub }),
        );
        expect(mockSetMobileUIWhenMemberDeckSelected).toHaveBeenCalled();
        expect(mockSetMobileUIWhenUTubDeckSelected).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });
    });

    describe("{ tagSheetOpen } restore branch", () => {
      it("restores the sheet directly (mobile): openTagSheet with HISTORY_NAV, no deck-switch routers", async () => {
        const fakeUTub = { id: 5, name: "Sheet UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 5, mobilePanel: "urls", tagSheetOpen: true },
        });
        popstateHandler!(event);

        expect(mockBeginPopstateClose).toHaveBeenCalledTimes(1);
        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
          mobilePanel: "urls",
        });
        expect(mockOpenTagSheet).toHaveBeenCalledWith({
          trigger: TAG_SHEET_TOGGLE_TRIGGER.HISTORY_NAV,
        });
        // Restore bypasses the deck-switch routers (would auto-close the sheet).
        expect(mockSetMobileUIWhenUTubDeckSelected).not.toHaveBeenCalled();
        expect(mockSetMobileUIWhenMemberDeckSelected).not.toHaveBeenCalled();
        expect(mockEndPopstateClose).toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("rebuilds the UTub but does not reopen the sheet on desktop", async () => {
        const fakeUTub = { id: 5, name: "Sheet UTub" };
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue(fakeUTub);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 5, mobilePanel: "urls", tagSheetOpen: true },
        });
        popstateHandler!(event);

        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: fakeUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        expect(mockOpenTagSheet).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("replaces state and resets when the sheet entry's UTubID is invalid", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(false);
        const replaceStateSpy = vi.spyOn(window.history, "replaceState");

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 999, mobilePanel: "urls", tagSheetOpen: true },
        });
        popstateHandler!(event);

        expect(replaceStateSpy).toHaveBeenCalledWith(null, "", "/home");
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
        expect(mockEndPopstateClose).toHaveBeenCalled();

        replaceStateSpy.mockRestore();
      });

      it("self-heals a stale tag-sheet entry for a since-deleted/left UTub via the reset path, without reopening the sheet (DD-26)", () => {
        // Simulates the narrow slow-fadeOut window where a tag-sheet history
        // entry survives a delete/leave: the next Back to it fails the existing
        // isUtubIdValidFromStateAccess check and self-heals via the pre-plan
        // replaceState(null, "", "/home") + resetHomePageToInitialState path.
        mockIsUtubIdValidFromStateAccess.mockReturnValue(false);
        mockOpenTagSheet.mockClear();
        const replaceStateSpy = vi.spyOn(window.history, "replaceState");

        const event = new PopStateEvent("popstate", {
          state: { UTubID: 314, mobilePanel: "urls", tagSheetOpen: true },
        });
        popstateHandler!(event);

        expect(replaceStateSpy).toHaveBeenCalledWith(null, "", "/home");
        expect(mockResetHomePageToInitialState).toHaveBeenCalled();
        // The stale entry self-heals rather than trying to reopen a deleted
        // UTub's sheet.
        expect(mockOpenTagSheet).not.toHaveBeenCalled();
        expect(mockEndPopstateClose).toHaveBeenCalled();

        replaceStateSpy.mockRestore();
      });
    });

    describe("Back FROM an open sheet TO a non-sheet entry (DD-31/DD-32)", () => {
      it("same-panel close: returnFocus true, focusLandmark false, suppressAnnouncement true", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 5, name: "UTub" });
        mockIsTagSheetOpen.mockReturnValue(true);
        mockGetTagSheetOriginPanel.mockReturnValue("urls");
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 5, mobilePanel: "urls" },
          }),
        );

        expect(mockCloseTagSheet).toHaveBeenCalledWith({
          returnFocus: true,
          focusLandmark: false,
          suppressAnnouncement: true,
          trigger: TAG_SHEET_TOGGLE_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("cross-panel close: returnFocus false, focusLandmark true, suppressAnnouncement true", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 5, name: "UTub" });
        mockIsTagSheetOpen.mockReturnValue(true);
        mockGetTagSheetOriginPanel.mockReturnValue("urls");
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 5, mobilePanel: "members" },
          }),
        );

        expect(mockCloseTagSheet).toHaveBeenCalledWith({
          returnFocus: false,
          focusLandmark: true,
          suppressAnnouncement: true,
          trigger: TAG_SHEET_TOGGLE_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("legacy bare-UTubID destination close: suppressAnnouncement false (no competing panel announcement)", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 5, name: "UTub" });
        mockIsTagSheetOpen.mockReturnValue(true);
        mockGetTagSheetOriginPanel.mockReturnValue("urls");
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        popstateHandler!(
          new PopStateEvent("popstate", { state: { UTubID: 5 } }),
        );

        expect(mockCloseTagSheet).toHaveBeenCalledWith({
          returnFocus: true,
          focusLandmark: false,
          suppressAnnouncement: false,
          trigger: TAG_SHEET_TOGGLE_TRIGGER.HISTORY_NAV,
        });

        widthSpy.mockRestore();
      });

      it("does not close the sheet when it is not open", () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        mockGetUTubInfo.mockResolvedValue({ id: 5, name: "UTub" });
        mockIsTagSheetOpen.mockReturnValue(false);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        popstateHandler!(
          new PopStateEvent("popstate", {
            state: { UTubID: 5, mobilePanel: "members" },
          }),
        );

        expect(mockCloseTagSheet).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });
    });

    describe("bare { UTubID } branch stale-guard (sibling fix)", () => {
      it("an out-of-order older bare-UTubID resolution does not apply", async () => {
        mockIsUtubIdValidFromStateAccess.mockReturnValue(true);
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        const olderUTub = { id: 5, name: "Older" };
        const newerUTub = { id: 6, name: "Newer" };
        let resolveOlder!: (value: unknown) => void;
        let resolveNewer!: (value: unknown) => void;
        const olderPromise = new Promise((resolve) => {
          resolveOlder = resolve;
        });
        const newerPromise = new Promise((resolve) => {
          resolveNewer = resolve;
        });
        mockGetUTubInfo
          .mockReturnValueOnce(olderPromise)
          .mockReturnValueOnce(newerPromise);

        popstateHandler!(
          new PopStateEvent("popstate", { state: { UTubID: 5 } }),
        );
        popstateHandler!(
          new PopStateEvent("popstate", { state: { UTubID: 6 } }),
        );

        resolveNewer(newerUTub);
        await vi.waitFor(() => {
          expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
            selectedUTub: newerUTub,
            keepSettings: false,
            keepMemberSettings: false,
            keepMemberSort: false,
            keepTagDisplay: false,
            forceOffKeys: [],
          });
        });
        resolveOlder(olderUTub);
        await Promise.resolve();
        await Promise.resolve();

        expect(mockBuildSelectedUTub).not.toHaveBeenCalledWith(
          expect.objectContaining({ selectedUTub: olderUTub }),
        );
        // Only one mobile-UI application (from the newer popstate).
        expect(
          mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
        ).toHaveBeenCalledTimes(1);

        widthSpy.mockRestore();
      });
    });
  });

  describe("handlePageShow", () => {
    beforeEach(() => {
      initWindowEvents();
      // Default: no history state, no search params
      Object.defineProperty(window, "location", {
        value: { search: "", assign: vi.fn() },
        writable: true,
        configurable: true,
      });
      vi.spyOn(window.history, "replaceState").mockImplementation(vi.fn());
    });

    afterEach(() => {
      vi.restoreAllMocks();
    });

    it("sets initial listeners and UI when no history state and no search params", () => {
      // history.state is null by default
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      Object.defineProperty(window, "location", {
        value: { search: "", assign: vi.fn() },
        writable: true,
        configurable: true,
      });

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      expect(mockSetUTubEventListenersOnInitialPageLoad).toHaveBeenCalled();
      expect(mockSetCreateUTubEventListeners).toHaveBeenCalled();
      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetMemberDeckWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetTagDeckSubheaderWhenNoUTubSelected).toHaveBeenCalled();
    });

    it("strips stale search markers on pageshow when no search overlay is active", () => {
      mockStripStaleSearchMarkers.mockClear();
      mockIsCrossUtubSearchActive.mockReturnValue(false);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockStripStaleSearchMarkers).toHaveBeenCalledTimes(1);
    });

    it("leaves search markers alone on pageshow while the search overlay is active", () => {
      mockStripStaleSearchMarkers.mockClear();
      mockIsCrossUtubSearchActive.mockReturnValue(true);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockStripStaleSearchMarkers).not.toHaveBeenCalled();
    });

    it("fetches UTub info when history.state has UTubID", async () => {
      const fakeUTub = { id: 2, name: "Restored UTub" };
      Object.defineProperty(history, "state", {
        value: { UTubID: 2 },
        writable: true,
        configurable: true,
      });
      mockGetUTubInfo.mockResolvedValue(fakeUTub);

      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      expect(mockSetUTubEventListenersOnInitialPageLoad).toHaveBeenCalled();
      expect(mockGetUTubInfo).toHaveBeenCalledWith(2);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });

      widthSpy.mockRestore();
    });

    it("redirects to error page when search params are invalid (multiple params)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=1&extra=2", assign: assignMock },
        writable: true,
        configurable: true,
      });

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      expect(assignMock).toHaveBeenCalledWith("/error");
    });

    describe("?view=trash cold load", () => {
      function coldLoad({ search }: { search: string }): void {
        Object.defineProperty(history, "state", {
          value: null,
          writable: true,
          configurable: true,
        });
        Object.defineProperty(window, "location", {
          value: { search, assign: vi.fn() },
          writable: true,
          configurable: true,
        });
        pageshowHandler!(new Event("pageshow") as PageTransitionEvent);
      }

      it("opens Trash from history and rewrites the entry on desktop", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        coldLoad({ search: "?view=trash" });

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(window.location.assign).not.toHaveBeenCalled();
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(mockIsUtubIdValidOnPageLoad).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("opens Trash and keeps the URL below 992px", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        coldLoad({ search: "?view=trash" });

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(window.location.assign).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("treats a bare ?panel=trash like ?view=trash", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        coldLoad({ search: "?panel=trash" });

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(window.location.assign).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("normalizes ?UTubID=5&panel=trash to Trash with no UTub request", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

        coldLoad({ search: "?UTubID=5&panel=trash" });

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(mockIsUtubIdValidOnPageLoad).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("normalizes a reload on a { UTubID, mobilePanel: trash } entry", () => {
        Object.defineProperty(history, "state", {
          value: { UTubID: 5, mobilePanel: "trash" },
          writable: true,
          configurable: true,
        });
        Object.defineProperty(window, "location", {
          value: { search: "?UTubID=5&panel=trash", assign: vi.fn() },
          writable: true,
          configurable: true,
        });

        pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
      });

      it("prefers Trash over UTubID and drops UTubID", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        coldLoad({ search: "?view=trash&UTubID=3" });

        expect(mockOpenTrash).toHaveBeenCalledWith({ fromHistory: true });
        expect(window.history.replaceState).toHaveBeenCalledWith(
          { trash: true },
          "",
          "/home?view=trash",
        );
        expect(mockGetUTubInfo).not.toHaveBeenCalled();
        expect(window.location.assign).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("still rejects an unrecognized extra param", () => {
        const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

        coldLoad({ search: "?view=trash&extra=1" });

        expect(window.location.assign).toHaveBeenCalledWith("/error");
        expect(mockOpenTrash).not.toHaveBeenCalled();

        widthSpy.mockRestore();
      });

      it("ignores an unrecognized view value", () => {
        coldLoad({ search: "?view=bogus" });

        expect(window.location.assign).toHaveBeenCalledWith("/error");
        expect(mockOpenTrash).not.toHaveBeenCalled();
      });
    });

    it("does not redirect to error page when only email_change_status is present (DD-9 authenticated confirm-forward), degrading to the no-UTub state", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?email_change_status=success", assign: assignMock },
        writable: true,
        configurable: true,
      });

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      // The server-render-only banner param must not be treated as malformed.
      expect(assignMock).not.toHaveBeenCalledWith("/error");
      // No UTubID present → graceful no-UTub landing (DD-24).
      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetMemberDeckWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetTagDeckSubheaderWhenNoUTubSelected).toHaveBeenCalled();
    });

    it("still redirects to error page when email_change_status is combined with a genuinely-unrecognized param", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: {
          search: "?email_change_status=success&evil=1",
          assign: assignMock,
        },
        writable: true,
        configurable: true,
      });

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      // Recognizing email_change_status must not open a hole: an extra
      // unrecognized param still trips the malformed-params rejection.
      expect(assignMock).toHaveBeenCalledWith("/error");
    });

    it("redirects to error page when UTubID fails isValidUTubID check", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=abc", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(false);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      expect(mockIsValidUTubID).toHaveBeenCalledWith("abc");
      expect(assignMock).toHaveBeenCalledWith("/error");
    });

    it("redirects to error page when UTubID fails isUtubIdValidOnPageLoad check", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=42", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(false);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      expect(mockIsUtubIdValidOnPageLoad).toHaveBeenCalledWith("42");
      expect(window.history.replaceState).toHaveBeenCalledWith(
        null,
        "",
        "/home",
      );
      expect(assignMock).toHaveBeenCalledWith("/error");
    });

    it("fetches and builds UTub when search param UTubID is valid", async () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=10", assign: vi.fn() },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(true);

      const fakeUTub = { id: 10, name: "URL UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);

      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      await vi.waitFor(() => {
        expect(mockGetUTubInfo).toHaveBeenCalledWith(10);
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });

      widthSpy.mockRestore();
    });

    it("no longer rejects ?UTubID=<id>&panel=<x> (both recognized params)", async () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=10&panel=urls", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(true);
      const fakeUTub = { id: 10, name: "URL UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      await vi.waitFor(() => {
        expect(mockGetUTubInfo).toHaveBeenCalledWith(10);
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      // The recognized `panel` param must not trip the malformed-params redirect.
      expect(assignMock).not.toHaveBeenCalledWith("/error");
    });

    it("routes to the member deck on mobile for ?UTubID=10&panel=members", async () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=10&panel=members", assign: vi.fn() },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(true);
      const fakeUTub = { id: 10, name: "Member UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      expect(mockSetMobileUIWhenMemberDeckSelected).toHaveBeenCalled();
      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).not.toHaveBeenCalled();
      expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
        mobilePanel: "members",
      });

      widthSpy.mockRestore();
    });

    it("does not route to a mobile panel on desktop width for ?UTubID=10&panel=members", async () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=10&panel=members", assign: vi.fn() },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(true);
      const fakeUTub = { id: 10, name: "Member UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(1200);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      // Desktop shows all panels — no panel-specific mobile routing, no tracking.
      expect(mockSetMobileUIWhenMemberDeckSelected).not.toHaveBeenCalled();
      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).not.toHaveBeenCalled();
      expect(mockSetCurrentMobilePanel).not.toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("routes to the UTub deck on mobile for ?UTubID=10&panel=utubs", async () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=10&panel=utubs", assign: vi.fn() },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(true);
      const fakeUTub = { id: 10, name: "UTub Deck UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      expect(mockSetMobileUIWhenUTubDeckSelected).toHaveBeenCalled();
      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).not.toHaveBeenCalled();
      expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
        mobilePanel: "utubs",
      });

      widthSpy.mockRestore();
    });

    it("routes to the recorded panel from warm history.state on mobile", async () => {
      Object.defineProperty(history, "state", {
        value: { UTubID: 7, mobilePanel: "members" },
        writable: true,
        configurable: true,
      });
      const fakeUTub = { id: 7, name: "Warm UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      expect(mockSetMobileUIWhenMemberDeckSelected).toHaveBeenCalled();
      expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
        mobilePanel: "members",
      });

      widthSpy.mockRestore();
    });

    it("routes to the UTub deck from warm history.state with mobilePanel utubs on mobile", async () => {
      Object.defineProperty(history, "state", {
        value: { UTubID: 7, mobilePanel: "utubs" },
        writable: true,
        configurable: true,
      });
      const fakeUTub = { id: 7, name: "Warm UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      expect(mockSetMobileUIWhenUTubDeckSelected).toHaveBeenCalled();
      expect(mockSetCurrentMobilePanel).toHaveBeenCalledWith({
        mobilePanel: "utubs",
      });

      widthSpy.mockRestore();
    });

    it("ignores tagSheetOpen on warm history.state and lands on the url-deck", async () => {
      Object.defineProperty(history, "state", {
        value: { UTubID: 7, mobilePanel: "urls", tagSheetOpen: true },
        writable: true,
        configurable: true,
      });
      const fakeUTub = { id: 7, name: "Warm UTub" };
      mockGetUTubInfo.mockResolvedValue(fakeUTub);
      const widthSpy = vi.spyOn($.fn, "width").mockReturnValue(500);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      await vi.waitFor(() => {
        expect(mockBuildSelectedUTub).toHaveBeenCalledWith({
          selectedUTub: fakeUTub,
          keepSettings: false,
          keepMemberSettings: false,
          keepMemberSort: false,
          keepTagDisplay: false,
          forceOffKeys: [],
        });
      });
      // Sheet does not auto-reopen on reload — land on the underlying url-deck.
      expect(
        mockSetMobileUIWhenUTubSelectedOrURLNavSelected,
      ).toHaveBeenCalled();
      expect(mockOpenTagSheet).not.toHaveBeenCalled();

      widthSpy.mockRestore();
    });

    it("degrades gracefully (no banner) for ?panel=urls with no UTubID (DD-24)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?panel=urls", assign: assignMock },
        writable: true,
        configurable: true,
      });

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetMemberDeckWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetTagDeckSubheaderWhenNoUTubSelected).toHaveBeenCalled();
      expect(assignMock).not.toHaveBeenCalled();
      // The plain empty landing has nothing to explain — no banner (DD-33).
      expect(mockShowURLDeckBannerError).not.toHaveBeenCalled();
    });

    it("degrades gracefully (no banner) for ?panel=members with no UTubID (DD-24)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?panel=members", assign: assignMock },
        writable: true,
        configurable: true,
      });

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetMemberDeckWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetTagDeckSubheaderWhenNoUTubSelected).toHaveBeenCalled();
      expect(assignMock).not.toHaveBeenCalled();
      expect(mockShowURLDeckBannerError).not.toHaveBeenCalled();
    });

    it("degrades gracefully with a banner for an inaccessible UTubID + panel param (DD-24/DD-33)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=99999&panel=urls", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(false);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetMemberDeckWhenNoUTubSelected).toHaveBeenCalled();
      expect(mockSetTagDeckSubheaderWhenNoUTubSelected).toHaveBeenCalled();
      expect(assignMock).not.toHaveBeenCalled();
      expect(mockShowURLDeckBannerError).toHaveBeenCalledWith(
        "The UTub you tried to open is no longer available",
      );
    });

    it("degrades gracefully with a banner for a syntactically-invalid UTubID + panel param (DD-24/DD-33)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=abc&panel=urls", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(false);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      expect(mockSetUIWhenNoUTubSelected).toHaveBeenCalled();
      expect(assignMock).not.toHaveBeenCalled();
      expect(mockShowURLDeckBannerError).toHaveBeenCalledWith(
        "The UTub you tried to open is no longer available",
      );
    });

    it("still redirects a bare invalid UTubID with no panel to /error (unchanged scope)", () => {
      Object.defineProperty(history, "state", {
        value: null,
        writable: true,
        configurable: true,
      });
      const assignMock = vi.fn();
      Object.defineProperty(window, "location", {
        value: { search: "?UTubID=99999", assign: assignMock },
        writable: true,
        configurable: true,
      });
      mockIsValidUTubID.mockReturnValue(true);
      mockIsUtubIdValidOnPageLoad.mockReturnValue(false);

      pageshowHandler!(new Event("pageshow") as PageTransitionEvent);

      // No panel param → graceful degradation does NOT apply; keep /error.
      expect(assignMock).toHaveBeenCalledWith("/error");
      expect(mockShowURLDeckBannerError).not.toHaveBeenCalled();
      expect(mockSetUIWhenNoUTubSelected).not.toHaveBeenCalled();
    });

    it("does not build UTub when getUTubInfo resolves with null/undefined", async () => {
      Object.defineProperty(history, "state", {
        value: { UTubID: 2 },
        writable: true,
        configurable: true,
      });
      mockGetUTubInfo.mockResolvedValue(null);

      const event = new Event("pageshow") as PageTransitionEvent;
      pageshowHandler!(event);

      await vi.waitFor(() => {
        expect(mockGetUTubInfo).toHaveBeenCalledWith(2);
      });

      expect(mockBuildSelectedUTub).not.toHaveBeenCalled();
    });
  });
});
