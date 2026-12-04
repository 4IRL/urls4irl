import { getState, resetStore } from "../../../store/app-store.js";
import { isShareChoosing, loadInitialShareState } from "../state.js";

function renderShareData(text: string | null): void {
  document.body.innerHTML =
    text === null
      ? ""
      : `<script id="share-data" type="application/json">${text}</script>`;
}

describe("loadInitialShareState", () => {
  beforeEach(() => {
    resetStore();
  });

  afterEach(() => {
    document.body.innerHTML = "";
    document.body.className = "";
  });

  it("stores a valid payload", () => {
    renderShareData('{"url":"https://example.com/a","title":"A page"}');
    loadInitialShareState();
    expect(getState().pendingShare).toEqual({
      url: "https://example.com/a",
      title: "A page",
    });
  });

  it("leaves pendingShare null when the block is missing", () => {
    renderShareData(null);
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();
  });

  it("treats a JSON null as no share", () => {
    renderShareData("null");
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();
  });

  it("rejects non-string fields", () => {
    renderShareData('{"url":5,"title":"x"}');
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();

    renderShareData('{"url":"https://example.com","title":null}');
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();
  });

  it("rejects non-objects and bad JSON", () => {
    renderShareData('"https://example.com"');
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();

    renderShareData("{not json");
    loadInitialShareState();
    expect(getState().pendingShare).toBeNull();
  });
});

describe("isShareChoosing", () => {
  afterEach(() => {
    document.body.className = "";
  });

  it("reads the body class", () => {
    expect(isShareChoosing()).toBe(false);
    document.body.classList.add("shareChoosing");
    expect(isShareChoosing()).toBe(true);
  });
});
