import { APP_CONFIG } from "../lib/config.js";
import { announce, fmt } from "./announce.js";

export interface TagChips {
  getTags(): string[];
  clear(): void;
  /** Stage typed text on Save. "over" means staging would exceed the max (nothing dropped). */
  stageRemaining(): "ok" | "over";
}

function splitPieces(value: string): string[] {
  return value
    .split(",")
    .map((piece) => piece.trim())
    .filter((piece) => piece.length > 0);
}

export function initTagChips({
  input,
  container,
}: {
  input: HTMLInputElement;
  container: HTMLElement;
}): TagChips {
  const maxTags = APP_CONFIG.constants.TAGS_MAX_ON_URLS;
  const tags: string[] = [];
  let composing = false;

  input.maxLength = APP_CONFIG.constants.TAGS_MAX_LENGTH;

  function has(tag: string): boolean {
    const key = tag.toLowerCase();
    return tags.some((existing) => existing.toLowerCase() === key);
  }

  function render(): void {
    container.replaceChildren(
      ...tags.map((tag) => {
        const chip = document.createElement("span");
        chip.className = "shareChip";
        const label = document.createElement("span");
        label.textContent = tag;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "shareChipRemove";
        remove.textContent = "×";
        remove.setAttribute(
          "aria-label",
          fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_REMOVE_LABEL)({ tag }),
        );
        remove.addEventListener("click", () => {
          const index = tags.indexOf(tag);
          if (index >= 0) tags.splice(index, 1);
          render();
          announce(fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_REMOVED)({ tag }));
          input.focus();
        });
        chip.append(label, remove);
        return chip;
      }),
    );
  }

  /** Stages pieces; returns the pieces that did not fit under the max. */
  function stage({
    pieces,
    announceEach,
  }: {
    pieces: string[];
    announceEach: boolean;
  }): string[] {
    const overflow: string[] = [];
    for (const piece of pieces) {
      if (has(piece)) {
        if (announceEach) {
          announce(
            fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_DUPLICATE)({ tag: piece }),
          );
        }
      } else if (tags.length >= maxTags) {
        overflow.push(piece);
      } else {
        tags.push(piece);
        if (announceEach) {
          announce(
            fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_ADDED)({ tag: piece }),
          );
        }
      }
    }
    render();
    return overflow;
  }

  input.addEventListener("compositionstart", () => {
    composing = true;
  });
  input.addEventListener("compositionend", () => {
    composing = false;
  });

  input.addEventListener("input", () => {
    if (!input.value.includes(",")) return;
    const overflow = stage({
      pieces: splitPieces(input.value),
      announceEach: true,
    });
    input.value = overflow.join(" ");
  });

  input.addEventListener("keydown", (event: KeyboardEvent) => {
    if (event.key === "Enter") {
      if (event.isComposing || event.keyCode === 229 || composing) return;
      // Never submit the form from the tags input.
      event.preventDefault();
      if (input.value.trim() === "") return;
      const overflow = stage({
        pieces: splitPieces(input.value),
        announceEach: true,
      });
      input.value = overflow.join(" ");
    } else if (
      event.key === "Backspace" &&
      input.value === "" &&
      tags.length > 0
    ) {
      const removed = tags.pop() as string;
      render();
      announce(
        fmt(APP_CONFIG.strings.SHARE_TARGET_TAG_REMOVED)({ tag: removed }),
      );
    }
  });

  return {
    getTags: () => [...tags],
    clear: () => {
      tags.length = 0;
      render();
    },
    stageRemaining: () => {
      const pieces = splitPieces(input.value);
      if (pieces.length === 0) {
        input.value = "";
        return "ok";
      }
      const unique = new Set<string>();
      for (const piece of pieces) {
        if (!has(piece)) unique.add(piece.toLowerCase());
      }
      if (tags.length + unique.size > maxTags) return "over";
      stage({ pieces, announceEach: false });
      input.value = "";
      return "ok";
    },
  };
}
