import { initShare } from "../init.js";
import { announce } from "../announce.js";
import { clearShare } from "../clear.js";
import { ajaxCall, ajaxCallWithHeaders } from "../../lib/ajax.js";
import { APP_CONFIG } from "../../lib/config.js";
import { URLErrorCodes } from "../../types/error-codes.js";
import { buildShareDom, byId, makeFakeXhr, makeUtubs } from "./helpers.js";
import type { FakeXhr } from "./helpers.js";

vi.mock("../announce.js", async () => {
  const actual =
    await vi.importActual<typeof import("../announce.js")>("../announce.js");
  return { ...actual, announce: vi.fn() };
});
vi.mock("../clear.js", () => ({ clearShare: vi.fn() }));
vi.mock("../../lib/ajax.js", async () => {
  const actual =
    await vi.importActual<typeof import("../../lib/ajax.js")>(
      "../../lib/ajax.js",
    );
  return { ...actual, ajaxCall: vi.fn(), ajaxCallWithHeaders: vi.fn() };
});

const title = (): HTMLInputElement => byId("ShareTitle") as HTMLInputElement;
const tagsInput = (): HTMLInputElement => byId("ShareTags") as HTMLInputElement;
const save = (): HTMLElement => byId("ShareSave");
const note = (): HTMLElement => byId("ShareFormNote");
const announced = (): string[] =>
  vi.mocked(announce).mock.calls.map((call) => String(call[0]));

function pick(id: number, pointerType: string): void {
  const event = new MouseEvent("click", { bubbles: true });
  Object.defineProperty(event, "pointerType", { value: pointerType });
  document.querySelector(`[data-utub-id="${id}"]`)?.dispatchEvent(event);
}

function submit(): void {
  byId("ShareForm").dispatchEvent(
    new Event("submit", { bubbles: true, cancelable: true }),
  );
}

function startSave(): FakeXhr {
  const fake = makeFakeXhr();
  vi.mocked(ajaxCallWithHeaders).mockReturnValueOnce(fake.xhr);
  submit();
  return fake;
}

function typeTag(value: string): void {
  tagsInput().value = value;
  tagsInput().dispatchEvent(new Event("input"));
}

describe("share screen init", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    buildShareDom({ utubs: makeUtubs(3) });
    initShare();
    // jsdom has no scrollIntoView; the page code feature-detects it.
    HTMLElement.prototype.scrollIntoView = vi.fn();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  describe("picking and Save label", () => {
    it("starts with the form hidden and Save stating the reason", () => {
      expect(byId("ShareForm").hidden).toBe(true);
      expect(save().textContent).toBe("Choose a UTub");
      expect(save().getAttribute("aria-disabled")).toBe("true");
    });

    it("a pick reveals the form and names the UTub on Save", () => {
      pick(2, "mouse");
      expect(byId("ShareForm").hidden).toBe(false);
      expect(save().textContent).toBe("Save to UTub 2");
      expect(save().getAttribute("aria-disabled")).toBe("false");
    });

    it("mouse pick focuses the title with no live-region write", () => {
      pick(1, "mouse");
      expect(document.activeElement?.id).toBe("ShareTitle");
      expect(announced().length).toBe(0);
    });

    it("touch and pen picks do not focus the title and scroll the form into view", () => {
      pick(1, "touch");
      expect(document.activeElement?.id).not.toBe("ShareTitle");
      expect(
        vi.mocked(HTMLElement.prototype.scrollIntoView),
      ).toHaveBeenCalled();
      pick(2, "pen");
      expect(document.activeElement?.id).not.toBe("ShareTitle");
    });

    it("announces the first reveal once; a re-pick is silent", () => {
      pick(1, "touch");
      pick(2, "touch");
      expect(announced().join("|")).toBe("Add a title and tags, then save.");
    });

    it("keyboard pick keeps focus on the radio and announces once", () => {
      const row = document.querySelector('[data-utub-id="1"]') as HTMLElement;
      row.dispatchEvent(
        new KeyboardEvent("keydown", { key: " ", bubbles: true }),
      );
      expect(document.activeElement?.getAttribute("data-utub-id")).toBe("1");
      expect(announced().length).toBe(1);
    });

    it("Save with no pick sends nothing", () => {
      submit();
      expect(vi.mocked(ajaxCallWithHeaders)).not.toHaveBeenCalled();
    });

    it("Enter keyup on an empty title does not submit", () => {
      pick(1, "mouse");
      title().value = "";
      title().dispatchEvent(new KeyboardEvent("keyup", { key: "Enter" }));
      expect(vi.mocked(ajaxCallWithHeaders)).not.toHaveBeenCalled();
    });
  });

  describe("save request", () => {
    it("sends the body, share-client header and timeout; a blank title is a field error", () => {
      pick(2, "mouse");
      title().value = "  ";
      submit();
      expect(vi.mocked(ajaxCallWithHeaders)).not.toHaveBeenCalled();
      expect(title().getAttribute("aria-invalid")).toBe("true");
      expect(document.activeElement?.id).toBe("ShareTitle");

      title().value = "My title";
      typeTag("a,");
      startSave();
      const args = vi.mocked(ajaxCallWithHeaders).mock.calls[0][0];
      expect(args.url).toBe("/utubs/2/urls");
      expect(args.headers["X-U4I-Share-Client"]).toBe("1");
      expect(JSON.stringify(args.data)).toBe(
        JSON.stringify({
          urlString: "https://example.com/page",
          urlTitle: "My title",
          tagStrings: ["a"],
        }),
      );
      expect(vi.mocked(ajaxCall)).not.toHaveBeenCalled();
    });

    it("saving state: readonly inputs, aria-busy, one Saving write, second submit ignored", () => {
      pick(1, "mouse");
      title().focus();
      startSave();
      expect(title().readOnly).toBe(true);
      expect(tagsInput().readOnly).toBe(true);
      expect(title().disabled).toBe(false);
      expect(document.activeElement?.id).toBe("ShareTitle");
      expect(save().getAttribute("aria-busy")).toBe("true");
      submit();
      expect(vi.mocked(ajaxCallWithHeaders)).toHaveBeenCalledTimes(1);
      expect(announced().filter((text) => text === "Saving...").length).toBe(1);
    });

    it("over-limit unstaged tag text blocks Save and focuses the tags input", () => {
      pick(1, "mouse");
      typeTag(
        Array.from({ length: 20 }, (_unused, index) => `t${index}`).join(",") +
          ",",
      );
      tagsInput().value = "one-too-many";
      submit();
      expect(vi.mocked(ajaxCallWithHeaders)).not.toHaveBeenCalled();
      expect(tagsInput().getAttribute("aria-invalid")).toBe("true");
      expect(document.activeElement?.id).toBe("ShareTags");
      expect(announced().filter((text) => text === "Saving...").length).toBe(0);
    });

    it("auto-stages unstaged tag text on Save", () => {
      pick(1, "mouse");
      tagsInput().value = "late";
      startSave();
      expect(
        JSON.stringify(vi.mocked(ajaxCallWithHeaders).mock.calls[0][0].data),
      ).toContain('"tagStrings":["late"]');
    });
  });

  describe("success", () => {
    it("200 -> Saved view, h1 focused, one instruction, no close hint", () => {
      pick(2, "mouse");
      const fake = startSave();
      fake.resolve({ utubID: 2, revivedFromTrash: false, lostTagCount: 0 });
      expect(byId("ShareHeading").textContent).toBe("Saved to UTub 2");
      expect(document.activeElement?.id).toBe("ShareHeading");
      expect(byId("ShareSaved").hidden).toBe(false);
      expect(byId("ShareForm").hidden).toBe(true);
      expect(byId("ShareCloseHint").hidden).toBe(true);
      expect(
        announced().filter((text) => text.includes("Press Done")).length,
      ).toBe(1);
      expect(byId("ShareOpen").getAttribute("href")).toBe("/home?UTubID=2");
      expect(save().getAttribute("aria-busy")).toBeNull();
    });

    it("revived copy and lost-tag line", () => {
      pick(1, "mouse");
      startSave().resolve({
        utubID: 1,
        revivedFromTrash: true,
        lostTagCount: 3,
      });
      expect(byId("ShareHeading").textContent).toBe(
        "Restored to UTub 1 from trash",
      );
      expect(byId("ShareSavedLost").textContent).toBe(
        "3 of its old tags no longer exist.",
      );
    });

    it("a fresh create shows no lost-tag line", () => {
      pick(1, "mouse");
      startSave().resolve({
        utubID: 1,
        revivedFromTrash: false,
        lostTagCount: 0,
      });
      expect(byId("ShareSavedLost").hidden).toBe(true);
    });

    it("a non-JSON 200 shows the signed-out state, never Saved", () => {
      pick(1, "mouse");
      startSave().resolve("<html>login</html>");
      expect(byId("ShareSaved").hidden).toBe(true);
      expect(byId("ShareExpired").hidden).toBe(false);
      expect(document.activeElement?.id).toBe("ShareExpiredHeading");
    });

    it("Done clears, closes and shows the fallback hint once only when the window stays open", () => {
      pick(1, "mouse");
      startSave().resolve({ utubID: 1 });
      const close = vi.fn();
      vi.stubGlobal("close", close);
      window.close = close;
      byId("ShareDone").click();
      expect(vi.mocked(clearShare)).toHaveBeenCalledTimes(1);
      expect(close).toHaveBeenCalledTimes(1);
      expect(byId("ShareCloseHint").hidden).toBe(false);
      expect(
        announced().filter((text) => text.startsWith("If this window")).length,
      ).toBe(1);
    });

    it("Done does not show the hint when the window closed", () => {
      pick(1, "mouse");
      startSave().resolve({ utubID: 1 });
      window.close = vi.fn(() => {
        Object.defineProperty(window, "closed", {
          value: true,
          configurable: true,
        });
      });
      byId("ShareDone").click();
      expect(byId("ShareCloseHint").hidden).toBe(true);
      Object.defineProperty(window, "closed", {
        value: false,
        configurable: true,
      });
    });

    it("Open clears the stash without preventing navigation", () => {
      pick(1, "mouse");
      startSave().resolve({ utubID: 1 });
      const event = new MouseEvent("click", {
        bubbles: true,
        cancelable: true,
      });
      byId("ShareOpen").dispatchEvent(event);
      expect(event.defaultPrevented).toBe(false);
      expect(vi.mocked(clearShare)).toHaveBeenCalledTimes(1);
    });
  });

  describe("errors", () => {
    function failWith({
      status,
      json,
      textStatus,
    }: {
      status: number;
      json?: unknown;
      textStatus?: string;
    }): void {
      pick(2, "mouse");
      title().value = "Kept title";
      const fake = startSave();
      fake.reject({ status, json, textStatus });
    }

    function expectCleared(): void {
      expect(title().readOnly).toBe(false);
      expect(save().getAttribute("aria-busy")).toBeNull();
    }

    it("400 errors map -> per-field message and focus on the first invalid field", () => {
      failWith({
        status: 400,
        json: { errors: { urlTitle: ["Title too long"] } },
      });
      expect(byId("ShareTitleError").textContent).toBe("Title too long");
      expect(document.activeElement?.id).toBe("ShareTitle");
      expectCleared();
    });

    it("400 errors with an empty or non-string message -> retry note, never 'undefined'", () => {
      failWith({
        status: 400,
        json: { errors: { urlTitle: [], tagStrings: [42] } },
      });
      const retry = APP_CONFIG.strings.SHARE_TARGET_RETRY_NOTE;
      expect(byId("ShareTitleError").textContent).toBe(retry);
      expect(byId(`${tagsInput().id}Error`).textContent).toBe(retry);
      expect(document.body.textContent).not.toContain("undefined");
    });

    it("400 errors.urlString goes to the form-level note", () => {
      failWith({ status: 400, json: { errors: { urlString: ["Bad link"] } } });
      expect(note().textContent).toContain("Bad link");
      expect(document.activeElement?.id).toBe("ShareFormNote");
    });

    it("400 with several non-field error keys -> one note with the first message", () => {
      failWith({
        status: 400,
        json: { errors: { urlString: ["First bad"], other: ["Second bad"] } },
      });
      const text = note().textContent ?? "";
      expect(text).toContain("First bad");
      expect(text.includes("Second bad")).toBe(false);
    });

    it("400 tag limit (message only) -> focused note and tags field flagged", () => {
      failWith({ status: 400, json: { message: "Too many tags" } });
      expect(note().textContent).toBe("Too many tags");
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expect(tagsInput().getAttribute("aria-invalid")).toBe("true");
      expect(note().getAttribute("role")).toBeNull();
    });

    it("400 invalid URL -> verbatim note, Save disabled, Done still present", () => {
      failWith({
        status: 400,
        json: {
          message: "Invalid URL",
          details: "Nope",
          errorCode: URLErrorCodes.INVALID_URL_ERROR,
        },
      });
      expect(note().textContent).toBe("Invalid URL Nope");
      expect(save().getAttribute("aria-disabled")).toBe("true");
      submit();
      expect(vi.mocked(ajaxCallWithHeaders)).toHaveBeenCalledTimes(1);
    });

    it("403 locked -> note, row disabled, pick cleared, form collapsed, title kept", () => {
      failWith({
        status: 403,
        json: { errorCode: URLErrorCodes.UTUB_IS_LOCKED },
      });
      expect(note().textContent).toContain("locked");
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expect(
        document
          .querySelector('[data-utub-id="2"]')
          ?.getAttribute("aria-disabled"),
      ).toBe("true");
      expect(byId("ShareForm").hidden).toBe(true);
      expect(title().value).toBe("Kept title");
      expect(save().textContent).toBe("Choose a UTub");
      // the next reveal is announced once again
      pick(1, "touch");
      expect(
        announced().filter((text) => text.startsWith("Add a title")).length,
      ).toBe(1);
    });

    it("403 tagging -> note focused, pick and form kept, chips cleared, next Save has no tags", () => {
      pick(2, "mouse");
      typeTag("a,b,");
      const fake = makeFakeXhr();
      vi.mocked(ajaxCallWithHeaders).mockReturnValueOnce(fake.xhr);
      submit();
      fake.reject({
        status: 403,
        json: { errorCode: URLErrorCodes.TAGGING_NOT_ALLOWED },
      });
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expect(byId("ShareForm").hidden).toBe(false);
      expect(byId("ShareTagChips").children.length).toBe(0);
      startSave();
      expect(
        JSON.stringify(vi.mocked(ajaxCallWithHeaders).mock.calls[1][0].data),
      ).toContain('"tagStrings":[]');
    });

    it("unmapped 5xx and unknown-errorCode 403 land on the retry row", () => {
      failWith({ status: 502 });
      expect(note().textContent).toContain("try again");
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expectCleared();
      startSave().reject({ status: 403, json: { errorCode: 9999 } });
      expect(note().textContent).toContain("try again");
      expect(byId("ShareForm").hidden).toBe(false);
    });

    it("timeout/offline -> retry state with the form intact", () => {
      failWith({ status: 0, textStatus: "timeout" });
      expect(note().textContent).toContain("try again");
      expect(title().value).toBe("Kept title");
      expectCleared();
    });

    it("429 -> inline note, page kept, Save re-enabled", () => {
      failWith({ status: 429, json: undefined });
      expect(note().textContent).toContain("Too many attempts");
      expectCleared();
    });

    it("non-JSON 403 -> signed-out state with the login link", () => {
      failWith({ status: 403 });
      expect(byId("ShareExpired").hidden).toBe(false);
      expect(document.activeElement?.id).toBe("ShareExpiredHeading");
      expect(byId("ShareExpiredLogin").getAttribute("href")).toBe(
        "/?next=/share/add",
      );
    });

    it("409 -> note with an Open link whose click fires exactly one clear", () => {
      failWith({
        status: 409,
        json: {
          message: "Already here",
          errorCode: URLErrorCodes.URL_ALREADY_IN_UTUB_ERROR,
        },
      });
      expect(note().textContent).toContain("Already here");
      const link = note().querySelector("a") as HTMLAnchorElement;
      expect(link.getAttribute("href")).toBe("/home?UTubID=2");
      link.click();
      expect(vi.mocked(clearShare)).toHaveBeenCalledTimes(1);
    });

    it("a timed-out save that committed lands in the 409 note on retry", () => {
      failWith({ status: 0, textStatus: "timeout" });
      startSave().reject({ status: 409, json: { message: "Dup" } });
      expect(note().querySelector("a")?.textContent).toBe("Open in UTub 2");
    });

    it("404 -> note focused once, picker refetched, row disabled, pick cleared, form collapsed", () => {
      const refetch = makeFakeXhr();
      vi.mocked(ajaxCall).mockReturnValueOnce(refetch.xhr);
      failWith({ status: 404, json: {} });
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expect(byId("ShareForm").hidden).toBe(true);
      expect(title().value).toBe("Kept title");
      refetch.resolve({ utubs: makeUtubs(1) });
      expect(
        document
          .querySelector('[data-utub-id="2"]')
          ?.getAttribute("aria-disabled"),
      ).toBe("true");
      expect(save().textContent).toBe("Choose a UTub");
    });

    it("404 refetch failure -> retry text and control, no second focus move or announcement", () => {
      const refetch = makeFakeXhr();
      vi.mocked(ajaxCall).mockReturnValueOnce(refetch.xhr);
      failWith({ status: 404, json: {} });
      const writesBefore = announced().length;
      refetch.reject({ status: 500 });
      expect(note().textContent).toContain("Couldn't refresh");
      expect(note().querySelector("button")?.textContent).toBe("Retry");
      expect(document.activeElement?.id).toBe("ShareFormNote");
      expect(announced().length).toBe(writesBefore);
    });

    it("404 refetch with a non-JSON body -> signed-out state", () => {
      const refetch = makeFakeXhr();
      vi.mocked(ajaxCall).mockReturnValueOnce(refetch.xhr);
      failWith({ status: 404, json: {} });
      refetch.resolve("<html>login</html>");
      expect(byId("ShareExpired").hidden).toBe(false);
    });
  });
});
