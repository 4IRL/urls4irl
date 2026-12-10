import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  SELF_BACK_TIMEOUT_MS,
  consumeSearchSelfBack,
  getSearchBaseState,
  isOptionsEntryActive,
  isOptionsEntryState,
  isSearchEntryState,
  isSearchOpenMarkerState,
  pushOptionsEntry,
  pushSearchEntry,
  releaseOptionsEntry,
  releaseSearchEntry,
  replaceSearchEntryWithResults,
  resetSearchEntryState,
  stripStaleSearchMarkers,
} from "../search-entry.js";

describe("search-entry — history entry bookkeeping", () => {
  let pushSpy: ReturnType<typeof vi.spyOn>;
  let replaceSpy: ReturnType<typeof vi.spyOn>;
  let backSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    resetSearchEntryState();
    window.history.replaceState(
      { UTubID: 4, mobilePanel: "urls" },
      "",
      "/home",
    );
    pushSpy = vi.spyOn(window.history, "pushState");
    replaceSpy = vi.spyOn(window.history, "replaceState");
    backSpy = vi.spyOn(window.history, "back").mockImplementation(() => {});
  });

  afterEach(() => {
    pushSpy.mockRestore();
    replaceSpy.mockRestore();
    backSpy.mockRestore();
    vi.useRealTimers();
    resetSearchEntryState();
  });

  describe("state predicates", () => {
    it("recognizes the overlay marker, the results entry and the options marker", () => {
      expect(isSearchEntryState({ crossSearchOpen: true })).toBe(true);
      expect(isSearchEntryState({ crossSearch: { query: "a" } })).toBe(true);
      expect(isSearchEntryState({ UTubID: 4 })).toBe(false);
      expect(isSearchEntryState(null)).toBe(false);
      expect(isSearchEntryState("crossSearchOpen")).toBe(false);
      expect(isSearchOpenMarkerState({ crossSearchOpen: true })).toBe(true);
      expect(isSearchOpenMarkerState({ crossSearch: {} })).toBe(false);
      expect(isOptionsEntryState({ crossSearchOptionsOpen: true })).toBe(true);
      expect(isOptionsEntryState({ crossSearchOpen: true })).toBe(false);
    });
  });

  describe("pushSearchEntry", () => {
    it("pushes one same-URL entry carrying the base fields and the marker", () => {
      pushSearchEntry();

      expect(pushSpy).toHaveBeenCalledTimes(1);
      expect(window.history.state.crossSearchOpen).toBe(true);
      expect(window.history.state.UTubID).toBe(4);
      expect(window.location.pathname).toBe("/home");
      expect((getSearchBaseState() as { UTubID: number }).UTubID === 4).toBe(
        true,
      );
    });

    it("does not push when the current entry already stands for search", () => {
      pushSearchEntry();
      pushSpy.mockClear();

      pushSearchEntry();

      expect(pushSpy).not.toHaveBeenCalled();
    });

    it("pushes a fresh entry when reopened before the self-back popstate arrives", () => {
      pushSearchEntry();
      releaseSearchEntry({ mode: "back" });
      pushSpy.mockClear();

      pushSearchEntry();

      expect(pushSpy).toHaveBeenCalledTimes(1);
    });

    it("does not push on a results entry (restore from Back)", () => {
      window.history.replaceState(
        { crossSearch: { query: "a", fields: ["url"] } },
        "",
        "/home",
      );
      pushSpy.mockClear();

      pushSearchEntry();

      expect(pushSpy).not.toHaveBeenCalled();
      expect(getSearchBaseState()).toBe(null);
    });

    it("derives the base from a Forward-reopened marker entry", () => {
      window.history.replaceState(
        { UTubID: 4, mobilePanel: "urls", crossSearchOpen: true },
        "",
        "/home",
      );

      pushSearchEntry();

      const base = getSearchBaseState() as Record<string, unknown>;
      expect(base.UTubID === 4).toBe(true);
      expect("crossSearchOpen" in base).toBe(false);
    });

    it("pushes a bare marker over a null state", () => {
      window.history.replaceState(null, "", "/home");

      pushSearchEntry();

      expect(JSON.stringify(window.history.state)).toBe(
        '{"crossSearchOpen":true}',
      );
    });
  });

  describe("releaseSearchEntry", () => {
    it("back pops the entry once and swallows exactly one popstate", () => {
      pushSearchEntry();

      releaseSearchEntry({ mode: "back" });

      expect(backSpy).toHaveBeenCalledTimes(1);
      expect(consumeSearchSelfBack()).toBe(true);
      expect(consumeSearchSelfBack()).toBe(false);
    });

    it("replace strips the marker in place and never calls back", () => {
      pushSearchEntry();
      pushSpy.mockClear();

      releaseSearchEntry({ mode: "replace" });

      expect(backSpy).not.toHaveBeenCalled();
      expect(pushSpy).not.toHaveBeenCalled();
      expect("crossSearchOpen" in window.history.state).toBe(false);
      expect(window.history.state.UTubID).toBe(4);
      expect(consumeSearchSelfBack()).toBe(false);
    });

    it("none leaves history alone and clears the base", () => {
      pushSearchEntry();

      releaseSearchEntry({ mode: "none" });

      expect(backSpy).not.toHaveBeenCalled();
      expect(consumeSearchSelfBack()).toBe(false);
      expect(getSearchBaseState()).toBe(null);
    });

    it("skips back when the current entry is not the search entry", () => {
      releaseSearchEntry({ mode: "back" });

      expect(backSpy).not.toHaveBeenCalled();
      expect(consumeSearchSelfBack()).toBe(false);
    });

    it("pops a restored results entry too", () => {
      window.history.replaceState({ crossSearch: { query: "a" } }, "", "/home");

      releaseSearchEntry({ mode: "back" });

      expect(backSpy).toHaveBeenCalledTimes(1);
    });

    it("drops the self-back flag when no popstate ever arrives", () => {
      vi.useFakeTimers();
      pushSearchEntry();

      releaseSearchEntry({ mode: "back" });
      vi.advanceTimersByTime(SELF_BACK_TIMEOUT_MS + 1);

      expect(consumeSearchSelfBack()).toBe(false);
    });
  });

  describe("replaceSearchEntryWithResults", () => {
    it("turns the overlay entry into the results entry without pushing", () => {
      pushSearchEntry();
      pushSpy.mockClear();

      const replaced = replaceSearchEntryWithResults({
        results: { query: "cats", fields: ["url"] },
      });

      expect(replaced).toBe(true);
      expect(pushSpy).not.toHaveBeenCalled();
      expect(window.history.state.crossSearch.query).toBe("cats");
      expect("crossSearchOpen" in window.history.state).toBe(false);
    });

    it("refuses when the current entry is not a search entry", () => {
      expect(replaceSearchEntryWithResults({ results: { query: "a" } })).toBe(
        false,
      );
      expect(replaceSpy).not.toHaveBeenCalledWith(
        { crossSearch: { query: "a" } },
        "",
        "/home",
      );
    });
  });

  describe("options modal entry", () => {
    it("pushes once and pops once on a user close", () => {
      pushSearchEntry();
      pushSpy.mockClear();

      pushOptionsEntry();
      pushOptionsEntry();
      expect(pushSpy).toHaveBeenCalledTimes(1);
      expect(isOptionsEntryActive()).toBe(true);
      expect(window.history.state.crossSearchOpen).toBe(true);
      expect(window.history.state.crossSearchOptionsOpen).toBe(true);

      releaseOptionsEntry({ mode: "back" });
      releaseOptionsEntry({ mode: "back" });
      expect(backSpy).toHaveBeenCalledTimes(1);
      expect(isOptionsEntryActive()).toBe(false);
      expect(consumeSearchSelfBack()).toBe(true);
    });

    it("does not pop when the browser's own pop already closed it", () => {
      pushSearchEntry();
      pushOptionsEntry();

      releaseOptionsEntry({ mode: "none" });
      releaseOptionsEntry({ mode: "back" });

      expect(backSpy).not.toHaveBeenCalled();
      expect(isOptionsEntryActive()).toBe(false);
    });
  });

  describe("stripStaleSearchMarkers (reload / bfcache)", () => {
    it("strips both markers in place without adding an entry", () => {
      window.history.replaceState(
        {
          UTubID: 4,
          mobilePanel: "urls",
          crossSearchOpen: true,
          crossSearchOptionsOpen: true,
        },
        "",
        "/home",
      );
      pushSpy.mockClear();

      stripStaleSearchMarkers();

      expect(pushSpy).not.toHaveBeenCalled();
      expect(JSON.stringify(window.history.state)).toBe(
        '{"UTubID":4,"mobilePanel":"urls"}',
      );
    });

    it("leaves an unmarked entry untouched", () => {
      replaceSpy.mockClear();

      stripStaleSearchMarkers();

      expect(replaceSpy).not.toHaveBeenCalled();
    });
  });
});
