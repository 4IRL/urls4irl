import { afterEach, describe, expect, it } from "vitest";

import {
  focusAfterShareNoticeDismissed,
  initShareNoLinkNotice,
} from "../home/share-notice.js";

function renderPage({
  rowClasses,
  withCreateButton,
}: {
  rowClasses: string[];
  withCreateButton: boolean;
}): void {
  const rows = rowClasses
    .map(
      (classes, index) =>
        `<div class="UTubSelector ${classes}" id="row${index}" tabindex="0"></div>`,
    )
    .join("");
  document.body.innerHTML = `
    <div id="ShareNoLinkNotice"><button id="dismiss">x</button></div>
    ${withCreateButton ? '<button id="utubBtnCreate">create</button>' : ""}
    <div id="listUTubs">${rows}</div>`;
}

describe("share no-link notice focus", () => {
  afterEach(() => {
    document.body.innerHTML = "";
  });

  it("focuses the first visible UTub row, skipping hidden ones", () => {
    renderPage({ rowClasses: ["hidden", "", ""], withCreateButton: true });
    focusAfterShareNoticeDismissed();
    expect(document.activeElement?.id).toBe("row1");
  });

  it("falls back to the create-UTub button when there is no visible row", () => {
    renderPage({ rowClasses: ["hidden"], withCreateButton: true });
    focusAfterShareNoticeDismissed();
    expect(document.activeElement?.id).toBe("utubBtnCreate");
  });

  it("does nothing when neither a row nor the create button exists", () => {
    renderPage({ rowClasses: [], withCreateButton: false });
    expect(() => focusAfterShareNoticeDismissed()).not.toThrow();
  });

  it("moves focus once the notice emits closed.bs.alert", () => {
    renderPage({ rowClasses: ["", ""], withCreateButton: true });
    initShareNoLinkNotice();
    const notice = document.getElementById("ShareNoLinkNotice");
    expect(notice).not.toBeNull();
    notice?.dispatchEvent(new Event("closed.bs.alert"));
    expect(document.activeElement?.id).toBe("row0");
  });

  it("does not bind anything when the notice is absent", () => {
    document.body.innerHTML =
      '<div class="UTubSelector" id="row0" tabindex="0"></div>';
    expect(() => initShareNoLinkNotice()).not.toThrow();
    expect(document.getElementById("ShareNoLinkNotice")).toBeNull();
  });
});
