import { APP_CONFIG } from "../lib/config.js";
import { announce, fmt } from "./announce.js";

export interface ShareUtub {
  id: number;
  name: string;
  isLocked: boolean;
  isPinned: boolean;
  /** Set client-side after a 404: the row stays listed but cannot be picked. */
  unavailable?: boolean;
}

export type PickKind = "keyboard" | "touch" | "mouse";

export interface Picker {
  getPicked(): ShareUtub | null;
  clearPick(): void;
  /** Marks a UTub locked (403) and clears the pick when it was the picked one. */
  lockUtub(id: number): void;
  /** Marks a UTub gone (404): stays listed, disabled, pick cleared. */
  markUnavailable(id: number): void;
  replaceUtubs(utubs: ShareUtub[]): void;
  setInert(inert: boolean): void;
}

const CHUNK_SIZE = 20;
const SEARCH_DEBOUNCE_MS = 150;

export function scrollBehavior(): ScrollBehavior {
  const reduced =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return reduced ? "auto" : "smooth";
}

function scrollRowIntoView(element: HTMLElement): void {
  if (typeof element.scrollIntoView === "function") {
    element.scrollIntoView({ block: "nearest", behavior: scrollBehavior() });
  }
}

function kindFromClick(event: MouseEvent): PickKind {
  const native = event as MouseEvent & { pointerType?: string };
  const pointerType = native.pointerType ?? "";
  if (pointerType === "touch" || pointerType === "pen") return "touch";
  if (pointerType === "mouse") return "mouse";
  const coarse =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(pointer: coarse)").matches;
  return coarse ? "touch" : "mouse";
}

function isDisabled(utub: ShareUtub): boolean {
  return utub.isLocked || utub.unavailable === true;
}

export function initPicker({
  utubs,
  onPick,
}: {
  utubs: ShareUtub[];
  onPick: (args: { utub: ShareUtub; kind: PickKind }) => void;
}): Picker {
  const list = document.getElementById("ShareUtubList") as HTMLElement;
  const search = document.getElementById("ShareSearch") as HTMLInputElement;
  const noMatches = document.getElementById("ShareNoMatches");
  const showMore = document.getElementById("ShareShowMore");

  let all: ShareUtub[] = utubs.map((utub) => ({ ...utub }));
  let pickedId: number | null = null;
  let query = "";
  let rendered = CHUNK_SIZE;
  let inert = false;
  let searchTimer: ReturnType<typeof setTimeout> | null = null;
  let observer: IntersectionObserver | null = null;

  function matching(): ShareUtub[] {
    const needle = query.trim().toLowerCase();
    const found = all.filter(
      (utub) => needle === "" || utub.name.toLowerCase().includes(needle),
    );
    return [
      ...found.filter((utub) => utub.isPinned),
      ...found.filter((utub) => !utub.isPinned),
    ];
  }

  function buildRow(utub: ShareUtub): HTMLElement {
    const row = document.createElement("div");
    const disabled = isDisabled(utub);
    row.className = "shareRow";
    row.setAttribute("role", "radio");
    row.dataset.utubId = String(utub.id);
    row.setAttribute("aria-checked", String(utub.id === pickedId));
    if (utub.id === pickedId) row.classList.add("sharePicked");
    if (disabled) {
      row.classList.add("shareLocked");
      row.setAttribute("aria-disabled", "true");
    }

    const left = document.createElement("span");
    left.className = "shareRowLeft";
    const radio = document.createElement("span");
    radio.className = "shareRadio";
    radio.setAttribute("aria-hidden", "true");
    const name = document.createElement("span");
    name.className = "shareName";
    name.textContent = utub.name;
    left.append(radio, name);
    if (utub.isPinned) {
      const pinned = document.createElement("span");
      pinned.className = "sharePinned";
      pinned.textContent = APP_CONFIG.strings.UTUB_PINNED_ROW_LABEL;
      left.append(pinned);
    }
    row.append(left);
    if (disabled) {
      const note = document.createElement("span");
      note.className = "shareLockedNote";
      note.textContent = utub.unavailable
        ? APP_CONFIG.strings.SHARE_TARGET_UNAVAILABLE_LABEL
        : APP_CONFIG.strings.SHARE_TARGET_LOCKED_LABEL;
      row.append(note);
    }

    row.addEventListener("click", (event) => {
      if (inert || isDisabled(utub)) return;
      pick({ id: utub.id, kind: kindFromClick(event) });
    });
    return row;
  }

  function render(): void {
    const activeId = (document.activeElement as HTMLElement | null)?.dataset
      ?.utubId;
    const matches = matching();
    let visible = matches.slice(0, rendered);
    const picked = all.find((utub) => utub.id === pickedId);
    if (picked && !visible.some((utub) => utub.id === picked.id)) {
      visible = [picked, ...visible];
    }

    const rows = visible.map(buildRow);
    const firstEnabled = rows.find(
      (row) => row.getAttribute("aria-disabled") !== "true",
    );
    const tabbable =
      rows.find((row) => row.getAttribute("aria-checked") === "true") ??
      firstEnabled;
    for (const row of rows) {
      row.tabIndex = row === tabbable ? 0 : -1;
    }
    list.replaceChildren(...rows);

    const hasMore = matches.length > rendered;
    observer?.disconnect();
    observer = null;
    if (hasMore) {
      const sentinel = document.createElement("div");
      sentinel.className = "shareSentinel";
      sentinel.setAttribute("aria-hidden", "true");
      list.append(sentinel);
      if (typeof IntersectionObserver === "function") {
        observer = new IntersectionObserver((entries) => {
          if (entries.some((entry) => entry.isIntersecting)) showNextChunk();
        });
        observer.observe(sentinel);
      }
    }
    if (showMore) showMore.hidden = !hasMore;
    if (noMatches)
      noMatches.hidden = !(query.trim() !== "" && matches.length === 0);

    if (activeId !== undefined) {
      const again = rows.find((row) => row.dataset.utubId === activeId);
      again?.focus();
    }
  }

  function showNextChunk(): void {
    rendered += CHUNK_SIZE;
    render();
  }

  function focusRow(id: number): void {
    const row = list.querySelector<HTMLElement>(`[data-utub-id="${id}"]`);
    if (row) {
      row.focus();
      scrollRowIntoView(row);
    }
  }

  function pick({ id, kind }: { id: number; kind: PickKind }): void {
    const utub = all.find((item) => item.id === id);
    if (!utub || inert || isDisabled(utub)) return;
    pickedId = id;
    render();
    if (kind === "keyboard") focusRow(id);
    onPick({ utub, kind });
  }

  function enabledRows(): HTMLElement[] {
    return Array.from(
      list.querySelectorAll<HTMLElement>('[role="radio"]'),
    ).filter((row) => row.getAttribute("aria-disabled") !== "true");
  }

  list.addEventListener("keydown", (event: KeyboardEvent) => {
    const row = (event.target as HTMLElement).closest<HTMLElement>(
      '[role="radio"]',
    );
    if (!row || inert) return;
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      if (row.getAttribute("aria-disabled") !== "true") {
        pick({ id: Number(row.dataset.utubId), kind: "keyboard" });
      }
      return;
    }
    const step =
      event.key === "ArrowDown" || event.key === "ArrowRight"
        ? 1
        : event.key === "ArrowUp" || event.key === "ArrowLeft"
          ? -1
          : 0;
    if (step === 0) return;
    event.preventDefault();
    const rows = enabledRows();
    if (rows.length === 0) return;
    const index = rows.indexOf(row);
    const next = rows[(index + step + rows.length) % rows.length];
    pick({ id: Number(next.dataset.utubId), kind: "keyboard" });
  });

  function applyFilter(): void {
    query = search.value;
    rendered = CHUNK_SIZE;
    render();
    if (query.trim() !== "") {
      const count = matching().length;
      announce(
        count === 0
          ? APP_CONFIG.strings.SHARE_TARGET_NO_MATCHES
          : fmt(APP_CONFIG.strings.SHARE_TARGET_MATCH_COUNT)({ n: count }),
      );
    }
  }

  search.addEventListener("input", () => {
    if (searchTimer !== null) clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      searchTimer = null;
      applyFilter();
    }, SEARCH_DEBOUNCE_MS);
  });
  search.addEventListener("keydown", (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    if (searchTimer !== null) clearTimeout(searchTimer);
    searchTimer = null;
    search.value = "";
    applyFilter();
  });
  showMore?.addEventListener("click", showNextChunk);

  render();

  return {
    getPicked: () => all.find((utub) => utub.id === pickedId) ?? null,
    clearPick: () => {
      pickedId = null;
      render();
    },
    lockUtub: (id) => {
      all = all.map((utub) =>
        utub.id === id ? { ...utub, isLocked: true } : utub,
      );
      if (pickedId === id) pickedId = null;
      render();
    },
    markUnavailable: (id) => {
      all = all.map((utub) =>
        utub.id === id ? { ...utub, unavailable: true } : utub,
      );
      if (pickedId === id) pickedId = null;
      render();
    },
    replaceUtubs: (fresh) => {
      const gone = all.filter(
        (utub) =>
          utub.unavailable && !fresh.some((item) => item.id === utub.id),
      );
      const unavailableIds = new Set(
        all.filter((utub) => utub.unavailable).map((utub) => utub.id),
      );
      all = [
        ...fresh.map((utub) => ({
          ...utub,
          unavailable: unavailableIds.has(utub.id) || undefined,
        })),
        ...gone,
      ];
      if (pickedId !== null && !all.some((utub) => utub.id === pickedId)) {
        pickedId = null;
      }
      render();
    },
    setInert: (value) => {
      inert = value;
      search.disabled = value;
      list.setAttribute("aria-disabled", String(value));
    },
  };
}
