import { initPicker } from "../picker.js";
import type { PickKind, Picker, ShareUtub } from "../picker.js";
import { announce } from "../announce.js";
import { buildShareDom, byId, makeUtubs, rowIds } from "./helpers.js";

vi.mock("../announce.js", async () => {
  const actual =
    await vi.importActual<typeof import("../announce.js")>("../announce.js");
  return { ...actual, announce: vi.fn() };
});

let observerCallback: (entries: { isIntersecting: boolean }[]) => void;

function setup(utubs: ShareUtub[]): {
  picker: Picker;
  picks: string[];
} {
  buildShareDom({ utubs });
  const picks: string[] = [];
  const picker = initPicker({
    utubs,
    onPick: ({ utub, kind }: { utub: ShareUtub; kind: PickKind }) =>
      picks.push(`${utub.id}:${kind}`),
  });
  return { picker, picks };
}

function rowFor(id: number): HTMLElement {
  return document.querySelector(`[data-utub-id="${id}"]`) as HTMLElement;
}

function click(id: number, pointerType?: string): void {
  const event = new MouseEvent("click", { bubbles: true });
  if (pointerType !== undefined) {
    Object.defineProperty(event, "pointerType", { value: pointerType });
  }
  rowFor(id).dispatchEvent(event);
}

function key(target: HTMLElement, name: string): void {
  target.dispatchEvent(
    new KeyboardEvent("keydown", {
      key: name,
      bubbles: true,
      cancelable: true,
    }),
  );
}

describe("share picker", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        constructor(callback: typeof observerCallback) {
          observerCallback = callback;
        }
        observe(): void {}
        disconnect(): void {}
      },
    );
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("lists pinned UTubs first", () => {
    const utubs = makeUtubs(4);
    utubs[2].isPinned = true;
    setup(utubs);
    expect(rowIds()).toBe("3,1,2,4");
  });

  it("renders in chunks of 20 and appends more on the sentinel and Show more", () => {
    setup(makeUtubs(45));
    expect(document.querySelectorAll("[role=radio]").length).toBe(20);
    expect(byId("ShareShowMore").hidden).toBe(false);
    observerCallback([{ isIntersecting: true }]);
    expect(document.querySelectorAll("[role=radio]").length).toBe(40);
    byId("ShareShowMore").click();
    expect(document.querySelectorAll("[role=radio]").length).toBe(45);
    expect(byId("ShareShowMore").hidden).toBe(true);
  });

  it("searches the full list (beyond the first chunk), debounced, with a count", () => {
    setup(makeUtubs(45));
    const search = byId("ShareSearch") as HTMLInputElement;
    search.value = "UTub 44";
    search.dispatchEvent(new Event("input"));
    expect(document.querySelectorAll("[role=radio]").length).toBe(20);
    vi.advanceTimersByTime(150);
    expect(rowIds()).toBe("44");
    expect(vi.mocked(announce)).toHaveBeenCalledWith("1 UTubs match");
  });

  it("shows No UTubs match for an empty result", () => {
    setup(makeUtubs(3));
    const search = byId("ShareSearch") as HTMLInputElement;
    search.value = "zzz";
    search.dispatchEvent(new Event("input"));
    vi.advanceTimersByTime(150);
    expect(byId("ShareNoMatches").hidden).toBe(false);
    expect(vi.mocked(announce)).toHaveBeenCalledWith("No UTubs match");
  });

  it("Escape clears the search and cancels the pending timer", () => {
    setup(makeUtubs(3));
    const search = byId("ShareSearch") as HTMLInputElement;
    search.value = "UTub 2";
    search.dispatchEvent(new Event("input"));
    key(search, "Escape");
    expect(search.value).toBe("");
    expect(rowIds()).toBe("1,2,3");
    vi.advanceTimersByTime(500);
    expect(rowIds()).toBe("1,2,3");
  });

  it("pins the picked row above a filter that excludes it", () => {
    setup(makeUtubs(5));
    click(5, "mouse");
    const search = byId("ShareSearch") as HTMLInputElement;
    search.value = "UTub 1";
    search.dispatchEvent(new Event("input"));
    vi.advanceTimersByTime(150);
    expect(rowIds()).toBe("5,1");
    search.value = "";
    search.dispatchEvent(new Event("input"));
    vi.advanceTimersByTime(150);
    expect(rowIds()).toBe("1,2,3,4,5");
  });

  it("keeps the picked row rendered across chunk changes", () => {
    setup(makeUtubs(45));
    click(3, "mouse");
    observerCallback([{ isIntersecting: true }]);
    expect(rowFor(3).getAttribute("aria-checked")).toBe("true");
  });

  it("uses roving tabindex that survives rebuilds", () => {
    setup(makeUtubs(3));
    expect(rowFor(1).tabIndex).toBe(0);
    expect(rowFor(2).tabIndex).toBe(-1);
    click(2, "mouse");
    expect(rowFor(2).tabIndex).toBe(0);
    expect(rowFor(1).tabIndex).toBe(-1);
  });

  it("arrow keys move and pick, skipping locked rows", () => {
    const utubs = makeUtubs(3);
    utubs[1].isLocked = true;
    const { picks } = setup(utubs);
    key(rowFor(1), "ArrowDown");
    expect(picks.join("|")).toBe("3:keyboard");
    expect(document.activeElement?.getAttribute("data-utub-id")).toBe("3");
    expect(rowFor(2).getAttribute("aria-disabled")).toBe("true");
    expect(rowFor(2).textContent).toContain("Locked");
  });

  it("scrolls a focused row into view", () => {
    setup(makeUtubs(3));
    const scroll = vi.fn();
    HTMLElement.prototype.scrollIntoView = scroll;
    key(rowFor(1), "ArrowDown");
    expect(scroll).toHaveBeenCalledTimes(1);
  });

  it("reads the pick kind from pointerType, falling back to matchMedia", () => {
    const { picks } = setup(makeUtubs(4));
    click(1, "touch");
    click(2, "pen");
    click(3, "mouse");
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query === "(pointer: coarse)",
    }));
    click(4);
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    click(1, "");
    expect(picks.join("|")).toBe("1:touch|2:touch|3:mouse|4:touch|1:mouse");
  });

  it("falls back to fine pointer when matchMedia is absent", () => {
    const { picks } = setup(makeUtubs(2));
    vi.stubGlobal("matchMedia", undefined);
    click(1);
    expect(picks.join("|")).toBe("1:mouse");
  });

  it("ignores clicks while inert and on locked rows", () => {
    const utubs = makeUtubs(2);
    utubs[1].isLocked = true;
    const { picker, picks } = setup(utubs);
    click(2, "mouse");
    picker.setInert(true);
    click(1, "mouse");
    expect(picks.length).toBe(0);
    expect((byId("ShareSearch") as HTMLInputElement).disabled).toBe(true);
  });

  it("lockUtub clears the pick; markUnavailable keeps the row disabled across a refetch", () => {
    const { picker } = setup(makeUtubs(3));
    click(1, "mouse");
    picker.lockUtub(1);
    expect(picker.getPicked()).toBeNull();
    expect(rowFor(1).getAttribute("aria-disabled")).toBe("true");
    click(2, "mouse");
    picker.markUnavailable(2);
    picker.replaceUtubs(makeUtubs(1));
    expect(rowIds()).toBe("1,2");
    expect(rowFor(2).getAttribute("aria-disabled")).toBe("true");
  });
});
