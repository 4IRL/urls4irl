/**
 * Application configuration
 * Reads config from JSON script element injected by Flask templates
 */

export type RouteId =
  | "home"
  | "login"
  | "register"
  | "resendRegistrationEmail"
  | "forgotPassword"
  | "oauthGoogleLogin"
  | "oauthGithubLogin"
  | "errorPage"
  | "logout"
  | "createUTub"
  | "getUTubs"
  | "contactUs"
  | "crossUtubSearch"
  | "copyURLsToUtubs"
  | "bulkDeleteURLs"
  | "restoreURLs"
  | "getTrash"
  | "emptyTrash";

export interface AppRoutes {
  // Static routes (string values)
  home: string;
  createUTub: string;
  getUTubs: string;
  getTrash: string;
  emptyTrash: string;
  copyURLsToUtubs: string;
  login: string;
  register: string;
  resendRegistrationEmail: string;
  forgotPassword: string;
  oauthGoogleLogin: string;
  oauthGithubLogin: string;
  errorPage: string;
  logout: string;
  updateUtubListPreferences: string;
  updateMemberListPreferences: string;
  updateTagDisplayPreferences: string;
  contactUs: string;
  crossUtubSearch: string;
  metricsIngest: string;
  serviceWorker: string;
  shareDone: string;

  // Dynamic single-param routes
  getUTub: (id: number) => string;
  refreshUTub: (id: number) => string;
  deleteUTub: (id: number) => string;
  restoreUTub: (id: number) => string;
  purgeUTub: (id: number) => string;
  transferUtubOwnership: (id: number) => string;
  getInviteLink: (utubID: number) => string;
  createInviteLink: (utubID: number) => string;
  updateInviteLink: (utubID: number) => string;
  replaceInviteLink: (utubID: number) => string;
  revokeInviteLink: (utubID: number) => string;
  updateUTubName: (id: number) => string;
  updateUTubDescription: (id: number) => string;
  updateUTubSettings: (id: number) => string;
  updateMemberSettings: (id: number) => string;
  updateUTubPin: (id: number) => string;
  createURL: (id: number) => string;
  createUTubTag: (id: number) => string;
  applyTagsToURLs: (utubId: number) => string;
  bulkDeleteURLs: (utubId: number) => string;
  createMember: (id: number) => string;
  coMemberCandidates: (id: number) => string;

  // Dynamic two-param routes
  getURL: (utubId: number, urlId: number) => string;
  deleteURL: (utubId: number, urlId: number) => string;
  updateURL: (utubId: number, urlId: number) => string;
  updateURLTitle: (utubId: number, urlId: number) => string;
  restoreURL: (utubId: number, urlId: number) => string;
  restoreURLs: (utubId: number) => string;
  purgeURL: (utubId: number, urlId: number) => string;
  mintShortLink: (utubId: number, urlId: number) => string;
  revokeShortLink: (utubId: number, urlId: number) => string;
  createURLTag: (utubId: number, urlId: number) => string;
  createURLTagsBatch: (utubId: number, urlId: number) => string;
  deleteUTubTag: (utubId: number, tagId: number) => string;
  removeMember: (utubId: number, userId: number) => string;
  modifyMemberRole: (utubId: number, userId: number) => string;

  // Dynamic three-param routes
  deleteURLTag: (utubId: number, urlId: number, tagId: number) => string;
}

/**
 * Admin-only routes. The backend merges these into `APP_CONFIG.routes` only
 * for authenticated admins, so every key is `undefined` on non-admin pages.
 * Read them through `requireAdminRoute()`.
 */
export interface AdminRoutes {
  metricsQueryTop: string | undefined;
  metricsQueryTimeseries: string | undefined;
  metricsQuerySummary: string | undefined;
  metricsQueryGroupedTimeseries: string | undefined;
  metricsQueryFlow: string | undefined;
  metricsQueryGaugesTimeseries: string | undefined;
  metricsQueryLatency: string | undefined;
  metricsQueryLatencyTimeseries: string | undefined;
  adminMetricFlowsList: string | undefined;
  adminMetricFlowDelete: string | undefined;
  adminMetricFlowCreate: string | undefined;
  adminMetricFlowUpdate: string | undefined;
  adminMetricFlowCatalog: string | undefined;
  adminMetricFlowPreview: string | undefined;
  adminWebhookState: string | undefined;
  adminWebhookReplace: string | undefined;
  adminWebhookTest: string | undefined;
}

export interface MemberRoles {
  readonly MEMBER: string;
  readonly CREATOR: string;
  readonly CO_CREATOR: string;
}

export interface DeviceTypeValues {
  readonly MOBILE: 1;
  readonly DESKTOP: 2;
}

export interface AppConstants {
  readonly MEMBER_ROLES: MemberRoles;
  readonly UTUBS_MIN_NAME_LENGTH: number;
  readonly MAX_PINNED_UTUBS: number;
  readonly URLS_MIN_LENGTH: number;
  readonly URLS_MAX_LENGTH: number;
  readonly URLS_TITLE_MIN_LENGTH: number;
  readonly URLS_TITLE_MAX_LENGTH: number;
  readonly TAGS_MIN_LENGTH: number;
  readonly TAGS_MAX_LENGTH: number;
  readonly TAGS_MAX_ON_URLS: number;
  readonly EMAIL_RESEND_COOLDOWN_SECONDS: number;
  readonly DIMENSION_KEYS: readonly string[];
  readonly TRACKING_QUERY_PARAMS: readonly string[];
  readonly TRACKING_QUERY_PARAM_PREFIXES: readonly string[];
  readonly TRACKING_STRIP_SCHEMES: readonly string[];
  readonly URL_SCHEMES: readonly string[];
  readonly URL_DEFAULT_SCHEME: string;
  readonly URL_AUTHORITY_SCHEMES: readonly string[];
  readonly URL_DEV_HOSTS: readonly string[];
  readonly URL_SCHEME_HINTS: Readonly<Record<string, string>>;
  readonly DEVICE_TYPE: DeviceTypeValues;
  readonly DEVICE_TYPE_DIM_KEY: string;
  readonly SUPPRESSED_DIM_VALUE: string;
  readonly METRIC_FLOWS_MIN_STEPS: number;
  readonly METRIC_FLOWS_MAX_STEPS: number;
  readonly METRIC_FLOWS_MAX_FILTERS: number;
  readonly METRIC_FLOWS_NAME_MIN_LENGTH: number;
  readonly METRIC_FLOWS_NAME_MAX_LENGTH: number;
  readonly METRIC_FLOWS_LABEL_MIN_LENGTH: number;
  readonly METRIC_FLOWS_LABEL_MAX_LENGTH: number;
  readonly METRIC_FLOWS_FILTER_VALUE_MAX_LENGTH: number;
  readonly METRIC_FLOWS_MAX_CUSTOM: number;
}

export interface AppConfig {
  readonly routes: Readonly<AppRoutes>;
  readonly adminRoutes: Readonly<AdminRoutes>;
  readonly constants: Readonly<AppConstants>;
  readonly strings: Readonly<Record<string, string>>;
  readonly debugEnabled: boolean;
  readonly isProduction: boolean;
  readonly serviceWorkerEnabled: boolean;
}

const configScript: HTMLElement | null = document.getElementById("app-config");
if (!configScript) {
  throw new Error("App configuration not found in DOM");
}
const rawConfig: {
  routes: Record<string, string>;
  constants: Record<string, unknown>;
  strings: Record<string, string>;
  debugEnabled: boolean;
  isProduction: boolean;
  serviceWorkerEnabled?: unknown;
} = (() => {
  if (!configScript.textContent) {
    throw new Error("App configuration script element is empty");
  }
  return JSON.parse(configScript.textContent);
})();

export const APP_CONFIG: AppConfig = Object.freeze({
  routes: Object.freeze({
    home: rawConfig.routes.home,
    createUTub: rawConfig.routes.createUTub,
    getUTubs: rawConfig.routes.getUTubs,
    getTrash: rawConfig.routes.getTrash,
    emptyTrash: rawConfig.routes.emptyTrash,
    copyURLsToUtubs: rawConfig.routes.copyURLsToUtubs,
    login: rawConfig.routes.login,
    register: rawConfig.routes.register,
    resendRegistrationEmail: rawConfig.routes.resendRegistrationEmail,
    forgotPassword: rawConfig.routes.forgotPassword,
    oauthGoogleLogin: rawConfig.routes.oauthGoogleLogin,
    oauthGithubLogin: rawConfig.routes.oauthGithubLogin,
    errorPage: rawConfig.routes.errorPage,
    logout: rawConfig.routes.logout,
    updateUtubListPreferences: rawConfig.routes.updateUtubListPreferences,
    updateMemberListPreferences: rawConfig.routes.updateMemberListPreferences,
    updateTagDisplayPreferences: rawConfig.routes.updateTagDisplayPreferences,

    getUTub: (id: number) => rawConfig.routes.getUTub.replace("-1", String(id)),
    refreshUTub: (id: number) =>
      rawConfig.routes.refreshUTub.replace("-1", String(id)),
    deleteUTub: (id: number) =>
      rawConfig.routes.deleteUTub.replace("-1", String(id)),
    restoreUTub: (id: number) =>
      rawConfig.routes.restoreUTub.replace("-1", String(id)),
    purgeUTub: (id: number) =>
      rawConfig.routes.purgeUTub.replace("-1", String(id)),
    transferUtubOwnership: (id: number) =>
      rawConfig.routes.transferUtubOwnership.replace("-1", String(id)),
    getInviteLink: (utubID: number) =>
      rawConfig.routes.getInviteLink.replace("-1", String(utubID)),
    createInviteLink: (utubID: number) =>
      rawConfig.routes.createInviteLink.replace("-1", String(utubID)),
    updateInviteLink: (utubID: number) =>
      rawConfig.routes.updateInviteLink.replace("-1", String(utubID)),
    replaceInviteLink: (utubID: number) =>
      rawConfig.routes.replaceInviteLink.replace("-1", String(utubID)),
    revokeInviteLink: (utubID: number) =>
      rawConfig.routes.revokeInviteLink.replace("-1", String(utubID)),
    updateUTubName: (id: number) =>
      rawConfig.routes.updateUTubName.replace("-1", String(id)),
    updateUTubDescription: (id: number) =>
      rawConfig.routes.updateUTubDescription.replace("-1", String(id)),
    updateUTubSettings: (id: number) =>
      rawConfig.routes.updateUTubSettings.replace("-1", String(id)),
    updateMemberSettings: (id: number) =>
      rawConfig.routes.updateMemberSettings.replace("-1", String(id)),
    updateUTubPin: (id: number) =>
      rawConfig.routes.updateUTubPin.replace("-1", String(id)),

    getURL: (utubId: number, urlId: number) =>
      rawConfig.routes.getURL
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    createURL: (id: number) =>
      rawConfig.routes.createURL.replace("-1", String(id)),
    deleteURL: (utubId: number, urlId: number) =>
      rawConfig.routes.deleteURL
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    updateURL: (utubId: number, urlId: number) =>
      rawConfig.routes.updateURL
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    updateURLTitle: (utubId: number, urlId: number) =>
      rawConfig.routes.updateURLTitle
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    restoreURL: (utubId: number, urlId: number) =>
      rawConfig.routes.restoreURL
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    purgeURL: (utubId: number, urlId: number) =>
      rawConfig.routes.purgeURL
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    mintShortLink: (utubId: number, urlId: number) =>
      rawConfig.routes.mintShortLink
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    revokeShortLink: (utubId: number, urlId: number) =>
      rawConfig.routes.revokeShortLink
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),

    createURLTag: (utubId: number, urlId: number) =>
      rawConfig.routes.createURLTag
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    createURLTagsBatch: (utubId: number, urlId: number) =>
      rawConfig.routes.createURLTagsBatch
        .replace("-1", String(utubId))
        .replace("-2", String(urlId)),
    deleteURLTag: (utubId: number, urlId: number, tagId: number) =>
      rawConfig.routes.deleteURLTag
        .replace("-1", String(utubId))
        .replace("-2", String(urlId))
        .replace("-3", String(tagId)),

    createUTubTag: (id: number) =>
      rawConfig.routes.createUTubTag.replace("-1", String(id)),
    applyTagsToURLs: (utubId: number) =>
      rawConfig.routes.applyTagsToURLs.replace("-1", String(utubId)),
    restoreURLs: (utubId: number) =>
      rawConfig.routes.restoreURLs.replace("-1", String(utubId)),
    bulkDeleteURLs: (utubId: number) =>
      rawConfig.routes.bulkDeleteURLs.replace("-1", String(utubId)),
    deleteUTubTag: (utubId: number, tagId: number) =>
      rawConfig.routes.deleteUTubTag
        .replace("-1", String(utubId))
        .replace("-2", String(tagId)),

    createMember: (id: number) =>
      rawConfig.routes.createMember.replace("-1", String(id)),
    coMemberCandidates: (id: number) =>
      rawConfig.routes.coMemberCandidates.replace("-1", String(id)),
    removeMember: (utubId: number, userId: number) =>
      rawConfig.routes.removeMember
        .replace("-1", String(utubId))
        .replace("-4", String(userId)),
    modifyMemberRole: (utubId: number, userId: number) =>
      rawConfig.routes.modifyMemberRole
        .replace("-1", String(utubId))
        .replace("-4", String(userId)),

    contactUs: rawConfig.routes.contactUs,
    crossUtubSearch: rawConfig.routes.crossUtubSearch,
    metricsIngest: rawConfig.routes.metricsIngest,
    serviceWorker: rawConfig.routes.serviceWorker,
    shareDone: rawConfig.routes.shareDone,
  }),
  adminRoutes: Object.freeze({
    metricsQueryTop: rawConfig.routes.metricsQueryTop,
    metricsQueryTimeseries: rawConfig.routes.metricsQueryTimeseries,
    metricsQuerySummary: rawConfig.routes.metricsQuerySummary,
    metricsQueryGroupedTimeseries:
      rawConfig.routes.metricsQueryGroupedTimeseries,
    metricsQueryFlow: rawConfig.routes.metricsQueryFlow,
    metricsQueryGaugesTimeseries: rawConfig.routes.metricsQueryGaugesTimeseries,
    metricsQueryLatency: rawConfig.routes.metricsQueryLatency,
    metricsQueryLatencyTimeseries:
      rawConfig.routes.metricsQueryLatencyTimeseries,
    adminMetricFlowsList: rawConfig.routes.adminMetricFlowsList,
    adminMetricFlowDelete: rawConfig.routes.adminMetricFlowDelete,
    adminMetricFlowCreate: rawConfig.routes.adminMetricFlowCreate,
    adminMetricFlowUpdate: rawConfig.routes.adminMetricFlowUpdate,
    adminMetricFlowCatalog: rawConfig.routes.adminMetricFlowCatalog,
    adminMetricFlowPreview: rawConfig.routes.adminMetricFlowPreview,
    adminWebhookState: rawConfig.routes.adminWebhookState,
    adminWebhookReplace: rawConfig.routes.adminWebhookReplace,
    adminWebhookTest: rawConfig.routes.adminWebhookTest,
  }),
  constants: Object.freeze(rawConfig.constants),
  strings: Object.freeze(rawConfig.strings),
  debugEnabled: rawConfig.debugEnabled,
  isProduction: rawConfig.isProduction,
  // Fail closed: anything but the literal `true` means disabled.
  serviceWorkerEnabled: rawConfig.serviceWorkerEnabled === true,
}) as AppConfig;

/**
 * Return an admin-only route URL, throwing when it is absent from
 * `APP_CONFIG` (i.e. the current page was not rendered for an admin).
 */
export function requireAdminRoute(key: keyof AdminRoutes): string {
  const url = APP_CONFIG.adminRoutes[key];
  if (url === undefined) {
    throw new Error(
      `Admin route ${key} missing from APP_CONFIG (non-admin page?)`,
    );
  }
  return url;
}
