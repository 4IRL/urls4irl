import jquery from "jquery";

// Provide jQuery on window before any module imports (mirrors global script tag)
window.jQuery = jquery;
window.$ = jquery;

// jsdom does not implement scrollIntoView
Element.prototype.scrollIntoView = function scrollIntoView() {};

// Factory for Bootstrap component mocks — each component shares the same
// constructor/show/hide/dispose/getInstance/getOrCreateInstance shape.
function makeBootstrapClass(
  componentName: string,
  extra?: Record<string, () => void>,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- test mock; full bootstrap typing not needed
): any {
  const ComponentClass = class {
    constructor() {}
    show() {}
    hide() {}
    dispose() {}
    static getInstance() {
      return null;
    }
    static getOrCreateInstance() {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any -- dynamic bootstrap mock access
      return new (window.bootstrap as any)[componentName]();
    }
  };
  if (extra) {
    Object.assign(ComponentClass.prototype, extra);
  }
  Object.defineProperty(ComponentClass, "name", { value: componentName });
  return ComponentClass;
}

// Mock Bootstrap (mirrors global script tag)
window.bootstrap = {
  Modal: makeBootstrapClass("Modal"),
  Tooltip: makeBootstrapClass("Tooltip"),
  Toast: makeBootstrapClass("Toast"),
  Collapse: makeBootstrapClass("Collapse", { toggle() {} }),
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- test mock; full bootstrap typing not needed
} as any;

// Approved exception to top-level-imports rule: window.jQuery AND window.bootstrap
// must both be assigned before jquery-plugins evaluates, requiring deferred loading
// that cannot be moved to module scope. jquery-plugins statically imports
// lib/globals.js, which snapshots `window.bootstrap` into its `bootstrap` export at
// evaluation time — so loading it before the assignment above would permanently
// leave that export `undefined` for every test that does not mock lib/globals.js.
const { registerJQueryPlugins } = await import("./lib/jquery-plugins.js");
registerJQueryPlugins();

// Inject app-config script element for lib/config.js
const appConfig = {
  debugEnabled: true,
  // Default to the non-prod path so tests exercise the ?resetNudges hook
  // (which is disabled in production).
  isProduction: false,
  serviceWorkerEnabled: false,
  routes: {
    home: "/",
    createUTub: "/utubs",
    getUTubs: "/utubs",
    login: "/login",
    register: "/register",
    resendRegistrationEmail: "/resend-registration-email",
    forgotPassword: "/forgot-password",
    errorPage: "/error",
    logout: "/logout",
    updateUtubListPreferences: "/users/preferences/utubs",
    updateMemberListPreferences: "/users/preferences/members",
    updateTagDisplayPreferences: "/users/preferences/tags",
    getTrash: "/utubs/trash",
    emptyTrash: "/utubs/trash/empty",
    getUTub: "/utubs/-1",
    refreshUTub: "/utubs/-1/refresh",
    deleteUTub: "/utubs/-1",
    restoreUTub: "/utubs/-1/restore",
    purgeUTub: "/utubs/-1/purge",
    transferUtubOwnership: "/utubs/-1/owner",
    getInviteLink: "/utubs/-1/invite-link",
    createInviteLink: "/utubs/-1/invite-link",
    updateInviteLink: "/utubs/-1/invite-link",
    replaceInviteLink: "/utubs/-1/invite-link/replace",
    revokeInviteLink: "/utubs/-1/invite-link",
    updateUTubName: "/utubs/-1/name",
    updateUTubDescription: "/utubs/-1/description",
    updateUTubSettings: "/utubs/-1/settings",
    updateMemberSettings: "/utubs/-1/member-settings",
    updateUTubPin: "/utubs/-1/pin",
    getURL: "/utubs/-1/urls/-2",
    createURL: "/utubs/-1/urls",
    deleteURL: "/utubs/-1/urls/-2",
    updateURL: "/utubs/-1/urls/-2",
    updateURLTitle: "/utubs/-1/urls/-2/title",
    createURLTag: "/utubs/-1/urls/-2/tags",
    createURLTagsBatch: "/utubs/-1/urls/-2/tags/batch",
    deleteURLTag: "/utubs/-1/urls/-2/tags/-3",
    createUTubTag: "/utubs/-1/tags",
    applyTagsToURLs: "/utubs/-1/urls/tags/batch",
    copyURLsToUtubs: "/utubs/urls/copy",
    bulkDeleteURLs: "/utubs/-1/urls/delete",
    restoreURL: "/utubs/-1/urls/-2/restore",
    restoreURLs: "/utubs/-1/urls/restore",
    purgeURL: "/utubs/-1/urls/-2/purge",
    mintShortLink: "/utubs/-1/urls/-2/short-link",
    revokeShortLink: "/utubs/-1/urls/-2/short-link",
    deleteUTubTag: "/utubs/-1/tags/-2",
    createMember: "/utubs/-1/members",
    coMemberCandidates: "/utubs/-1/co-members",
    removeMember: "/utubs/-1/members/-4",
    modifyMemberRole: "/utubs/-1/members/-4",
    contactUs: "/contact",
    crossUtubSearch: "/search",
    metricsIngest: "/api/metrics",
    serviceWorker: "/sw.js",
    shareDone: "/share/done",
    // Admin-only keys (backend merges these in only for admins).
    metricsQueryTop: "/api/metrics/query/top",
    metricsQueryTimeseries: "/api/metrics/query/timeseries",
    metricsQuerySummary: "/api/metrics/query/summary",
    metricsQueryGroupedTimeseries: "/api/metrics/query/grouped-timeseries",
    metricsQueryFlow: "/api/metrics/query/flow",
    metricsQueryGaugesTimeseries: "/api/metrics/query/gauges/timeseries",
    metricsQueryLatency: "/api/metrics/query/latency",
    metricsQueryLatencyTimeseries: "/api/metrics/query/latency/timeseries",
    adminMetricFlowsList: "/admin/metrics/flows",
    adminMetricFlowDelete: "/admin/metrics/flows/-1",
    adminMetricFlowCreate: "/admin/metrics/flows",
    adminMetricFlowUpdate: "/admin/metrics/flows/-1",
    adminMetricFlowCatalog: "/admin/metrics/flows/catalog",
    adminMetricFlowPreview: "/admin/metrics/flows/preview",
    adminWebhookState: "/admin/webhooks/state",
    adminWebhookReplace: "/admin/webhooks/replace",
    adminWebhookTest: "/admin/webhooks/test",
  },
  constants: {
    UTUBS_MIN_NAME_LENGTH: 1,
    EMAIL_RESEND_COOLDOWN_SECONDS: 60,
    // Source of truth: backend/metrics/flow_limits.py
    METRIC_FLOWS_MIN_STEPS: 2,
    METRIC_FLOWS_MAX_STEPS: 8,
    METRIC_FLOWS_MAX_FILTERS: 5,
    METRIC_FLOWS_NAME_MIN_LENGTH: 1,
    METRIC_FLOWS_NAME_MAX_LENGTH: 64,
    METRIC_FLOWS_LABEL_MIN_LENGTH: 1,
    METRIC_FLOWS_LABEL_MAX_LENGTH: 64,
    METRIC_FLOWS_FILTER_VALUE_MAX_LENGTH: 255,
    METRIC_FLOWS_MAX_CUSTOM: 20,
    URLS_MIN_LENGTH: 1,
    URLS_TITLE_MIN_LENGTH: 1,
    URLS_TITLE_MAX_LENGTH: 100,
    URLS_MAX_LENGTH: 8000,
    // Representative subset of backend/extensions/url_validation/constants.py;
    // tests assert behaviour, not blocklist membership.
    TRACKING_QUERY_PARAMS: ["gclid", "fbclid", "msclkid"],
    TRACKING_QUERY_PARAM_PREFIXES: ["utm_"],
    TRACKING_STRIP_SCHEMES: ["http", "https"],
    // Representative subset of the backend URL scheme whitelist
    // (backend/extensions/url_validation/constants.py); https/http pinned first.
    URL_SCHEMES: [
      "https",
      "http",
      "mailto",
      "ftp",
      "ftps",
      "tel",
      "sms",
      "ws",
      "wss",
      "magnet",
      "ssh",
      "spotify",
      "zoom",
    ],
    URL_DEFAULT_SCHEME: "https",
    URL_AUTHORITY_SCHEMES: [
      "https",
      "http",
      "ftp",
      "ftps",
      "ws",
      "wss",
      "ssh",
      "zoom",
    ],
    URL_DEV_HOSTS: ["localhost", "127.0.0.1", "0.0.0.0"],
    URL_SCHEME_HINTS: { mailto: "email", tel: "phone" },
    MAX_PINNED_UTUBS: 5,
    TAGS_MIN_LENGTH: 1,
    TAGS_MAX_LENGTH: 30,
    TAGS_MAX_ON_URLS: 20,
    MEMBER_ROLES: {
      MEMBER: "member",
      CREATOR: "creator",
      CO_CREATOR: "cocreator",
    },
    // Source of truth: backend/metrics/dimension_models.py (DIMENSION_MODELS registry).
    // — keep this array in sync when DIMENSION_MODELS changes.
    DIMENSION_KEYS: [
      "action",
      "active_tag_count",
      "deck",
      "device_type",
      "form",
      "result",
      "scope",
      "search_active",
      "target",
      "trigger",
    ],
    // Source of truth: backend/metrics/events.py (DeviceType IntEnum).
    DEVICE_TYPE: {
      MOBILE: 1,
      DESKTOP: 2,
    },
    // Source of truth: backend/metrics/events.py (DEVICE_TYPE_DIM_KEY).
    DEVICE_TYPE_DIM_KEY: "device_type",
    // Source of truth: backend/metrics/suppression.py (SUPPRESSED_DIM_VALUE).
    SUPPRESSED_DIM_VALUE: "suppressed",
  },
  strings: {
    UTUB_QUERY_PARAM: "UTubID",
    MOBILE_PANEL_QUERY_PARAM: "panel",
    EMAIL_CHANGE_STATUS_QUERY_PARAM: "email_change_status",
    MOBILE_PANEL_ANNOUNCEMENT_UTUBS: "Now showing UTub list",
    MOBILE_PANEL_ANNOUNCEMENT_URLS: "Now showing URLs",
    MOBILE_PANEL_ANNOUNCEMENT_MEMBERS: "Now showing Members",
    MOBILE_PANEL_ANNOUNCEMENT_TRASH: "Now showing Trash",
    UTUB_NO_LONGER_AVAILABLE:
      "The UTub you tried to open is no longer available",
    UTUB_ROW_URL_SINGULAR: "URL",
    UTUB_ROW_URL_PLURAL: "URLs",
    UTUB_ROW_MEMBER_SINGULAR: "member",
    UTUB_ROW_MEMBER_PLURAL: "members",
    UTUB_PINNED_ROW_LABEL: "Pinned",
    SHARE_TARGET_LOCKED_NOTICE:
      "That UTub is locked, so the shared link wasn't added.",
    SHARE_TARGET_CHOOSE_UTUB: "Choose a UTub",
    SHARE_TARGET_SAVE_TO: "Save to {name}",
    SHARE_TARGET_SAVING: "Saving...",
    SHARE_TARGET_ADD_DETAILS: "Add a title and tags, then save.",
    SHARE_TARGET_LOCKED_LABEL: "Locked",
    SHARE_TARGET_UNAVAILABLE_LABEL: "Unavailable",
    SHARE_TARGET_MATCH_COUNT: "{n} UTubs match",
    SHARE_TARGET_NO_MATCHES: "No UTubs match",
    SHARE_TARGET_SAVED_HEADING: "Saved to {name}",
    SHARE_TARGET_RESTORED_HEADING: "Restored to {name} from trash",
    SHARE_TARGET_LOST_TAGS: "{n} of its old tags no longer exist.",
    SHARE_TARGET_SAVED_INSTRUCTION: "Link saved. Press Done to return.",
    SHARE_TARGET_CLOSE_HINT:
      "If this window doesn't close, switch back to your previous app.",
    SHARE_TARGET_OPEN_IN: "Open in {name}",
    SHARE_TARGET_RETRY: "Retry",
    SHARE_TARGET_RETRY_NOTE:
      "Couldn't save. Check your connection and try again.",
    SHARE_TARGET_RATE_LIMIT_NOTE:
      "Too many attempts. Wait a moment, then try again.",
    SHARE_TARGET_DUPLICATE_NOTE: "That link is already in this UTub.",
    SHARE_TARGET_REFRESH_FAILED: "Couldn't refresh your UTubs. Try again.",
    SHARE_TARGET_TAGGING_NOT_ALLOWED:
      "Tags aren't allowed in this UTub. Save again to add the link without tags.",
    SHARE_TARGET_TITLE_REQUIRED: "Add a title.",
    SHARE_TARGET_TAG_LIMIT: "You can add up to {n} tags.",
    SHARE_TARGET_TAG_ADDED: "Added tag {tag}",
    SHARE_TARGET_TAG_REMOVED: "Removed tag {tag}",
    SHARE_TARGET_TAG_DUPLICATE: "{tag} is already added",
    SHARE_TARGET_TAG_REMOVE_LABEL: "Remove tag {tag}",
    ADMIN_ACTION_REASON_LABEL: "Reason",
    ADMIN_ACTION_REASON_REQUIRED: "A reason is required for this action.",
    ADMIN_ACTION_GENERIC_ERROR: "Action failed. Check the server logs.",
    ADMIN_ACTION_SUBMIT_DEFAULT: "Confirm",
    ADMIN_ACTION_DISMISS: "Cancel",
    ADMIN_ACTION_SUCCESS_DEFAULT: "Action completed.",
    WEBHOOK_STATE_NOT_SET_UP: "Not set up",
    WEBHOOK_STATE_ACTIVE: "Active",
    WEBHOOK_STATE_DISABLED: "Disabled",
    WEBHOOK_STATE_UNKNOWN: "Unknown",
    WEBHOOK_UNKNOWN_HINT:
      "This destination's state could not be read; try again later",
    WEBHOOK_HAS_URL_LABEL: "Discord webhook",
    WEBHOOK_NOT_SET_UP_NOTE: "No webhook has been added yet.",
    WEBHOOK_UNDELIVERED_NOTE:
      "Messages sent while a destination has no webhook are kept for 7 days and then marked failed.",
    WEBHOOK_DISABLED_PENDING_NOTE:
      "This destination is disabled and has no webhook. Adding one enables it.",
    WEBHOOK_LOCKED_NOTE:
      "An operator disabled this destination. It cannot be changed or tested from here.",
    WEBHOOK_LOCKED_HINT:
      "Locked: the app cannot change a destination the operator disabled.",
    WEBHOOK_LOCKED_BADGE: "Locked",
    WEBHOOK_DISABLED_NOTE:
      "This destination is disabled. Replacing the webhook turns it back on.",
    WEBHOOK_DISABLED_REASON: "Reason: {reason}",
    WEBHOOK_TEST_HINT: "Test is available once the destination is active",
    WEBHOOK_LAST_CHANGED: "Last changed by {by} at {at}",
    WEBHOOK_URL_LABEL_NEW: "Discord webhook URL",
    WEBHOOK_URL_LABEL_REPLACE: "Replace Discord webhook URL",
    WEBHOOK_SAVE_LABEL: "Save",
    WEBHOOK_REPLACE_LABEL: "Replace",
    WEBHOOK_SAVE_AND_ENABLE_LABEL: "Save and enable",
    WEBHOOK_REPLACE_AND_ENABLE_LABEL: "Replace and enable",
    WEBHOOK_SAVING: "Saving...",
    WEBHOOK_SENDING_TEST: "Sending test...",
    WEBHOOK_CHECKING: "Checking...",
    WEBHOOK_DEAD_RECHECK_NOTE:
      "The hub is still updating this destination; checking again...",
    WEBHOOK_HUB_DOWN_RESULT:
      "Could not reach the notification hub. What you typed was kept; try again.",
    WEBHOOK_EMPTY_INPUT: "Enter a webhook URL.",
    WEBHOOK_LOCKED_RESULT:
      "This destination was disabled by an operator. It cannot be changed here.",
    WEBHOOK_REFRESH_FAILED:
      "Could not refresh this destination. Reload the page to see its state.",
    WEBHOOK_BADGE_HIDDEN_TEXT: "({count} not set up)",
    COOKIE_BANNER_SEEN: "cookie_banner_seen=true",
    EDIT_URL_TITLE_TOOLTIP: "Edit URL title",
    COPY_URL_TOOLTIP: "Copy URL",
    CONFIRM_URL_TITLE_EDIT_TOOLTIP: "Confirm title edit",
    CANCEL_URL_TITLE_EDIT_TOOLTIP: "Cancel title edit",
    CONFIRM_URL_EDIT_TOOLTIP: "Confirm URL edit",
    CANCEL_URL_EDIT_TOOLTIP: "Cancel URL edit",
    REMOVE_URL_TAG_TOOLTIP: "Remove tag",
    INVALID_URL: "This is not a valid URL.",
    URL_SCHEME_TOGGLE_LABEL: "URL scheme",
    URL_SCHEME_FILTER_LABEL: "Filter schemes",
    URL_SCHEME_NO_MATCHES: "No matching schemes",
    URL_SCHEME_MATCH_ONE: "1 scheme matches",
    URL_SCHEME_MATCH_MANY: "{count} schemes match",
    URL_SCHEME_SET_ANNOUNCE: "Scheme set to {scheme}",
    URL_SCHEME_HELPER_WILL_SAVE_AS: "Will be saved as",
    URL_SCHEME_HELPER_DEFAULT: "Links here start with",
    URL_SCHEME_HELPER_TYPE_HINT:
      "Type or paste a different scheme to change it.",
    TAG_FILTER_NO_RESULTS: "No URLs match selected tags",
    TAG_SEARCH_NO_RESULTS: "No tags found",
    TAG_SEARCH_PLACEHOLDER: "Filter tags",
    TAG_SEARCH_COUNT_TEMPLATE: "{{ visible }} of {{ total }} tags shown",
    TAG_DECK_NO_TAGS: "This UTub has no tags yet",
    TAG_FILTER_PILL_COUNT: "{n} filtered",
    TAG_FILTER_ANNOUNCEMENT_COUNT: "{n} tags filtered",
    TAG_FILTER_ANNOUNCEMENT_COUNT_ONE: "1 tag filtered",
    TAGS_PERSONAL_SETTINGS_SECTION_TITLE: "Your tags",
    TAGS_PERSONAL_SETTINGS_SORT_LABEL: "Sort tags by",
    TAGS_PERSONAL_SETTINGS_SORT_DESC:
      "The order follows in-view counts, even when counts are hidden.",
    TAGS_PERSONAL_SETTINGS_SORT_OPTION_MOST_IN_VIEW: "Most in view",
    TAGS_PERSONAL_SETTINGS_SORT_OPTION_MOST_USED: "Most used overall",
    TAGS_PERSONAL_SETTINGS_SORT_OPTION_NAME_AZ: "Name A–Z",
    TAGS_PERSONAL_SETTINGS_SORT_OPTION_NEWEST: "Newest first",
    TAGS_PERSONAL_SETTINGS_SORT_OPTION_OLDEST: "Oldest first",
    TAGS_PERSONAL_SETTINGS_MATCH_LABEL: "When several tags are selected",
    TAGS_PERSONAL_SETTINGS_MATCH_OPTION_ALL: "Show URLs with all of them",
    TAGS_PERSONAL_SETTINGS_MATCH_OPTION_ANY: "Show URLs with any of them",
    TAGS_PERSONAL_SETTINGS_COUNT_LABEL: "Tag counts",
    TAGS_PERSONAL_SETTINGS_COUNT_OPTION_IN_VIEW_TOTAL:
      "In view / total (3 / 7)",
    TAGS_PERSONAL_SETTINGS_COUNT_OPTION_TOTAL_ONLY: "Total only (7)",
    TAGS_PERSONAL_SETTINGS_COUNT_OPTION_HIDDEN: "Hide counts",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_LABEL: "Show tags on collapsed URLs",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_DESC: "List and Cards views.",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_STYLE_LABEL: "How many",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_STYLE_OPTION_ONE_LINE:
      "One line (+N more)",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_STYLE_OPTION_ALL: "All tags",
    TAGS_PERSONAL_SETTINGS_COLLAPSED_STYLE_ALL_WARNING:
      "All tags: rows and cards with many tags get taller.",
    TAGS_PERSONAL_SETTINGS_DROP_LABEL:
      "Open the URL after dropping a tag on it",
    TAGS_PERSONAL_SETTINGS_DROP_DESC: "Mouse or trackpad.",
    TAGS_PERSONAL_SETTINGS_ALL_UTUBS_LABEL: "All your UTubs",
    TAGS_PERSONAL_SETTINGS_THIS_UTUB_LABEL: "This UTub only",
    TAGS_PERSONAL_SETTINGS_OVERRIDE_DISCLOSURE: "Set differently for this UTub",
    TAGS_PERSONAL_SETTINGS_USE_DEFAULT_OPTION: "Use my default here",
    TAG_MATCH_MODE_CUE: "Matching any selected tag",
    TAG_FILTER_PILL_ANY_SUFFIX: " · any",
    TAG_FILTER_ANNOUNCEMENT_ANY_SUFFIX: ", matching any",
    TAG_FILTER_TRIM_ANNOUNCEMENT:
      "Kept your first 20 tags. Matching all of them.",
    TAG_FILTER_RESULT_ANY: "{n} URLs shown, matching any selected tags",
    TAG_FILTER_RESULT_ALL: "{n} URLs shown, matching all selected tags",
    TAG_FILTER_RESULT_ANY_ONE: "1 URL shown, matching any selected tags",
    TAG_FILTER_RESULT_ALL_ONE: "1 URL shown, matching all selected tags",
    TAG_MORE_COUNT: "{n} more tags",
    TAG_MORE_COUNT_ONE: "1 more tag",
    TAG_SHEET_ANNOUNCEMENT_OPEN: "Tag filter sheet opened",
    TAG_SHEET_ANNOUNCEMENT_CLOSE: "Tag filter sheet closed",
    ADD_TAGS_PLACEHOLDER: "Type to search or create tags…",
    ADD_TAGS_SUBMIT: "Add tags",
    ADD_TAGS_ARIA_LABEL: "Add tags",
    TAGS_OPTIONAL_LABEL: "Tags (optional)",
    TAG_CREATE_NEW: "Create tag",
    TAGS_LIMIT_REACHED: "Maximum {max} tags reached — remove a tag to add more",
    TAGS_NO_MATCHES: "No matching tags",
    TAGS_MATCH_COUNT: "{n} matches",
    TAGS_MATCH_COUNT_ONE: "1 match",
    TAGS_EMPTY_HINT: "No tags yet — type to create one",
    TAG_CREATE_NOT_ALLOWED:
      "Only the owner and co-owners can create tags in this UTub.",
    TAG_URLS_NOT_ALLOWED:
      "Only the owner and co-owners can tag URLs in this UTub.",
    TAG_REMOVE_NOT_ALLOWED:
      "Only the owner and co-owners can remove tags in this UTub.",
    TAG_DELETE_NOT_ALLOWED:
      "Only the owner and co-owners can delete tags in this UTub.",
    TAGS_SETTINGS_SECTION_TITLE: "Tag permissions",
    TAGS_SETTINGS_MEMBERS_CAN_TAG_LABEL: "Members can tag",
    TAGS_SETTINGS_MEMBERS_CAN_TAG_DESC:
      "Create tags and add or remove them on URLs. Off: members can only filter.",
    TAGS_SETTINGS_MEMBERS_CAN_DELETE_LABEL: "Members can delete tags",
    TAGS_SETTINGS_MEMBERS_CAN_DELETE_DESC:
      "Deleting a tag removes it from every URL.",
    TAGS_SETTINGS_DELETE_REQUIRES_TAG: 'Turn on "Members can tag" first.',
    TAGS_SETTINGS_MEMBERS_CAN_TAG_ON: "Members can now tag.",
    TAGS_SETTINGS_MEMBERS_CAN_TAG_OFF: "Members can no longer tag.",
    TAGS_SETTINGS_MEMBERS_CAN_DELETE_ON: "Members can now delete tags.",
    TAGS_SETTINGS_MEMBERS_CAN_DELETE_OFF: "Members can no longer delete tags.",
    TAGS_SETTINGS_TAG_OFF_DELETE_FORCED:
      "Members can no longer tag. Deleting tags is unavailable too.",
    TAG_DROP_HINT_ADD: 'Add "{tag}" to this URL',
    TAG_DROP_HINT_HAS: 'Already has "{tag}"',
    TAG_DROP_ADDED: 'Added tag "{tag}" to {title}.',
    TAG_DROP_NOOP: '"{tag}" is already on {title}.',
    TAG_DROP_FAILED: "Couldn't add the tag. Please try again.",
    URL_BULK_ADD_TAGS_ARIA: "Add tags to {n} selected URLs",
    URL_BULK_TAGS_APPLIED: "Tags added to {n} URLs.",
    URL_BULK_TAGS_APPLIED_ONE: "Tags added to 1 URL.",
    URL_BULK_TAGS_PARTIAL:
      "Tags added to {applied} URLs; {skipped} at the {max}-tag limit.",
    URL_BULK_TAGS_NONE:
      "No tags added — all {n} selected URLs are at the {max}-tag limit.",
    URL_BULK_TAGS_NONE_SOME_SKIPPED:
      "No new tags added — {skipped} at the {max}-tag limit.",
    URL_BULK_TAGS_NO_CHANGES:
      "No changes — the selected URLs already had those tags.",
    URL_BULK_CARD_APPLIED: "Tagged",
    URL_BULK_CARD_SKIPPED: "At tag limit",
    URL_BULK_TAGS_STALE_SELECTION:
      "One or more selected URLs are no longer available — refresh your selection.",
    URL_BULK_TAGS_SUBMITTING: "Adding tags…",
    URLS_COPIED: "URLs copied to UTub.",
    URLS_COPIED_PARTIAL: "{copied} copied; {skipped} already in the UTub.",
    URLS_COPY_NONE_NEW: "All selected URLs are already in the UTub.",
    URLS_COPIED_MULTI: "Copied to {n} UTubs.",
    URLS_COPIED_MULTI_PARTIAL:
      "Copied to {n} UTubs; {skipped} already present.",
    URLS_COPY_MULTI_NONE_NEW:
      "All selected URLs were already in the chosen UTubs.",
    URLS_COPIED_MULTI_SOME_LOCKED:
      "Copied to {n} UTubs; {locked} skipped (locked).",
    URLS_COPIED_SOME_LOCKED: "Copied to 1 UTub; {locked} skipped (locked).",
    URL_BULK_COPY_SELECT_DESTINATION: "Select at least one UTub to copy into.",
    URL_BULK_COPY_ONE_SELECTED: "1 UTub selected.",
    URL_BULK_COPY_N_SELECTED: "{n} UTubs selected.",
    URL_BULK_COPY_ROLE_ARIA: "Role: {role}",
    URL_BULK_COPY_LOCKED_LABEL: "🔒 locked",
    URL_BULK_CARD_COPIED: "Copied",
    URL_BULK_CARD_ALREADY_THERE: "Already there",
    URL_BULK_COPY_LABEL: "Copy to UTub",
    URL_BULK_COPY_SUBMITTING: "Copying…",
    URL_BULK_COPY_ALL_LOCKED: "All other UTubs are locked.",
    URL_BULK_COPY_ARIA: "Copy {n} selected URLs to…",
    URL_BULK_COPY_FILTER_PLACEHOLDER: "Filter UTubs…",
    URL_BULK_COPY_NO_MATCHES: "No UTubs match your filter.",
    UNABLE_TO_COPY_URLS: "Unable to copy the selected URLs.",
    URL_BULK_DELETE_LABEL: "Delete",
    URL_BULK_DELETE_DISABLED_REASON:
      "You can delete only URLs you added, or any URL in a UTub you created.",
    URL_BULK_DELETE_CANCEL: "Just kidding",
    URL_BULK_DELETE_SKIPPED_SUFFIX:
      "{n} skipped because you can't delete them.",
    URL_BULK_DELETE_SKIPPED_SUFFIX_ONE:
      "1 skipped because you can't delete it.",
    URL_BULK_DELETE_NONE:
      "No URLs were deleted — you can't delete the selected URLs.",
    URL_BULK_CARD_CANT_DELETE: "Can't delete",
    UNABLE_TO_DELETE_URLS: "Unable to delete these URLs.",
    URL_SEARCH_NO_RESULTS: "No URLs found",
    URL_BULK_SELECTED_COUNT: "{n} URLs selected",
    URL_BULK_SELECTED_COUNT_ONE: "1 URL selected",
    URL_BULK_NONE_SELECTED: "No URLs selected",
    URL_BULK_N_HIDDEN: "{n} hidden by filter",
    UTUB_NO_URLS: "No URLs yet",
    ADD_URL_BUTTON: "Add URL",
    ONBOARDING_CREATE_UTUB_TIP_TITLE: "Start here",
    ONBOARDING_CREATE_UTUB_TIP_BODY:
      "Create your first UTub to begin collecting URLs.",
    ONBOARDING_ADD_URL_TIP_TITLE: "Add a URL",
    ONBOARDING_ADD_URL_TIP_BODY:
      "Tap here to save your first link to this UTub.",
    ONBOARDING_ADD_TAG_TIP_TITLE: "Tag your links",
    ONBOARDING_ADD_TAG_TIP_BODY:
      "Add a tag to group and find URLs in this UTub.",
    ONBOARDING_ADD_MEMBER_TIP_TITLE: "Invite a member",
    ONBOARDING_ADD_MEMBER_TIP_BODY:
      "Add a member to share this UTub and gather links together.",
    URL_ADDED_BY: "Added by",
    HIDDEN_MEMBER_LABEL: "a member",
    URL_ADDED_BY_FORMER_MEMBER: "a former member",
    URL_ADDED_ON: "on",
    URL_DATE_ADDED_LABEL: "Added:",
    URL_DATE_ADDED_ARIA: "Added",
    URL_TRIM_PARAMS_LABEL: "Trim URL parameters ({n})",
    URL_TRIM_PARAMS_LABEL_ONE: "Trim URL parameter (1)",
    URL_TRIM_WARNING: "Warning: removing parameters may break this link.",
    URL_TRIM_WARNING_ONE:
      "Warning: removing this parameter may break this link.",
    URL_UPDATED_BANNER: "URL updated.",
    URL_DELETED_BY_OTHER_USER: "Another user has deleted this URL",
    URL_TRIM_GROUP_ARIA: "URL parameters to keep or drop",
    URL_TRIM_DROP_ALL: "Drop all",
    URL_TRIM_KEEP_ALL: "Keep all",
    URL_TRIM_KEPT_COUNT: "{kept} of {total} kept",
    URL_TRIM_PREVIEW_LABEL: "Saves as",
    URL_TRIM_HEADER_DROPPED: "{n} dropped",
    URL_TRIM_CHIP_KEEP_ARIA: "Keep parameter {param}",
    URL_TRIM_CHIP_DROP_ARIA: "Drop parameter {param}",
    URL_TRIM_CHIP_AUTO_ARIA: "Parameter {param} is removed automatically",
    URL_TRIM_AUTO_TAG: "auto",
    URL_TRIM_ANNOUNCE: "{verb} {param}. {kept} of {total} parameters kept.",
    URL_TRIM_BULK_ANNOUNCE: "{kept} of {total} parameters kept.",
    URL_TRIM_SAVED_BANNER: "Saved without {n} parameters.",
    URL_TRIM_SAVED_BANNER_ONE: "Saved without 1 parameter.",
    URL_REVIVED_FROM_TRASH: "Restored from trash.",
    URL_REVIVED_LOST_TAGS: "Restored from trash. {n} tags no longer exist.",
    URL_REVIVED_LOST_TAGS_ONE: "Restored from trash. 1 tag no longer exists.",
    URL_MOVED_TO_TRASH: "Moved {n} URLs to Trash.",
    URL_MOVED_TO_TRASH_ONE: "Moved 1 URL to Trash.",
    URL_DELETE_HIDDEN_DETAIL: "Includes {n} URLs hidden by your filters.",
    URL_DELETE_HIDDEN_DETAIL_ONE: "Includes 1 URL hidden by your filters.",
    URL_UNDO_RESTORED: "Restored {n} URLs from trash.",
    URL_UNDO_RESTORED_SOME: "Restored {restored} of {total} URLs from trash.",
    URL_UNDO_LOST_TAGS: "{n} tags no longer exist.",
    URL_UNDO_LOST_TAGS_ONE: "1 tag no longer exists.",
    URL_UNDO_NOT_IN_TRASH: "{n} are no longer in Trash.",
    URL_UNDO_NOT_IN_TRASH_ONE: "1 is no longer in Trash.",
    URL_UNDO_DESTINATION_REQUIRED:
      "{n} are still in Trash — pick a destination in the Trash panel.",
    URL_UNDO_DESTINATION_REQUIRED_ONE:
      "1 is still in Trash — pick a destination in the Trash panel.",
    URL_UNDO_DELETE_ARIA: "Undo delete of {n} URLs",
    URL_UNDO_DELETE_ARIA_ONE: "Undo delete of 1 URL",
    TRASH_TAB_URLS: "URLs ({n})",
    TRASH_TAB_UTUBS: "UTubs ({n})",
    TRASH_RETENTION_NOTICE:
      "Items here are permanently deleted {n} days after they were removed.",
    TRASH_EMPTY_STATE: "Nothing in Trash.",
    TRASH_DAYS_LEFT: "{n} days left",
    TRASH_DAY_LEFT: "1 day left",
    TRASH_EXPIRES_TODAY: "Expires today",
    TRASH_FROM_UTUB: "from {utub}",
    TRASH_ORIGIN_DELETED: "Origin UTub deleted · choose a UTub on restore",
    TRASH_ORIGIN_LOCKED: "Origin UTub locked",
    TRASH_UTUB_LOCKED: "UTub locked",
    TRASH_DELETED_BY: "Deleted by {user} · {ago}",
    TRASH_DELETED_BY_YOU: "Deleted by you · {ago}",
    TRASH_AGO_TODAY: "today",
    TRASH_AGO_ONE_DAY: "1 day ago",
    TRASH_AGO_DAYS: "{n} days ago",
    TRASH_UTUB_SUMMARY: "URLs: {urls} · Members: {members}",
    TRASH_RESTORE: "Restore",
    TRASH_RESTORE_TO: "Restore to…",
    TRASH_DELETE_FOREVER: "Delete forever",
    TRASH_PICK_DESTINATION: "Restore to which UTub?",
    TRASH_PICKER_LOCKED: "Locked",
    TRASH_NO_DESTINATION: "You have no unlocked UTub to restore into.",
    TRASH_RESTORED_TO: "Restored to {utub}.",
    TRASH_UTUB_RESTORED: "Restored {utub}.",
    TRASH_URL_PURGED: "Deleted forever.",
    TRASH_UTUB_PURGED: "Deleted {utub} forever.",
    TRASH_EMPTIED: "{n} items deleted forever.",
    TRASH_EMPTIED_ONE: "1 item deleted forever.",
    TRASH_EMPTY_SKIPPED_LOCKED: "{n} locked items were kept.",
    TRASH_EMPTY_SKIPPED_LOCKED_ONE: "1 locked item was kept.",
    TRASH_NOT_IN_TRASH: "This item is no longer in Trash.",
    TRASH_ALREADY_IN_DESTINATION: "That UTub already has this URL.",
    SHORT_LINK_TOOLTIP: "Copy short link",
    SHORT_LINK_TOOLTIP_ACTIVE: "Copy short link (expires {date})",
    SHORT_LINK_REMOVED_SUFFIX: "Its short link was removed.",
    SHORT_LINK_COPIED: "Short link copied. Expires {date}.",
    SHORT_LINK_EXPIRES: "Short link active · expires {date}",
    SHORT_LINK_REVOKE_LABEL: "Revoke",
    SHORT_LINK_REVOKE_ARIA: "Revoke short link",
    SHORT_LINK_REVOKED: "Short link revoked.",
    SHORT_LINK_CLIPBOARD_FALLBACK:
      "Couldn't copy automatically. Copy the link below.",
    SHORT_LINK_COPY_FAILED: "Couldn't create a short link. Try again.",
    SHORT_LINK_REVOKE_FAILED: "Couldn't revoke the short link. Try again.",
    SHORT_LINK_REVOKE_CONFIRM_TITLE: "Revoke short link?",
    SHORT_LINK_REVOKE_CONFIRM_BODY:
      "Anyone who has this link will no longer be able to open it. It would otherwise expire on {date}.",
    SHORT_LINK_SHORT_LINKS_DISABLED:
      "Short links are turned off for this UTub.",
    CONTACT_SENDING: "Sending...",
    INVITE_LINK_PANEL_LOADING: "Loading invite link…",
    INVITE_LINK_PANEL_LOAD_FAILED: "Couldn't load the invite link.",
    INVITE_LINK_PANEL_TRY_AGAIN: "Try again",
    INVITE_LINK_PANEL_EMPTY_HINT:
      "Anyone with the link can join this UTub as a member.",
    INVITE_LINK_PANEL_EXPIRES_LABEL: "Expires",
    INVITE_LINK_PANEL_USES_LABEL: "Uses",
    INVITE_LINK_PANEL_EXPIRES_IN_1: "in 1 day",
    INVITE_LINK_PANEL_EXPIRES_IN_7: "in 7 days",
    INVITE_LINK_PANEL_EXPIRES_IN_30: "in 30 days",
    INVITE_LINK_PANEL_EXPIRES_FROM_NOW_1: "1 day from now",
    INVITE_LINK_PANEL_EXPIRES_FROM_NOW_7: "7 days from now",
    INVITE_LINK_PANEL_EXPIRES_FROM_NOW_30: "30 days from now",
    INVITE_LINK_PANEL_USES_UNLIMITED: "Unlimited",
    INVITE_LINK_PANEL_USES_ONE: "1 use",
    INVITE_LINK_PANEL_USES_MANY: "{count} uses",
    INVITE_LINK_PANEL_CREATE_LINK: "Create link",
    INVITE_LINK_PANEL_COPY: "Copy",
    INVITE_LINK_PANEL_LINK_LABEL: "Invite link URL",
    INVITE_LINK_PANEL_NEW_LINK: "New link",
    INVITE_LINK_PANEL_REVOKE: "Revoke",
    INVITE_LINK_PANEL_META_CREATED_BY: "Created by {user}",
    INVITE_LINK_PANEL_META_EXPIRES: "expires {date}",
    INVITE_LINK_PANEL_META_JOINED: "{count} joined",
    INVITE_LINK_PANEL_USES_FLOOR_HINT_ONE:
      "1 person has joined, so the limit can't go below 1.",
    INVITE_LINK_PANEL_USES_FLOOR_HINT:
      "{count} people have joined, so the limit can't go below {count}.",
    INVITE_LINK_PANEL_DEAD_EXPIRED: "This link expired on {date}.",
    INVITE_LINK_PANEL_DEAD_USED_UP: "This link reached its limit of {uses}.",
    INVITE_LINK_PANEL_DEAD_CREATOR_DEMOTED:
      "This link stopped working because the person who made it is no longer an owner or co-owner.",
    INVITE_LINK_PANEL_DEAD_CREATOR_NOT_ALLOWED:
      "This link stopped working because its creator is no longer allowed to create invite links.",
    INVITE_LINK_PANEL_DEAD_UNKNOWN: "This invite link no longer works.",
    INVITE_LINK_PANEL_CREATE_NOT_ALLOWED:
      "You can no longer create invite links in this UTub.",
    INVITE_LINK_PANEL_PREVIEW_OWNER_ONLY_HINT:
      "Only the UTub owner can turn on previews or change their length.",
    INVITE_LINK_PANEL_FORCED_CLOSE:
      "The invite link panel closed because you can no longer manage this UTub's invite link.",
    INVITE_LINK_PANEL_MANAGE_LOST:
      "You can no longer manage this UTub's invite link.",
    INVITE_LINK_PANEL_ERROR_GENERIC: "Something went wrong. Try again.",
    INVITE_LINK_PANEL_CANCEL: "Cancel",
    INVITE_LINK_PANEL_CREATED: "Invite link created.",
    INVITE_LINK_PANEL_REPLACED:
      "New invite link created. The old link no longer works.",
    INVITE_LINK_PANEL_REVOKED: "Invite link revoked.",
    INVITE_LINK_PANEL_RESYNC_REVOKED: "This invite link was already revoked.",
    INVITE_LINK_PANEL_RESYNC_LIVE_EXISTS:
      "This UTub already has a live invite link.",
    INVITE_LINK_PANEL_CONFIRM_GROUP_LABEL: "Confirm invite link action",
    INVITE_LINK_PANEL_CONFIRM_REVOKE_QUESTION:
      "Revoke this link? It stops working right away. People who already joined stay in the UTub.",
    INVITE_LINK_PANEL_CONFIRM_REVOKE_ACTION: "Revoke link",
    INVITE_LINK_PANEL_CONFIRM_NEW_QUESTION:
      "Make a new link? The current link stops working. People who already joined stay in the UTub.",
    INVITE_LINK_PANEL_CONFIRM_NEW_ACTION: "Make new link",
    INVITE_LINK_PANEL_COPIED: "Copied",
    INVITE_LINK_PANEL_COPY_SUCCESS: "Invite link copied.",
    INVITE_LINK_PANEL_COPY_FALLBACK:
      "Couldn't copy automatically. The link is selected: press Ctrl+C (⌘C on Mac).",
    INVITE_LINK_PANEL_SAVING: "Saving…",
    INVITE_LINK_PANEL_EXPIRES_SET: "Link now expires {date}.",
    INVITE_LINK_PANEL_USES_SET: "Use limit set to {label}.",
    INVITE_LINK_PANEL_RESYNC_DEAD_UPDATE: "This invite link no longer works.",
    INVITE_LINK_PANEL_USES_BELOW_JOINED_ONE:
      "1 person has already joined. Choose a limit of at least 1.",
    INVITE_LINK_PANEL_USES_BELOW_JOINED:
      "{count} people have already joined. Choose a limit of at least {count}.",
    INVITE_LINK_PANEL_PREVIEW_LABEL: "Preview for visitors without an account",
    INVITE_LINK_PANEL_PREVIEW_DESC:
      "Shows this UTub's name, description, URLs, titles and tags, read-only.",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_LABEL: "Preview length",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_DAYS_ONE: "1 day",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_DAYS: "{days} days",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_CAPPED_OPTION:
      "Until {date} (link expiry)",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_LIMIT_HINT:
      "Lengths longer than the time left on the link are unavailable.",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_CAPPED_HINT:
      "The preview can't outlast the link. You chose {label}; lengthening Expires brings that back.",
    INVITE_LINK_PANEL_PREVIEW_WARNING:
      "Anyone with this link can view this UTub's name, description, URLs, titles and tags without an account until {date}. Member names are never shown.",
    INVITE_LINK_PANEL_PREVIEW_ON: "Preview on until {date}.",
    INVITE_LINK_PANEL_PREVIEW_OFF: "Preview off.",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_OFF_HINT:
      "It applies when you turn the preview on.",
    INVITE_LINK_PANEL_PREVIEW_WINDOW_SET:
      "Preview length set to {label}. It applies when you turn the preview on.",
    INVITE_LINK_PANEL_PREVIEW_ENDS_SET: "Preview now ends {date}.",
    INVITE_LINK_PANEL_PREVIEW_CAPPED:
      "Preview now ends {date}, when the link expires.",
    TRASH_LOCKED: "That UTub is locked, so this item can't be changed.",
    TRASH_ORIGIN_UNAVAILABLE:
      "That UTub is no longer available. Choose a UTub to restore this URL into.",
    TRASH_CONFIRM_PURGE_TITLE: "Delete forever?",
    TRASH_CONFIRM_PURGE_URL_BODY:
      "“{title}” will be permanently deleted. This can't be undone.",
    TRASH_CONFIRM_PURGE_UTUB_BODY:
      "“{utub}” and its {n} URLs will be permanently deleted. This can't be undone.",
    TRASH_CONFIRM_PURGE_UTUB_BODY_ONE:
      "“{utub}” and its 1 URL will be permanently deleted. This can't be undone.",
    TRASH_CONFIRM_EMPTY_TITLE: "Empty trash?",
    TRASH_CONFIRM_EMPTY_URLS_BODY:
      "Permanently delete {n} URLs? This can't be undone.",
    TRASH_CONFIRM_EMPTY_URLS_BODY_ONE:
      "Permanently delete 1 URL? This can't be undone.",
    TRASH_CONFIRM_EMPTY_UTUBS_BODY:
      "Permanently delete {n} UTubs and their URLs? This can't be undone.",
    TRASH_CONFIRM_EMPTY_UTUBS_BODY_ONE:
      "Permanently delete 1 UTub and its URLs? This can't be undone.",
    TRASH_VIEW_QUERY_PARAM: "view",
    TRASH_VIEW: "trash",
    URL_TRIM_SAVE_URL: "Save URL",
    URL_TRIM_UNDO: "Undo",
    URL_TRIM_DISMISS_ARIA: "Dismiss",
    URL_TRIM_UNDO_NOOP:
      "Nothing to undo — those parameters are always removed automatically.",
    URL_TRIM_UNDO_CONFLICT:
      "Cannot undo — the original URL is already in this UTub.",
    URL_TRIM_CONFLICT:
      "That URL is already in this UTub once the parameters you removed are dropped.",
    URL_TRIM_DROPS_RESET: "URL changed — all parameters are kept again.",
    URL_TRIM_VERB_DROPPED: "Dropped",
    URL_TRIM_VERB_KEPT: "Kept",
    CROSS_SEARCH_NO_RESULTS: "No results found across your UTubs",
    CROSS_SEARCH_SHORT_QUERY:
      "Type a search and press Enter or the search button",
    CROSS_SEARCH_PLACEHOLDER: "Search all UTubs",
    CROSS_SEARCH_COUNT_TEMPLATE: "{{ count }} results across {{ utubs }} UTubs",
    CROSS_SEARCH_FIELD_URL: "URL",
    CROSS_SEARCH_FIELD_TITLE: "Title",
    CROSS_SEARCH_FIELD_TAG: "Tag",
    CROSS_SEARCH_HISTORY_HEADING: "Recent searches",
    CROSS_SEARCH_HISTORY_CLEAR: "Clear",
    CROSS_SEARCH_SUBMIT_LABEL: "Search across your UTubs",
    CROSS_SEARCH_REFRESH_LABEL: "Refresh these search results",
    CONFIRM_EMAIL_RESEND_COOLDOWN: "Sent — resend in a minute",
    REGISTRATION_EMAIL_RESEND_SENDING: "Sending…",
    REGISTRATION_EMAIL_RESENT: "Confirmation email resent — check your inbox.",
    REGISTRATION_EMAIL_RESEND_ERROR:
      "Something went wrong resending your email. Please try again.",
    UTUB_IS_LOCKED: "This UTub is locked and cannot be modified.",
    UTUB_UNLOCKED_ANNOUNCEMENT: "This UTub has been unlocked.",
    UTUB_SEARCH_NO_RESULTS: "No UTubs found",
    UTUB_SEARCH_PLACEHOLDER: "Filter UTubs",
    UTUB_SEARCH_COUNT_TEMPLATE: "{{ visible }} of {{ total }} UTubs shown",
    MEMBER_SEARCH_NO_RESULTS: "No members found",
    MEMBER_SEARCH_PLACEHOLDER: "Filter members",
    MEMBER_SEARCH_COUNT_TEMPLATE: "{{ visible }} of {{ total }} members shown",
    MAKE_CO_OWNER_ACTION: "Make co-owner",
    REVOKE_CO_OWNER_ACTION: "Revoke co-owner",
    MAKE_CO_OWNER_TITLE: "Make this member a co-owner?",
    MAKE_CO_OWNER_WARNING:
      "Co-owners can add and remove members and manage this UTub's URLs.",
    REVOKE_CO_OWNER_TITLE: "Revoke this member's co-owner status?",
    REVOKE_CO_OWNER_WARNING:
      "This member will return to a regular member with no management access.",
    MEMBER_ROLE_CHANGE_GRANT_SUCCESS: "{{ username }} is now a co-owner.",
    MEMBER_ROLE_CHANGE_REVOKE_SUCCESS:
      "{{ username }} is no longer a co-owner.",
    MEMBER_ROLE_CHANGE_GRANT_POSITION: "Now listed under co-owners.",
    MEMBER_ROLE_CHANGE_REVOKE_POSITION: "Now listed under members.",
    MEMBERS_LIST_SETTINGS_SECTION_TITLE: "Your member list",
    MEMBERS_LIST_SORT_LABEL: "Sort members by",
    MEMBERS_TRANSFER_SECTION_TITLE: "Ownership",
    MEMBERS_PERMISSIONS_SECTION_TITLE: "Member permissions",
    MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_LABEL: "Co-owners can remove members",
    MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_DESC:
      "Co-owners can remove members who aren't co-owners.",
    MEMBERS_PERMISSIONS_MEMBERS_ADD_LABEL: "Members can add members",
    MEMBERS_PERMISSIONS_MEMBERS_ADD_DESC:
      "Members can add people they share other UTubs with, or by exact username. Up to 25 a day.",
    MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_ON_NOTICE:
      "Co-owners can now remove members",
    MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_OFF_NOTICE:
      "Co-owners can no longer remove members",
    MEMBERS_PERMISSIONS_MEMBERS_ADD_ON_NOTICE: "Members can now add members",
    MEMBERS_PERMISSIONS_MEMBERS_ADD_OFF_NOTICE:
      "Members can no longer add members",
    MEMBERS_PERMISSIONS_HIDE_MEMBER_LIST_LABEL: "Hide member list from members",
    MEMBERS_PERMISSIONS_HIDE_MEMBER_LIST_DESC:
      "Members see only the owner, co-owners and themselves.",
    MEMBERS_PERMISSIONS_HIDE_MEMBER_LIST_ON_NOTICE:
      "Members now see only the owner, co-owners and themselves",
    MEMBERS_PERMISSIONS_HIDE_MEMBER_LIST_OFF_NOTICE:
      "Members can now see everyone in this UTub",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_LABEL: "Who can create invite links",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_DESC_ALL:
      "Invite links let people join this UTub.",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_DESC_OWNER_ONLY:
      "Only the owner sees the invite button.",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_DESC_NO_ONE:
      "No one sees the invite button. Choose Owner and co-owners or Owner only to turn it back on.",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_OPTION_ALL: "Owner and co-owners",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_OPTION_OWNER_ONLY: "Owner only",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_OPTION_NO_ONE: "No one",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_WARN_OWNER_ONLY:
      "A link a co-owner made stops working, even if you change this back.",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_WARN_NO_ONE:
      "The current link stops working, even if you change this back. No one sees the invite button.",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_NOTICE_ALL:
      "The owner and co-owners can create invite links",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_NOTICE_OWNER_ONLY:
      "Only the owner can create invite links",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_NOTICE_NO_ONE:
      "No one can create invite links",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_REVOKED_OWNER_ONLY:
      "A co-owner's invite link stopped working",
    MEMBERS_PERMISSIONS_INVITE_CREATORS_REVOKED_NO_ONE:
      "The invite link stopped working",
    MEMBERS_PERMISSIONS_INVITE_PREVIEW_ENDED: "The current preview ended",
    MEMBERS_PERMISSIONS_APPLY_LABEL: "Apply",
    MEMBERS_PERMISSIONS_NOT_APPLIED_YET: "Not applied yet.",
    MEMBERS_PERMISSIONS_CHANGE_NOT_APPLIED: "Change not applied.",
    MEMBERS_PERMISSIONS_CO_OWNERS_PREVIEW_LABEL:
      "Co-owners can turn on previews",
    MEMBERS_PERMISSIONS_CO_OWNERS_PREVIEW_DESC:
      "The owner always can. Turning this off also ends a preview that's on now. Applies only while co-owners can create links.",
    MEMBERS_PERMISSIONS_CO_OWNERS_PREVIEW_ON_NOTICE:
      "Co-owners can now turn on previews",
    MEMBERS_PERMISSIONS_CO_OWNERS_PREVIEW_OFF_NOTICE:
      "Co-owners can no longer turn on previews",
    MEMBERS_LIST_SORT_DESC: "In all your UTubs. The owner always stays on top.",
    MEMBERS_LIST_SORT_OPTION_NAME_AZ: "Name A–Z",
    MEMBERS_LIST_SORT_OPTION_ROLE: "Role, then name",
    MEMBERS_LIST_SORT_OPTION_JOINED: "Recently joined",
    MEMBERS_LIST_SORT_NOTICE_PREFIX: "Sorted by ",
    MEMBERS_LIST_SORT_JOINED_NOTE:
      "Members who joined before join dates were recorded are listed by name.",
    TRANSFER_OWNER_ACTION: "Transfer ownership",
    TRANSFER_OWNER_PICKER_TITLE: "Transfer ownership to…",
    TRANSFER_OWNER_FILTER_PLACEHOLDER: "Filter members…",
    TRANSFER_OWNER_NO_MATCHES: "No members match your search.",
    TRANSFER_OWNER_NO_ELIGIBLE:
      "This UTub has no other members to transfer to. Add a member first.",
    TRANSFER_OWNER_SUBMIT: "Transfer ownership",
    TRANSFER_OWNER_LISTBOX_ARIA: "Choose a member to transfer ownership to",
    TRANSFER_OWNER_CONFIRM_TITLE: "Transfer ownership of this UTub?",
    TRANSFER_OWNER_CONFIRM_WARNING:
      "You'll hand ownership to {{ username }} and stay on as a co-owner. Only the new owner can transfer it back.",
    TRANSFER_OWNER_CONFIRM_SUBMIT: "Transfer to {{ username }}",
    TRANSFER_OWNER_SUCCESS:
      "{{ username }} is now the owner. You're a co-owner.",
    TRANSFER_INSTEAD_ACTION: "Transfer instead",
    MEMBER_REMOVE_ACTION: "Remove member",
    MEMBER_ROW_ACTIONS_ARIA_LABEL: "Actions for {{ username }}",
    MEMBER_ADD_LABEL: "Add member",
    MEMBER_ADD_PLACEHOLDER: "Add a member by username",
    MEMBER_ADD_SUBMIT: "Add",
    MEMBER_ADD_LOADING_HINT: "Loading matches…",
    MEMBER_ADD_NO_COMEMBERS_HINT:
      "No shared members yet — type a username to add",
    MEMBER_ADD_ALREADY_MEMBER_HINT: '"{{ username }}" is already a member',
    MEMBER_ADD_OUTSIDER_LABEL: 'Add "{{ username }}" by username',
    MEMBER_ADD_SHARES_COUNT_ONE: "shares 1 UTub",
    MEMBER_ADD_SHARES_COUNT: "shares {n} UTubs",
    MEMBER_ADD_SUBMIT_COUNT: "Add {n}",
    MEMBER_ADD_SUMMARY_ADDED_ONE: "1 member added",
    MEMBER_ADD_SUMMARY_ADDED: "{{ count }} members added",
    MEMBER_ADD_SUMMARY_FAILED_ONE: "1 member couldn't be added",
    MEMBER_ADD_SUMMARY_FAILED: "{{ count }} members couldn't be added",
    CO_OWNER_REMOVE_NOT_ALLOWED:
      "The UTub owner turned off removing members for co-owners.",
    CO_OWNER_CANNOT_REMOVE_CO_OWNER: "Co-owners can't remove other co-owners.",
    INVALID_PERMISSION_TO_REMOVE:
      "Not allowed to remove a member from this UTub.",
    MEMBER_ADD_NOT_ALLOWED: "The UTub owner turned off adding members.",
    MEMBER_ADD_EXACT_USERNAME_HINT: "Type an exact username to add",
    MEMBER_CANNOT_BE_ADDED: "That user can't be added to this UTub.",
    MEMBER_ADD_NOW_ALLOWED_ANNOUNCEMENT: "You can now add members.",
    MEMBER_ADD_NO_LONGER_ALLOWED_ANNOUNCEMENT: "You can no longer add members.",
    UTUB_CREATE_MSG: "Create a UTub",
    FIELD_SAVED: "Saved",
    FIELD_SAVED_LABEL_UTUB_NAME: "UTub name",
    FIELD_SAVED_LABEL_UTUB_DESCRIPTION: "UTub description",
    FIELD_SAVED_LABEL_URL_TITLE: "URL title",
    FIELD_SAVED_LABEL_URL: "URL",
    URL_ADDED_ANNOUNCEMENT: "URL added",
    NOT_AUTHORIZED: "Not authorized.",
    PANEL_SETTINGS_SAVING: "Saving…",
    PANEL_SETTINGS_SAVED: "Saved",
    PANEL_SETTINGS_REVERTED: "Couldn't save — reverted",
    PANEL_SETTINGS_SAVE_FAILED: "Couldn't save",
    PANEL_SETTINGS_CLOSED: "Settings closed",
    PANEL_SETTINGS_UTUB_LOCKED: "UTub is locked",
    PANEL_SETTINGS_MANAGERS_ONLY: "Only UTub managers can change this",
    PANEL_SETTINGS_OWNER_ONLY: "Only the UTub owner can change this",
    PANEL_SETTINGS_SCOPE_UTUB: "Shared with this UTub",
    PANEL_SETTINGS_SCOPE_USER: "Just for you",
    PANEL_SETTINGS_EMPTY: "No settings available",
    URLS_SETTINGS_SECTION_TITLE: "New URLs",
    URLS_SETTINGS_DEFAULT_SCHEME_LABEL: "Default scheme",
    URLS_SETTINGS_DEFAULT_SCHEME_DESC: "New URLs start with this scheme.",
    URLS_SETTINGS_HIDE_LABEL: "Hide scheme selector",
    URLS_SETTINGS_HIDE_DESC:
      "Members see the scheme as a note under the URL field.",
    URLS_SETTINGS_HIDE_REQUIRES_HTTPS:
      "Only available when the default is https.",
    URLS_SETTINGS_SELECTOR_RESTORED:
      "Scheme selector shown again because the default is no longer https.",
    URLS_SETTINGS_ALLOW_SHORT_LINKS_LABEL: "Allow short links",
    URLS_SETTINGS_ALLOW_SHORT_LINKS_DESC:
      "Turning this off removes Copy short link for every member. Existing short links keep working until they expire or are revoked.",
    URLS_SETTINGS_SHORT_LINKS_OFF_NOTICE: "Short links turned off",
    URLS_SETTINGS_SHORT_LINKS_ON_NOTICE: "Short links turned on",
    URLS_PERSONAL_SETTINGS_SECTION_TITLE: "Your view of this UTub",
    URLS_PERSONAL_SETTINGS_SORT_LABEL: "Sort URLs",
    URLS_PERSONAL_SETTINGS_VIEW_LABEL: "Layout",
    URLS_PERSONAL_SETTINGS_DENSITY_LABEL: "Density",
    URLS_PERSONAL_SETTINGS_DENSITY_DESC:
      "Compact spacing applies with a mouse or trackpad.",
    URLS_PERSONAL_SETTINGS_DEFAULT_OPTION_PREFIX: "Default: ",
    URLS_PERSONAL_SETTINGS_SORT_OPTION_NEWEST: "Date added (newest)",
    URLS_PERSONAL_SETTINGS_SORT_OPTION_OLDEST: "Date added (oldest)",
    URLS_PERSONAL_SETTINGS_SORT_OPTION_TITLE_AZ: "Title A–Z",
    URLS_PERSONAL_SETTINGS_VIEW_OPTION_LIST: "List",
    URLS_PERSONAL_SETTINGS_VIEW_OPTION_TITLE_LINE: "Title line",
    URLS_PERSONAL_SETTINGS_VIEW_OPTION_URL_LINE: "URL line",
    URLS_PERSONAL_SETTINGS_VIEW_OPTION_CARDS: "Cards",
    URLS_PERSONAL_SETTINGS_VIEW_OPTION_CARDS_SMALL_SCREEN:
      "Cards (List on small screens)",
    URLS_PERSONAL_SETTINGS_DENSITY_VIEW_HINT:
      "Density applies to List view and the selected URL",
    URLS_PERSONAL_SETTINGS_DENSITY_OPTION_COMFORTABLE: "Comfortable",
    URLS_PERSONAL_SETTINGS_DENSITY_OPTION_COMPACT: "Compact",
    URLS_PERSONAL_SETTINGS_HIDE_COPY_LABEL: "Hide Copy button",
    URLS_PERSONAL_SETTINGS_HIDE_COPY_DESC:
      "Selecting several URLs can still copy them.",
    URLS_PERSONAL_SETTINGS_HIDE_SHORT_LINK_LABEL: "Hide Copy short link button",
    URLS_PERSONAL_SETTINGS_HIDE_SHORT_LINK_DESC:
      "Existing short links and Revoke stay.",
    URLS_PERSONAL_SETTINGS_HIDE_DATE_LABEL: "Hide date added",
    URLS_PERSONAL_SETTINGS_HIDE_DATE_DESC: '"Added by" names stay.',
    URLS_PERSONAL_SETTINGS_DISABLE_SWIPE_LABEL: "Turn off swipe to delete",
    URLS_PERSONAL_SETTINGS_DISABLE_SWIPE_DESC:
      "On touch screens. The Delete button still works.",
    URLS_PERSONAL_SETTINGS_SHORT_LINKS_OFF_HINT:
      "Short links are turned off for everyone in this UTub.",
    URLS_PERSONAL_SETTINGS_COPY_HIDDEN_NOTICE: "Copy button hidden",
    URLS_PERSONAL_SETTINGS_COPY_SHOWN_NOTICE: "Copy button shown",
    URLS_PERSONAL_SETTINGS_SHORT_LINK_HIDDEN_NOTICE:
      "Copy short link button hidden",
    URLS_PERSONAL_SETTINGS_SHORT_LINK_SHOWN_NOTICE:
      "Copy short link button shown",
    URLS_PERSONAL_SETTINGS_DATE_HIDDEN_NOTICE: "Date added hidden",
    URLS_PERSONAL_SETTINGS_DATE_SHOWN_NOTICE: "Date added shown",
    URLS_PERSONAL_SETTINGS_SWIPE_OFF_NOTICE: "Swipe to delete turned off",
    URLS_PERSONAL_SETTINGS_SWIPE_ON_NOTICE: "Swipe to delete turned on",
    URLS_PERSONAL_SETTINGS_SORT_ORDER_PENDING_NOTICE:
      "Order will update on next refresh",
    URLS_PERSONAL_SETTINGS_SORT_SET_NOTICE_PREFIX: "Sort set to ",
    URLS_PERSONAL_SETTINGS_SORT_DEFAULT_NOTICE: "Sort uses your default",
    URLS_PERSONAL_SETTINGS_VIEW_SET_NOTICE_PREFIX: "Layout set to ",
    URLS_PERSONAL_SETTINGS_VIEW_DEFAULT_NOTICE: "Layout uses your default",
    URLS_PERSONAL_SETTINGS_DENSITY_SET_NOTICE_PREFIX: "Density set to ",
    URLS_PERSONAL_SETTINGS_DENSITY_DEFAULT_NOTICE: "Density uses your default",
    UTUB_LIST_SETTINGS_SECTION_TITLE: "Your UTub list",
    UTUB_LIST_SETTINGS_SORT_LABEL: "Sort UTubs by",
    UTUB_LIST_SETTINGS_SORT_OPTION_RECENT: "Recent activity",
    UTUB_LIST_SETTINGS_SORT_OPTION_OPENED: "Last opened by me",
    UTUB_LIST_SETTINGS_SORT_OPTION_NAME_AZ: "Name A–Z",
    UTUB_LIST_SETTINGS_SORT_OPTION_NEWEST: "Newest created",
    UTUB_LIST_SETTINGS_SORT_OPTION_OLDEST: "Oldest created",
    UTUB_LIST_SETTINGS_SORT_NOTICE_PREFIX: "Sorted by ",
    UTUB_LIST_SETTINGS_ROW_COUNTS_LABEL: "Show URL and member counts",
    UTUB_LIST_SETTINGS_ROW_COUNTS_DESC: "On each UTub in the list.",
    UTUB_LIST_SETTINGS_ROW_COUNTS_SHOWN_NOTICE: "Row counts shown",
    UTUB_LIST_SETTINGS_ROW_COUNTS_HIDDEN_NOTICE: "Row counts hidden",
    UTUB_LIST_SETTINGS_LIST_TOTALS_LABEL: "Show list totals",
    UTUB_LIST_SETTINGS_LIST_TOTALS_DESC:
      'The number beside "UTubs" and on Trash.',
    UTUB_LIST_SETTINGS_LIST_TOTALS_SHOWN_NOTICE: "List totals shown",
    UTUB_LIST_SETTINGS_LIST_TOTALS_HIDDEN_NOTICE: "List totals hidden",
    UTUB_PINS_CAP_REACHED:
      "You can pin up to 5 UTubs. Unpin one to pin another.",
    UTUB_PINS_SECTION_TITLE: "Pinned UTubs",
    UTUB_PINS_DESC: "Pinned UTubs stay at the top of your list.",
    UTUB_PINS_EMPTY_HINT: "No pinned UTubs yet.",
    UTUB_PINS_NONE_LEFT_HINT: "No UTubs left to pin.",
    UTUB_PINS_UTUB_GONE:
      "That UTub is no longer available. Your pins were refreshed.",
    UTUB_PINS_PICKER_PLACEHOLDER: "Pin a UTub…",
    UTUB_PINS_NO_MATCH: "No UTubs match.",
    UTUB_PINS_COUNTER: "{count} of {max}",
    UTUB_PINS_UNPIN_LABEL: "Unpin {name}",
    UTUB_PINS_PINNED_NOTICE: "{name} pinned. {count} of {max}",
    UTUB_PINS_UNPINNED_NOTICE: "{name} unpinned. {count} of {max}",
    // Admin Metrics Dashboard strings — source of truth: backend/utils/strings/admin_metrics_strs.py.
    // Only keys read by production TS are mirrored here. Jinja-only labels are inline in templates;
    // Python-test-only keys live in ui_testing_strs.py. Vitest runs in Node with no Flask app context,
    // so APP_CONFIG must be hand-mocked.
    METRICS_TIMESERIES_SELECT_ARIA: "Select event for timeseries chart",
    METRICS_LAST_FLUSH_UNKNOWN: "Last flush unknown",
    METRICS_LAST_FLUSH_JUST_NOW: "Last flush just now",
    METRICS_LAST_FLUSH_SECONDS: "Last flush {{ n }}s ago",
    METRICS_LAST_FLUSH_MINUTES: "Last flush {{ n }}m ago",
    METRICS_LAST_FLUSH_STALE_MINUTES: "Last flush {{ n }}m ago (stale)",
    METRICS_LAST_FLUSH_STALE_HOURS: "Last flush {{ n }}h ago (stale)",
    METRICS_LAST_EVENT_UNKNOWN: "Last event unknown",
    METRICS_LAST_EVENT_JUST_NOW: "Last event just now",
    METRICS_LAST_EVENT_SECONDS: "Last event {{ n }}s ago",
    METRICS_LAST_EVENT_MINUTES: "Last event {{ n }}m ago",
    METRICS_LAST_EVENT_HOURS: "Last event {{ n }}h ago",
    METRICS_EMPTY_STATE: "No events recorded in the selected window.",
    METRICS_FETCH_FAILED_BANNER:
      "Refresh failed — showing last successful data. Retrying in 60 seconds.",
    METRICS_SUMMARY_TOTAL_EVENTS: "Total Events",
    METRICS_SUMMARY_API_HITS: "API hits",
    METRICS_SUMMARY_UI_EVENTS: "UI events",
    METRICS_SUMMARY_DOMAIN_ACTIONS: "Domain actions",
    METRICS_SUMMARY_DELTA_SUFFIX: " vs prev",
    METRICS_SUMMARY_DELTA_UNAVAILABLE: "—",
    METRICS_TOP_TABLE_HEADER_RANK: "#",
    METRICS_TOP_TABLE_HEADER_ENDPOINT: "Endpoint",
    METRICS_TOP_TABLE_HEADER_EVENT: "Event",
    METRICS_TOP_TABLE_HEADER_ACTION: "Action",
    METRICS_TOP_TABLE_HEADER_HITS: "Hits",
    METRICS_TOP_TABLE_HEADER_DELTA: "Δ vs prev",
    METRICS_TOP_TABLE_ROW_ARIA: "Show timeseries for {{ name }}",
    METRICS_CHART_Y_AXIS_LABEL: "Count",
    METRICS_TOP_RESOURCE_ALL: "All resources",
    METRICS_TOP_RESOURCE_UTUB: "UTubs",
    METRICS_TOP_RESOURCE_URL: "URLs",
    METRICS_TOP_RESOURCE_TAG: "Tags",
    METRICS_TOP_RESOURCE_MEMBER: "Members",
    METRICS_TOP_RESOURCE_AUTH: "Auth",
    METRICS_TOP_RESOURCE_SEARCH: "Search",
    METRICS_TOP_RESOURCE_FORM: "Forms",
    METRICS_TOP_RESOURCE_DECK: "Deck",
    METRICS_TOP_RESOURCE_NAV: "Navigation",
    METRICS_TOP_RESOURCE_ERROR: "Errors",
    METRICS_TOP_RESOURCE_CONTACT: "Contact",
    METRICS_TOP_RESOURCE_ADMIN: "Admin",
    METRICS_TOP_RESOURCE_ONBOARDING: "Onboarding",
    METRICS_TOP_RESOURCE_OTHER: "Other",
    METRICS_TOP_DEVICE_ALL: "All devices",
    METRICS_TOP_DEVICE_MOBILE: "Mobile",
    METRICS_TOP_DEVICE_DESKTOP: "Desktop",
    METRICS_TOP_EMPTY_NO_MATCHES: "No events match the current filter.",
    METRICS_PIPELINE_HEALTH_TITLE: "Pipeline Health",
    METRICS_PIPELINE_HEALTH_EMPTY_STATE:
      "No ingest batches recorded in the selected window.",
    METRICS_PIPELINE_HEALTH_AXIS_LABEL: "Batches",
    METRICS_PIPELINE_HEALTH_AXIS_LABEL_X: "Events per batch",
    METRICS_PIPELINE_HEALTH_LEGEND_FETCH_DESKTOP: "fetch · desktop",
    METRICS_PIPELINE_HEALTH_LEGEND_FETCH_MOBILE: "fetch · mobile",
    METRICS_PIPELINE_HEALTH_LEGEND_BEACON_DESKTOP: "beacon · desktop",
    METRICS_PIPELINE_HEALTH_LEGEND_BEACON_MOBILE: "beacon · mobile",
    METRICS_PIPELINE_HEALTH_CHART_DESC:
      "Stacked bar chart of accepted ingest batches grouped by batch size and split by transport and device type.",
    METRICS_PIPELINE_HEALTH_SUPPRESSED_COLUMN: "suppressed (<5)",
    METRICS_PIPELINE_HEALTH_LEGEND_SUPPRESSED: "suppressed (fewer than 5)",
    METRICS_PIPELINE_HEALTH_DESC_SUPPRESSED:
      "{{ count }} batches in suppressed cells (fewer than 5 each).",
    METRICS_FLOW_SUCCEEDED: "succeeded",
    METRICS_FLOW_CONVERSION: "conversion",
    METRICS_FLOW_DROPOFF: "drop-off",
    METRICS_FLOW_CATEGORY_UI: "UI",
    METRICS_FLOW_CATEGORY_API: "API",
    METRICS_FLOW_CATEGORY_DOMAIN: "Domain",
    METRICS_FLOW_EMPTY: "No funnel activity recorded in the selected window.",
    METRICS_FLOWS_LOADED: "Flow funnels updated.",
    METRICS_FLOWS_COUNT: "{builtin} built-in · {custom} custom (of {max})",
    METRICS_FLOWS_COUNT_BUILTIN_ONLY: "{builtin} built-in",
    METRICS_FLOWS_COUNT_LOADING: "Loading flows…",
    METRICS_FLOWS_ZERO_CUSTOM_HINT:
      "No custom flows yet. Custom flows created by admins appear here.",
    METRICS_FLOW_BADGE_BUILTIN: "Built-in",
    METRICS_FLOW_BADGE_CUSTOM: "Custom",
    METRICS_FLOW_CUSTOM_SUFFIX: "(custom)",
    METRICS_FLOW_DELETE_LABEL: "Delete flow {name}",
    METRICS_FLOW_DELETE_PROMPT: "Delete “{name}”? This cannot be undone.",
    METRICS_FLOW_DELETE_CONFIRM: "Delete",
    METRICS_FLOW_DELETE_CANCEL: "Cancel",
    METRICS_FLOW_DELETING: "Deleting…",
    METRICS_FLOW_DELETED: "Flow “{name}” deleted.",
    METRICS_FLOW_ALREADY_DELETED:
      "“{name}” was already deleted by another admin.",
    METRICS_FLOW_DELETE_FAILED: "Couldn't delete this flow. Try again.",
    METRICS_FLOW_RATE_LIMITED:
      "Too many requests. Wait a moment and try again.",
    METRICS_FLOW_NEEDS_ATTENTION: "Needs attention.",
    METRICS_FLOW_NEEDS_ATTENTION_STEP: "Step {step}: {reason}",
    METRICS_FLOW_NEEDS_ATTENTION_HELP:
      "This flow can't be counted. Edit the flow to fix it, or delete it.",
    METRICS_FLOW_LOADING_LABEL: "{title}: loading",
    METRICS_FLOW_LOAD_FAILED: "Couldn't load this flow.",
    METRICS_FLOW_RETRY: "Retry",
    METRICS_FLOW_PREVIEW_HEADING: "Preview",
    METRICS_FLOW_PREVIEW_HINT:
      "Updates as you edit, for the selected time window.",
    METRICS_FLOW_PREVIEW_PLACEHOLDER: "Finish the steps to see a preview.",
    METRICS_FLOW_PREVIEW_FIX_FIELDS: "Fix the marked fields to see a preview.",
    METRICS_FLOW_PREVIEW_UPDATING: "Updating preview…",
    METRICS_FLOW_PREVIEW_FAILED: "Couldn't load the preview.",
    METRICS_FLOW_PREVIEW_ANNOUNCE_RESULT:
      "Preview updated: {succeeded} of {total} succeeded, {pct} conversion.",
    METRICS_FLOW_PREVIEW_ANNOUNCE_EMPTY:
      "Preview updated: no funnel activity in the selected window.",
    METRICS_FLOW_PREVIEW_ANNOUNCE_PROBLEMS:
      "Preview: {count} problems found. Fix the marked fields.",
    METRICS_FLOW_PREVIEW_ANNOUNCE_PROBLEM_ONE:
      "Preview: 1 problem found. Fix the marked fields.",
    METRICS_FLOWS_LIST_FAILED: "Custom flows couldn't be loaded.",
    METRICS_FLOWS_LIST_RETRYING: "Retrying…",
    METRICS_FLOW_DELETE_LOCKED: "Another flow is being deleted.",
    METRICS_FLOW_BUILDER_TITLE_NEW: "New flow",
    METRICS_FLOW_BUILDER_TITLE_EDIT: "Edit flow",
    METRICS_FLOW_BUILDER_EDIT_LABEL: "Edit flow {name}",
    METRICS_FLOW_BUILDER_FIELD_NAME: "Display name",
    METRICS_FLOW_BUILDER_STEP_HEADING: "Step {step}",
    METRICS_FLOW_BUILDER_STEP_LABEL: "Step {step} label",
    METRICS_FLOW_BUILDER_STEP_STREAM: "Step {step} stream",
    METRICS_FLOW_BUILDER_STEP_EVENT: "Step {step} event",
    METRICS_FLOW_BUILDER_STEP_ENDPOINT: "Step {step} endpoint",
    METRICS_FLOW_BUILDER_STEP_METHOD: "Step {step} method",
    METRICS_FLOW_BUILDER_MOVE_UP: "Move step {step} up",
    METRICS_FLOW_BUILDER_MOVE_DOWN: "Move step {step} down",
    METRICS_FLOW_BUILDER_REMOVE_STEP: "Remove step {step}",
    METRICS_FLOW_BUILDER_ADD_STEP: "+ Add step ({count} of {max})",
    METRICS_FLOW_BUILDER_SAVE: "Save flow",
    METRICS_FLOW_BUILDER_SAVING: "Saving…",
    METRICS_FLOW_BUILDER_CANCEL: "Cancel",
    METRICS_FLOW_BUILDER_DELETE: "Delete flow",
    METRICS_FLOW_BUILDER_STREAM_UI: "UI",
    METRICS_FLOW_BUILDER_STREAM_API: "API",
    METRICS_FLOW_BUILDER_STREAM_DOMAIN: "Domain",
    METRICS_FLOW_BUILDER_CHOOSE_EVENT: "Choose an event",
    METRICS_FLOW_BUILDER_CHOOSE_ENDPOINT: "Choose an endpoint",
    METRICS_FLOW_BUILDER_CHOOSE_METHOD: "Choose a method",
    METRICS_FLOW_BUILDER_HINT_FIRST_STEP:
      'Conversion is measured against Step 1. A browser "open" event as Step 1 can undercount (dropped beacons), which overstates conversion.',
    METRICS_FLOW_BUILDER_HINT_CAP:
      "Limit of {max} custom flows reached. Delete one to add another.",
    METRICS_FLOW_BUILDER_HINT_MIN_STEPS: "At least {min} steps are required.",
    METRICS_FLOW_BUILDER_HINT_MAX_STEPS: "At most {max} steps are allowed.",
    METRICS_FLOW_BUILDER_HINT_ALREADY_FIRST: "Already the first step.",
    METRICS_FLOW_BUILDER_HINT_ALREADY_LAST: "Already the last step.",
    METRICS_FLOW_BUILDER_NOTE_STALE_VALUE: "{value} (no longer exists)",
    METRICS_FLOW_BUILDER_ANNOUNCE_FILTERS_CLEARED:
      "Filters and breakdown cleared for this step.",
    METRICS_FLOW_BUILDER_FILTER_INCOMPLETE: "Choose a field and value.",
    METRICS_FLOW_BUILDER_BREAKDOWN_INCOMPLETE:
      "Choose an event and a group by field.",
    METRICS_FLOW_BUILDER_DAMAGED_FILTERS:
      "This step's stored filters could not be read. Add a filter to replace them.",
    METRICS_FLOW_BUILDER_DAMAGED_BREAKDOWN:
      "This step's stored breakdown could not be read. Add a breakdown to replace it.",
    METRICS_FLOW_BUILDER_DAMAGED_BREAKDOWN_FILTERS:
      "This breakdown's stored filters could not be read. Add a filter to replace them.",
    METRICS_FLOW_BUILDER_DAMAGED_RECOURSE_STEP:
      "Or change this step's event or endpoint to clear it.",
    METRICS_FLOW_BUILDER_DAMAGED_RECOURSE_BREAKDOWN:
      "Or change the breakdown event to clear it.",
    METRICS_FLOW_BUILDER_ANNOUNCE_DAMAGED_FILTERS_REPLACED:
      "Stored filters replaced.",
    METRICS_FLOW_BUILDER_ANNOUNCE_DAMAGED_BREAKDOWN_REPLACED:
      "Stored breakdown replaced.",
    METRICS_FLOW_BUILDER_ANNOUNCE_DAMAGED_BREAKDOWN_FILTERS_REPLACED:
      "Stored breakdown filters replaced.",
    METRICS_FLOW_BUILDER_ERR_FILTER_LINE: "Step {step}, filter {n}: {message}",
    METRICS_FLOW_BUILDER_ERR_BREAKDOWN_LINE:
      "Step {step}, breakdown: {message}",
    METRICS_FLOW_BUILDER_ERR_BREAKDOWN_FILTER_LINE:
      "Step {step}, breakdown filter {n}: {message}",
    METRICS_FLOW_BUILDER_ERR_FILTERS_LINE: "Step {step}, filters: {message}",
    METRICS_FLOW_BUILDER_ERR_BREAKDOWN_FILTERS_LINE:
      "Step {step}, breakdown filters: {message}",
    METRICS_FLOW_BUILDER_ERR_PROBLEMS: "{count} problems to fix",
    METRICS_FLOW_BUILDER_ERR_PROBLEM_ONE: "1 problem to fix",
    METRICS_FLOW_BUILDER_ERR_SAVE_FAILED: "Couldn't save this flow. Try again.",
    METRICS_FLOW_BUILDER_ERR_CATALOG_FAILED:
      "Could not load the event list. Nothing was lost.",
    METRICS_FLOW_BUILDER_CATALOG_RETRY: "Try again",
    METRICS_FLOW_BUILDER_ERR_FLOW_GONE: "This flow no longer exists.",
    METRICS_FLOW_BUILDER_CATALOG_LOADING: "Loading the event list…",
    METRICS_FLOW_BUILDER_DISCARD_TITLE: "Discard changes to “{name}”?",
    METRICS_FLOW_BUILDER_DISCARD_BODY: "Your unsaved changes will be lost.",
    METRICS_FLOW_BUILDER_DISCARD_CONFIRM: "Discard changes",
    METRICS_FLOW_BUILDER_DISCARD_KEEP: "Keep editing",
    METRICS_FLOW_BUILDER_DELETE_TITLE: "Delete “{name}”?",
    METRICS_FLOW_BUILDER_DELETE_BODY_CLEAN: "This cannot be undone.",
    METRICS_FLOW_BUILDER_DELETE_BODY:
      "This cannot be undone. Your unsaved changes will also be lost.",
    METRICS_FLOW_BUILDER_ANNOUNCE_MOVED:
      "Step moved to position {position} of {total}.",
    METRICS_FLOW_BUILDER_ANNOUNCE_REMOVED: "Step removed.",
    METRICS_FLOW_BUILDER_ANNOUNCE_ADDED: "Step added.",
    METRICS_FLOW_BUILDER_ANNOUNCE_SAVED: "Flow “{name}” saved.",
    METRICS_FLOW_BUILDER_ADD_FILTER: "+ Add filter ({count} of {max})",
    METRICS_FLOW_BUILDER_FOR_STEP_SUFFIX: " for step {step}",
    METRICS_FLOW_BUILDER_FILTERS_HEADING: "Filters",
    METRICS_FLOW_BUILDER_FILTER_DIM_PLACEHOLDER: "Choose a field",
    METRICS_FLOW_BUILDER_FILTER_VALUE_PLACEHOLDER: "Choose a value",
    METRICS_FLOW_BUILDER_FILTER_VALUE_NEEDS_DIM: "Choose a field first",
    METRICS_FLOW_BUILDER_FILTER_STATUS_PLACEHOLDER: "Status code, like 200",
    METRICS_FLOW_BUILDER_FILTER_LIMIT_REASON:
      "At most {max} filters are allowed.",
    METRICS_FLOW_BUILDER_FILTER_NEEDS_EVENT_REASON: "Choose an event first.",
    METRICS_FLOW_BUILDER_FILTER_NONE_REASON:
      "This event has no fields to filter on.",
    METRICS_FLOW_BUILDER_FILTER_ALL_USED_REASON:
      "Every field already has a filter.",
    METRICS_FLOW_BUILDER_FILTER_STATUS_HINT: "Three digits, 100-599",
    METRICS_FLOW_BUILDER_FILTER_STALE_DIM:
      "Field '{dim}' does not exist for this event.",
    METRICS_FLOW_BUILDER_FILTER_STALE_VALUE: "Choose a value from the list.",
    METRICS_FLOW_BUILDER_FILTER_DIM_LABEL: "Step {step} filter {n} field",
    METRICS_FLOW_BUILDER_FILTER_VALUE_LABEL: "Step {step} filter {n} value",
    METRICS_FLOW_BUILDER_FILTER_REMOVE_LABEL: "Remove step {step} filter {n}",
    METRICS_FLOW_BUILDER_ANNOUNCE_FILTER_ADDED: "Filter added.",
    METRICS_FLOW_BUILDER_ANNOUNCE_FILTER_REMOVED: "Filter removed.",
    METRICS_FLOW_BUILDER_ADD_BREAKDOWN: "+ Add drop-off breakdown",
    METRICS_FLOW_BUILDER_REMOVE_BREAKDOWN: "Remove breakdown",
    METRICS_FLOW_BUILDER_BREAKDOWN_HEADING: "Drop-off breakdown",
    METRICS_FLOW_BUILDER_ADD_BREAKDOWN_FILTER:
      "+ Add breakdown filter ({count} of {max})",
    METRICS_FLOW_BUILDER_BREAKDOWN_EVENT_PLACEHOLDER: "Choose an event",
    METRICS_FLOW_BUILDER_BREAKDOWN_GROUP_BY_PLACEHOLDER: "Choose a field",
    METRICS_FLOW_BUILDER_BREAKDOWN_UNAVAILABLE:
      "This event cannot be broken down.",
    METRICS_FLOW_BUILDER_BREAKDOWN_EVENT_MISSING:
      "This event no longer exists.",
    METRICS_FLOW_BUILDER_BREAKDOWN_GROUP_BY_STALE:
      "Group by field '{group_by}' is not available for this event.",
    METRICS_FLOW_BUILDER_BREAKDOWN_EVENT_LABEL: "Step {step} breakdown event",
    METRICS_FLOW_BUILDER_BREAKDOWN_GROUP_BY_LABEL:
      "Step {step} breakdown group by",
    METRICS_FLOW_BUILDER_BREAKDOWN_FILTERS_LABEL:
      "Step {step} breakdown filters",
    METRICS_FLOW_BUILDER_BREAKDOWN_FILTER_DIM_LABEL:
      "Step {step} breakdown filter {n} field",
    METRICS_FLOW_BUILDER_BREAKDOWN_FILTER_VALUE_LABEL:
      "Step {step} breakdown filter {n} value",
    METRICS_FLOW_BUILDER_BREAKDOWN_FILTER_REMOVE_LABEL:
      "Remove step {step} breakdown filter {n}",
    METRICS_FLOW_BUILDER_ANNOUNCE_BREAKDOWN_ADDED: "Breakdown added.",
    METRICS_FLOW_BUILDER_ANNOUNCE_BREAKDOWN_REMOVED: "Breakdown removed.",
    METRICS_FLOW_BUILDER_ERR_EVENT_REQUIRED: "Choose an event.",
    METRICS_FLOW_BUILDER_ERR_ENDPOINT_REQUIRED: "Choose an endpoint.",
    METRICS_FLOW_BUILDER_ERR_METHOD_REQUIRED: "Choose a method.",
    METRICS_FLOW_BUILDER_ERR_NAME_LENGTH:
      "Enter a name of {min} to {max} characters.",
    METRICS_FLOW_BUILDER_ERR_LABEL_LENGTH:
      "Enter a label of {min} to {max} characters.",
    METRICS_FLOW_BUILDER_ERR_STEP_LINE: "Step {step}: {message}",
    METRICS_GAUGE_KIND_VOLUME: "Volume",
    METRICS_GAUGE_KIND_DISTRIBUTION_MAX: "Distribution (max)",
    METRICS_GAUGE_KIND_DISTRIBUTION_AVG: "Distribution (avg)",
    METRICS_GAUGE_KIND_DISTRIBUTION_MEDIAN: "Distribution (median)",
    METRICS_GAUGE_KIND_DISTRIBUTION_P90: "Distribution (p90)",
    METRICS_GAUGE_SUPPRESSED_ARIA: "Value unavailable",
    METRICS_SUPPRESSED_LABEL: "suppressed (fewer than 5)",
    METRICS_FLOW_COUNT_SUPPRESSED_ARIA: "Count hidden to protect small groups",
    METRICS_GAUGES_LOADED: "Gauge values updated.",
    METRICS_GAUGE_SELECT_PROMPT: "Select a gauge to view its timeseries.",
    METRICS_GAUGE_COL_NAME: "Gauge",
    METRICS_GAUGE_COL_VALUE: "Value",
    METRICS_GAUGES_EMPTY: "No gauge samples recorded in the selected window.",
    METRICS_TAB_LATENCY: "Backend Performance",
    METRICS_LATENCY_EMPTY:
      "No latency samples recorded in the selected window.",
    METRICS_LATENCY_SELECT_PROMPT:
      "Select an endpoint to view its latency trend",
    METRICS_LATENCY_COL_ENDPOINT: "Endpoint",
    METRICS_LATENCY_COL_P50: "p50 (ms)",
    METRICS_LATENCY_COL_P95: "p95 (ms)",
    METRICS_LATENCY_COL_P99: "p99 (ms)",
    METRICS_LATENCY_COL_SAMPLES: "Samples",
    METRICS_LATENCY_Y_AXIS_LABEL: "Latency (ms)",
    METRICS_LATENCY_ROW_ARIA:
      "{{endpoint}}: p50 {{p50}} ms, p95 {{p95}} ms, p99 {{p99}} ms",
    METRICS_LATENCY_SERIES_ARIA_P50: "p50 latency series",
    METRICS_LATENCY_SERIES_ARIA_P95: "p95 latency series",
    METRICS_LATENCY_SERIES_ARIA_P99: "p99 latency series",
    METRICS_LATENCY_APPROXIMATE_NOTE:
      "Summary percentiles for this window are approximate (daily rollup); the per-day trend below is exact.",
    METRICS_LATENCY_DAILY_RESOLUTION_NOTE:
      "Showing daily trend for this long window; hourly detail is only available within the last 35 days.",
    METRICS_TIMESERIES_DAILY_RESOLUTION_NOTE:
      "Daily totals in UTC. The current day appears after it ends.",
    SETTINGS_ACCOUNT_PENDING_EMAIL_NOTE:
      "Pending change to {email} — check that inbox for the confirmation link.",
    SETTINGS_EXPORT_PREPARING: "Preparing your export…",
    SETTINGS_EXPORT_STARTED: "Your download is starting.",
    SETTINGS_EXPORT_ERROR: "Couldn't export your data. Please try again.",
    SETTINGS_DELETE_BLOCKED_BY_EXPORT:
      "Wait for your data export to finish before deleting your account.",
    SETTINGS_EXPORT_BLOCKED_BY_DELETE:
      "Finish or cancel the account deletion in progress before exporting.",
    SETTINGS_PREFERENCES_SAVED: "Preferences saved",
  },
};

const configScript = document.createElement("script");
configScript.id = "app-config";
configScript.type = "application/json";
configScript.textContent = JSON.stringify(appConfig);
document.head.appendChild(configScript);
