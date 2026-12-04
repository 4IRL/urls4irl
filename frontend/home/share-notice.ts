const SHARE_NOTICE_ID = "ShareNoLinkNotice";
const CREATE_UTUB_BUTTON_ID = "utubBtnCreate";

/**
 * Move focus to the first visible UTub row, else the create-UTub button.
 * Runs after the notice (and the dismiss button that held focus) leaves the DOM.
 */
export function focusAfterShareNoticeDismissed(): void {
  const rows = document.querySelectorAll<HTMLElement>(".UTubSelector");
  const firstVisibleRow = Array.from(rows).find(
    (row) => !row.classList.contains("hidden"),
  );
  const target =
    firstVisibleRow ?? document.getElementById(CREATE_UTUB_BUTTON_ID);
  target?.focus();
}

/**
 * Wire the no-link notice rendered by /home. Bootstrap's delegated
 * `data-bs-dismiss="alert"` handler removes the element; this listens for its
 * `closed.bs.alert` (fired on the element itself, which is already detached, so
 * it cannot be observed from `document`) to restore focus.
 */
export function initShareNoLinkNotice(): void {
  const notice = document.getElementById(SHARE_NOTICE_ID);
  if (notice === null) return;
  notice.addEventListener("closed.bs.alert", focusAfterShareNoticeDismissed, {
    once: true,
  });
}
