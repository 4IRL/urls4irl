import { debug } from "../../lib/debug.js";
import { setState } from "../../store/app-store.js";

const log = debug("share-target");

const SHARE_DATA_ID = "share-data";

/** The shared link the server handed to `/home` (once-only). */
export interface SharePayload {
  url: string;
  title: string;
}

export const SHARE_CHOOSING_CLASS = "shareChoosing";

/**
 * True while the share chooser owns the UTub list (and, briefly, after a keyboard
 * exit until the key's `keyup`). Handlers that must not run while choosing read
 * this, never the chooser's own state.
 */
export function isShareChoosing(): boolean {
  return document.body.classList.contains(SHARE_CHOOSING_CLASS);
}

function isSharePayload(value: unknown): value is SharePayload {
  if (typeof value !== "object" || value === null) return false;
  const { url, title } = value as Record<string, unknown>;
  return typeof url === "string" && typeof title === "string";
}

/**
 * Reads `#share-data` into the store's `pendingShare`. Anything that is not an
 * object with a string `url` and `title` (missing block, `null`, bad JSON)
 * leaves `pendingShare` null.
 */
export function loadInitialShareState(): void {
  const script = document.getElementById(SHARE_DATA_ID);
  if (script === null) {
    log("share-data element missing — no pending share");
    setState({ pendingShare: null });
    return;
  }
  let parsed: unknown = null;
  try {
    parsed = JSON.parse(script.textContent ?? "null");
  } catch {
    log("share-data is not valid JSON — no pending share");
  }
  setState({ pendingShare: isSharePayload(parsed) ? parsed : null });
}
