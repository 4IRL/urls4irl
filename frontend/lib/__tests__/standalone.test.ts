import { afterEach, describe, expect, it } from "vitest";
import { isIosStandalone } from "../standalone.js";

function setStandalone(value: boolean | undefined): void {
  Object.defineProperty(navigator, "standalone", {
    value,
    configurable: true,
  });
}

describe("isIosStandalone", () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, "standalone");
  });

  it("is true when navigator.standalone is true", () => {
    setStandalone(true);

    expect(isIosStandalone()).toBe(true);
  });

  it("is false when navigator.standalone is false", () => {
    setStandalone(false);

    expect(isIosStandalone()).toBe(false);
  });

  it("is false when navigator.standalone is undefined", () => {
    setStandalone(undefined);

    expect(isIosStandalone()).toBe(false);
  });
});
