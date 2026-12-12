// Shared fixture for the share screen tests. Compare strings/lengths only: never
// assert directly on DOM nodes.
import type { ShareUtub } from "../picker.js";

export function buildShareDom({
  utubs,
  title = "Example",
  link = "https://example.com/page",
}: {
  utubs: ShareUtub[];
  title?: string;
  link?: string;
}): void {
  document.body.innerHTML = `
    <main>
      <h1 id="ShareHeading" tabindex="-1">Add this link</h1>
      <p id="ShareLinkUrl">${link}</p>
      <div id="SharePicker">
        <input id="ShareSearch" type="search">
        <div id="ShareUtubList" role="radiogroup"></div>
        <p id="ShareNoMatches" hidden></p>
        <button id="ShareShowMore" type="button" hidden></button>
      </div>
      <script id="share-utubs-data" type="application/json">${JSON.stringify(utubs)}</script>
      <form id="ShareForm" hidden>
        <input id="ShareTitle" type="text" value="${title}">
        <div id="ShareTagChips"></div>
        <input id="ShareTags" type="text">
        <div id="ShareFormNote" tabindex="-1" hidden></div>
        <button id="ShareSave" type="submit" aria-disabled="true">x</button>
      </form>
      <section id="ShareSaved" hidden>
        <p id="ShareSavedLost" hidden></p>
        <ul id="ShareSavedTags"></ul>
        <a id="ShareOpen" href="/home">Open</a>
        <button id="ShareDone" type="button">Done</button>
        <p id="ShareCloseHint" hidden></p>
      </section>
      <section id="ShareExpired" hidden>
        <h2 id="ShareExpiredHeading" tabindex="-1">Signed out</h2>
        <a id="ShareExpiredLogin" href="/?next=/share/add">Log in</a>
      </section>
      <p id="ShareLiveRegion" aria-live="polite"></p>
    </main>`;
}

export function makeUtubs(count: number): ShareUtub[] {
  return Array.from({ length: count }, (_unused, index) => ({
    id: index + 1,
    name: `UTub ${index + 1}`,
    isLocked: false,
    isPinned: false,
  }));
}

export interface FakeXhr {
  xhr: JQuery.jqXHR;
  resolve: (body: unknown) => void;
  reject: (args: {
    status: number;
    json?: unknown;
    textStatus?: string;
  }) => void;
}

export function makeFakeXhr(): FakeXhr {
  let doneCallback: (body: unknown) => void = () => undefined;
  let failCallback: (xhr: unknown, textStatus: string) => void = () =>
    undefined;
  const xhr = {
    done: (callback: (body: unknown) => void) => {
      doneCallback = callback;
      return xhr;
    },
    fail: (callback: (xhr: unknown, textStatus: string) => void) => {
      failCallback = callback;
      return xhr;
    },
  };
  return {
    xhr: xhr as unknown as JQuery.jqXHR,
    resolve: (body) => doneCallback(body),
    reject: ({ status, json, textStatus = "error" }) =>
      failCallback({ status, responseJSON: json }, textStatus),
  };
}

export function byId(id: string): HTMLElement {
  return document.getElementById(id) as HTMLElement;
}

export function rowIds(): string {
  return Array.from(document.querySelectorAll("#ShareUtubList [role=radio]"))
    .map((row) => (row as HTMLElement).dataset.utubId)
    .join(",");
}
