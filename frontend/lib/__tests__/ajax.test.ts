import { ajaxCall, ajaxCallWithHeaders } from "../ajax.js";

describe("ajax helpers", () => {
  let ajaxSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    ajaxSpy = vi
      .spyOn(window.jQuery, "ajax")
      .mockReturnValue({} as unknown as JQuery.jqXHR);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("ajaxCallWithHeaders passes headers and timeout through", () => {
    ajaxCallWithHeaders({
      type: "post",
      url: "/x",
      data: { a: 1 },
      headers: { "X-Test": "1" },
      timeout: 5000,
    });
    const options = ajaxSpy.mock.calls[0][0];
    expect(options.headers["X-Test"]).toBe("1");
    expect(options.timeout).toBe(5000);
    expect(options.type).toBe("post");
  });

  it("ajaxCallWithHeaders builds the same JSON body as ajaxCall", () => {
    ajaxCall("post", "/x", { a: 1 });
    ajaxCallWithHeaders({
      type: "post",
      url: "/x",
      data: { a: 1 },
      headers: {},
    });
    const plain = ajaxSpy.mock.calls[0][0];
    const withHeaders = ajaxSpy.mock.calls[1][0];
    expect(withHeaders.data).toBe(plain.data);
    expect(withHeaders.contentType).toBe(plain.contentType);
    expect(withHeaders.timeout).toBe(plain.timeout);
  });

  it("sends no body for empty or null data", () => {
    ajaxCallWithHeaders({ type: "post", url: "/x", data: null, headers: {} });
    ajaxCallWithHeaders({ type: "post", url: "/x", data: {}, headers: {} });
    expect(ajaxSpy.mock.calls[0][0].data).toBeUndefined();
    expect(ajaxSpy.mock.calls[1][0].data).toBeUndefined();
  });

  it("ajaxCall passes no headers", () => {
    ajaxCall("post", "/x", { a: 1 });
    expect(ajaxSpy.mock.calls[0][0].headers).toBeUndefined();
  });
});
