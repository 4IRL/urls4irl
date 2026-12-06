import { $ } from "../lib/globals.js";
import { APP_CONFIG } from "../lib/config.js";
import { debug } from "../lib/debug.js";

const log = debug("share");

/**
 * Fire-and-forget stash clear shared by Done, Open and the 409 Open link. Never
 * awaited and never throws: it must not delay or fail navigation or window.close().
 */
export function clearShare(): void {
  try {
    const token = $("meta[name=csrf-token]").attr("content");
    const request = fetch(APP_CONFIG.routes.shareDone, {
      method: "POST",
      keepalive: true,
      credentials: "same-origin",
      headers: token === undefined ? {} : { "X-CSRFToken": token },
    });
    Promise.resolve(request).catch((error: unknown) => {
      log("share clear failed", error);
    });
  } catch (error) {
    log("share clear failed", error);
  }
}
