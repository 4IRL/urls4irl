import { clearShare } from "../clear.js";

describe("clearShare", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts to the share-done route with keepalive and the CSRF header", () => {
    const meta = document.createElement("meta");
    meta.name = "csrf-token";
    meta.content = "tok";
    document.head.appendChild(meta);
    const fetchMock = vi.fn().mockResolvedValue({});
    vi.stubGlobal("fetch", fetchMock);
    clearShare();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/share/done");
    expect(init.method).toBe("POST");
    expect(init.keepalive).toBe(true);
    expect(init.headers["X-CSRFToken"]).toBe("tok");
    meta.remove();
  });

  it("swallows a rejected request and a synchronous throw", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    expect(() => clearShare()).not.toThrow();
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        throw new Error("boom");
      }),
    );
    expect(() => clearShare()).not.toThrow();
    await Promise.resolve();
  });
});
