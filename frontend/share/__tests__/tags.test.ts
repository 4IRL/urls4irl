import { initTagChips } from "../tags.js";
import type { TagChips } from "../tags.js";
import { announce } from "../announce.js";

vi.mock("../announce.js", async () => {
  const actual =
    await vi.importActual<typeof import("../announce.js")>("../announce.js");
  return { ...actual, announce: vi.fn() };
});

describe("share tag chips", () => {
  let input: HTMLInputElement;
  let container: HTMLElement;
  let chips: TagChips;

  beforeEach(() => {
    vi.clearAllMocks();
    document.body.innerHTML = `<div id="c"></div><input id="i" type="text">`;
    input = document.getElementById("i") as HTMLInputElement;
    container = document.getElementById("c") as HTMLElement;
    chips = initTagChips({ input, container });
  });

  function type(value: string): void {
    input.value = value;
    input.dispatchEvent(new Event("input"));
  }

  function press(init: KeyboardEventInit): KeyboardEvent {
    const event = new KeyboardEvent("keydown", {
      bubbles: true,
      cancelable: true,
      ...init,
    });
    input.dispatchEvent(event);
    return event;
  }

  it("sets the input maxlength from the tag max length", () => {
    expect(input.maxLength).toBe(30);
  });

  it("splits a trailing comma and a pasted list into chips", () => {
    type("a,");
    expect(chips.getTags().join("|")).toBe("a");
    type("b,c,d");
    expect(chips.getTags().join("|")).toBe("a|b|c|d");
    expect(input.value).toBe("");
  });

  it("strips pieces and ignores whitespace-only ones", () => {
    type(" a , ,b");
    expect(chips.getTags().join("|")).toBe("a|b");
  });

  it("ignores case-insensitive duplicates, keeps first casing and announces", () => {
    type("Foo,");
    type("foo,");
    expect(chips.getTags().join("|")).toBe("Foo");
    expect(vi.mocked(announce).mock.calls.length).toBe(2);
  });

  it("Enter stages text and prevents submit; empty Enter is a no-op", () => {
    input.value = "x";
    const staged = press({ key: "Enter" });
    expect(staged.defaultPrevented).toBe(true);
    expect(chips.getTags().join("|")).toBe("x");
    const empty = press({ key: "Enter" });
    expect(empty.defaultPrevented).toBe(true);
    expect(chips.getTags().length).toBe(1);
  });

  it("composition Enter (isComposing, 229, or between composition events) does not stage", () => {
    input.value = "y";
    press({ key: "Enter", isComposing: true });
    press({ key: "Enter", keyCode: 229 });
    input.dispatchEvent(new Event("compositionstart"));
    press({ key: "Enter" });
    expect(chips.getTags().length).toBe(0);
    input.dispatchEvent(new Event("compositionend"));
    press({ key: "Enter" });
    expect(chips.getTags().join("|")).toBe("y");
  });

  it("Backspace on an empty input removes the last chip", () => {
    type("a,b,");
    press({ key: "Backspace" });
    expect(chips.getTags().join("|")).toBe("a");
  });

  it("each chip has a remove button whose name includes the tag", () => {
    type("zed,");
    const button = container.querySelector("button") as HTMLButtonElement;
    expect(button.getAttribute("aria-label")).toBe("Remove tag zed");
    button.click();
    expect(chips.getTags().length).toBe(0);
  });

  it("stageRemaining stages typed text under the max", () => {
    input.value = "p, q";
    expect(chips.stageRemaining()).toBe("ok");
    expect(chips.getTags().join("|")).toBe("p|q");
    expect(input.value).toBe("");
  });

  it("stageRemaining blocks over the max and drops nothing", () => {
    type(
      Array.from({ length: 20 }, (_unused, index) => `t${index}`).join(",") +
        ",",
    );
    expect(chips.getTags().length).toBe(20);
    input.value = "extra";
    expect(chips.stageRemaining()).toBe("over");
    expect(chips.getTags().length).toBe(20);
    expect(input.value).toBe("extra");
  });
});
