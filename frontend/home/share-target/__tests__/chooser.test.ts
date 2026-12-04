import { APP_CONFIG } from "../../../lib/config.js";
import { AppEvents, emit as emitAppEvent, on } from "../../../lib/event-bus.js";
import {
  clearOpenForm,
  getOpenForm,
  setOpenForm,
} from "../../../lib/modal-tracking.js";
import { getState, resetStore, setState } from "../../../store/app-store.js";
import { UI_EVENTS } from "../../../types/metrics-events.js";
import { makeUtubSummaryItem } from "../../../__tests__/helpers/utub-summary.js";

const { mockMetricsClient } = await vi.hoisted(
  async () => await import("../../../__tests__/helpers/mock-metrics-client.js"),
);

vi.mock("../../../lib/metrics-client.js", () => mockMetricsClient());

const { mobileState } = vi.hoisted(() => ({ mobileState: { mobile: false } }));

vi.mock("../../mobile.js", () => ({
  isMobile: () => mobileState.mobile,
  isCoarsePointer: () => false,
  setMobileUIWhenUTubDeckSelected: vi.fn(),
  setMobileUIWhenUTubNotSelectedOrUTubDeleted: vi.fn(),
  setMobileUIWhenUTubSelectedOrURLNavSelected: vi.fn(),
}));
vi.mock("../../utubs/selectors.js", () => ({ selectUTub: vi.fn() }));
vi.mock("../../urls/cards/create.js", () => ({
  createURLShowInputPrefilled: vi.fn(),
}));
vi.mock("../../urls/outcome-banner.js", () => ({
  showURLOutcomeBanner: vi.fn(),
}));
vi.mock("../../onboarding/nudges.js", () => ({ maybeShowNextTip: vi.fn() }));
vi.mock("../../collapsible-decks.js", () => ({
  refreshDeckHeaderDisclosure: vi.fn(),
}));

import { emit } from "../../../lib/metrics-client.js";
import {
  setMobileUIWhenUTubDeckSelected,
  setMobileUIWhenUTubNotSelectedOrUTubDeleted,
  setMobileUIWhenUTubSelectedOrURLNavSelected,
} from "../../mobile.js";
import { selectUTub } from "../../utubs/selectors.js";
import { createURLShowInputPrefilled } from "../../urls/cards/create.js";
import { showURLOutcomeBanner } from "../../urls/outcome-banner.js";
import { maybeShowNextTip } from "../../onboarding/nudges.js";
import { refreshDeckHeaderDisclosure } from "../../collapsible-decks.js";
import {
  _resetShareChooserForTests,
  initShareChooser,
  setShareConfirmHandler,
} from "../chooser.js";

interface RowSpec {
  id: number;
  name: string;
  locked?: boolean;
  hidden?: boolean;
}

const STRINGS = APP_CONFIG.strings;
const LONG_PATH = "a".repeat(200);

function rowMarkup(row: RowSpec): string {
  const padlock = row.locked
    ? '<svg class="utubLockedIcon" aria-label="Locked"></svg>'
    : "";
  return `<span class="UTubSelector${row.hidden ? " hidden" : ""}" utubid="${row.id}" tabindex="0"><b class="UTubName">${row.name}</b>${padlock}</span>`;
}

function render({
  rows,
  url = "https://example.com/page",
}: {
  rows: RowSpec[];
  url?: string;
}): void {
  document.body.innerHTML = `
    <button id="lhsToggleSeam">seam</button>
    <button id="toCrossUtubSearch">search</button>
    <div id="UTubDeck">
      <button id="UTubDeckHeaderAndCaret">UTubs</button>
      <div id="ShareTargetBanner" class="shareBanner hidden">
        <div><span>Add shared link</span><button id="ShareTargetCancel" type="button">Cancel</button></div>
        <div id="ShareTargetUrl">${url}</div>
        <p id="ShareTargetPrompt">Choose a UTub to add it to.</p>
        <p id="ShareTargetNoUTubs" class="hidden"></p>
        <button id="ShareTargetConfirm" type="button" aria-disabled="true">Choose a UTub</button>
      </div>
      <div id="createUTubWrap" class="hidden"></div>
      <div id="listUTubs">${rows.map(rowMarkup).join("")}</div>
      <div id="TrashSelectorWrap"><div id="TrashSelector"></div></div>
      <button id="utubBtnCreate">create</button>
    </div>
    <span id="shareTargetAnnouncement" aria-live="polite"></span>`;
  setState({
    utubs: rows.map((row) =>
      makeUtubSummaryItem({
        id: row.id,
        name: row.name,
        isLocked: row.locked ?? false,
      }),
    ),
    pendingShare: { url, title: "" },
  });
}

const THREE_ROWS: RowSpec[] = [
  { id: 1, name: "Alpha" },
  { id: 2, name: "Beta", locked: true },
  { id: 3, name: "Gamma" },
];

function el(id: string): HTMLElement {
  const found = document.getElementById(id);
  if (found === null) throw new Error(`missing #${id}`);
  return found;
}

function rowEls(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>(".UTubSelector"));
}

function row(id: number): HTMLElement {
  const found = rowEls().find(
    (candidate) => candidate.getAttribute("utubid") === String(id),
  );
  if (found === undefined) throw new Error(`missing row ${id}`);
  return found;
}

function press({
  target,
  key,
  type = "keydown",
}: {
  target: HTMLElement;
  key: string;
  type?: "keydown" | "keyup";
}): KeyboardEvent {
  const event = new KeyboardEvent(type, {
    key,
    bubbles: true,
    cancelable: true,
  });
  target.dispatchEvent(event);
  return event;
}

function pointerClick(target: HTMLElement): void {
  target.dispatchEvent(
    new MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }),
  );
}

function confirmText(): string {
  return el("ShareTargetConfirm").textContent ?? "";
}

async function flushObservers(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0));
}

function cancelEvents(): unknown[][] {
  return (
    emit as unknown as { mock: { calls: unknown[][] } }
  ).mock.calls.filter(
    ([args]) => (args as { event: string }).event === UI_EVENTS.UI_FORM_CANCEL,
  );
}

describe("share chooser", () => {
  beforeEach(() => {
    resetStore();
    mobileState.mobile = false;
    vi.mocked(emit).mockClear();
    vi.mocked(maybeShowNextTip).mockClear();
    vi.mocked(setMobileUIWhenUTubDeckSelected).mockClear();
    vi.mocked(setMobileUIWhenUTubNotSelectedOrUTubDeleted).mockClear();
    vi.mocked(refreshDeckHeaderDisclosure).mockClear();
  });

  afterEach(() => {
    _resetShareChooserForTests();
    clearOpenForm();
    document.body.innerHTML = "";
    document.body.className = "";
    vi.useRealTimers();
  });

  describe("activation", () => {
    it("does nothing without a pending share", () => {
      render({ rows: THREE_ROWS });
      setState({ pendingShare: null });
      initShareChooser();
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
      expect(el("ShareTargetBanner").classList.contains("hidden")).toBe(true);
      expect(el("listUTubs").hasAttribute("role")).toBe(false);
      expect(getOpenForm()).toBeNull();
    });

    it("decorates every row and shows the banner", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();

      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      expect(el("ShareTargetBanner").classList.contains("hidden")).toBe(false);
      expect(el("listUTubs").getAttribute("role")).toBe("radiogroup");
      expect(el("listUTubs").getAttribute("aria-describedby")).toBe(
        "ShareTargetPrompt",
      );
      expect(el("ShareTargetBanner").hasAttribute("role")).toBe(false);
      expect(rowEls().map((item) => item.getAttribute("role"))).toEqual([
        "radio",
        "radio",
        "radio",
      ]);
      expect(document.querySelectorAll(".shareRadio").length).toBe(3);
      expect(document.querySelectorAll(".shareRowLeft .UTubName").length).toBe(
        3,
      );
      expect(rowEls().map((item) => item.getAttribute("aria-checked"))).toEqual(
        ["false", "false", "false"],
      );
      expect(el("TrashSelectorWrap").classList.contains("hidden")).toBe(true);
      expect(getOpenForm()).toBe("share_target_choose");
    });

    it("marks locked rows disabled with an aria-hidden note and keeps the padlock label", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();

      const locked = row(2);
      expect(locked.classList.contains("shareLocked")).toBe(true);
      expect(locked.getAttribute("aria-disabled")).toBe("true");
      const note = locked.querySelector(".shareLockedNote");
      expect(note?.getAttribute("aria-hidden")).toBe("true");
      expect(note?.textContent).toBe("Locked");
      expect(
        locked.querySelector(".utubLockedIcon")?.getAttribute("aria-label"),
      ).toBe("Locked");
      expect(row(1).classList.contains("shareLocked")).toBe(false);
    });

    it("dims only .shareRowLeft inside a locked row", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const left = row(2).querySelector(".shareRowLeft");
      expect(left).not.toBeNull();
      expect(left?.querySelector(".shareRadio")).not.toBeNull();
      expect(
        row(2).querySelector(".shareLockedNote")?.closest(".shareRowLeft"),
      ).toBeNull();
    });

    it("writes the announcement and gives exactly one row the tab stop and focus", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();

      expect(el("shareTargetAnnouncement").textContent).toBe(
        `${STRINGS.SHARE_TARGET_ANNOUNCE} https://example.com/page`,
      );
      expect(rowEls().map((item) => item.getAttribute("tabindex"))).toEqual([
        "0",
        "-1",
        "-1",
      ]);
      expect(document.activeElement).toBe(row(1));
    });

    it("truncates a long URL in the announcement to host plus 80 characters", () => {
      const url = `https://example.com/${LONG_PATH}`;
      render({ rows: THREE_ROWS, url });
      initShareChooser();

      const text = el("shareTargetAnnouncement").textContent ?? "";
      expect(text.startsWith(STRINGS.SHARE_TARGET_ANNOUNCE)).toBe(true);
      expect(text).toContain("https://example.com/");
      expect(text.endsWith("…")).toBe(true);
      expect(text.includes(url)).toBe(false);
      expect(el("ShareTargetUrl").textContent).toBe(url);
    });

    it("on mobile with the URL panel showing, switches to the UTub list panel", () => {
      mobileState.mobile = true;
      render({ rows: THREE_ROWS });
      const left = document.createElement("div");
      left.id = "leftPanel";
      left.className = "hidden";
      document.body.append(left);
      initShareChooser();
      expect(
        setMobileUIWhenUTubNotSelectedOrUTubDeleted,
      ).toHaveBeenCalledOnce();
    });
  });

  describe("picking", () => {
    it("keeps Confirm disabled until a pick, then names the UTub", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );
      expect(confirmText()).toBe(STRINGS.SHARE_TARGET_CONFIRM_PICK);

      pointerClick(row(3));
      expect(row(3).classList.contains("sharePicked")).toBe(true);
      expect(row(3).getAttribute("aria-checked")).toBe("true");
      expect(el("ShareTargetConfirm").hasAttribute("aria-disabled")).toBe(
        false,
      );
      expect(confirmText()).toBe(`${STRINGS.SHARE_TARGET_CONFIRM_ADD_TO}Gamma`);
    });

    it("lets only one row be picked and never a locked one", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(1));
      pointerClick(row(2));
      pointerClick(row(3));
      expect(document.querySelectorAll(".sharePicked").length).toBe(1);
      expect(row(3).classList.contains("sharePicked")).toBe(true);

      pointerClick(row(2));
      expect(row(2).classList.contains("sharePicked")).toBe(false);
      expect(row(3).classList.contains("sharePicked")).toBe(true);
    });

    it("ArrowDown/ArrowUp move focus and pick, skipping locked and hidden rows", () => {
      render({
        rows: [
          { id: 1, name: "Alpha" },
          { id: 2, name: "Beta", locked: true },
          { id: 3, name: "Gamma", hidden: true },
          { id: 4, name: "Delta" },
        ],
      });
      initShareChooser();

      const down = press({ target: row(1), key: "ArrowDown" });
      expect(down.defaultPrevented).toBe(true);
      expect(row(4).classList.contains("sharePicked")).toBe(true);
      expect(document.activeElement).toBe(row(4));
      expect(row(4).getAttribute("tabindex")).toBe("0");

      press({ target: row(4), key: "ArrowUp" });
      expect(row(1).classList.contains("sharePicked")).toBe(true);
      expect(document.activeElement).toBe(row(1));
    });

    it("Space and Enter pick; Space on a picked row does nothing", () => {
      render({ rows: THREE_ROWS });
      const onConfirm = vi.fn();
      initShareChooser();
      setShareConfirmHandler(onConfirm);

      const space = press({ target: row(3), key: " " });
      expect(space.defaultPrevented).toBe(true);
      expect(row(3).classList.contains("sharePicked")).toBe(true);
      press({ target: row(3), key: " " });
      expect(row(3).classList.contains("sharePicked")).toBe(true);
      expect(onConfirm).not.toHaveBeenCalled();

      press({ target: row(1), key: "Enter" });
      expect(row(1).classList.contains("sharePicked")).toBe(true);
      expect(onConfirm).not.toHaveBeenCalled();
    });

    it("Enter on the picked row activates Confirm once and announces the hint", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const onConfirm = vi.fn();
      setShareConfirmHandler(onConfirm);

      press({ target: row(1), key: "Enter" });
      const describedBy = row(1).getAttribute("aria-describedby");
      expect(describedBy).toBe("ShareTargetEnterHint");
      expect(el("ShareTargetEnterHint").textContent).toBe(
        STRINGS.SHARE_TARGET_CONFIRM_HINT,
      );

      const enter = press({ target: row(1), key: "Enter" });
      expect(enter.defaultPrevented).toBe(true);
      expect(onConfirm).toHaveBeenCalledOnce();
      expect(onConfirm).toHaveBeenCalledWith({ utubID: 1, heldKey: "Enter" });
    });

    it("clears the hint when the pick clears", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      press({ target: row(1), key: "Enter" });
      row(1).remove();
      await flushObservers();
      expect(row(3).hasAttribute("aria-describedby")).toBe(false);
      expect(
        document.querySelectorAll("[aria-describedby='ShareTargetEnterHint']")
          .length,
      ).toBe(0);
    });
  });

  describe("rebuilds and filters", () => {
    it("clears the pick and reverts Confirm when the picked row is removed", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(3));
      row(3).remove();
      await flushObservers();
      expect(document.querySelectorAll(".sharePicked").length).toBe(0);
      expect(confirmText()).toBe(STRINGS.SHARE_TARGET_CONFIRM_PICK);
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );
    });

    it("clears the pick when the picked row is filtered out and retargets the tab stop", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(1));
      row(1).classList.add("hidden");
      await flushObservers();
      expect(document.querySelectorAll(".sharePicked").length).toBe(0);
      expect(row(3).getAttribute("tabindex")).toBe("0");
      expect(row(1).getAttribute("tabindex")).toBe("-1");
    });

    it("a filter that hides every row keeps the prompt and a disabled Confirm", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      for (const item of rowEls()) item.classList.add("hidden");
      await flushObservers();
      expect(el("ShareTargetPrompt").classList.contains("hidden")).toBe(false);
      expect(el("ShareTargetNoUTubs").classList.contains("hidden")).toBe(true);
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );
    });

    it("decorates a row added after activation", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const extra = document.createElement("span");
      extra.className = "UTubSelector";
      extra.setAttribute("utubid", "9");
      extra.innerHTML = '<b class="UTubName">Zeta</b>';
      setState({
        utubs: [
          ...getState().utubs,
          makeUtubSummaryItem({ id: 9, name: "Zeta" }),
        ],
      });
      el("listUTubs").append(extra);
      await flushObservers();
      expect(extra.getAttribute("role")).toBe("radio");
      expect(extra.querySelector(".shareRadio")).not.toBeNull();
    });
  });

  describe("state C", () => {
    it("zero UTubs shows the create-first message, announces it and focuses Cancel", () => {
      render({ rows: [] });
      initShareChooser();
      expect(el("ShareTargetNoUTubs").classList.contains("hidden")).toBe(false);
      expect(el("ShareTargetNoUTubs").textContent).toBe(
        STRINGS.SHARE_TARGET_NO_UTUBS,
      );
      expect(el("ShareTargetPrompt").classList.contains("hidden")).toBe(true);
      expect(el("ShareTargetConfirm").classList.contains("hidden")).toBe(true);
      expect(el("shareTargetAnnouncement").textContent).toBe(
        STRINGS.SHARE_TARGET_NO_UTUBS,
      );
      expect(document.activeElement).toBe(el("ShareTargetCancel"));
    });

    it("only locked UTubs shows the all-locked message", () => {
      render({ rows: [{ id: 1, name: "Alpha", locked: true }] });
      initShareChooser();
      expect(el("ShareTargetNoUTubs").textContent).toBe(
        STRINGS.SHARE_TARGET_ALL_LOCKED,
      );
      expect(el("shareTargetAnnouncement").textContent).toBe(
        STRINGS.SHARE_TARGET_ALL_LOCKED,
      );
      expect(document.activeElement).toBe(el("ShareTargetCancel"));
    });

    it("switches to state A when a UTub row is added", async () => {
      render({ rows: [] });
      initShareChooser();
      const added = document.createElement("span");
      added.className = "UTubSelector";
      added.setAttribute("utubid", "5");
      added.innerHTML = '<b class="UTubName">New</b>';
      setState({ utubs: [makeUtubSummaryItem({ id: 5, name: "New" })] });
      el("listUTubs").append(added);
      await flushObservers();
      expect(el("ShareTargetNoUTubs").classList.contains("hidden")).toBe(true);
      expect(el("ShareTargetPrompt").classList.contains("hidden")).toBe(false);
      expect(el("ShareTargetConfirm").classList.contains("hidden")).toBe(false);
      expect(added.getAttribute("tabindex")).toBe("0");
    });

    it("Escape on the banner cancels from state C", () => {
      render({ rows: [] });
      initShareChooser();
      const escape = press({ target: el("ShareTargetCancel"), key: "Escape" });
      expect(escape.defaultPrevented).toBe(true);
      expect(getState().pendingShare).toBeNull();
    });
  });

  describe("cancel and exit", () => {
    it("Cancel restores the rows, trash and focus, clears the share and reports", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(3));
      pointerClick(el("ShareTargetCancel"));

      expect(rowEls().some((item) => item.hasAttribute("role"))).toBe(false);
      expect(document.querySelectorAll(".shareRadio").length).toBe(0);
      expect(document.querySelectorAll(".shareRowLeft").length).toBe(0);
      expect(rowEls().map((item) => item.getAttribute("tabindex"))).toEqual([
        "0",
        "0",
        "0",
      ]);
      expect(row(1).querySelector(".UTubName")?.parentElement).toBe(row(1));
      expect(
        document.querySelectorAll(".sharePicked, .shareLocked").length,
      ).toBe(0);
      expect(el("listUTubs").hasAttribute("role")).toBe(false);
      expect(el("TrashSelectorWrap").classList.contains("hidden")).toBe(false);
      expect(el("ShareTargetBanner").classList.contains("hidden")).toBe(true);
      expect(getState().pendingShare).toBeNull();
      expect(getOpenForm()).toBeNull();
      expect(document.activeElement).toBe(row(1));
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
      expect(cancelEvents()).toEqual([
        [
          {
            event: UI_EVENTS.UI_FORM_CANCEL,
            form: "share_target_choose",
            trigger: "cancel_button",
          },
        ],
      ]);
      expect(maybeShowNextTip).toHaveBeenCalledOnce();
    });

    it("falls back to #utubBtnCreate when no row is visible", () => {
      render({ rows: [] });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      expect(document.activeElement).toBe(el("utubBtnCreate"));
    });

    it("Escape in the list and on the banner cancels with escape_key", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const fromList = press({ target: row(1), key: "Escape" });
      expect(fromList.defaultPrevented).toBe(true);
      expect(cancelEvents()[0][0]).toMatchObject({ trigger: "escape_key" });
      expect(getState().pendingShare).toBeNull();

      _resetShareChooserForTests();
      document.body.className = "";
      vi.mocked(emit).mockClear();
      render({ rows: THREE_ROWS });
      initShareChooser();
      const fromBanner = press({
        target: el("ShareTargetConfirm"),
        key: "Escape",
      });
      expect(fromBanner.defaultPrevented).toBe(true);
      expect(cancelEvents()[0][0]).toMatchObject({
        form: "share_target_choose",
        trigger: "escape_key",
      });
    });

    it("unbinds the banner Escape listener after exit", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      vi.mocked(emit).mockClear();
      const escape = press({ target: el("ShareTargetConfirm"), key: "Escape" });
      expect(escape.defaultPrevented).toBe(false);
      expect(cancelEvents().length).toBe(0);
    });

    it("exit never re-registers the chooser", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      expect(getOpenForm()).toBeNull();
      setOpenForm("utub_create");
      clearOpenForm();
      expect(getOpenForm()).toBeNull();
    });
  });

  describe("open-form ownership", () => {
    it("re-registers when another form closes while active", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      setOpenForm("utub_create");
      expect(getOpenForm()).toBe("utub_create");
      clearOpenForm();
      expect(getOpenForm()).toBe("share_target_choose");
    });

    it("cancel leaves a foreign registration in place", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      setOpenForm("utub_create");
      pointerClick(el("ShareTargetCancel"));
      expect(getOpenForm()).toBe("utub_create");
      clearOpenForm();
      expect(getOpenForm()).toBeNull();
    });
  });

  describe("blocked Confirm", () => {
    it("blocks Confirm while a foreign form is open and re-enables it after", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(1));
      setOpenForm("utub_create");

      const confirm = el("ShareTargetConfirm");
      expect(confirm.getAttribute("aria-disabled")).toBe("true");
      const reasons = (): (string | null)[] =>
        Array.from(document.querySelectorAll(".disabledReasonTooltip")).map(
          (tooltip) => tooltip.textContent,
        );
      expect(reasons()).toContain(STRINGS.SHARE_TARGET_CONFIRM_BLOCKED);

      clearOpenForm();
      expect(confirm.hasAttribute("aria-disabled")).toBe(false);
      expect(reasons()).not.toContain(STRINGS.SHARE_TARGET_CONFIRM_BLOCKED);
    });

    it("a pick made while blocked is honoured once the form closes", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      setOpenForm("utub_create");
      pointerClick(row(3));
      const confirm = el("ShareTargetConfirm");
      expect(confirm.getAttribute("aria-disabled")).toBe("true");
      expect(confirmText()).toBe(`${STRINGS.SHARE_TARGET_CONFIRM_ADD_TO}Gamma`);

      clearOpenForm();
      expect(confirm.hasAttribute("aria-disabled")).toBe(false);
      expect(confirmText()).toBe(`${STRINGS.SHARE_TARGET_CONFIRM_ADD_TO}Gamma`);
    });

    it("blocks Confirm while #createUTubWrap is visible", async () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(1));
      el("createUTubWrap").classList.remove("hidden");
      await flushObservers();
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );

      el("createUTubWrap").classList.add("hidden");
      await flushObservers();
      expect(el("ShareTargetConfirm").hasAttribute("aria-disabled")).toBe(
        false,
      );
    });

    it("an aria-disabled Confirm does not run the handler", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const onConfirm = vi.fn();
      setShareConfirmHandler(onConfirm);
      pointerClick(el("ShareTargetConfirm"));
      expect(onConfirm).not.toHaveBeenCalled();
      pointerClick(row(1));
      pointerClick(el("ShareTargetConfirm"));
      expect(onConfirm).toHaveBeenCalledOnce();
    });
  });

  describe("create while choosing", () => {
    it("makes a newly selected UTub the pick and re-shows the list on mobile", async () => {
      mobileState.mobile = true;
      render({ rows: THREE_ROWS });
      initShareChooser();
      const added = document.createElement("span");
      added.className = "UTubSelector active";
      added.setAttribute("utubid", "7");
      added.innerHTML = '<b class="UTubName">Fresh</b>';
      setState({
        utubs: [
          ...getState().utubs,
          makeUtubSummaryItem({ id: 7, name: "Fresh" }),
        ],
      });
      el("listUTubs").append(added);

      emitAppEvent(AppEvents.UTUB_SELECTED, {
        utubID: 7,
        utubName: "Fresh",
        urls: [],
        tags: [],
        members: [],
        utubOwnerID: 1,
        isCurrentUserOwner: true,
        currentUserID: 1,
      });

      expect(setMobileUIWhenUTubDeckSelected).toHaveBeenCalledOnce();
      expect(added.classList.contains("sharePicked")).toBe(true);
      expect(added.classList.contains("active")).toBe(true);
      expect(confirmText()).toBe(`${STRINGS.SHARE_TARGET_CONFIRM_ADD_TO}Fresh`);
      expect(el("ShareTargetConfirm").hasAttribute("aria-disabled")).toBe(
        false,
      );
    });

    it("stops listening after exit", () => {
      mobileState.mobile = true;
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      emitAppEvent(AppEvents.UTUB_SELECTED, {
        utubID: 1,
        utubName: "Alpha",
        urls: [],
        tags: [],
        members: [],
        utubOwnerID: 1,
        isCurrentUserOwner: true,
        currentUserID: 1,
      });
      expect(setMobileUIWhenUTubDeckSelected).not.toHaveBeenCalled();
    });
  });

  describe("inert controls", () => {
    it("blocks the LHS toggle, deck header and cross-search with the bridged reason, then restores them", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      for (const id of [
        "lhsToggleSeam",
        "UTubDeckHeaderAndCaret",
        "toCrossUtubSearch",
      ]) {
        expect(el(id).getAttribute("aria-disabled")).toBe("true");
      }
      const reasons = Array.from(
        document.querySelectorAll(".disabledReasonTooltip"),
      ).map((tooltip) => tooltip.textContent);
      expect(
        reasons.filter((text) => text === STRINGS.SHARE_TARGET_INERT_REASON)
          .length,
      ).toBe(3);

      pointerClick(el("ShareTargetCancel"));
      for (const id of [
        "lhsToggleSeam",
        "UTubDeckHeaderAndCaret",
        "toCrossUtubSearch",
      ]) {
        expect(el(id).hasAttribute("aria-disabled")).toBe(false);
      }
      expect(document.querySelectorAll(".disabledReasonTooltip").length).toBe(
        0,
      );
      expect(refreshDeckHeaderDisclosure).toHaveBeenCalled();
    });
  });

  describe("store changes", () => {
    it("a row becomes pickable when the store catches up", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const original = getState().utubs;
      setState({ utubs: [] });
      expect(row(1).classList.contains("shareLocked")).toBe(true);

      setState({ utubs: original });
      expect(row(1).classList.contains("shareLocked")).toBe(false);
      pointerClick(row(1));
      expect(row(1).classList.contains("sharePicked")).toBe(true);
    });

    it("a store change after exit no longer re-decorates rows", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      setState({ utubs: [] });
      expect(row(1).classList.contains("shareLocked")).toBe(false);
      expect(row(1).hasAttribute("role")).toBe(false);
    });
  });

  describe("Confirm hint", () => {
    it("describes the picked row only while Confirm is enabled", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(row(1));
      expect(row(1).getAttribute("aria-describedby")).toBe(
        "ShareTargetEnterHint",
      );

      setOpenForm("utub_create");
      expect(row(1).hasAttribute("aria-describedby")).toBe(false);

      clearOpenForm();
      expect(row(1).getAttribute("aria-describedby")).toBe(
        "ShareTargetEnterHint",
      );
    });

    it("no row carries the hint before anything is picked", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      expect(
        document.querySelectorAll("[aria-describedby='ShareTargetEnterHint']")
          .length,
      ).toBe(0);
    });
  });

  describe("breakpoint re-assert", () => {
    let changeListeners: Array<() => void>;
    let removeSpy: ReturnType<typeof vi.fn>;
    const originalMatchMedia = window.matchMedia;

    beforeEach(() => {
      changeListeners = [];
      removeSpy = vi.fn();
      window.matchMedia = vi.fn().mockReturnValue({
        matches: false,
        addEventListener: (_type: string, listener: () => void) => {
          changeListeners.push(listener);
        },
        removeEventListener: removeSpy,
      });
      vi.useFakeTimers();
    });

    afterEach(() => {
      window.matchMedia = originalMatchMedia;
    });

    it("re-blocks the controls after another handler rewrote them", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      const header = el("UTubDeckHeaderAndCaret");
      header.removeAttribute("aria-disabled");

      changeListeners.forEach((listener) => listener());
      vi.runAllTimers();

      expect(header.getAttribute("aria-disabled")).toBe("true");
    });

    it("removes the listener on exit and never re-blocks afterwards", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      changeListeners.forEach((listener) => listener());
      pointerClick(el("ShareTargetCancel"));
      expect(removeSpy).toHaveBeenCalledWith("change", changeListeners[0]);

      vi.runAllTimers();
      expect(el("UTubDeckHeaderAndCaret").hasAttribute("aria-disabled")).toBe(
        false,
      );
    });
  });

  describe("confirm", () => {
    function selected(utubID: number): void {
      emitAppEvent(AppEvents.UTUB_SELECTED, {
        utubID,
        utubName: "x",
        urls: [],
        tags: [],
        members: [],
        utubOwnerID: 1,
        isCurrentUserOwner: true,
        currentUserID: 1,
      });
    }

    function startAndPick(id: number): void {
      initShareChooser();
      pointerClick(row(id));
    }

    beforeEach(() => {
      vi.mocked(selectUTub).mockClear();
      vi.mocked(createURLShowInputPrefilled).mockClear();
      vi.mocked(showURLOutcomeBanner).mockClear();
      vi.mocked(setMobileUIWhenUTubSelectedOrURLNavSelected).mockClear();
    });

    it("on a non-active UTub selects once and prefills only after UTUB_SELECTED", () => {
      render({ rows: THREE_ROWS });
      setState({ pendingShare: { url: "https://example.com/p", title: "T" } });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));

      expect(selectUTub).toHaveBeenCalledOnce();
      expect(vi.mocked(selectUTub).mock.calls[0]![0]).toBe(3);
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();

      selected(3);
      expect(createURLShowInputPrefilled).toHaveBeenCalledWith({
        utubID: 3,
        urlString: "https://example.com/p",
        urlTitle: "T",
      });
      expect(getState().pendingShare).toBeNull();
    });

    it("on the active UTub prefills immediately without selectUTub", () => {
      mobileState.mobile = true;
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      startAndPick(1);
      pointerClick(el("ShareTargetConfirm"));

      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).toHaveBeenCalledOnce();
      expect(
        setMobileUIWhenUTubSelectedOrURLNavSelected,
      ).toHaveBeenCalledOnce();
      expect(getState().pendingShare).toBeNull();
    });

    it("passes an empty title through", () => {
      render({ rows: THREE_ROWS });
      setState({
        activeUTubID: 1,
        pendingShare: { url: "https://example.com/p", title: "" },
      });
      startAndPick(1);
      pointerClick(el("ShareTargetConfirm"));
      expect(
        vi.mocked(createURLShowInputPrefilled).mock.calls[0]![0].urlTitle,
      ).toBe("");
    });

    it("exits chooser mode without a cancel event or a tip", () => {
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      startAndPick(1);
      pointerClick(el("ShareTargetConfirm"));

      expect(getOpenForm()).toBeNull();
      expect(cancelEvents()).toHaveLength(0);
      expect(maybeShowNextTip).not.toHaveBeenCalled();
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
      expect(rowEls().map((item) => item.getAttribute("tabindex"))).toEqual([
        "0",
        "0",
        "0",
      ]);
    });

    it("keeps the choosing class until keyup after a keyboard confirm", () => {
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      initShareChooser();
      press({ target: row(1), key: "Enter" });
      press({ target: row(1), key: "Enter" });

      expect(createURLShowInputPrefilled).toHaveBeenCalledOnce();
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      press({ target: row(2), key: "Enter", type: "keyup" });
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).toHaveBeenCalledOnce();
      expect(getOpenForm()).toBeNull();
    });

    it("pagehide clears the held choosing class after a keyboard confirm", () => {
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      initShareChooser();
      press({ target: row(1), key: "Enter" });
      press({ target: row(1), key: "Enter" });
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      window.dispatchEvent(new Event("pagehide"));
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("Enter on the Confirm button holds the class; fallback timer and pagehide clear it", () => {
      vi.useFakeTimers();
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      startAndPick(1);
      press({ target: el("ShareTargetConfirm"), key: "Enter" });
      el("ShareTargetConfirm").dispatchEvent(
        new MouseEvent("click", { bubbles: true, detail: 0 }),
      );
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      vi.advanceTimersByTime(301);
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("does nothing while Confirm is aria-disabled", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetConfirm"));
      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(el("ShareTargetBanner").classList.contains("hidden")).toBe(false);
    });

    it("does nothing while another home form is open, then works once it closes", async () => {
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      startAndPick(1);
      el("createUTubWrap").classList.remove("hidden");
      await flushObservers();
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );
      pointerClick(el("ShareTargetConfirm"));
      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(document.body.classList.contains("shareChoosing")).toBe(true);

      el("createUTubWrap").classList.add("hidden");
      await flushObservers();
      pointerClick(el("ShareTargetConfirm"));
      expect(createURLShowInputPrefilled).toHaveBeenCalledOnce();
    });

    it("refuses when a non-chooser form id is open", () => {
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1 });
      startAndPick(1);
      clearOpenForm();
      setOpenForm("utub_create");
      pointerClick(el("ShareTargetConfirm"));
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(selectUTub).not.toHaveBeenCalled();
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
    });

    it("refuses on a non-active UTub while the create-UTub form is open", async () => {
      render({ rows: THREE_ROWS });
      startAndPick(3);
      el("createUTubWrap").classList.remove("hidden");
      await flushObservers();
      pointerClick(el("ShareTargetConfirm"));
      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(el("ShareTargetConfirm").getAttribute("aria-disabled")).toBe(
        "true",
      );
      expect(
        Array.from(document.querySelectorAll(".disabledReasonTooltip")).map(
          (tooltip) => tooltip.textContent,
        ),
      ).toContain(STRINGS.SHARE_TARGET_CONFIRM_BLOCKED);
    });

    it("drops the subscription when a different UTub is selected first", () => {
      render({ rows: THREE_ROWS });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      selected(1);
      selected(3);
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(getState().pendingShare).toBeNull();
    });

    it("pagehide drops the subscription", () => {
      render({ rows: THREE_ROWS });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      window.dispatchEvent(new Event("pagehide"));
      selected(3);
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(getState().pendingShare).toBeNull();
    });

    it("a locked target shows the notice after a tick instead of the form", () => {
      vi.useFakeTimers();
      render({ rows: THREE_ROWS });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      // Stands in for clearURLOutcomeBanner, an earlier UTUB_SELECTED listener.
      const clearBanner = vi.fn();
      const offClear = on(AppEvents.UTUB_SELECTED, clearBanner);
      setState({ isCurrentUTubLocked: true });
      selected(3);

      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(showURLOutcomeBanner).not.toHaveBeenCalled();
      expect(getState().pendingShare).toBeNull();
      expect(maybeShowNextTip).toHaveBeenCalledOnce();

      vi.runAllTimers();
      offClear();
      const args = vi.mocked(showURLOutcomeBanner).mock.calls[0]![0];
      expect(args.message).toBe(STRINGS.SHARE_TARGET_LOCKED_NOTICE);
      expect(args.returnFocusTo.attr("utubid")).toBe("1");
      expect(clearBanner).toHaveBeenCalledOnce();
      expect(
        vi.mocked(showURLOutcomeBanner).mock.invocationCallOrder[0],
      ).toBeGreaterThan(clearBanner.mock.invocationCallOrder[0]!);
    });

    it("a locked target that is already active reads the lock at once and shows the notice after a tick", () => {
      vi.useFakeTimers();
      render({ rows: THREE_ROWS });
      setState({ activeUTubID: 1, isCurrentUTubLocked: true });
      startAndPick(1);
      pointerClick(el("ShareTargetConfirm"));

      expect(selectUTub).not.toHaveBeenCalled();
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(showURLOutcomeBanner).not.toHaveBeenCalled();
      vi.runAllTimers();
      expect(showURLOutcomeBanner).toHaveBeenCalledOnce();
    });

    it("prefills after the listeners that were registered before the confirm", () => {
      render({ rows: THREE_ROWS });
      // Stands in for the deck reset, registered at init (before any confirm).
      const resetForm = vi.fn();
      const offReset = on(AppEvents.UTUB_SELECTED, resetForm);
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      selected(3);
      offReset();
      expect(
        vi.mocked(createURLShowInputPrefilled).mock.invocationCallOrder[0],
      ).toBeGreaterThan(resetForm.mock.invocationCallOrder[0]!);
    });

    it("does not prefill over a form opened while the UTub was loading", () => {
      render({ rows: THREE_ROWS });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      setOpenForm("utub_create");
      selected(3);
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(getState().pendingShare).toBeNull();
      expect(maybeShowNextTip).toHaveBeenCalledOnce();
    });

    it("ends the share when the picked row is already .active but the store disagrees", () => {
      render({ rows: THREE_ROWS });
      row(3).classList.add("active");
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      expect(createURLShowInputPrefilled).not.toHaveBeenCalled();
      expect(getState().pendingShare).toBeNull();
    });

    it("a different UTub selected first also re-evaluates the tip", () => {
      render({ rows: THREE_ROWS });
      startAndPick(3);
      pointerClick(el("ShareTargetConfirm"));
      selected(1);
      expect(maybeShowNextTip).toHaveBeenCalledOnce();
    });
  });

  describe("string bridge parity", () => {
    const BRIDGED_KEYS = [
      "SHARE_TARGET_NO_UTUBS",
      "SHARE_TARGET_ANNOUNCE",
      "SHARE_TARGET_CONFIRM_ADD_TO",
      "SHARE_TARGET_CONFIRM_PICK",
      "SHARE_TARGET_CONFIRM_BLOCKED",
      "SHARE_TARGET_INERT_REASON",
      "SHARE_TARGET_ALL_LOCKED",
      "SHARE_TARGET_CONFIRM_HINT",
      "SHARE_TARGET_LOCKED_NOTICE",
    ] as const;

    it("mocks every bridged SHARE_TARGET_* string as a non-empty string", () => {
      for (const key of BRIDGED_KEYS) {
        expect(typeof STRINGS[key]).toBe("string");
        expect(STRINGS[key].length).toBeGreaterThan(0);
      }
    });

    it("does not bridge the Jinja-only no-link notice", () => {
      expect(
        (STRINGS as Record<string, unknown>).SHARE_TARGET_NO_LINK_NOTICE,
      ).toBeUndefined();
    });
  });

  describe("keyup hold after a keyboard exit", () => {
    it("Enter on Cancel keeps the choosing class until the keyup", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      press({ target: el("ShareTargetCancel"), key: "Enter" });
      el("ShareTargetCancel").dispatchEvent(
        new MouseEvent("click", { bubbles: true, detail: 0 }),
      );
      expect(getState().pendingShare).toBeNull();
      expect(document.body.classList.contains("shareChoosing")).toBe(true);

      press({ target: row(1), key: "Enter", type: "keyup" });
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("Space on Cancel (click fires on keyup) releases the class immediately", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      press({ target: el("ShareTargetCancel"), key: " " });
      press({ target: el("ShareTargetCancel"), key: " ", type: "keyup" });
      el("ShareTargetCancel").dispatchEvent(
        new MouseEvent("click", { bubbles: true, detail: 0 }),
      );
      expect(getState().pendingShare).toBeNull();
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("falls back to a timer when no keyup arrives", () => {
      vi.useFakeTimers();
      render({ rows: THREE_ROWS });
      initShareChooser();
      press({ target: row(1), key: "Escape" });
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      vi.advanceTimersByTime(299);
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      vi.advanceTimersByTime(2);
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("a pointer exit removes the class immediately", () => {
      render({ rows: THREE_ROWS });
      initShareChooser();
      pointerClick(el("ShareTargetCancel"));
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });

    it("pagehide clears the hold", () => {
      vi.useFakeTimers();
      render({ rows: THREE_ROWS });
      initShareChooser();
      press({ target: row(1), key: "Escape" });
      expect(document.body.classList.contains("shareChoosing")).toBe(true);
      window.dispatchEvent(new Event("pagehide"));
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
      vi.advanceTimersByTime(1000);
      expect(document.body.classList.contains("shareChoosing")).toBe(false);
    });
  });
});
