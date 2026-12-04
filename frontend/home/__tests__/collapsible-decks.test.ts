import {
  initCollapsibleDecks,
  addCollapsibleClickableHeaderClass,
  removeCollapsibleClickableHeaderClass,
  minimizeMemberAndTagDecksWhenNoUTub,
  resetAllDecksIfCollapsed,
  applyPersistedDeckLayout,
} from "../collapsible-decks.js";
import { AppEvents, emit, on } from "../../lib/event-bus.js";
import { resetStore, setState } from "../../store/app-store.js";

vi.mock("../mobile.js", () => ({ isMobile: vi.fn(() => false) }));
vi.mock("../utubs/utils.js", () => ({ isUTubSelected: vi.fn(() => false) }));
vi.mock("../utubs/search.js", () => ({
  resetUTubSearch: vi.fn(),
}));
vi.mock("../utubs/create.js", () => ({ createUTubHideInput: vi.fn() }));
vi.mock("../members/create.js", () => ({ createMemberHideInput: vi.fn() }));
vi.mock("../members/search.js", () => ({ closeMemberNameFilter: vi.fn() }));
vi.mock("../tags/create.js", () => ({ createUTubTagHideInput: vi.fn() }));
vi.mock("../tags/search.js", () => ({ closeTagNameFilter: vi.fn() }));
vi.mock("../onboarding/nudges.js", () => ({ maybeShowNextTip: vi.fn() }));

const $ = window.jQuery;

const DECK_LAYOUT_STORAGE_KEY = "u4i:deckLayout";

// Map-backed localStorage stub, copied from `deck-layout-storage.test.ts`:
// happy-dom has no ambient localStorage, so without it every persistence write
// the caret handlers make would hit the module's try/catch and silently vanish,
// making the assertions below unfalsifiable.
function installStorageStub(): void {
  const data = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string): string | null => data.get(key) ?? null,
    setItem: (key: string, value: string): void => {
      data.set(key, String(value));
    },
    removeItem: (key: string): void => {
      data.delete(key);
    },
    clear: (): void => {
      data.clear();
    },
    key: (index: number): string | null =>
      Array.from(data.keys())[index] ?? null,
    get length(): number {
      return data.size;
    },
  });
}

// The raw persisted layout, or `null` when nothing was ever written — the
// difference between "saved as expanded" and "never saved at all".
function readPersistedLayout(): unknown {
  const raw = window.localStorage.getItem(DECK_LAYOUT_STORAGE_KEY);
  return raw === null ? null : JSON.parse(raw);
}

// Seed a saved layout the way a previous session's caret clicks would have,
// writing the raw key rather than calling the module so the restore path is
// exercised against real stored bytes.
function seedPersistedLayout(layout: {
  membersMinimized: boolean;
  tagsMinimized: boolean;
}): void {
  window.localStorage.setItem(DECK_LAYOUT_STORAGE_KEY, JSON.stringify(layout));
}

// restoreMemberAndTagDecksForUTub() is private and subscribed at module-eval
// scope, so it is reached the way production does: a real UTUB_SELECTED on the
// real event bus.
function selectUTub(): void {
  emit(AppEvents.UTUB_SELECTED, {
    utubID: 1,
    utubName: "MyUTub",
    urls: [],
    tags: [],
    members: [],
    utubOwnerID: 1,
    isCurrentUserOwner: true,
    currentUserID: 1,
  });
}

// data-last-collapsed="false" mirrors the Jinja default every deck is rendered
// with (UTubDeck.html:1, MemberDeck.html:1, TagsDeck.html:1); the Member/Tag
// `.sidePanelTitle.pad-b-0-25rem` wrappers mirror MemberDeckHeaders.html:1 and
// TagsDeck.html:2, which the collapse/reset paths add and remove that class on.
// Each header mirrors the production disclosure markup: a real <button> holding
// the caret AND the visible, unroled title <span>, with the semantic heading as
// a visually-hidden <h2> SIBLING after the button (ARIA prunes descendant roles
// inside a button, so the heading cannot nest). `aria-expanded="true"` is the
// static Jinja default the code then keeps in sync.
const DECK_HTML = `
  <div class="deck" id="UTubDeck" data-last-collapsed="false">
    <button type="button" id="UTubDeckHeaderAndCaret" aria-expanded="true" aria-controls="UTubDeckContent">
      <span class="title-caret"></span>
      <span id="UTubDeckHeader">UTubs</span>
    </button>
    <h2 id="UTubDeckHeaderA11y" class="visually-hidden">UTubs</h2>
    <div id="SearchUTubWrap"></div>
    <div id="UTubDeckContent" class="content"></div>
  </div>
  <div class="deck" id="MemberDeck" data-last-collapsed="false">
    <div class="titleElement sidePanelTitle pad-b-0-25rem">
      <button type="button" id="MemberDeckHeaderAndCaret" aria-expanded="true" aria-controls="MemberDeckContent">
        <span class="title-caret"></span>
        <span id="MemberDeckHeader">Members</span>
      </button>
      <h2 id="MemberDeckHeaderA11y" class="visually-hidden">Members</h2>
    </div>
    <div id="MemberDeckContent" class="content"></div>
  </div>
  <div class="deck" id="TagDeck" data-last-collapsed="false">
    <div class="titleElement sidePanelTitle pad-b-0-25rem">
      <button type="button" id="TagDeckHeaderAndCaret" aria-expanded="true" aria-controls="TagDeckContent">
        <span class="title-caret"></span>
        <span id="TagDeckHeader">Tags</span>
      </button>
      <h2 id="TagDeckHeaderA11y" class="visually-hidden">Tags</h2>
      <span id="TagDeckFilterPill"><span id="TagDeckFilterPillLabel"></span></span>
      <span id="TagDeckCollapsedFilterAnnouncement" class="visually-hidden" aria-live="polite"></span>
    </div>
    <div id="TagDeckContent" class="content"></div>
  </div>
`;

const DECK_HEADER_SELECTORS = [
  "#UTubDeckHeaderAndCaret",
  "#MemberDeckHeaderAndCaret",
  "#TagDeckHeaderAndCaret",
];

describe("Collapsible Decks", () => {
  beforeEach(() => {
    installStorageStub();
    document.body.innerHTML = DECK_HTML;
    initCollapsibleDecks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  describe("addCollapsibleClickableHeaderClass", () => {
    it("adds clickable class to all 3 deck headers", () => {
      removeCollapsibleClickableHeaderClass();
      addCollapsibleClickableHeaderClass();
      expect($("#UTubDeckHeaderAndCaret").hasClass("clickable")).toBe(true);
      expect($("#MemberDeckHeaderAndCaret").hasClass("clickable")).toBe(true);
      expect($("#TagDeckHeaderAndCaret").hasClass("clickable")).toBe(true);
    });
  });

  describe("removeCollapsibleClickableHeaderClass", () => {
    it("removes clickable class from all 3 deck headers", () => {
      removeCollapsibleClickableHeaderClass();
      expect($("#UTubDeckHeaderAndCaret").hasClass("clickable")).toBe(false);
      expect($("#MemberDeckHeaderAndCaret").hasClass("clickable")).toBe(false);
      expect($("#TagDeckHeaderAndCaret").hasClass("clickable")).toBe(false);
    });
  });

  describe("UTub deck header while the share chooser is choosing", () => {
    afterEach(() => {
      document.body.classList.remove("shareChoosing");
    });

    it("a click does not collapse the deck", () => {
      document.body.classList.add("shareChoosing");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
    });

    it("collapses again once choosing ends", () => {
      document.body.classList.add("shareChoosing");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      document.body.classList.remove("shareChoosing");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
    });
  });

  describe("single deck collapse and expand", () => {
    it("clicking #UTubDeckHeaderAndCaret collapses the UTub deck and closes caret", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        true,
      );
    });

    it("clicking #UTubDeckHeaderAndCaret again expands the deck", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
    });

    it("collapsing the UTub deck does not hide #SearchUTubWrap", () => {
      expect($("#SearchUTubWrap").hasClass("hidden")).toBe(false);
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect($("#SearchUTubWrap").hasClass("hidden")).toBe(false);
    });
  });

  describe("resetAllDecksIfCollapsed", () => {
    it("removes collapsed and closed classes from a collapsed UTub deck", () => {
      $(".deck#UTubDeck").addClass("collapsed");
      $("#UTubDeckHeaderAndCaret .title-caret").addClass("closed");

      resetAllDecksIfCollapsed();

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
    });

    it("is a no-op when no deck is collapsed", () => {
      resetAllDecksIfCollapsed();
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
    });

    // The Member branch used to `return` before the Tag branch ever ran, so a
    // Members-collapsed state stranded #TagDeck.collapsed — which the desktop ->
    // mobile crossing then relocates into the bottom sheet as an empty, unopenable
    // panel.
    it("expands all three decks, including the Tag deck the Member branch used to short-circuit past", () => {
      const deckSelectors = [
        ".deck#UTubDeck",
        ".deck#MemberDeck",
        ".deck#TagDeck",
      ];
      const caretSelectors = [
        "#UTubDeckHeaderAndCaret .title-caret",
        "#MemberDeckHeaderAndCaret .title-caret",
        "#TagDeckHeaderAndCaret .title-caret",
      ];
      deckSelectors.forEach((deckSelector) =>
        $(deckSelector).addClass("collapsed"),
      );
      caretSelectors.forEach((caretSelector) =>
        $(caretSelector).addClass("closed"),
      );

      resetAllDecksIfCollapsed();

      deckSelectors.forEach((deckSelector) =>
        expect($(deckSelector).hasClass("collapsed")).toBe(false),
      );
      caretSelectors.forEach((caretSelector) =>
        expect($(caretSelector).hasClass("closed")).toBe(false),
      );
    });

    // isUTubSelected() is false by default in this spec, so both guarded
    // pad-b-0-25rem re-adds fire — the Tag one only became reachable once the
    // Member branch stopped returning.
    it("re-adds pad-b-0-25rem to both the Member and Tag titles when no UTub is selected", () => {
      const titleSelectors = [
        "#MemberDeck > .sidePanelTitle",
        "#TagDeck > .sidePanelTitle",
      ];
      $(".deck#MemberDeck").addClass("collapsed");
      $("#MemberDeckHeaderAndCaret .title-caret").addClass("closed");
      $(".deck#TagDeck").addClass("collapsed");
      $("#TagDeckHeaderAndCaret .title-caret").addClass("closed");
      // The collapse handlers strip this class; the reset path restores it.
      titleSelectors.forEach((titleSelector) =>
        $(titleSelector).removeClass("pad-b-0-25rem"),
      );

      resetAllDecksIfCollapsed();

      titleSelectors.forEach((titleSelector) =>
        expect($(titleSelector).hasClass("pad-b-0-25rem")).toBe(true),
      );
    });
  });

  describe("tag filter close on collapse", () => {
    // Collapsing the Tag deck requires a selected UTub (otherwise the header is
    // inert and the collapse branch never runs).
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      vi.clearAllMocks();
    });

    it("collapsing the Tag deck closes the tag name filter", async () => {
      const { closeTagNameFilter } = await import("../tags/search.js");

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(closeTagNameFilter).toHaveBeenCalledTimes(1);
    });

    it("expanding the Tag deck does not close the tag name filter", async () => {
      const { closeTagNameFilter } = await import("../tags/search.js");

      // Collapse first, then clear mocks so only the expand call is observed.
      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.clearAllMocks();

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect(closeTagNameFilter).not.toHaveBeenCalled();
    });
  });

  describe("collapsed tag-filter announcement", () => {
    // [DD-19] The collapse click emits no TAG_FILTER_CHANGED, so the handler
    // writes the announcement itself — otherwise a user who collapses an
    // already-filtered deck hears nothing until they next change a filter.
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      resetStore();
    });

    afterEach(() => {
      resetStore();
    });

    const announcement = (): string =>
      $("#TagDeckCollapsedFilterAnnouncement").text();

    it("announces the applied filter count when the Tag deck is collapsed", () => {
      setState({ selectedTagIDs: [1, 2, 3] });

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(announcement()).toBe("3 tags filtered");
    });

    it("announces a single filter in the singular", () => {
      setState({ selectedTagIDs: [7] });

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect(announcement()).toBe("1 tag filtered");
    });

    it("clears a prior announcement when collapsed with no tag filter applied", () => {
      // Reached from a NON-default state on purpose: the fixture renders this
      // span empty, so asserting "" against a fresh fixture would survive
      // deleting the collapse-branch write outright. Collapsing once with a
      // filter applied puts a real sentence in the span; the second collapse,
      // with the filter gone, is what must clear it.
      setState({ selectedTagIDs: [1, 2] });
      $("#TagDeckHeaderAndCaret").trigger("click");
      expect(announcement()).toBe("2 tags filtered");
      $("#TagDeckHeaderAndCaret").trigger("click");

      setState({ selectedTagIDs: [] });
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(announcement()).toBe("");
    });

    it("does not announce when the Member deck is collapsed", () => {
      setState({ selectedTagIDs: [1, 2] });

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(announcement()).toBe("");
    });
  });

  describe("member filter close on collapse", () => {
    // Collapsing the Member deck requires a selected UTub (otherwise the header
    // is inert and the collapse branch never runs).
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      vi.clearAllMocks();
    });

    it("collapsing the Member deck closes the member name filter", async () => {
      const { closeMemberNameFilter } = await import("../members/search.js");

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(closeMemberNameFilter).toHaveBeenCalledTimes(1);
    });

    it("expanding the Member deck does not close the member name filter", async () => {
      const { closeMemberNameFilter } = await import("../members/search.js");

      // Collapse first, then clear mocks so only the expand call is observed.
      $("#MemberDeckHeaderAndCaret").trigger("click");
      vi.clearAllMocks();

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(closeMemberNameFilter).not.toHaveBeenCalled();
    });
  });

  describe("two-deck maximum enforcement", () => {
    // Collapsing the Member/Tag decks requires a selected UTub (otherwise they
    // are locked minimized and their headers are inert).
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
    });

    it("auto-expands the most-recently collapsed deck when a third is collapsed", () => {
      // 1st collapse: UTub (data-last-collapsed=true)
      $("#UTubDeckHeaderAndCaret").trigger("click");
      // 2nd collapse: Member (data-last-collapsed=true, UTub=false)
      $("#MemberDeckHeaderAndCaret").trigger("click");
      // 3rd collapse: Tag triggers auto-expand of Member (most recently collapsed)
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
    });

    // No deck carries data-last-collapsed="true" on a freshly-loaded page —
    // Jinja seeds "false" on all three and only a caret click ever flips one to
    // "true". Collapsing a third deck from that state must still evict one, and
    // the UTubs deck is the deterministic choice: it is the only deck that is
    // never auto-locked, so expanding it always leaves a usable left panel.
    //
    // The production route into that marker-free pair is the no-UTub state, where
    // minimizeMemberAndTagDecksWhenNoUTub() collapses and locks Members + Tags
    // without ever writing a marker. Collapsing the UTubs deck there would be
    // reverted by the cap immediately, so the click is inert instead — it must
    // not wipe the UTub search on a collapse that cannot stick.
    it("makes the UTubs caret click inert when Members and Tags are locked collapsed with no UTub selected", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      const { resetUTubSearch } = await import("../utubs/search.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      vi.clearAllMocks();

      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(resetUTubSearch).not.toHaveBeenCalled();
    });

    it("expands the UTubs deck when the Tag deck is collapsed third with no data-last-collapsed marker", () => {
      $(".deck#UTubDeck").addClass("collapsed");
      $("#UTubDeckHeaderAndCaret .title-caret").addClass("closed");
      $(".deck#MemberDeck").addClass("collapsed");
      $("#MemberDeckHeaderAndCaret .title-caret").addClass("closed");

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
    });
  });

  // data-last-collapsed is the 2-collapsed cap's LRU anchor, and it used to be
  // written on collapse but never cleared on expand — so it could name a deck
  // that is wide open. Two independent guards keep such a marker from
  // misdirecting an eviction: every expand path clears its own marker, and the
  // cap discards a marker naming a deck that is not actually `.collapsed`.
  describe("stale data-last-collapsed marker", () => {
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
    });

    it("clears the marker when the UTubs caret expands the deck again", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").attr("data-last-collapsed")).toBe("true");

      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#UTubDeck").attr("data-last-collapsed")).toBe("false");
    });

    it("clears the marker when the Member caret expands the deck again", () => {
      $("#MemberDeckHeaderAndCaret").trigger("click");
      expect($(".deck#MemberDeck").attr("data-last-collapsed")).toBe("true");

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#MemberDeck").attr("data-last-collapsed")).toBe("false");
    });

    it("clears the marker when the Tag caret expands the deck again", () => {
      $("#TagDeckHeaderAndCaret").trigger("click");
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("true");

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("false");
    });

    // The fourth writer is the programmatic expand: a UTub selection whose saved
    // layout has the deck open must not leave the marker an earlier caret
    // collapse wrote. Nothing re-seeds it here — seedLastCollapsedFromRestoredLayout()
    // returns early when neither deck came back collapsed.
    it("clears the marker when the persisted-layout restore expands the deck", () => {
      $("#TagDeckHeaderAndCaret").trigger("click");
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("true");
      seedPersistedLayout({ membersMinimized: false, tagsMinimized: false });

      selectUTub();

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("false");
    });

    // The cap's own half of the fix, asserted against a marker written straight
    // into the DOM: every expand path already clears its own, so this is the
    // safety net that keeps a marker left behind by some FUTURE expand path
    // harmless. Without it the stale marker is non-undefined, the
    // would-be-reverted guard lets the click through, and the collapse runs its
    // side effects (wiping an in-progress UTub search) for a collapse the cap
    // undoes in the same tick.
    it("treats a marker on an expanded deck as absent, keeping the UTubs click inert", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      const { resetUTubSearch } = await import("../utubs/search.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      // Marked, yet wide open — exactly what an expand path that forgot to
      // clear would leave behind.
      $(".deck#UTubDeck").attr("data-last-collapsed", "true");
      vi.clearAllMocks();

      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(resetUTubSearch).not.toHaveBeenCalled();
    });

    // The end-to-end sequence the two guards were added for, driven entirely
    // through real clicks and the real programmatic minimize: collapse the
    // UTubs deck, expand it again, then deselect the UTub so Members + Tags are
    // minimized programmatically (that path writes no marker of its own).
    // Re-clicking the UTubs caret from there must stay inert — the cap could
    // only ever "evict" the UTubs deck itself, silently undoing the user's own
    // click — and must leave the saved layout untouched.
    it("keeps the UTubs click inert after a collapse/expand cycle, with the saved layout untouched", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      const { resetUTubSearch } = await import("../utubs/search.js");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      const layoutBeforeClick = readPersistedLayout();
      vi.clearAllMocks();

      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(resetUTubSearch).not.toHaveBeenCalled();
      expect(readPersistedLayout()).toEqual(layoutBeforeClick);
    });
  });

  // The user's chosen Member/Tag layout is persisted so it survives UTub
  // switches and reloads. The write lives ONLY on the user-click path (and on
  // the cap's forced expand, which is the user's effective layout from then on)
  // — never on the app-forced programmatic paths.
  describe("deck layout persistence", () => {
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
    });

    it("persists a Member collapse and the expand that follows it", () => {
      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: true,
        tagsMinimized: false,
      });

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: false,
      });
    });

    it("persists a Tag collapse and the expand that follows it", () => {
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: true,
      });

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: false,
      });
    });

    // The UTubs deck is deliberately out of scope (Design Decision 1).
    it("persists nothing for a UTubs deck collapse", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect(readPersistedLayout()).toBeNull();
    });

    // With no UTub selected the Member/Tag headers are inert, so the synthetic
    // clicks the Selenium suite fires at a locked deck must not write a bogus
    // preference — the write sits after the isUTubSelected() guard.
    it("persists nothing for a click while no UTub is selected", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);

      $("#MemberDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toBeNull();
    });

    // isMobile() is a live viewport read: a desktop user who narrows the window
    // must not have the mobile layout's forced expand saved as their choice.
    it("persists nothing for a click while mobile", async () => {
      const { isMobile } = await import("../mobile.js");
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);

      $("#MemberDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      expect(readPersistedLayout()).toBeNull();
    });

    // Without this, a regression that poisons the saved value to "both
    // collapsed" on every UTub leave/delete would ship green.
    it("persists nothing when the app force-minimizes the decks with no UTub selected", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);

      minimizeMemberAndTagDecksWhenNoUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(readPersistedLayout()).toBeNull();
    });

    it("persists the Member deck's forced expand when the two-collapsed cap evicts it", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#MemberDeckHeaderAndCaret").trigger("click");
      expect(readPersistedLayout()).toEqual({
        membersMinimized: true,
        tagsMinimized: false,
      });

      // Collapsing a third deck evicts the Member deck (data-last-collapsed),
      // so the saved preference has to follow it back open.
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: true,
      });
    });

    it("persists the Tag deck's forced expand when the two-collapsed cap evicts it", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: true,
      });

      $("#MemberDeckHeaderAndCaret").trigger("click");

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: true,
        tagsMinimized: false,
      });
    });

    // The marker-free fallback expands the UTubs deck, which is never
    // persisted — only the Tag collapse that triggered the cap is saved.
    it("persists nothing extra when the cap's fallback evicts the UTubs deck", () => {
      $(".deck#UTubDeck").addClass("collapsed");
      $("#UTubDeckHeaderAndCaret .title-caret").addClass("closed");
      $(".deck#MemberDeck").addClass("collapsed");
      $("#MemberDeckHeaderAndCaret .title-caret").addClass("closed");

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect(readPersistedLayout()).toEqual({
        membersMinimized: false,
        tagsMinimized: true,
      });
    });
  });

  // Selecting a UTub used to force-expand the Member + Tag decks, erasing the
  // user's chosen layout on every switch. It now applies the saved layout
  // instead — unlocking the decks either way.
  describe("persisted layout restore on UTub selection", () => {
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
    });

    // The mobile case below flips isMobile(); reset it here rather than at the
    // end of that test so a failing assertion cannot leak the viewport into
    // every test that follows.
    afterEach(async () => {
      const { isMobile } = await import("../mobile.js");
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
    });

    it("restores only the deck the saved layout marks minimized", () => {
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(
        $("#MemberDeckHeaderAndCaret .title-caret").hasClass("closed"),
      ).toBe(true);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($("#TagDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
    });

    it("restores the Tag deck collapsed on its own", () => {
      seedPersistedLayout({ membersMinimized: false, tagsMinimized: true });

      selectUTub();

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      // Tags-only takes the same seeding branch as both-collapsed, so assert it
      // here rather than leaving that branch proven only by the "both" case.
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("true");
      expect($(".deck#MemberDeck").attr("data-last-collapsed")).toBe("false");
    });

    // A first-time user must get the original both-expanded layout. The decks
    // are locked collapsed FIRST (the real no-UTub state every cold load starts
    // in) so this cannot pass vacuously against a fixture that was never
    // collapsed — deleting the restore subscriber has to fail it.
    it("expands both decks when nothing was ever saved", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      expect(readPersistedLayout()).toBeNull();

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#TagDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      // Neither deck came back collapsed, so there is nothing to anchor the LRU
      // to and every marker stays at the Jinja default.
      for (const deckSelector of [
        ".deck#UTubDeck",
        ".deck#MemberDeck",
        ".deck#TagDeck",
      ]) {
        expect($(deckSelector).attr("data-last-collapsed")).toBe("false");
      }
    });

    // getDeckLayout() falls back to both-expanded on a corrupt value too, so a
    // poisoned key can never leave a user staring at two shut decks.
    it("expands both decks when the stored layout is malformed", () => {
      window.localStorage.setItem(DECK_LAYOUT_STORAGE_KEY, "{not-valid-json");

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
    });

    // The unlock is unconditional and runs ahead of every early return —
    // test_member_and_tag_decks_unlocked_when_utub_selected asserts it, and a
    // restored-collapsed deck that stayed locked could never be reopened.
    it("clears deck-locked and aria-disabled even when both decks restore collapsed", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      expect($(".deck#MemberDeck").hasClass("deck-locked")).toBe(true);
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: true });

      selectUTub();

      for (const deckSelector of [".deck#MemberDeck", ".deck#TagDeck"]) {
        expect($(deckSelector).hasClass("collapsed")).toBe(true);
        expect($(deckSelector).hasClass("deck-locked")).toBe(false);
      }
      for (const headerSelector of [
        "#MemberDeckHeaderAndCaret",
        "#TagDeckHeaderAndCaret",
      ]) {
        expect($(headerSelector).attr("aria-disabled")).toBeUndefined();
        expect($(headerSelector).attr("tabindex")).toBeUndefined();
      }
    });

    // Both persisted decks collapsed composes with a UTubs deck the user left
    // collapsed into three header-only decks. The UTubs deck is the one that is
    // never persisted, so forcing it open discards no saved intent.
    it("force-expands the UTubs deck when the restored layout would collapse all three", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: true });

      selectUTub();

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect($("#UTubDeckHeaderAndCaret .title-caret").hasClass("closed")).toBe(
        false,
      );
      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      // The user's own choice for the two persisted decks is left intact.
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
    });

    // Without a seeded marker every deck stays at the Jinja default "false",
    // so the next cap trip would hit the marker-free UTubs fallback instead of
    // evicting the deck the user actually left shut.
    it("seeds data-last-collapsed on the single deck restored collapsed", () => {
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });

      selectUTub();

      expect($(".deck#MemberDeck").attr("data-last-collapsed")).toBe("true");
      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("false");
      expect($(".deck#UTubDeck").attr("data-last-collapsed")).toBe("false");
    });

    // Both collapsed: the Tag deck is the later-restored of the two, so it is
    // the one the next collapse evicts.
    it("seeds the Tag deck as last-collapsed when both restore collapsed, and the cap then evicts it", () => {
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: true });

      selectUTub();

      expect($(".deck#TagDeck").attr("data-last-collapsed")).toBe("true");
      expect($(".deck#MemberDeck").attr("data-last-collapsed")).toBe("false");

      // Collapsing the UTubs deck now trips the cap, which evicts the marked
      // deck rather than falling back to expanding the UTubs deck itself.
      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
    });

    // The bottom pad belongs to an expanded header band; the click-collapse
    // path already strips it, and the programmatic restore now matches.
    it("strips pad-b-0-25rem from a deck it restores collapsed and leaves it on an expanded one", () => {
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });

      selectUTub();

      expect($("#MemberDeck > .sidePanelTitle").hasClass("pad-b-0-25rem")).toBe(
        false,
      );
      expect($("#TagDeck > .sidePanelTitle").hasClass("pad-b-0-25rem")).toBe(
        true,
      );
    });

    // The strip has no symmetric re-add, deliberately: the class belongs to the
    // no-UTub state (init.ts adds it from setUIWhenNoUTubSelected(), and every
    // re-add is guarded on !isUTubSelected()). Pinned so a future "fix" that
    // re-adds it on expand has to change this assertion consciously.
    it("does not re-add pad-b-0-25rem when it restores a previously-minimized deck expanded", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      expect($("#MemberDeck > .sidePanelTitle").hasClass("pad-b-0-25rem")).toBe(
        false,
      );
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($("#MemberDeck > .sidePanelTitle").hasClass("pad-b-0-25rem")).toBe(
        false,
      );
    });

    // Below the breakpoint the decks are not collapsible at all (the Tag deck
    // lives in the bottom sheet), so a saved collapse must not be applied —
    // but the unlock still has to run.
    it("unlocks the decks but applies no layout on mobile", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: true });
      // The decks come back expanded on the crossing to mobile.
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);
      resetAllDecksIfCollapsed();

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#MemberDeck").hasClass("deck-locked")).toBe(false);
      expect($(".deck#TagDeck").hasClass("deck-locked")).toBe(false);
    });

    // Reading the layout must never write one back: restore is not a user
    // choice, so it cannot overwrite the preference it just read. Asserted on
    // setItem rather than on the stored value, so a write that happens to
    // reproduce the seeded value is still caught.
    it("persists nothing of its own", () => {
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });
      const setItem = vi.spyOn(window.localStorage, "setItem");

      selectUTub();

      expect(setItem).not.toHaveBeenCalled();
      expect(readPersistedLayout()).toEqual({
        membersMinimized: true,
        tagsMinimized: false,
      });
      setItem.mockRestore();
    });
  });

  // mobile.ts calls the exported entry point directly on the crossing back to
  // desktop, bypassing the UTUB_SELECTED unlock, so its own guards are what
  // keep that call safe.
  describe("applyPersistedDeckLayout called directly", () => {
    // These cases flip isMobile() and isUTubSelected(); reset BOTH here rather
    // than inline so a failing assertion cannot leak either one into every test
    // that follows.
    afterEach(async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
    });

    it("re-applies a saved collapse after the mobile crossing expanded the decks", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });
      // Land in the real desktop state first — Member genuinely collapsed — so
      // the mobile reset below has something to undo and this cannot pass
      // vacuously against a fixture that was never collapsed.
      selectUTub();
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);

      // Exactly what the crossing into mobile does: expand every deck.
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);
      resetAllDecksIfCollapsed();
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      applyPersistedDeckLayout();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
    });

    // With no UTub selected both decks are locked collapsed and their carets
    // are hidden, so honouring a saved-expanded value would open a deck the
    // user has no way to shut again.
    it("leaves the locked no-UTub decks collapsed instead of applying a saved-expanded layout", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      seedPersistedLayout({ membersMinimized: false, tagsMinimized: false });
      minimizeMemberAndTagDecksWhenNoUTub();

      applyPersistedDeckLayout();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );
    });
  });

  // A programmatic collapse can fire while focus sits inside the deck (nothing
  // in the deck initiated it), and `.deck.collapsed .content` is
  // `visibility: hidden`, which prunes the focused node and drops focus to
  // <body>. Real-browser proof lives in
  // test_deck_minimize_ui.py::test_programmatic_collapse_moves_focus_to_the_deck_header;
  // these cases pin the JS contract itself (happy-dom loads no CSS, so the
  // pruning cannot be reproduced here — only the retarget it exists to avoid).
  describe("focus rescue on a programmatic collapse", () => {
    afterEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
    });

    function focusableInside(containerId: string): HTMLButtonElement {
      const button = document.createElement("button");
      button.type = "button";
      button.id = `${containerId}Control`;
      document.getElementById(containerId)!.appendChild(button);
      button.focus();
      expect(document.activeElement).toBe(button);
      return button;
    }

    it("moves focus to the deck header when the restore collapses the focused deck", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });
      focusableInside("MemberDeckContent");

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(document.activeElement).toBe(
        document.getElementById("MemberDeckHeaderAndCaret"),
      );
    });

    it("leaves focus alone when it sits outside the deck being collapsed", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });
      const outsideControl = focusableInside("UTubDeckContent");

      selectUTub();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect(document.activeElement).toBe(outsideControl);
    });

    it("does not disturb focus already parked on the collapsing deck's own header", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      seedPersistedLayout({ membersMinimized: true, tagsMinimized: false });
      const header = document.getElementById("MemberDeckHeaderAndCaret")!;
      header.focus();

      selectUTub();

      expect(document.activeElement).toBe(header);
    });
  });

  describe("onboarding nudge re-evaluation on expand", () => {
    // Expanding a Member/Tag deck re-evaluates the onboarding nudges, so a tip
    // whose anchor was hidden inside the collapsed deck can finally show. The
    // call is deferred one tick (the visibility transition is still in flight in
    // the click's own task), so fake timers make it deterministic.
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      vi.useFakeTimers();
      vi.clearAllMocks();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it("expanding the Member deck re-evaluates the onboarding nudges on the next tick", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      // Collapse first, then clear mocks so only the expand call is observed.
      $("#MemberDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();
      vi.clearAllMocks();

      $("#MemberDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(maybeShowNextTip).toHaveBeenCalledTimes(1);
    });

    it("expanding the Tag deck re-evaluates the onboarding nudges on the next tick", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();
      vi.clearAllMocks();

      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect(maybeShowNextTip).toHaveBeenCalledTimes(1);
    });

    it("collapsing the Member or Tag deck queues no nudge re-evaluation", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      $("#MemberDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");
      // Run the timers through to prove no deferred call was ever queued, not
      // just that none has fired yet.
      vi.runAllTimers();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(true);
      expect(maybeShowNextTip).not.toHaveBeenCalled();
    });

    // The two-collapsed cap opens a deck exactly like a caret click does, so a
    // nudge anchored inside the evicted deck has to be re-evaluated too. Fired
    // for all three eviction targets: NUDGE_REGISTRY anchors a tip in every
    // deck, not only the two persistable ones.
    it("re-evaluates the nudges when the cap evicts the Member deck", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#MemberDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();
      vi.clearAllMocks();

      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect(maybeShowNextTip).toHaveBeenCalledTimes(1);
    });

    it("re-evaluates the nudges when the cap evicts the Tag deck", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();
      vi.clearAllMocks();

      $("#MemberDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();

      expect($(".deck#TagDeck").hasClass("collapsed")).toBe(false);
      expect(maybeShowNextTip).toHaveBeenCalledTimes(1);
    });

    it("re-evaluates the nudges when the cap's marker-free fallback evicts the UTubs deck", async () => {
      const { maybeShowNextTip } = await import("../onboarding/nudges.js");

      $(".deck#UTubDeck").addClass("collapsed");
      $("#UTubDeckHeaderAndCaret .title-caret").addClass("closed");
      $(".deck#MemberDeck").addClass("collapsed");
      $("#MemberDeckHeaderAndCaret .title-caret").addClass("closed");

      $("#TagDeckHeaderAndCaret").trigger("click");
      vi.runAllTimers();

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);
      expect(maybeShowNextTip).toHaveBeenCalledTimes(1);
    });
  });

  // The headers are real <button> disclosure controls, so aria-expanded has to
  // track .collapsed on EVERY path — the Jinja templates render a static
  // aria-expanded="true" that is already wrong on first paint, since Members and
  // Tags are minimized at init when no UTub is selected.
  describe("deck header disclosure ARIA", () => {
    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
    });

    it("seeds aria-expanded and aria-controls from the live deck state on init", () => {
      // Strip the attributes the fixture inherits from Jinja and pre-collapse
      // one deck FIRST, so these assertions can only pass if init actually
      // wrote them — asserting the fixture's own static values would pass even
      // with enableDeckHeaderDisclosureForDesktop() deleted.
      document.body.innerHTML = DECK_HTML;
      for (const headerSelector of DECK_HEADER_SELECTORS) {
        $(headerSelector)
          .removeAttr("aria-expanded")
          .removeAttr("aria-controls");
      }
      $(".deck#TagDeck").addClass("collapsed");

      initCollapsibleDecks();

      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#TagDeckHeaderAndCaret").attr("aria-expanded")).toBe("false");
      expect($("#UTubDeckHeaderAndCaret").attr("aria-controls")).toBe(
        "UTubDeckContent",
      );
      expect($("#MemberDeckHeaderAndCaret").attr("aria-controls")).toBe(
        "MemberDeckContent",
      );
      expect($("#TagDeckHeaderAndCaret").attr("aria-controls")).toBe(
        "TagDeckContent",
      );
    });

    it.each(DECK_HEADER_SELECTORS)(
      "aria-expanded flips on every %s click",
      (headerSelector) => {
        $(headerSelector).trigger("click");
        expect($(headerSelector).attr("aria-expanded")).toBe("false");

        $(headerSelector).trigger("click");
        expect($(headerSelector).attr("aria-expanded")).toBe("true");
      },
    );

    it("aria-expanded follows the deck the two-collapsed cap force-expands", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#MemberDeckHeaderAndCaret").trigger("click");
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );

      // Collapsing a third deck evicts the one marked data-last-collapsed —
      // the Member deck here — so its header must re-announce itself expanded.
      $("#TagDeckHeaderAndCaret").trigger("click");

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("false");
      expect($("#TagDeckHeaderAndCaret").attr("aria-expanded")).toBe("false");
    });

    it("resetAllDecksIfCollapsed restores aria-expanded on all three headers", () => {
      $("#MemberDeckHeaderAndCaret").trigger("click");
      $("#TagDeckHeaderAndCaret").trigger("click");

      resetAllDecksIfCollapsed();

      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#TagDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
    });

    // minimizeMemberAndTagDecksWhenNoUTub() is the only caller of the
    // programmatic setDeckMinimized() path, so it stands in for it here.
    it("a programmatic minimize sets aria-expanded=false, aria-disabled and tabindex=-1", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);

      minimizeMemberAndTagDecksWhenNoUTub();

      for (const headerSelector of [
        "#MemberDeckHeaderAndCaret",
        "#TagDeckHeaderAndCaret",
      ]) {
        expect($(headerSelector).attr("aria-expanded")).toBe("false");
        // aria-disabled alone does NOT remove an element from the tab order —
        // the pairing with tabindex="-1" is the whole point.
        expect($(headerSelector).attr("aria-disabled")).toBe("true");
        expect($(headerSelector).attr("tabindex")).toBe("-1");
      }
      // The UTubs deck is never auto-locked.
      expect(
        $("#UTubDeckHeaderAndCaret").attr("aria-disabled"),
      ).toBeUndefined();
    });

    it("selecting a UTub clears aria-disabled/tabindex and re-expands the headers", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);

      // restoreMemberAndTagDecksForUTub() is private, reached via the bus.
      emit(AppEvents.UTUB_SELECTED, {
        utubID: 1,
        utubName: "MyUTub",
        urls: [],
        tags: [],
        members: [],
        utubOwnerID: 1,
        isCurrentUserOwner: true,
        currentUserID: 1,
      });

      for (const headerSelector of [
        "#MemberDeckHeaderAndCaret",
        "#TagDeckHeaderAndCaret",
      ]) {
        expect($(headerSelector).attr("aria-expanded")).toBe("true");
        expect($(headerSelector).attr("aria-disabled")).toBeUndefined();
        expect($(headerSelector).attr("tabindex")).toBeUndefined();
      }
    });
  });

  // Below 992px initCollapsibleDecks() binds NO click handler and .title-caret
  // is display:none, so the three <button>s would be dead tab stops announcing a
  // disclosure that does nothing. Worse for the Tag deck: sheet.ts relocates it
  // into the bottom sheet, where activating the button bubbles to
  // #TagDeckTitleGroup and closes the whole sheet.
  describe("mobile disclosure guard", () => {
    afterEach(async () => {
      const { isMobile } = await import("../mobile.js");
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
    });

    it("takes the headers out of the tab order and strips the disclosure ARIA on mobile init", async () => {
      const { isMobile } = await import("../mobile.js");
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);

      document.body.innerHTML = DECK_HTML;
      initCollapsibleDecks();

      for (const headerSelector of DECK_HEADER_SELECTORS) {
        expect($(headerSelector).attr("tabindex")).toBe("-1");
        expect($(headerSelector).attr("aria-expanded")).toBeUndefined();
        expect($(headerSelector).attr("aria-controls")).toBeUndefined();
      }
    });

    // setDeckHeaderLocked() no-ops on mobile, so a lock written on desktop can
    // only be cleared by the mobile strip itself — otherwise it sticks for the
    // whole mobile session, including after a UTub is selected.
    it("also clears a desktop-written aria-disabled on the crossing to mobile", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();
      expect($("#MemberDeckHeaderAndCaret").attr("aria-disabled")).toBe("true");

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);
      removeCollapsibleClickableHeaderClass();

      for (const headerSelector of DECK_HEADER_SELECTORS) {
        expect($(headerSelector).attr("aria-disabled")).toBeUndefined();
      }
    });

    it("restores the tab order and re-derives aria-expanded on the crossing back to desktop", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);
      removeCollapsibleClickableHeaderClass();
      // A deck left collapsed must come back as aria-expanded="false", not the
      // template's static "true".
      $(".deck#MemberDeck").addClass("collapsed");

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      addCollapsibleClickableHeaderClass();

      for (const headerSelector of DECK_HEADER_SELECTORS) {
        expect($(headerSelector).attr("tabindex")).toBeUndefined();
      }
      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("true");
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );
      expect($("#TagDeckHeaderAndCaret").attr("aria-controls")).toBe(
        "TagDeckContent",
      );
    });

    // initCollapsibleDecks() runs once, at DOM-ready. A page first loaded on
    // mobile therefore has NO click handlers bound, so the desktop crossing has
    // to bind them — otherwise it hands back focusable buttons that announce a
    // disclosure and do nothing.
    it("binds the collapse handlers on a mobile-first load that later crosses to desktop", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);

      document.body.innerHTML = DECK_HTML;
      initCollapsibleDecks();
      // Nothing is bound yet: a click on mobile must be inert.
      $("#UTubDeckHeaderAndCaret").trigger("click");
      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(false);

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      addCollapsibleClickableHeaderClass();

      $("#UTubDeckHeaderAndCaret").trigger("click");

      expect($(".deck#UTubDeck").hasClass("collapsed")).toBe(true);
      expect($("#UTubDeckHeaderAndCaret").attr("aria-expanded")).toBe("false");
    });

    // The real crossing runs resetAllDecksIfCollapsed() on the way to mobile,
    // which drops `.collapsed` but never `.deck-locked` — so without re-asserting
    // the no-UTub state the decks would come back visually expanded yet inert,
    // and aria-expanded="true" would contradict a locked, unusable deck.
    it("re-asserts the no-UTub lock on the desktop crossing instead of announcing a stale expanded state", async () => {
      const { isMobile } = await import("../mobile.js");
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);
      minimizeMemberAndTagDecksWhenNoUTub();

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(true);
      resetAllDecksIfCollapsed();
      removeCollapsibleClickableHeaderClass();
      // Exactly the stale state the crossing leaves behind.
      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(false);
      expect($(".deck#MemberDeck").hasClass("deck-locked")).toBe(true);

      (isMobile as ReturnType<typeof vi.fn>).mockReturnValue(false);
      addCollapsibleClickableHeaderClass();

      expect($(".deck#MemberDeck").hasClass("collapsed")).toBe(true);
      expect($("#MemberDeckHeaderAndCaret").attr("aria-expanded")).toBe(
        "false",
      );
      expect($("#MemberDeckHeaderAndCaret").attr("tabindex")).toBe("-1");
      expect($("#MemberDeckHeaderAndCaret").attr("aria-disabled")).toBe("true");
      // The UTubs deck is never auto-locked, so it stays a live tab stop.
      expect($("#UTubDeckHeaderAndCaret").attr("tabindex")).toBeUndefined();
    });
  });

  describe("DECK_COLLAPSE_CHANGED emission", () => {
    type CollapsePayload = { deck: string; collapsed: boolean };
    let received: CollapsePayload[];
    let unsubscribe: () => void;

    beforeEach(async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(true);
      received = [];
      unsubscribe = on(AppEvents.DECK_COLLAPSE_CHANGED, (payload) => {
        received.push(payload);
      });
    });

    afterEach(() => {
      unsubscribe();
    });

    it.each([
      ["#UTubDeckHeaderAndCaret", "utubs"],
      ["#MemberDeckHeaderAndCaret", "members"],
      ["#TagDeckHeaderAndCaret", "tags"],
    ])("%s click emits collapse then expand for %s", (header, deck) => {
      $(header).trigger("click");
      $(header).trigger("click");

      expect(received).toEqual([
        { deck, collapsed: true },
        { deck, collapsed: false },
      ]);
    });

    it("emits collapsed:false for the evicted deck when a third deck collapses", () => {
      $("#UTubDeckHeaderAndCaret").trigger("click");
      $("#MemberDeckHeaderAndCaret").trigger("click");
      received.length = 0;

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect(received).toContainEqual({ deck: "members", collapsed: false });
      expect(received).toContainEqual({ deck: "tags", collapsed: true });
    });

    it("emits collapsed:false for the UTubs deck when it is the fallback eviction", () => {
      $(".deck#UTubDeck").addClass("collapsed");
      $("#UTubDeckHeaderAndCaret .title-caret").addClass("closed");
      $(".deck#MemberDeck").addClass("collapsed");
      $("#MemberDeckHeaderAndCaret .title-caret").addClass("closed");

      $("#TagDeckHeaderAndCaret").trigger("click");

      expect(received).toContainEqual({ deck: "utubs", collapsed: false });
    });

    it("emits collapsed:false for each deck that resetAllDecksIfCollapsed expands", () => {
      for (const deck of ["UTub", "Member", "Tag"]) {
        $(`.deck#${deck}Deck`).addClass("collapsed");
        $(`#${deck}DeckHeaderAndCaret .title-caret`).addClass("closed");
      }

      resetAllDecksIfCollapsed();

      expect(received).toEqual(
        expect.arrayContaining([
          { deck: "utubs", collapsed: false },
          { deck: "members", collapsed: false },
          { deck: "tags", collapsed: false },
        ]),
      );
      expect(received.every((payload) => payload.collapsed === false)).toBe(
        true,
      );
    });

    it("emits collapsed:true for the decks setDeckMinimized collapses, once each", async () => {
      const { isUTubSelected } = await import("../utubs/utils.js");
      (isUTubSelected as ReturnType<typeof vi.fn>).mockReturnValue(false);

      minimizeMemberAndTagDecksWhenNoUTub();
      minimizeMemberAndTagDecksWhenNoUTub();

      expect(received).toEqual([
        { deck: "members", collapsed: true },
        { deck: "tags", collapsed: true },
      ]);
    });
  });
});
