import { APP_CONFIG } from "../config.js";

describe("APP_CONFIG shape", () => {
  describe("static routes", () => {
    const STATIC_ROUTE_KEYS = [
      "home",
      "login",
      "register",
      "forgotPassword",
      "errorPage",
      "logout",
      "updateUtubListPreferences",
      "updateMemberListPreferences",
      "updateTagDisplayPreferences",
      "createUTub",
      "getUTubs",
      "contactUs",
      "metricsIngest",
    ] as const;

    it.each(STATIC_ROUTE_KEYS)("routes.%s is a string", (key) => {
      expect(typeof APP_CONFIG.routes[key]).toBe("string");
    });

    it("routes.shareDone resolves to the server value", () => {
      expect(APP_CONFIG.routes.shareDone).toBe("/share/done");
    });
  });

  describe("single-param dynamic routes", () => {
    const SINGLE_PARAM_ROUTE_KEYS = [
      "getUTub",
      "refreshUTub",
      "deleteUTub",
      "transferUtubOwnership",
      "updateUTubName",
      "updateUTubDescription",
      "updateUTubSettings",
      "updateMemberSettings",
      "updateUTubPin",
      "createURL",
      "createUTubTag",
      "createMember",
    ] as const;

    it.each(SINGLE_PARAM_ROUTE_KEYS)("routes.%s is a function", (key) => {
      expect(typeof APP_CONFIG.routes[key]).toBe("function");
    });

    it.each(SINGLE_PARAM_ROUTE_KEYS)(
      "routes.%s returns a string when called with an id",
      (key) => {
        const route = APP_CONFIG.routes[key] as (id: number) => string;
        expect(typeof route(42)).toBe("string");
      },
    );

    it("routes.transferUtubOwnership substitutes the utub id", () => {
      expect(APP_CONFIG.routes.transferUtubOwnership(10)).toBe(
        "/utubs/10/owner",
      );
    });

    it("routes.updateUTubSettings substitutes the utub id", () => {
      expect(APP_CONFIG.routes.updateUTubSettings(7)).toBe("/utubs/7/settings");
    });

    it("routes.updateMemberSettings substitutes the utub id", () => {
      expect(APP_CONFIG.routes.updateMemberSettings(7)).toBe(
        "/utubs/7/member-settings",
      );
    });

    it("routes.updateUTubPin substitutes the utub id", () => {
      expect(APP_CONFIG.routes.updateUTubPin(7)).toBe("/utubs/7/pin");
    });

    it.each([
      ["getInviteLink", "/utubs/7/invite-link"],
      ["createInviteLink", "/utubs/7/invite-link"],
      ["updateInviteLink", "/utubs/7/invite-link"],
      ["replaceInviteLink", "/utubs/7/invite-link/replace"],
      ["revokeInviteLink", "/utubs/7/invite-link"],
    ] as const)("routes.%s substitutes the utub id", (key, expected) => {
      expect(APP_CONFIG.routes[key](7)).toBe(expected);
    });
  });

  describe("two-param dynamic routes", () => {
    const TWO_PARAM_ROUTE_KEYS = [
      "getURL",
      "deleteURL",
      "updateURL",
      "updateURLTitle",
      "createURLTag",
      "deleteUTubTag",
      "removeMember",
      "modifyMemberRole",
    ] as const;

    it.each(TWO_PARAM_ROUTE_KEYS)("routes.%s is a function", (key) => {
      expect(typeof APP_CONFIG.routes[key]).toBe("function");
    });

    it.each(TWO_PARAM_ROUTE_KEYS)(
      "routes.%s returns a string when called with two ids",
      (key) => {
        const route = APP_CONFIG.routes[key] as (
          firstId: number,
          secondId: number,
        ) => string;
        expect(typeof route(1, 2)).toBe("string");
      },
    );

    it("routes.modifyMemberRole substitutes both the utub and user ids", () => {
      expect(APP_CONFIG.routes.modifyMemberRole(10, 5)).toBe(
        "/utubs/10/members/5",
      );
    });

    it("routes.removeMember substitutes both the utub and user ids", () => {
      expect(APP_CONFIG.routes.removeMember(10, 5)).toBe("/utubs/10/members/5");
    });
  });

  describe("three-param dynamic routes", () => {
    it("routes.deleteURLTag is a function", () => {
      expect(typeof APP_CONFIG.routes.deleteURLTag).toBe("function");
    });

    it("routes.deleteURLTag returns a string when called with three ids", () => {
      expect(typeof APP_CONFIG.routes.deleteURLTag(1, 2, 3)).toBe("string");
    });
  });

  describe("constants and strings", () => {
    it("constants is a non-null object", () => {
      expect(APP_CONFIG.constants).toBeDefined();
      expect(typeof APP_CONFIG.constants).toBe("object");
      expect(APP_CONFIG.constants).not.toBeNull();
    });

    it("strings is a non-null object", () => {
      expect(APP_CONFIG.strings).toBeDefined();
      expect(typeof APP_CONFIG.strings).toBe("object");
      expect(APP_CONFIG.strings).not.toBeNull();
    });

    it("exposes the bridged pinned-UTub cap as a positive integer", () => {
      // The value itself is asserted against the backend constant in
      // tests/unit/test_config_constants.py.
      expect(Number.isInteger(APP_CONFIG.constants.MAX_PINNED_UTUBS)).toBe(
        true,
      );
      expect(APP_CONFIG.constants.MAX_PINNED_UTUBS).toBeGreaterThan(0);
    });

    it("exposes the bridged URL scheme constants", () => {
      const constants = APP_CONFIG.constants;
      expect(constants.URL_SCHEMES[0]).toBe("https");
      expect(constants.URL_SCHEMES.slice(0, 2)).toEqual(["https", "http"]);
      expect(constants.URL_DEFAULT_SCHEME).toBe("https");
      expect(constants.URL_SCHEMES).toContain(constants.URL_DEFAULT_SCHEME);
      expect(Array.isArray(constants.URL_AUTHORITY_SCHEMES)).toBe(true);
      expect(constants.URL_AUTHORITY_SCHEMES).toContain("https");
      expect(Array.isArray(constants.URL_DEV_HOSTS)).toBe(true);
      expect(constants.URL_DEV_HOSTS).toContain("localhost");
      expect(typeof constants.URL_SCHEME_HINTS).toBe("object");
      expect(constants.URL_SCHEME_HINTS).not.toBeNull();
      expect(Array.isArray(constants.URL_SCHEME_HINTS)).toBe(false);
      expect(constants.URL_SCHEME_HINTS.mailto).toBe("email");
    });

    it.each([
      "URL_SCHEME_TOGGLE_LABEL",
      "URL_SCHEME_FILTER_LABEL",
      "URL_SCHEME_NO_MATCHES",
      "URL_SCHEME_MATCH_ONE",
      "URL_SCHEME_MATCH_MANY",
      "URL_SCHEME_SET_ANNOUNCE",
      "URL_SCHEME_HELPER_WILL_SAVE_AS",
      "URL_SCHEME_HELPER_DEFAULT",
      "URL_SCHEME_HELPER_TYPE_HINT",
    ])("strings.%s is a non-empty string", (key) => {
      expect(typeof APP_CONFIG.strings[key]).toBe("string");
      expect(APP_CONFIG.strings[key].length).toBeGreaterThan(0);
    });

    it("URL scheme templated strings keep their placeholders", () => {
      expect(APP_CONFIG.strings.URL_SCHEME_MATCH_MANY).toContain("{count}");
      expect(APP_CONFIG.strings.URL_SCHEME_SET_ANNOUNCE).toContain("{scheme}");
    });

    it("debugEnabled is a boolean", () => {
      expect(typeof APP_CONFIG.debugEnabled).toBe("boolean");
    });

    it("isProduction is a boolean", () => {
      expect(typeof APP_CONFIG.isProduction).toBe("boolean");
    });
  });

  describe("admin routes", () => {
    it("requireAdminRoute returns the admin route URL when present", async () => {
      const { requireAdminRoute } = await import("../config.js");
      expect(requireAdminRoute("metricsQueryTop")).toBe(
        "/api/metrics/query/top",
      );
    });

    it("requireAdminRoute throws when the admin route is absent", async () => {
      const configElement = document.getElementById("app-config")!;
      const originalConfigText = configElement.textContent;
      const parsedConfig = JSON.parse(originalConfigText!);
      delete parsedConfig.routes.metricsQueryTop;
      configElement.textContent = JSON.stringify(parsedConfig);
      try {
        vi.resetModules();
        const { requireAdminRoute } = await import("../config.js");
        expect(() => requireAdminRoute("metricsQueryTop")).toThrow(
          "Admin route metricsQueryTop missing from APP_CONFIG (non-admin page?)",
        );
      } finally {
        configElement.textContent = originalConfigText;
        vi.resetModules();
      }
    });
  });

  describe("immutability", () => {
    it("APP_CONFIG is frozen", () => {
      expect(Object.isFrozen(APP_CONFIG)).toBe(true);
    });

    it("APP_CONFIG.routes is frozen", () => {
      expect(Object.isFrozen(APP_CONFIG.routes)).toBe(true);
    });
  });
});
