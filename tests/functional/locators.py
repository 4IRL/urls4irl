class GenericPageLocator:
    ERROR_PAGE_HANDLER = "#ErrorPageHandler"
    ERROR_PAGE_REFRESH_BTN = f"{ERROR_PAGE_HANDLER} .refresh-button"
    NAVBAR_TOGGLER = ".navbar-toggler"
    NAVBAR_DROPDOWN = "#NavbarNavDropdown"
    U4I_LOGO = ".navbar-brand"
    SUBHEADER_INVALID_FEEDBACK = ".invalid-feedback"

    # Footer
    PRIVACY_BTN = "#PrivacyBtn"
    TERMS_BTN = "#TermsBtn"
    CONTACT_BTN = "#ContactBtn"

    # Privacy Terms Pages
    PRIVACY_HEADER = "#PrivacyTitle"
    TERMS_HEADER = "#TermsTitle"
    BACK_HOME_BTN = "#backHomeBtn"
    BACK_SPLASH_BTN = "#backToSplashBtn"

    # Contact Us Page
    CONTACT_US_HEADER = "#ContactTitle"
    CONTACT_SUBJECT_INPUT = "#subject"
    CONTACT_CONTENT_INPUT = "#content"
    CONTACT_SUBMIT = "#submit"
    CONTACT_BANNER = "#Banner"
    CONTACT_SUBJECT_ERROR = "#subject-error"
    CONTACT_CONTENT_ERROR = "#content-error"

    # Cookie Banner
    COOKIE_BANNER = "#CookieBanner"
    COOKIE_BANNER_BTN = "#CookieBanner #CookieButton"


class HomePageLocators(GenericPageLocator):
    """A collector class for main page locators"""

    INVALID_FIELD_SUFFIX = "-error"
    # Class marking an input (or the scheme toggle) as failing validation
    INVALID_FIELD_CLASS = "invalid-field"
    EDITABLE_CLASS = "editable"
    TOOLTIP_SUFFIX = "-tooltip"
    # Bootstrap's shown-state class on a tooltip bubble. It is added when the
    # fade-in starts and removed synchronously by `hide()`, so appending it to a
    # bubble selector distinguishes "shown" from "mid-fade-out but still in the
    # DOM" -- which Playwright would otherwise still count as visible, since a
    # fading tip keeps its bounding box until Bootstrap removes it.
    TOOLTIP_SHOWN_SUFFIX = ".show"

    # Change-email confirm-outcome banner (Phase 3, DD-9/DD-14). Net-new here:
    # HomePageLocators carried no banner locator before. Same CSS id as the
    # SplashPageLocators one, since home.html's banner markup is an identical
    # copy of splash.html's — rendered on /home for an already-logged-in browser
    # when splash_page() forwards the `email_change_status` param.
    EMAIL_CHANGE_STATUS_BANNER = "#EmailChangeStatusBanner"

    # Navbar
    BUTTON_LOGOUT = "#logout > .nav-bar-inner-item"
    LOGGED_IN_USERNAME_READ = "#userLoggedIn"
    LOGGED_IN_USERNAME_DESKTOP = "#userLoggedInDesktop"
    NAVBAR_ADMIN_METRICS = "#NavbarDropdownsHome #adminMetrics"
    NAVBAR_ADMIN_METRICS_LINK = "#adminMetricsLink"
    NAVBAR_ADMIN_PORTAL = "#NavbarDropdownsHome #adminPortal"
    NAVBAR_ADMIN_PORTAL_LINK = "#adminPortalLink"
    NAVBAR_USER_SETTINGS = "#NavbarDropdownsHome #userSettings"
    NAVBAR_UTUB_DECK = "#NavbarDropdownsHome #toUTubs"
    NAVBAR_URLS_DECK = "#NavbarDropdownsHome #toURLs"
    NAVBAR_MEMBER_DECK = "#NavbarDropdownsHome #toMembers"
    NAVBAR_TAGS_DECK = "#NavbarDropdownsHome #toTags"
    NAVBAR_LOGOUT = "#NavbarDropdownsHome #logout"
    MOBILE_NAVBAR_OPTIONS = (
        LOGGED_IN_USERNAME_READ,
        NAVBAR_UTUB_DECK,
        NAVBAR_URLS_DECK,
        NAVBAR_MEMBER_DECK,
        NAVBAR_TAGS_DECK,
        NAVBAR_LOGOUT,
    )

    # UTub Deck
    HEADER_UTUB_DECK = "#UTubDeckHeader"
    HEADER_AND_CARET_UTUB_DECK = "#UTubDeckHeaderAndCaret"
    SUBHEADER_UTUB_DECK = "#UTubDeckSubheader"
    LIST_UTUB = "#listUTubs"
    SELECTORS_UTUB = ".UTubSelector"
    SELECTORS_UTUB_NAME = ".UTubName"
    SELECTOR_SELECTED_UTUB = ".UTubSelector.active"
    MOBILE_NAV_MEMBERS = "button#toMembers"
    MOBILE_NAV_TAGS = "button#toTags"
    MOBILE_NAV_URLS = "button#toURLs"
    UTUB_SELECTION_INDICATOR = "#UTubSelectionIndicator"
    UTUB_SELECTION_BAR = "#UTubSelectionIndicator .utubSelectionBar"
    UTUB_SELECTION_SHIMMER = "#UTubSelectionIndicator .utubSelectionShimmer"
    UTUB_SELECTION_SHIMMER_CLIP = "#UTubSelectionIndicator .utubSelectionShimmerClip"
    UTUB_SELECTED_ANNOUNCE = ".utubSelectedAnnounce"

    # Per-panel settings shell: one gear per deck header (last child of the
    # header's button container), the desktop popover and its live region.
    BUTTON_UTUB_SETTINGS_GEAR = "#utubBtnSettings"
    BUTTON_MEMBER_SETTINGS_GEAR = "#memberBtnSettings"
    BUTTON_TAG_SETTINGS_GEAR = "#utubTagBtnSettings"
    BUTTON_URL_SETTINGS_GEAR = "#urlBtnSettings"
    PANEL_SETTINGS_GEARS = ".panelSettingsGear"
    PANEL_SETTINGS_ROOT = "#panelSettingsRoot"
    PANEL_SETTINGS_POPOVER = "#panelSettingsPopover"
    PANEL_SETTINGS_POPOVER_HEADER = "#panelSettingsPopoverHeader"
    PANEL_SETTINGS_POPOVER_TITLE = "#panelSettingsPopoverTitle"
    PANEL_SETTINGS_POPOVER_CLOSE = "#panelSettingsPopoverClose"
    PANEL_SETTINGS_POPOVER_BODY = "#panelSettingsPopoverBody"
    PANEL_SETTINGS_ANNOUNCEMENT = "#PanelSettingsAnnouncement"
    PANEL_SETTINGS_SHEET = "#panelSettingsSheet"
    PANEL_SETTINGS_SHEET_BACKDROP = "#panelSettingsBackdrop"
    # "New URLs" section controls (URLs gear): default-scheme picker toggle, the
    # hide-selector switch and its https-only hint.
    URLS_SETTINGS_DEFAULT_SCHEME = "#urlsSettingsDefaultScheme"
    URLS_SETTINGS_HIDE_SWITCH = "#urlsSettingsHideSwitch"
    URLS_SETTINGS_HIDE_HINT = "#urlsSettingsHideHint"
    # The personal section also renders a (hidden) note, so match the shown one.
    URLS_SETTINGS_READ_ONLY_NOTE = (
        f"{PANEL_SETTINGS_POPOVER} .panelSettingsReadOnlyNote:not([hidden])"
    )
    # Listbox parts of the settings picker, scoped to the popover.
    URLS_SETTINGS_SCHEME_FILTER = f"{PANEL_SETTINGS_POPOVER} .urlSchemeFilter"
    URLS_SETTINGS_SCHEME_LISTBOX = f"{PANEL_SETTINGS_POPOVER} .urlSchemeListbox"
    # Mobile sheet chrome and the same picker/note parts scoped to the sheet.
    PANEL_SETTINGS_SHEET_HEADER = "#panelSettingsSheetHeader"
    PANEL_SETTINGS_SHEET_CLOSE = "#panelSettingsSheetClose"
    URLS_SETTINGS_SHEET_SCHEME_FILTER = f"{PANEL_SETTINGS_SHEET} .urlSchemeFilter"
    URLS_SETTINGS_SHEET_SCHEME_LISTBOX = f"{PANEL_SETTINGS_SHEET} .urlSchemeListbox"
    URLS_SETTINGS_SHEET_SCHEME_OPTION_VISIBLE = (
        f"{PANEL_SETTINGS_SHEET} .urlSchemeOption:not(.hidden)"
    )
    URLS_SETTINGS_SHEET_READ_ONLY_NOTE = (
        f"{PANEL_SETTINGS_SHEET} .panelSettingsReadOnlyNote:not([hidden])"
    )
    # Owner's "Member permissions" switches in the Members settings section.
    MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_SWITCH = (
        "#membersPermissionsCoOwnersRemoveSwitch"
    )
    MEMBERS_PERMISSIONS_MEMBERS_ADD_SWITCH = "#membersPermissionsMembersAddSwitch"
    MEMBERS_PERMISSIONS_HIDE_LIST_SWITCH = "#membersPermissionsHideListSwitch"
    # Owner's "Who can create invite links" select, its staged warning, the
    # "Not applied yet." text and the Apply button (popover or sheet, whichever
    # is open; the section renders once).
    MEMBERS_PERMISSIONS_INVITE_CREATORS_SELECT = (
        "#membersPermissionsInviteCreatorsSelect"
    )
    MEMBERS_PERMISSIONS_INVITE_CREATORS_DESC = "#membersPermissionsInviteCreatorsDesc"
    MEMBERS_PERMISSIONS_INVITE_CREATORS_WARNING = (
        "#membersPermissionsInviteCreatorsWarning"
    )
    MEMBERS_PERMISSIONS_INVITE_CREATORS_NOT_APPLIED = (
        "#membersPermissionsInviteCreatorsNotApplied"
    )
    MEMBERS_PERMISSIONS_INVITE_CREATORS_APPLY = (
        "#membersPermissionsInviteCreatorsApplyButton"
    )
    MEMBERS_PERMISSIONS_CO_OWNERS_PREVIEW_SWITCH = (
        "#membersPermissionsCoOwnersPreviewSwitch"
    )
    MEMBERS_PERMISSIONS_STATUS = "#panelSettingsStatus-members-permissions"
    MEMBER_DECK_COUNT = "#MemberDeckCount"
    UTUB_ROW_COUNT_NUMBERS = ".UTubRowCountNum"
    MEMBERS_PERMISSIONS_SECTION = (
        "section.panelSettingsSection[data-section-id='members-permissions']"
    )
    MEMBERS_PERMISSIONS_NOTE = "#panelSettingsNote-members-permissions"
    MEMBERS_PERMISSIONS_SHEET_CO_OWNERS_REMOVE_SWITCH = (
        f"{PANEL_SETTINGS_SHEET} {MEMBERS_PERMISSIONS_CO_OWNERS_REMOVE_SWITCH}"
    )
    MEMBERS_PERMISSIONS_SHEET_MEMBERS_ADD_SWITCH = (
        f"{PANEL_SETTINGS_SHEET} {MEMBERS_PERMISSIONS_MEMBERS_ADD_SWITCH}"
    )
    # Co-owner viewer's Remove-only row kebab (built on plain-member rows, shown
    # by #MemberDeck[data-co-owners-can-remove="true"]) and the deck refusal notice.
    MEMBER_ROW_KEBAB_CO_OWNER = ".memberRowKebab--coOwner"
    MEMBER_DECK_NOTICE = "#MemberDeckNotice"
    # Personal member-list sort select in the Members settings section.
    MEMBERS_SETTINGS_SORT_SELECT = "#members-list-sort"
    MEMBERS_SETTINGS_SHEET_SORT_SELECT = (
        f"{PANEL_SETTINGS_SHEET} {MEMBERS_SETTINGS_SORT_SELECT}"
    )
    # The pre-date-members note, shown only under "Recently joined".
    MEMBERS_SETTINGS_SORT_NOTE = (
        f"{PANEL_SETTINGS_POPOVER} #members-list-sort-note:not([hidden])"
    )
    # Members gear (popover or sheet, whichever is open): the sort select, and
    # the owner-only "Transfer ownership" row/button. The row is rendered with the
    # section and hidden unless the viewer owns the UTub and another member exists
    # (members/list-settings-section.ts); clicking it closes the gear and opens the
    # dedicated transfer modal (#transferOwnerModal).
    MEMBER_BTN_TRANSFER_OWNER = "#members-transfer-owner"
    MEMBERS_SETTINGS_TRANSFER_HEADING = "#members-transfer-heading"
    # Usernames of the non-owner member rows, in deck order (owner is in #UTubOwner).
    MEMBERS_DECK_ROW_NAMES = "#listMembers > .member > b"
    MEMBERS_DECK_OWNER_NAME = "#UTubOwner > .member > b"
    MEMBER_ROW_ACTION_ANNOUNCEMENT = "#MemberRowActionAnnouncement"
    # Shared (manager-only) short-link policy switch in the "New URLs" section.
    URLS_SETTINGS_ALLOW_SHORT_LINKS_SWITCH = "#urlsSettingsAllowShortLinksSwitch"
    # Shared "Tag permissions" switches (and Delete's hint) on the Tags gear.
    TAGS_PERMISSIONS_MEMBERS_CAN_TAG_SWITCH = "#tagsPermissionsMembersCanTagSwitch"
    TAGS_PERMISSIONS_MEMBERS_CAN_DELETE_SWITCH = (
        "#tagsPermissionsMembersCanDeleteSwitch"
    )
    TAGS_PERMISSIONS_MEMBERS_CAN_DELETE_HINT = "#tagsPermissionsMembersCanDeleteHint"
    # Blocked-control surfaces from lib/disabled-reason.ts (any permission gate).
    DISABLED_REASON_TOOLTIP = ".disabledReasonTooltip"
    DISABLED_REASON_TOOLTIP_VISIBLE = ".disabledReasonTooltipVisible"
    DISABLED_REASON_LOCK = ".disabledReasonLock"
    DISABLED_REASON_NOTE = ".disabledReasonNote"
    TAG_SHEET_BODY = "#tagSheetBody"
    # "Your view of this UTub" (per-member) controls on the URLs gear.
    URLS_PERSONAL_SORT_SELECT = "#urlsSettingsSortSelect"
    URLS_PERSONAL_VIEW_SELECT = "#urlsSettingsViewSelect"
    URLS_PERSONAL_DENSITY_SELECT = "#urlsSettingsDensitySelect"
    URLS_PERSONAL_DENSITY_HINT = "#urlsSettingsDensityHint"
    URLS_PERSONAL_HIDE_COPY_SWITCH = "#urlsPersonalHideCopySwitch"
    URLS_PERSONAL_HIDE_SHORT_LINK_SWITCH = "#urlsPersonalHideShortLinkSwitch"
    URLS_PERSONAL_HIDE_DATE_SWITCH = "#urlsPersonalHideDateSwitch"
    URLS_PERSONAL_DISABLE_SWIPE_SWITCH = "#urlsPersonalDisableSwipeSwitch"
    # "Your tags" (per-user default + optional per-UTub override) controls on the
    # Tags gear, one row per setting: the all-UTubs control, the reveal link, the
    # per-UTub override control and its "use my default" link.
    TAGS_PERSONAL_SORT_DEFAULT = "#tagsPersonalSortDefaultControl"
    TAGS_PERSONAL_SORT_OVERRIDE = "#tagsPersonalSortOverrideControl"
    TAGS_PERSONAL_SORT_REVEAL = "#tagsPersonalSortRevealLink"
    TAGS_PERSONAL_SORT_USE_DEFAULT = "#tagsPersonalSortUseDefault"
    TAGS_PERSONAL_MATCH_DEFAULT = "#tagsPersonalMatchDefaultControl"
    TAGS_PERSONAL_MATCH_OVERRIDE = "#tagsPersonalMatchOverrideControl"
    TAGS_PERSONAL_MATCH_REVEAL = "#tagsPersonalMatchRevealLink"
    TAGS_PERSONAL_COUNT_DEFAULT = "#tagsPersonalCountDefaultControl"
    TAGS_PERSONAL_COUNT_OVERRIDE = "#tagsPersonalCountOverrideControl"
    TAGS_PERSONAL_COUNT_REVEAL = "#tagsPersonalCountRevealLink"
    TAGS_PERSONAL_COUNT_USE_DEFAULT = "#tagsPersonalCountUseDefault"
    TAGS_PERSONAL_COLLAPSED_DEFAULT = "#tagsPersonalCollapsedDefaultControl"
    TAGS_PERSONAL_COLLAPSED_STYLE_DEFAULT = "#tagsPersonalCollapsedStyleDefaultControl"
    TAGS_PERSONAL_DROP_DEFAULT = "#tagsPersonalDropDefaultControl"
    TAGS_PERSONAL_DROP_OVERRIDE = "#tagsPersonalDropOverrideControl"
    TAGS_PERSONAL_DROP_REVEAL = "#tagsPersonalDropRevealLink"
    TAG_MATCH_MODE_CUE = "#TagMatchModeCue"
    TAG_MORE_BADGE = ".urlRow .tagBadge.tagBadgeMore"
    TAG_BADGE_OVERFLOW = ".tagBadgeOverflow"
    # Collapsible settings sections (shell-owned subheaders): the title toggle
    # button, keyed by the registered section id. A section that is the only one
    # in its scope group renders no heading (the toggle stays in the DOM, hidden),
    # so no panel registered today exposes a clickable section toggle.
    SETTINGS_SECTION_URLS_DEFAULTS = "urls-defaults"
    SETTINGS_SECTION_URLS_PERSONAL = "urls-personal"
    SETTINGS_SECTION_TOGGLE_FORMAT = (
        ".panelSettingsSection[data-section-id='{section_id}']"
        " .panelSettingsSectionToggle"
    )
    # Top-level collapsible parents ("Shared with this UTub" / "Just for you"),
    # keyed by scope; the registered sections nest inside each parent's region.
    SETTINGS_GROUP_UTUB = "utub"
    SETTINGS_GROUP_USER = "user"
    SETTINGS_GROUP_TOGGLE_FORMAT = (
        ".panelSettingsGroup[data-group='{scope}']"
        " > .panelSettingsGroupHeading .panelSettingsGroupToggle"
    )
    SETTINGS_GROUP_SECTION_FORMAT = (
        ".panelSettingsGroup[data-group='{scope}'] [data-section-id='{section_id}']"
    )
    SETTINGS_GROUP_HEADING_FORMAT = (
        ".panelSettingsGroup[data-group='{scope}'] > .panelSettingsGroupHeading"
    )

    # Settings surface layout: the mobile sheet's scrolling body, every control
    # row, and the shared scheme toggle (a joined-control half styled for a row).
    PANEL_SETTINGS_SHEET_BODY = f"{PANEL_SETTINGS_SHEET} .panelSettingsSheetBody"
    PANEL_SETTINGS_ROW = ".panelSettingsRow"
    PANEL_SETTINGS_SCHEME_TOGGLE = ".panelSettingsRow > .urlSchemeToggle"

    BUTTON_UTUB_CREATE = "#utubBtnCreate"
    BUTTON_UTUB_DELETE = "#utubBtnDelete"
    INPUT_UTUB_NAME_CREATE = "#utubNameCreate"
    INPUT_UTUB_DESCRIPTION_CREATE = "#utubDescriptionCreate"
    BUTTON_UTUB_SUBMIT_CREATE = "#utubSubmitBtnCreate"
    BUTTON_UTUB_CANCEL_CREATE = "#utubCancelBtnCreate"
    CREATE_UTUB_WRAP = "#createUTubWrap"
    TRASH_SELECTOR_WRAP = "#TrashSelectorWrap"
    UTUB_DECK_CONTENT = "#UTubDeckContent"

    # Onboarding nudges (first-time tooltips). The bubble is a programmatic
    # Bootstrap tooltip skinned via data-bs-custom-class="onboarding-nudge-tooltip"
    # (see frontend/home/onboarding/nudges.ts + styles/home/onboarding-nudges.css).
    ONBOARDING_NUDGE_TOOLTIP = ".onboarding-nudge-tooltip"
    ONBOARDING_NUDGE_TITLE = ".onboarding-nudge-tooltip .onboarding-nudge-title"
    ONBOARDING_NUDGE_BODY = ".onboarding-nudge-tooltip .onboarding-nudge-body"

    # Tooltip custom-class STEMS -- NOT element locators. assert_tooltip_animates
    # builds the bubble selector by raw concatenation,
    # f"{tooltip_parent_class}{TOOLTIP_SUFFIX}", so the Jinja-static deck-header
    # and create-form buttons -- whose own locators in this class are `#id`-form
    # -- need a class-form twin to feed that helper. Each value below matches a
    # template's data-bs-custom-class minus the "-tooltip" suffix and matches NO
    # element on the page; never use one as a selector. The TS-rendered URL-card
    # buttons already carry real class locators (BUTTON_URL_TITLE_SUBMIT_UPDATE,
    # BUTTON_TAG_DELETE, ...) and are passed to that same parameter directly.
    TOOLTIP_CLASS_STEM_UTUB_DELETE = ".utubBtnDelete"
    TOOLTIP_CLASS_STEM_UTUB_LEAVE = ".memberSelfBtnDelete"
    TOOLTIP_CLASS_STEM_UTUB_NAME_FILTER = ".utubNameFilterBtn"
    TOOLTIP_CLASS_STEM_UNSELECT_ALL = ".unselectAllTagFilters"
    TOOLTIP_CLASS_STEM_UTUB_SUBMIT_CREATE = ".utubSubmitBtnCreate"
    TOOLTIP_CLASS_STEM_UTUB_CANCEL_CREATE = ".utubCancelBtnCreate"
    TOOLTIP_CLASS_STEM_UTUB_TAG_SUBMIT_CREATE = ".utubTagSubmitBtnCreate"
    TOOLTIP_CLASS_STEM_UTUB_TAG_CANCEL_CREATE = ".utubTagCancelBtnCreate"

    MEMBER_ICON = ".bi-people-fill"
    CO_CREATOR_ICON = ".bi-diamond-half"
    CREATOR_ICON = ".bi-diamond-fill"
    # Padlock shown in a UTub deck selector in place of the member-role icon
    # when the UTub is locked (server-rendered via UTubCard.html, client-rendered
    # via createUTubSelector).
    UTUB_LOCKED_ICON = "svg.utubLockedIcon"

    UTUB_SEARCH_INPUT = "#UTubNameSearch"
    UTUB_SEARCH_WRAP = "#SearchUTubWrap"
    UTUB_SEARCH_NO_RESULTS = "#UTubSearchNoResults"
    # Desktop-only funnel toggle that reveals/hides the UTub name search input.
    BUTTON_UTUB_NAME_FILTER = "#utubNameFilterBtn"
    BUTTON_UTUB_NAME_FILTER_CLOSE = "#utubNameFilterBtnClose"

    URL_OPEN_SEARCH_ICON = "#URLSearchFilterIcon"
    URL_CLOSE_SEARCH_ICON = "#URLSearchFilterIconClose"
    URL_SEARCH_INPUT = "#URLContentSearch"
    URL_SEARCH_WRAP = "#SearchURLWrap"
    URL_SEARCH_NO_RESULTS = "#URLSearchNoResults"
    TAG_FILTER_NO_RESULTS = "#URLTagFilterNoResults"
    TAG_FILTER_ANNOUNCEMENT = "#URLTagFilterAnnouncement"

    # Cross-UTub search mode
    CROSS_SEARCH_TRIGGER = "#toCrossUtubSearch"
    CROSS_SEARCH_MODE = "#crossUtubSearchMode"
    CROSS_SEARCH_INPUT = "#crossUtubSearchInput"
    CROSS_SEARCH_CLEAR_INPUT = "#crossUtubSearchClear"
    CROSS_SEARCH_SUBMIT = "#crossUtubSearchSubmit"
    CROSS_SEARCH_SUBMIT_ICON = "#crossUtubSearchSubmit .crossSearchSubmitIcon"
    CROSS_SEARCH_REFRESH_ICON = "#crossUtubSearchSubmit .crossSearchRefreshIcon"
    CROSS_SEARCH_TRIGGER_OPEN_ICON = "#crossSearchTriggerOpenIcon"
    CROSS_SEARCH_BACK = "#crossUtubSearchBack"
    CROSS_SEARCH_SETTINGS_DONE = "#crossUtubSearchSettingsDone"
    NAV_RETURN_HOME = "#navReturnHome"
    CROSS_SEARCH_RESULTS = "#crossUtubSearchResults"
    CROSS_SEARCH_GROUP = ".crossSearchGroup"
    CROSS_SEARCH_HIT_CARD = ".crossSearchHitCard"
    CROSS_SEARCH_NO_RESULTS = "#crossUtubSearchNoResults"
    CROSS_SEARCH_FIELD_CONTROLS = "#crossUtubSearchFieldControls"
    CROSS_SEARCH_SETTINGS_BTN = "#crossUtubSearchSettingsBtn"
    CROSS_SEARCH_SETTINGS_MODAL = "#crossUtubSearchSettingsModal"
    CROSS_SEARCH_HISTORY_LIST = "#crossUtubSearchHistoryList"
    CROSS_SEARCH_HISTORY_ROW = ".crossSearchHistoryRow"
    CROSS_SEARCH_HISTORY_DELETE = ".crossSearchHistoryDelete"
    CROSS_SEARCH_HISTORY_CLEAR = "#crossUtubSearchHistoryClear"

    # Tag Deck
    HEADER_TAG_DECK = "#TagDeckHeader"
    HEADER_AND_CARET_TAG_DECK = "#TagDeckHeaderAndCaret"
    TAG_DECK_COUNT = "#TagDeckCount"
    LIST_TAGS = "#listTags"
    TAG_FILTERS = ".tagFilter"
    # Togglable funnel filter on the Tag Deck (mirrors the UTub name filter).
    TAG_SEARCH_INPUT = "#TagNameSearch"
    TAG_SEARCH_WRAP = "#SearchTagWrap"
    # Tag-deck filter "No tags found" message. NOT the URL-deck TAG_FILTER_NO_RESULTS
    # ("#URLTagFilterNoResults") message above, which is the "no URLs match" message.
    TAG_SEARCH_NO_RESULTS = "#TagSearchNoResults"
    BUTTON_TAG_NAME_FILTER = "#tagNameFilterBtn"
    BUTTON_TAG_NAME_FILTER_CLOSE = "#tagNameFilterBtnClose"
    # Zero-tags empty state shown when a selected UTub has no tags.
    TAG_DECK_EMPTY_STATE = "#noTagsEmptyState"
    TAG_COUNT = ".tagAppliedToUrlsCount"
    TAG_COUNT_IN_VIEW = f"{TAG_COUNT} .tagCountInView"
    TAG_COUNT_SEP = f"{TAG_COUNT} .tagCountSep"
    TAG_COUNT_TOTAL = f"{TAG_COUNT} .tagCountTotal"
    BUTTON_UNSELECT_ALL = "#unselectAllTagFilters"
    BUTTON_UTUB_TAG_CREATE = "#utubTagBtnCreate"
    INPUT_UTUB_TAG_CREATE = "#utubTagCreate"
    BUTTON_UTUB_TAG_SUBMIT_CREATE = "#utubTagSubmitBtnCreate"
    BUTTON_UTUB_TAG_CANCEL_CREATE = "#utubTagCancelBtnCreate"
    BUTTON_UTUB_TAG_DELETE = ".utubTagBtnDelete"
    UNSELECTED = ".unselected"
    SELECTED = ".selected"
    BUTTON_UPDATE_TAG_BTN_ALL_OPEN = "#utubTagBtnUpdateAllOpen"
    BUTTON_UPDATE_TAG_BTN_ALL_CLOSE = "#utubTagBtnUpdateAllClose"
    WRAP_BUTTON_UPDATE_TAG_ALL_CLOSE = "#utubTagCloseUpdateTagBtnContainer"
    WRAP_BUTTONS_CREATE_UNFILTER_UTUB_TAGS = "#utubTagStandardBtns"
    UTUB_TAG_MENU_WRAP = ".tagMenuWrap"
    UTUB_TAG_COUNT_WRAP = ".tagCountWrap"
    BUTTON_UTUB_TAG_DELETE = ".utubTagBtnDelete"

    # Mobile Tag filter bottom sheet. The handle is the sheet's header/peek lip
    # (first child of #tagDeckSheet) and the single drag target for open + close.
    TAG_SHEET = "#tagDeckSheet"
    TAG_SHEET_HANDLE = "#tagSheetHandle"
    TAG_SHEET_BACKDROP = "#tagSheetBackdrop"
    TAG_SHEET_HANDLE_COUNT = "#tagSheetHandleCount"
    TAG_SHEET_OPEN_CLASS = "tag-sheet-open"

    # URL Deck
    WRAP_UTUB_NAME_UPDATE = "#UTubNameUpdateWrap"
    HEADER_URL_DECK = "#URLDeckHeader"
    # Padlock beside the UTub title in the URL deck header; the `hidden` class is
    # removed when a locked UTub is selected. `body.utub-locked` drives the CSS
    # that disables every mutation control while a locked UTub is selected.
    URL_DECK_LOCK_ICON = "#URLDeckLockIcon"
    BODY_LOCKED_CLASS = "utub-locked"
    INPUT_UTUB_NAME_UPDATE = "#utubNameUpdate"
    BUTTON_UTUB_NAME_SUBMIT_UPDATE = "#utubNameSubmitBtnUpdate"
    WRAP_URL_CREATE = "#createURLWrap"
    BUTTON_UTUB_NAME_CANCEL_UPDATE = "#utubNameCancelBtnUpdate"
    BUTTON_ADD_UTUB_DESC_ON_EMPTY = "#URLDeckSubheaderCreateDescription"
    LABEL_NO_DESCRIPTION = "#URLDeckNoDescription"

    PENCIL_ICON_NAME = "#UTubNameUpdateWrap .edit-pencil-icon"
    PENCIL_ICON_DESCRIPTION = "#UTubDescriptionSubheaderWrap .edit-pencil-icon"

    # Consolidated mobile UTub edit-panel controls (coarse-pointer only). One
    # `<button>` in the URL-deck header toolbar opens a panel showing both the
    # UTub name and description forms; the paired close button dismisses it.
    BUTTON_UTUB_EDIT_PANEL_TOGGLE = "#utubEditPanelToggle"
    BUTTON_UTUB_EDIT_PANEL_CLOSE = "#utubEditPanelClose"

    # Transient "Saved ✓" acknowledgment shown next to a kept-open field after a
    # per-field save on the mobile consolidated panel, plus the shared polite
    # aria-live announcer.
    SAVED_TICK_NAME = "#utubNameSavedTick"
    SAVED_TICK_DESCRIPTION = "#utubDescriptionSavedTick"
    FIELD_SAVED_ANNOUNCEMENT = "#fieldSavedAnnouncement"

    WRAP_UTUB_DESCRIPTION_UPDATE = "#UTubDescriptionSubheaderWrap"
    SUBHEADER_URL_DECK = "#URLDeckSubheader"
    URL_DECK_ERROR_INDICATOR = "#URLDeckErrorIndicator"
    MOBILE_PANEL_ANNOUNCEMENT = "#MobilePanelAnnouncement"
    SUBHEADER_NO_URLS = "#noURLsSubheader"
    EMPTY_STATE_NO_URLS = "#noURLsEmptyState"
    INPUT_UTUB_DESCRIPTION_UPDATE = "#utubDescriptionUpdate"
    BUTTON_UTUB_DESCRIPTION_SUBMIT_UPDATE = "#utubDescriptionSubmitBtnUpdate"
    BUTTON_UTUB_DESCRIPTION_CANCEL_UPDATE = "#utubDescriptionCancelBtnUpdate"

    LIST_URL = "#listURLs"
    ROWS_URLS = ".urlRow"
    ROW_SELECTED_URL = f"{ROWS_URLS}[urlselected='true']"
    ROW_VISIBLE_URL = f"{ROWS_URLS}[filterable='true']"

    BUTTON_CORNER_URL_CREATE = "#urlBtnCreate"
    BUTTON_DECK_URL_CREATE = "#urlBtnDeckCreate"

    # URL multi-select (bulk-action) mode
    BUTTON_MULTI_SELECT_TOGGLE = "#urlBtnMultiSelect"
    ROW_MULTI_SELECTED = ".urlRow.multiSelected"
    URL_SELECT_CHECKBOX = ".urlSelectCheckbox"
    BULK_ACTION_BAR = "#bulkActionBar"
    # Selection-context region relocated into the URL-deck header (selection-mode
    # IA restructure). The count/hidden-hint/Exit ids are UNCHANGED — only their
    # DOM home moved from the bottom bar into #bulkSelectContext (and the header
    # .button-container for #bulkSelectExit), so bulk-bar.ts's global $(id)
    # lookups keep driving them.
    BULK_SELECT_CONTEXT = "#bulkSelectContext"
    BULK_SELECT_COUNT = "#bulkSelectCount"
    BULK_SELECT_HIDDEN_HINT = "#bulkSelectHiddenHint"
    BULK_SELECT_ALL = "#bulkSelectAll"
    BULK_SELECT_CLEAR = "#bulkSelectClear"
    BULK_SELECT_EXIT = "#bulkSelectExit"
    # Desktop-only selection-context "range strip" (subheader left). Select all /
    # Clear are surfaced here on desktop (the header #bulkSelectAll/#bulkSelectClear
    # are display:none >=992px); Invert is net-new (flips the visible selection).
    # The strip is hidden on mobile — the drawer keeps its own Select All / Clear.
    BULK_SELECT_RANGE_STRIP = "#bulkSelectRangeStrip"
    BULK_RANGE_SELECT_ALL = "#bulkRangeSelectAll"
    BULK_RANGE_INVERT = "#bulkRangeInvert"
    BULK_RANGE_CLEAR = "#bulkRangeClear"
    # Mobile-only on-demand tag-filter glyph (bi-tag) in the header; opens the
    # existing tag-sheet in selection mode. Hidden on desktop (min-width:992px).
    BULK_TAG_FILTER_ICON = "#bulkTagFilterIcon"
    BULK_SELECTION_ANNOUNCEMENT = "#URLBulkSelectionAnnouncement"

    # Bulk multi-URL tag-apply (Phase 2). The "Add tags" action button rendered
    # into #bulkActionButtons by the bulk-action registry, the stable picker mount
    # that hosts the BULK-mode combobox, and the partial-success result banner.
    BUTTON_BULK_ADD_TAGS = '[data-bulk-action-id="bulk-add-tags"]'
    BULK_TAG_PICKER_MOUNT = "#bulkTagPickerMount"
    BULK_TAG_BANNER = "#bulkTagResultBanner"
    # Dedicated Cancel button prepended into the BULK picker's actions row
    # (distinct from the per-URL big-cancel button BUTTON_TAGS_CANCEL_BATCH).
    BUTTON_BULK_TAG_CANCEL = ".urlTagComboboxCancelBtn"

    # Bulk multi-URL copy-to-UTub (Phase 3). The "Copy to UTub" action button
    # rendered into #bulkActionButtons by the bulk-action registry, the stable
    # destination-picker mount (a role="listbox" of role="option" rows), and the
    # result banner. Row selectors resolve by role="option" (not just the
    # .UTubSelector class) so Playwright's ARIA assertions (aria-selected,
    # aria-disabled) read the role directly.
    BUTTON_BULK_COPY_URLS = '[data-bulk-action-id="bulk-copy"]'
    BULK_COPY_PICKER_MOUNT = "#bulkCopyPickerMount"
    # role="listbox" lives on an INNER element (not the mount itself) so the
    # filter input + footer are not invalid listbox children.
    BULK_COPY_PICKER_LISTBOX = "#bulkCopyPickerMount .bulkCopyListbox[role='listbox']"
    # Destination-picker filter box + its no-results message.
    BULK_COPY_FILTER_INPUT = ".bulkCopyFilterInput"
    BULK_COPY_NO_MATCHES = ".bulkCopyNoMatches"
    BULK_COPY_BANNER = "#bulkCopyResultBanner"
    # Shared banner body class (the copy banner reuses .bulkTagBanner markup).
    BULK_COPY_BANNER_BODY = f"{BULK_COPY_BANNER} .bulkTagBannerBody"
    # Destination rows, resolved by role="option" (all rows / enabled-only /
    # enabled-and-visible, the last excluding rows the filter box has hidden).
    BULK_COPY_OPTION = '.UTubSelector[role="option"]'
    BULK_COPY_OPTION_ENABLED = '.UTubSelector[role="option"]:not(.disabled)'
    BULK_COPY_OPTION_VISIBLE = (
        '.UTubSelector[role="option"]:not(.disabled):not(.hidden)'
    )
    # Multi-select: destination rows currently staged (aria-selected="true") —
    # used to count how many destinations are staged (2+ for multi-copy).
    BULK_COPY_OPTION_SELECTED = '.UTubSelector[role="option"][aria-selected="true"]'
    # Per-row trailing affordances (DD-4/DD-12, mutually exclusive): an enabled
    # row shows its role badge; a locked row shows the locked text label instead.
    BULK_COPY_ROLE_BADGE = ".bulkCopyRoleBadge"
    BULK_COPY_LOCKED_LABEL = ".bulkCopyLockedLabel"
    # In-picker footer controls + the all-other-UTubs-locked message.
    BUTTON_BULK_COPY_CANCEL = ".bulkCopyCancelBtn"
    BUTTON_BULK_COPY_CONFIRM = ".bulkCopyConfirmBtn"
    BULK_COPY_PICKER_MSG = ".bulkCopyPickerMsg"
    BULK_COPY_ALL_LOCKED = ".bulkCopyAllLocked"

    # Bulk multi-URL delete-from-UTub (Phase 5). The destructive "Delete" action
    # button rendered into #bulkActionButtons by the bulk-action registry. It
    # deletes immediately; the result is the URL-deck outcome toast
    # (URL_OUTCOME_BANNER), which survives the action-button rebuild.
    BUTTON_BULK_DELETE_URLS = '[data-bulk-action-id="bulk-delete"]'
    # Deck-level outcome announcer (subheader live region) used on the
    # deck-empties path, where the bulk-bar banner is torn down by mode exit.
    URL_DECK_OUTCOME_ANNOUNCEMENT = "#URLDeckOutcomeAnnouncement"

    INPUT_URL_TITLE_CREATE = "#urlTitleCreate"
    INPUT_URL_STRING_CREATE = "#urlStringCreate"
    # Searchable scheme selector mounted on the create form's URL input (the
    # .urlSchemeSelector class sits on the input's .text-input-container).
    SCHEME_SELECTOR_CREATE = f"{WRAP_URL_CREATE} .urlSchemeSelector"
    SCHEME_TOGGLE_CREATE = f"{WRAP_URL_CREATE} .urlSchemeToggle"
    SCHEME_FILTER_CREATE = f"{WRAP_URL_CREATE} .urlSchemeFilter"
    SCHEME_LISTBOX_CREATE = f"{WRAP_URL_CREATE} .urlSchemeListbox"
    SCHEME_OPTION_CREATE = f"{WRAP_URL_CREATE} .urlSchemeOption"
    # Parts of a scheme selector, relative to the selector itself (shared by the
    # create form and the edit form)
    SCHEME_TOGGLE_LABEL = ".urlSchemeToggleLabel"
    SCHEME_INPUT_ROW_URL_INPUT = ".urlSchemeInputRow input"
    SCHEME_FILTER = ".urlSchemeFilter"
    SCHEME_LISTBOX = ".urlSchemeListbox"
    SCHEME_OPTION_VISIBLE = ".urlSchemeOption:not(.hidden)"
    # str.format template: one option row by its scheme
    SCHEME_OPTION_BY_SCHEME_FORMAT = '.urlSchemeOption[data-scheme="{scheme}"]'
    BUTTON_URL_SUBMIT_CREATE = "#urlSubmitBtnCreate"
    BUTTON_URL_CANCEL_CREATE = "#urlCancelBtnCreate"

    # URLs
    URL_TITLE_READ = ".urlTitle"
    URL_STRING_READ = ".urlString"

    URL_TAGS_READ = ".urlTags"
    URL_TAGS_CONTAINER = ".urlTagsContainer"
    TAG_BADGES = ".tagBadge"
    TAG_BADGE_NAME_READ = ".tagBadge > span"
    TAG_BADGE_ID_ATTRIB = "data-utub-tag-id"
    URL_BUTTONS_OPTIONS_READ = ".urlOptions"

    BUTTON_URL_TITLE_UPDATE = ".urlTitleBtnUpdate"
    INPUT_URL_TITLE_UPDATE = ".urlTitleUpdate"
    BUTTON_URL_TITLE_SUBMIT_UPDATE = ".urlTitleSubmitBtnUpdate"
    BUTTON_URL_TITLE_CANCEL_UPDATE = ".urlTitleCancelBtnUpdate"

    BUTTON_URL_ACCESS = ".urlBtnAccess"

    BUTTON_TAG_CREATE = ".urlTagBtnCreate"
    BUTTON_BIG_TAG_CANCEL_CREATE = ".urlTagCancelBigBtnCreate"

    # Per-URL tag combobox (replaces the legacy single free-text input). The
    # combobox always submits via the batch endpoint, so the legacy submit/cancel
    # locators below are repointed to the combobox's own submit/cancel buttons
    # and the legacy "input" locator to the combobox text input — this keeps the
    # sibling tags_ui suites (which only use these as add-a-tag setup) driving the
    # current built UI instead of the removed single input.
    INPUT_TAG_COMBOBOX = ".urlTagComboboxInput"
    TAG_COMBOBOX_OPTION = ".urlTagOption"
    TAG_COMBOBOX_OPTION_LABEL = ".urlTagOptionLabel"
    TAG_COMBOBOX_CREATE_NEW = ".urlTagOptionCreateNew"
    TAG_STAGED_CHIP = ".urlTagStagedChip"
    TAG_STAGED_CHIP_REMOVE = ".urlTagStagedChip button"
    BUTTON_TAGS_SUBMIT_BATCH = ".urlTagComboboxSubmitBtn"
    BUTTON_TAGS_CANCEL_BATCH = BUTTON_BIG_TAG_CANCEL_CREATE
    TAG_COMBOBOX_MSG = ".urlTagComboboxMsg"

    INPUT_TAG_CREATE = INPUT_TAG_COMBOBOX
    BUTTON_TAG_SUBMIT_CREATE = BUTTON_TAGS_SUBMIT_BATCH
    BUTTON_TAG_CANCEL_CREATE = BUTTON_TAGS_CANCEL_BATCH
    ERROR_TAG_CREATE = TAG_COMBOBOX_MSG

    # Create-URL-form tag combobox (staging-only). The combobox mounts inside
    # `#createURLWrap` (not inside a URL card), so its selectors are scoped to
    # the create wrap rather than `ROW_SELECTED_URL`. The create-mode combobox
    # does NOT render the batch submit button.
    CREATE_FORM_TAG_COMBOBOX_INPUT = f"{WRAP_URL_CREATE} {INPUT_TAG_COMBOBOX}"
    CREATE_FORM_TAG_COMBOBOX_OPTION = f"{WRAP_URL_CREATE} {TAG_COMBOBOX_OPTION}"
    CREATE_FORM_TAG_COMBOBOX_CREATE_NEW = f"{WRAP_URL_CREATE} {TAG_COMBOBOX_CREATE_NEW}"
    CREATE_FORM_TAG_STAGED_CHIP = f"{WRAP_URL_CREATE} {TAG_STAGED_CHIP}"
    CREATE_FORM_TAG_COMBOBOX_MSG = f"{WRAP_URL_CREATE} {TAG_COMBOBOX_MSG}"

    # Opt-in query-parameter trim control. Built once by createParamTrimBlock and
    # mounted in the create form (`#createURLWrap`) and inside each URL card's
    # string-edit form, so the unscoped class selectors below are combined with
    # WRAP_URL_CREATE / ROW_SELECTED_URL by the CREATE_FORM_* / EDIT_FORM_* sets.
    TRIM_WRAP = ".urlParamTrimWrap"
    TRIM_HEADER = f"{TRIM_WRAP} .urlParamTrimHeader"
    TRIM_CARET = f"{TRIM_HEADER} .title-caret"
    TRIM_DROPPED_COUNT = f"{TRIM_HEADER} .urlParamTrimDroppedCount"
    TRIM_CHIP = f"{TRIM_WRAP} .urlParamTrimChips .urlParamTrimChip"
    TRIM_CHIP_ACTIONABLE = f"{TRIM_CHIP}[aria-pressed]"
    TRIM_CHIP_AUTO = f"{TRIM_CHIP}[data-auto='true']"
    TRIM_DROP_ALL = f"{TRIM_WRAP} .urlParamTrimBtn.danger"
    TRIM_KEEP_ALL = f"{TRIM_WRAP} .urlParamTrimBtn:not(.danger)"
    TRIM_PREVIEW = f"{TRIM_WRAP} .urlParamTrimPreviewValue"
    TRIM_TITLE = f"{TRIM_HEADER} .urlParamTrimTitle"
    TRIM_WARNING = f"{TRIM_WRAP} .urlParamTrimMsg"
    TRIM_ACTIONS = f"{TRIM_WRAP} .urlParamTrimActions"

    CREATE_FORM_TRIM_TITLE = f"{WRAP_URL_CREATE} {TRIM_TITLE}"
    CREATE_FORM_TRIM_WARNING = f"{WRAP_URL_CREATE} {TRIM_WARNING}"
    CREATE_FORM_TRIM_ACTIONS = f"{WRAP_URL_CREATE} {TRIM_ACTIONS}"
    CREATE_FORM_TRIM_WRAP = f"{WRAP_URL_CREATE} {TRIM_WRAP}"
    CREATE_FORM_TRIM_HEADER = f"{WRAP_URL_CREATE} {TRIM_HEADER}"
    CREATE_FORM_TRIM_CARET = f"{WRAP_URL_CREATE} {TRIM_CARET}"
    CREATE_FORM_TRIM_DROPPED_COUNT = f"{WRAP_URL_CREATE} {TRIM_DROPPED_COUNT}"
    CREATE_FORM_TRIM_CHIP = f"{WRAP_URL_CREATE} {TRIM_CHIP}"
    CREATE_FORM_TRIM_CHIP_ACTIONABLE = f"{WRAP_URL_CREATE} {TRIM_CHIP_ACTIONABLE}"
    CREATE_FORM_TRIM_CHIP_AUTO = f"{WRAP_URL_CREATE} {TRIM_CHIP_AUTO}"
    CREATE_FORM_TRIM_DROP_ALL = f"{WRAP_URL_CREATE} {TRIM_DROP_ALL}"
    CREATE_FORM_TRIM_KEEP_ALL = f"{WRAP_URL_CREATE} {TRIM_KEEP_ALL}"
    CREATE_FORM_TRIM_PREVIEW = f"{WRAP_URL_CREATE} {TRIM_PREVIEW}"

    EDIT_FORM_TRIM_WRAP = f"{ROW_SELECTED_URL} {TRIM_WRAP}"
    EDIT_FORM_TRIM_HEADER = f"{ROW_SELECTED_URL} {TRIM_HEADER}"
    EDIT_FORM_TRIM_CARET = f"{ROW_SELECTED_URL} {TRIM_CARET}"
    EDIT_FORM_TRIM_DROPPED_COUNT = f"{ROW_SELECTED_URL} {TRIM_DROPPED_COUNT}"
    EDIT_FORM_TRIM_CHIP_AUTO = f"{ROW_SELECTED_URL} {TRIM_CHIP_AUTO}"
    EDIT_FORM_TRIM_CHIP_ACTIONABLE = f"{ROW_SELECTED_URL} {TRIM_CHIP_ACTIONABLE}"
    EDIT_FORM_TRIM_PREVIEW = f"{ROW_SELECTED_URL} {TRIM_PREVIEW}"
    EDIT_FORM_TRIM_TITLE = f"{ROW_SELECTED_URL} {TRIM_TITLE}"

    # Outcome banner shown after a trim-and-save (shared deck-level container)
    URL_OUTCOME_BANNER = "#URLDeckOutcomeBanner"
    URL_OUTCOME_BANNER_MESSAGE = f"{URL_OUTCOME_BANNER} .urlOutcomeBannerMessage"
    URL_OUTCOME_BANNER_DETAIL = f"{URL_OUTCOME_BANNER} .urlOutcomeBannerDetail"
    URL_OUTCOME_BANNER_UNDO = f"{URL_OUTCOME_BANNER} .urlOutcomeBannerAction"
    URL_OUTCOME_BANNER_DISMISS = f"{URL_OUTCOME_BANNER} .urlOutcomeBannerDismiss"

    BUTTON_TAG_DELETE = ".urlTagBtnDelete"

    UPDATE_URL_STRING_WRAP = ".updateUrlStringWrap"
    UPDATE_URL_TITLE_WRAP = ".updateUrlTitleWrap"
    BUTTON_URL_STRING_UPDATE = ".urlStringBtnUpdate"
    INPUT_URL_STRING_UPDATE = ".urlStringUpdate"
    INPUT_URL_STRING_UPDATE_SELECTED = f"{ROW_SELECTED_URL} {INPUT_URL_STRING_UPDATE}"
    # Scheme toggle + URL input row of the selected card's edit form
    SCHEME_INPUT_ROW_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeInputRow"
    )
    # Searchable scheme selector mounted on the selected card's edit form
    SCHEME_SELECTOR_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeSelector"
    )
    SCHEME_TOGGLE_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeToggle"
    )
    SCHEME_FILTER_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeFilter"
    )
    SCHEME_LISTBOX_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeListbox"
    )
    SCHEME_OPTION_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeOption"
    )
    # Helper line under the URL input when the UTub hides the scheme selector
    SCHEME_HELPER_CREATE = f"{WRAP_URL_CREATE} .urlSchemeHelper"
    SCHEME_HELPER_UPDATE = (
        f"{ROW_SELECTED_URL} {UPDATE_URL_STRING_WRAP} .urlSchemeHelper"
    )
    BUTTON_URL_STRING_SUBMIT_UPDATE = ".urlStringSubmitBtnUpdate"
    BUTTON_URL_STRING_CANCEL_UPDATE = ".urlStringCancelBtnUpdate"
    BUTTON_BIG_URL_STRING_CANCEL_UPDATE = ".urlStringCancelBigBtnUpdate"
    BUTTON_BIG_URL_STRING_SAVE_UPDATE = ".urlStringSaveBigBtnUpdate"
    # Mobile form-model "Saved ✓" ticks (card-scoped by wrap since cards repeat)
    SAVED_TICK_URL_TITLE = ".updateUrlTitleWrap .field-saved-tick"
    SAVED_TICK_URL_STRING = ".updateUrlStringWrap .field-saved-tick"

    BUTTON_URL_DELETE = ".urlBtnDelete"
    URL_DATE_ADDED_BADGE_STACKED = ".urlDateAddedBadgeStacked"
    URL_DATE_ADDED_BADGE_INLINE = ".urlDateAddedBadgeInline"
    URL_ROW_SWIPE_REVEAL = ".urlRowSwipeReveal"

    BUTTON_URL_COPY = ".urlBtnCopy"

    # Share short link: the "Copy short link" button, the card's "link active"
    # status line and its lasting Revoke button
    BUTTON_URL_SHORT_LINK = ".urlBtnShortLink"
    SHORT_LINK_STATUS = ".shortLinkStatus"
    SHORT_LINK_STATUS_ROW = ".shortLinkStatusRow"
    BUTTON_SHORT_LINK_REVOKE = ".shortLinkRevoke"

    URL_STRING_IN_DATA = "href"
    GO_TO_URL_ICON = ".goToUrlIcon"

    # Members Deck
    HEADER_MEMBER_DECK = "#MemberDeckHeader"
    HEADER_AND_CARET_MEMBER_DECK = "#MemberDeckHeaderAndCaret"
    BUTTON_MEMBER_CREATE = "#memberBtnCreate"
    BUTTON_MEMBER_INVITE_LINK = "#memberBtnInviteLink"
    INVITE_LINK_MODAL = "#inviteLinkModal"
    INVITE_LINK_MODAL_BODY = "#inviteLinkModalBody"
    INVITE_LINK_MODAL_TITLE = "#inviteLinkModalTitle"
    INVITE_LINK_MODAL_CLOSE = "#inviteLinkModal .btn-close"
    INVITE_LINK_MODAL_DIALOG = "#inviteLinkModal .modal-dialog"
    # Members title-row overflow (three-dot) menu; holds the filter and gear
    # when the row is narrow (container query in members.css).
    BUTTON_MEMBER_OVERFLOW = "#memberBtnOverflow"
    MEMBER_OVERFLOW_MENU = "#memberOverflowMenu"
    MEMBER_OVERFLOW_FILTER = "#memberOverflowFilter"
    MEMBER_OVERFLOW_SETTINGS = "#memberOverflowSettings"
    INVITE_LINK_TRY_AGAIN_BTN = "#inviteLinkTryAgainBtn"
    INVITE_LINK_CREATE_BTN = "#inviteLinkCreateBtn"
    INVITE_LINK_COPY_BTN = "#inviteLinkCopyBtn"
    INVITE_LINK_URL_INPUT = "#inviteLinkUrlInput"
    INVITE_LINK_EXPIRES_SELECT = "#inviteLinkExpiresSelect"
    INVITE_LINK_USES_SELECT = "#inviteLinkUsesSelect"
    INVITE_LINK_PREVIEW_SWITCH = "#inviteLinkPreviewSwitch"
    INVITE_LINK_PREVIEW_WINDOW_SELECT = "#inviteLinkPreviewWindowSelect"
    INVITE_LINK_PREVIEW_OWNER_HINT = "#inviteLinkPreviewOwnerHint"
    INVITE_LINK_PREVIEW_WINDOW_HINT = "#inviteLinkPreviewWindowHint"
    INVITE_LINK_PREVIEW_WARNING = "#inviteLinkPreviewWarning"
    INVITE_LINK_NEW_BTN = "#inviteLinkNewBtn"
    INVITE_LINK_REVOKE_BTN = "#inviteLinkRevokeBtn"
    INVITE_LINK_CONFIRM_GROUP = "#inviteLinkModal [role='group']"
    INVITE_LINK_CONFIRM_ACTION_BTN = "#inviteLinkConfirmActionBtn"
    INVITE_LINK_CONFIRM_CANCEL_BTN = "#inviteLinkConfirmCancelBtn"
    INVITE_LINK_INLINE_ERROR = "#inviteLinkInlineError"
    BUTTON_UTUB_LEAVE = "#memberSelfBtnDelete"
    BUTTON_MEMBER_DELETE = ".memberOtherBtnDelete"

    # Per-row kebab (overflow) menu — the owner's view of each non-owner member
    # row folds its actions (currently only "Remove member") into this menu.
    # Built in members.ts's createMemberBadge; open/close wiring in row-menu.ts.
    # The kebab is opacity:0 until row-hover on fine pointers and always-visible
    # on coarse pointers; opening it toggles `.open` + unsets `hidden` on the menu.
    MEMBER_ROW_KEBAB = ".memberRowKebab"
    MEMBER_ROW_MENU = ".memberRowMenu"
    MEMBER_ROW_MENU_REMOVE = ".memberRowMenuItem.danger"
    # The "Make/Revoke co-owner" role-toggle menu item. Targeted by its dedicated
    # class (NOT by text) because its label alternates between "Make co-owner" and
    # "Revoke co-owner" as the row's role is swapped (DD-8) — a text-based selector
    # would break precisely on the swap this test exercises.
    MEMBER_ROW_MENU_ROLE = ".memberRowMenuItemRole"

    # Per-row role icon rendered on every member deck row. Deck-scoped variants of
    # the generic CO_CREATOR_ICON/CREATOR_ICON/MEMBER_ICON above so a members-panel
    # assertion never matches a UTub-deck selector icon. Per-member assertions scope
    # these glyphs under a `.member[memberid=...]` prefix instead.
    MEMBER_ROW_ROLE_ICON = ".member .memberRole"
    MEMBER_ROW_CO_CREATOR_ICON = ".member svg.bi-diamond-half"

    # Dedicated Bootstrap ownership-transfer modal (#transferOwnerModal) with an
    # inline pick→confirm transition (transfer.ts + transfer-picker.ts). The PICK
    # view holds the filter input + a role=listbox of member options; the CONFIRM
    # view holds the warning text (starts .hidden, shown after Continue). One shared
    # footer: #transferOwnerCancel dismisses in BOTH views; #transferOwnerSubmit
    # advances pick→confirm (Continue) then commits the PATCH (relabeled per view).
    TRANSFER_OWNER_MODAL = "#transferOwnerModal"
    TRANSFER_OWNER_MODAL_TITLE = "#transferOwnerModalTitle"
    TRANSFER_OWNER_PICK_VIEW = "#transferOwnerPickView"
    TRANSFER_OWNER_CONFIRM_VIEW = "#transferOwnerConfirmView"
    TRANSFER_OWNER_SUBMIT = "#transferOwnerSubmit"
    TRANSFER_OWNER_CANCEL = "#transferOwnerCancel"
    TRANSFER_OWNER_FOOTER_MSG = "#transferOwnerFooterMsg"
    # Bootstrap's shared modal backdrop element (appended to <body> on show). Used
    # to assert the transfer modal inherently covers/blocks the deck behind it.
    MODAL_BACKDROP = ".modal-backdrop"
    # Pick-view listbox internals: each .transferPickerOption row carries a
    # `memberid` attribute (id="transferPickerOption-<id>") for id-scoped targeting.
    TRANSFER_PICKER_LISTBOX = ".transferPickerListbox"
    TRANSFER_PICKER_OPTION = ".transferPickerOption"
    TRANSFER_PICKER_FILTER_INPUT = ".transferPickerFilterInput"

    # Add-member combobox (built in TS by member-combobox.ts; mounted into
    # #createMemberWrap on open). The legacy single #memberCreate input,
    # #memberCancelBtnCreate, and #memberSubmitBtnCreate were removed in the
    # member-add-search feature — every element below is the combobox shell.
    CREATE_MEMBER_WRAP = "#createMemberWrap"
    MEMBER_COMBOBOX_WRAP = ".memberAddComboboxWrap"
    # The flex-row that holds staged chips + the input (flex-wrap:wrap on mobile).
    MEMBER_COMBOBOX = ".memberAddCombobox"
    MEMBER_COMBOBOX_INPUT = ".memberAddComboboxInput"
    MEMBER_COMBOBOX_LABEL = ".memberAddComboboxLabel"
    MEMBER_COMBOBOX_LISTBOX = ".memberAddListbox"
    MEMBER_COMBOBOX_OPTION = ".memberAddOption"
    MEMBER_COMBOBOX_OPTION_OUTSIDER = ".memberAddOptionOutsider"
    MEMBER_COMBOBOX_OPTION_LABEL = ".memberAddOptionLabel"
    MEMBER_COMBOBOX_OPTION_COUNT = ".memberAddOptionCount"
    MEMBER_COMBOBOX_OPTION_ROLE = ".memberAddOptionRole"
    MEMBER_COMBOBOX_LISTBOX_HINT = ".memberAddListboxHint"
    MEMBER_COMBOBOX_STAGED_CHIP = ".memberAddStagedChip"
    MEMBER_COMBOBOX_STAGED_CHIP_TEXT = ".memberAddStagedChipText"
    MEMBER_COMBOBOX_STAGED_CHIP_NEW = ".memberAddStagedChipNew"
    MEMBER_COMBOBOX_STAGED_CHIP_RING = ".memberAddStagedChipRing"
    MEMBER_COMBOBOX_STAGED_CHIP_STATUS = ".memberAddStagedChipStatus"
    MEMBER_COMBOBOX_STAGED_CHIP_FAILED = ".memberAddStagedChipFailed"
    MEMBER_COMBOBOX_STAGED_CHIP_REMOVE = ".memberAddStagedChipRemove"
    MEMBER_COMBOBOX_STAGED_CHIP_OUTSIDER = ".memberAddStagedChipOutsider"
    MEMBER_COMBOBOX_LOADING_RING = ".dual-loading-ring"
    MEMBER_COMBOBOX_SUBMIT = ".memberAddComboboxSubmitBtn"
    MEMBER_COMBOBOX_MESSAGE = ".memberAddComboboxMsg"
    MEMBER_COMBOBOX_CANCEL_BTN = "#memberBtnCreate:has(svg.bi-x-square-fill)"

    LIST_MEMBERS = "#listMembers"
    BADGES_MEMBERS = ".member"
    BADGE_OWNER = "#UTubOwner > .member"

    DISPLAY_MEMBER_WRAP = "#displayMemberWrap"
    MEMBER_SEARCH_INPUT = "#MemberNameSearch"
    MEMBER_SEARCH_WRAP = "#SearchMemberWrap"
    MEMBER_SEARCH_NO_RESULTS = "#MemberSearchNoResults"
    BUTTON_MEMBER_NAME_FILTER = "#memberNameFilterBtn"
    BUTTON_MEMBER_NAME_FILTER_CLOSE = "#memberNameFilterBtnClose"

    # Modal
    HOME_MODAL = "#confirmModal"
    HEADER_MODAL = "#confirmModalTitle"
    BODY_MODAL = "#confirmModalBody"
    BUTTON_MODAL_DISMISS = "#modalDismiss"
    BUTTON_MODAL_REDIRECT = "#modalRedirect"
    BUTTON_MODAL_SUBMIT = "#modalSubmit"
    BUTTON_X_CLOSE = ".btn-close"
    ACCESS_EXTERNAL_URL_MODAL = "#confirmModal.accessExternalURLModal"

    # Decks
    UTUB_DECK = ".deck#UTubDeck"
    MEMBER_DECK = ".deck#MemberDeck"
    TAG_DECK = ".deck#TagDeck"
    URL_DECK = ".deck#URLDeck"
    TAG_DECK_FILTER_PILL = "#TagDeckFilterPill"
    TAG_DECK_COLLAPSED_FILTER_ANNOUNCEMENT = "#TagDeckCollapsedFilterAnnouncement"

    # Panels
    MAIN_PANEL = "main#mainPanel"
    LEFT_PANEL = ".panel#leftPanel"

    # Toggles
    LHS_TOGGLE_SEAM_BTN = "#lhsToggleSeam"
    LHS_TOGGLE_HEADER_BTN = "#lhsToggleHeader"


class SplashPageLocators(GenericPageLocator):
    """A collector class for splash page locators"""

    # Options
    SPLASH_NAVBAR = "#NavbarDropdownsSplash"
    BUTTON_REGISTER = ".btn.to-register"
    BUTTON_LOGIN = ".btn.to-login"

    # Navbar
    NAVBAR_REGISTER = ".nav-bar-inner-item > .to-register"
    NAVBAR_LOGIN = ".nav-bar-inner-item > .to-login"

    # Per-form modal locators
    LOGIN_MODAL = "#LoginModal"
    REGISTER_MODAL = "#RegisterModal"
    REGISTER_CONFIRMATION_MODAL = "#RegisterConfirmationModal"
    FORGOT_PASSWORD_MODAL = "#ForgotPasswordModal"

    # Change-email confirm-outcome banner (Phase 3, DD-11). Rendered near the
    # hero on splash.html when the `email_change_status` query param maps to a
    # banner. Mirrors the settings LINK_STATUS_BANNER id-selector pattern; the
    # identical id is also added to HomePageLocators for the DD-9 HOME render.
    EMAIL_CHANGE_STATUS_BANNER = "#EmailChangeStatusBanner"

    # Keep SPLASH_MODAL for the reset password flow only. It uses a single generic
    # #SplashModal shell that is populated with different form content at runtime
    # (via URL dispatch), unlike the other modals (e.g. ForgotPasswordModal,
    # ConfirmEmailModal) which are pre-rendered with their own specific IDs and
    # can be targeted directly. SPLASH_MODAL_ALERT is intentionally unscoped (not
    # nested under SPLASH_MODAL) so it matches the alert in any splash modal.
    SPLASH_MODAL = "#SplashModal"

    # Unscoped common selectors (use for reset password / single-modal pages)
    INPUT_USERNAME = "#username"
    INPUT_PASSWORD = "#password"
    INPUT_EMAIL = "#email"
    INPUT_EMAIL_CONFIRM = "#confirmEmail"
    INPUT_PASSWORD_CONFIRM = "#confirmPassword"
    BUTTON_SUBMIT = "#submit"

    # Login modal scoped selectors
    LOGIN_INPUT_USERNAME = f"{LOGIN_MODAL} #username"
    LOGIN_INPUT_PASSWORD = f"{LOGIN_MODAL} #password"
    LOGIN_BUTTON_SUBMIT = f"{LOGIN_MODAL} #submit"
    LOGIN_INVALID_FEEDBACK = f"{LOGIN_MODAL} .invalid-feedback"
    LOGIN_BUTTON_GOOGLE_OAUTH = f"{LOGIN_MODAL} #GoogleOAuthLogin"
    LOGIN_BUTTON_GITHUB_OAUTH = f"{LOGIN_MODAL} #GitHubOAuthLogin"

    # Register modal scoped selectors
    REGISTER_INPUT_USERNAME = f"{REGISTER_MODAL} #username"
    REGISTER_INPUT_PASSWORD = f"{REGISTER_MODAL} #password"
    REGISTER_INPUT_EMAIL = f"{REGISTER_MODAL} #email"
    REGISTER_INPUT_EMAIL_CONFIRM = f"{REGISTER_MODAL} #confirmEmail"
    REGISTER_INPUT_PASSWORD_CONFIRM = f"{REGISTER_MODAL} #confirmPassword"
    REGISTER_BUTTON_SUBMIT = f"{REGISTER_MODAL} #submit"
    REGISTER_INVALID_FEEDBACK = f"{REGISTER_MODAL} .invalid-feedback"
    REGISTER_BTN_CLOSE = f"{REGISTER_MODAL} .btn-close"
    REGISTER_BUTTON_GOOGLE_OAUTH = f"{REGISTER_MODAL} #GoogleOAuthRegister"
    REGISTER_BUTTON_GITHUB_OAUTH = f"{REGISTER_MODAL} #GitHubOAuthRegister"

    # Forgot password modal scoped selectors
    FORGOT_PASSWORD_INPUT_EMAIL = f"{FORGOT_PASSWORD_MODAL} #email"
    FORGOT_PASSWORD_BUTTON_SUBMIT = f"{FORGOT_PASSWORD_MODAL} #submit"
    FORGOT_PASSWORD_INVALID_FEEDBACK = f"{FORGOT_PASSWORD_MODAL} .invalid-feedback"
    FORGOT_PASSWORD_BTN_CLOSE = f"{FORGOT_PASSWORD_MODAL} .btn-close"

    # Reset password (uses #SplashModal — only modal on page, no scoping needed)
    RESET_PASSWORD_BUTTON_SUBMIT = f"{SPLASH_MODAL} #submit"
    RESET_PASSWORD_INVALID_FEEDBACK = f"{SPLASH_MODAL} .invalid-feedback"
    # Set by initResetPasswordForm after the submit handler is bound; tests
    # wait on this so they never race the JS bundle finishing initialization.
    RESET_PASSWORD_FORM_READY = f"{SPLASH_MODAL} form[data-form-ready='true']"

    # Register
    BUTTON_LOGIN_FROM_REGISTER = "#ToLoginFromRegister"

    # Post-register confirmation modal
    REGISTER_CONFIRMATION_MODAL_ALERT = (
        f"{REGISTER_CONFIRMATION_MODAL} #SplashModalAlertBanner"
    )
    RESEND_REGISTRATION_EMAIL_LINK = "#ResendRegistrationEmail"
    BACK_TO_LOGIN_FROM_CONFIRMATION = "#BackToLoginFromConfirmation"
    HEADER_REGISTER_CONFIRMATION = "#RegisterConfirmationModalLabel"

    # "Confirm your email" modal (shown after a login on an unconfirmed account)
    CONFIRM_EMAIL_MODAL = "#ConfirmEmailModal"
    CONFIRM_EMAIL_MODAL_ALERT = f"{CONFIRM_EMAIL_MODAL} #SplashModalAlertBanner"
    HEADER_CONFIRM_EMAIL = "#ConfirmEmailModalLabel"
    RESEND_CONFIRMATION_EMAIL_BUTTON = "#ResendConfirmationEmail"
    BACK_TO_LOGIN_FROM_CONFIRM_EMAIL = "#BackToLoginFromConfirmEmail"

    # Login
    BUTTON_REGISTER_FROM_LOGIN = "#ToRegisterFromLogin"

    BUTTON_LOGIN_FROM_FORGOT_PASSWORD = "#ToLoginFromForgotPassword"

    # Alert banner (scoped to visible modal via compound selector)
    LOGIN_MODAL_ALERT = f"{LOGIN_MODAL} #SplashModalAlertBanner"
    REGISTER_MODAL_ALERT = f"{REGISTER_MODAL} #SplashModalAlertBanner"
    FORGOT_PASSWORD_MODAL_ALERT = f"{FORGOT_PASSWORD_MODAL} #SplashModalAlertBanner"
    SPLASH_MODAL_ALERT = "#SplashModalAlertBanner"

    # Collision confirm-link page (components/splash/oauth_confirm_link.html)
    CONFIRM_LINK_PROMPT = "#SplashModal #ConfirmLinkPrompt"
    CONFIRM_LINK_INPUT_PASSWORD = "#SplashModal #password"
    CONFIRM_LINK_BUTTON_SUBMIT = "#SplashModal #submit"
    # Password-less (OAuth-only) branch: "Continue with <provider>" anchors,
    # one per provider already linked to the colliding local account.
    CONFIRM_LINK_CONTINUE_WITH_GOOGLE = "#SplashModal #ConfirmLinkContinueWithGoogle"
    CONFIRM_LINK_CONTINUE_WITH_GITHUB = "#SplashModal #ConfirmLinkContinueWithGitHub"

    BUTTON_X_MODAL_DISMISS = ".close-register-login-modal"
    BUTTON_FORGOT_PASSWORD_MODAL = ".to-forgot-password"

    # Modal-scoped dismiss buttons
    LOGIN_BTN_CLOSE = f"{LOGIN_MODAL} .btn-close"
    LOGIN_X_MODAL_DISMISS = f"{LOGIN_MODAL} .close-register-login-modal"
    REGISTER_X_MODAL_DISMISS = f"{REGISTER_MODAL} .close-register-login-modal"

    # Anonymous-splash readiness signal. splashModals.html (and so #splashConfig)
    # is included by the layout only for unauthenticated visitors, so its
    # presence is a deterministic positive signal that the page is the anonymous
    # splash, used in place of a stale-element race.
    SPLASH_CONFIG_ANONYMOUS = "#splashConfig"

    # Hero section
    WELCOME_TEXT = "#splash-major-text"
    SPLASH_HERO = "#splashHero"
    SPLASH_TAGLINE = "#splash-mini-text"

    # Feature tiles
    SPLASH_FEATURES = "#splashFeatures"
    SPLASH_FEATURES_HEADING = "#splashFeaturesHeading"
    SPLASH_FEATURE_TILES = ".splash-feature-tile"

    # Product preview mock
    SPLASH_PRODUCT_PREVIEW = "#splashProductPreview"
    SPLASH_PRODUCT_MOCK = ".splash-product-mock"
    SPLASH_MOCK_UTUB_ROWS = ".mock-utub-row"
    SPLASH_MOCK_UTUB_SELECTED = ".mock-utub-row--selected"
    SPLASH_MOCK_URL_ROWS = ".mock-url-row"
    SPLASH_MOCK_URL_SELECTED = ".mock-url-row--selected"
    SPLASH_MOCK_TAGS = ".mock-tag"
    SPLASH_MOCK_ACTIONS = ".mock-action"
    SPLASH_MOCK_UTUBS_DECK = ".mock-deck--utubs"
    SPLASH_MOCK_URLS_DECK = ".mock-deck--urls"

    # Reset Password
    INPUT_NEW_PASSWORD = "#newPassword"
    INPUT_CONFIRM_NEW_PASSWORD = "#confirmNewPassword"


class ShortLinkPageLocators(GenericPageLocator):
    """A collector class for the public share-link confirmation page (``/s/<code>``)"""

    MAIN = "#ShortLinkMain"
    PANEL = f"{MAIN} .short-link-panel"
    HEADING = f"{MAIN} .short-link-heading"
    FULL_URL = f"{MAIN} .short-link-full-url"
    BUTTON_CONTINUE = f"{MAIN} a.splash-button"
    LINK_GO_TO_APP = f"{MAIN} a.short-link-secondary"
    DEAD_LINK_HEADING = "#shortLinkGoneHeading"
    VALID_LINK_HEADING = "#shortLinkHeading"


class SharePageLocators(GenericPageLocator):
    """A collector class for the standalone share screen (``/share/add``)"""

    MAIN = "#ShareMain"
    HEADING = "#ShareHeading"
    LINK_CARD = "#ShareLinkCard"
    LINK_URL = "#ShareLinkUrl"
    NO_LINK_CARD = "#ShareNoLinkCard"
    NO_UTUBS_CARD = "#ShareNoUtubsCard"
    ALL_LOCKED_CARD = "#ShareAllLockedCard"
    OPEN_APP = "#ShareOpenApp"
    PICKER = "#SharePicker"
    SEARCH = "#ShareSearch"
    UTUB_LIST = "#ShareUtubList"
    UTUBS_DATA = "#share-utubs-data"
    FORM = "#ShareForm"
    TITLE_INPUT = "#ShareTitle"
    TAGS_INPUT = "#ShareTags"
    SAVE = "#ShareSave"
    FORM_NOTE = "#ShareFormNote"
    LIVE_REGION = "#ShareLiveRegion"
    EXPIRED = "#ShareExpired"
    EXPIRED_HEADING = "#ShareExpiredHeading"
    EXPIRED_LOGIN = "#ShareExpiredLogin"
    UTUB_ROW = "#ShareUtubList [role='radio']"
    SAVED = "#ShareSaved"
    DONE = "#ShareDone"
    OPEN = "#ShareOpen"
    CLOSE_HINT = "#ShareCloseHint"
    SHOW_MORE = "#ShareShowMore"
    NO_MATCHES = "#ShareNoMatches"


class InvitePageLocators(GenericPageLocator):
    """A collector class for the public UTub invite page (``/invite/<token>``)"""

    MAIN = "#InviteMain"
    PANEL = f"{MAIN} .short-link-panel"
    HEADING = "#inviteHeading"
    DESCRIPTION = f"{MAIN} .invite-description"
    MESSAGE = f"{MAIN} .invite-message"
    JOIN_FORM = "#inviteJoinForm"
    BUTTON_JOIN = "#inviteJoinBtn"
    JOIN_STATUS = "#inviteJoinStatus"
    CTA_ROW = f"{MAIN} .short-link-cta-row"
    LINK_NOT_NOW = f"{MAIN} a.short-link-secondary[href='/home']"
    LINK_LOG_IN = f"{MAIN} a.short-link-secondary"
    LINK_CREATE_ACCOUNT = f"{MAIN} a.splash-button"
    LINK_GO_TO_APP = f"{MAIN} a.splash-button[href='/']"
    ANY_ROOT_LINK = "a[href='/']"

    # State 3: read-only preview
    PREVIEW_SKIP_LINK = "a#invitePreviewSkip"
    PREVIEW_BADGE = "#invitePreviewBadge"
    PREVIEW_BADGE_TIME = "#invitePreviewBadge time"
    PREVIEW_LIST = "#invitePreviewList"
    PREVIEW_CARD = "#invitePreviewList .invite-preview-card"
    PREVIEW_URL_ANCHOR = "a.invite-preview-url"
    PREVIEW_URL_SPAN = "span.invite-preview-url"
    PREVIEW_BAR = "#invitePreviewBar"
    PREVIEW_BAR_TEXT = "#invitePreviewBar .invite-preview-bar-text"
    PREVIEW_BAR_ACTIONS = "#invitePreviewBar .invite-preview-bar-actions"
    PREVIEW_BAR_CREATE_ACCOUNT = "#invitePreviewCreateAccount"
    PREVIEW_BAR_LOG_IN = "#invitePreviewLogIn"


class ModalLocators:
    """A collector class for general modal locators"""

    ELEMENT_MODAL = ".modal"
    BUTTON_MODAL_DISMISS = ".btn-close"
    BUTTON_X_MODAL_DISMISS = ".btn-close"


class MetricsDashboardLocators(GenericPageLocator):
    """A collector class for admin metrics dashboard locators.

    Selectors mirror the IDs defined in
    `backend/templates/pages/admin_metrics.html` and the included
    `backend/templates/components/admin/metrics_panel.html` partial.
    """

    # Root containers
    DASHBOARD_ROOT = "#MetricsDashboard"
    DASHBOARD_TITLE = "#MetricsDashboardTitle"

    # Last-flush badge + refresh button
    LAST_FLUSH_BADGE = "#MetricsLastFlush"
    REFRESH_NOW_BUTTON = "#MetricsRefreshNowBtn"
    REFRESH_PAUSED_HINT = "#MetricsRefreshPausedHint"
    ERROR_BANNER = "#MetricsErrorBanner"

    # Window selector buttons
    WINDOW_DAY_BUTTON = "#MetricsWindowDay"
    WINDOW_WEEK_BUTTON = "#MetricsWindowWeek"
    WINDOW_MONTH_BUTTON = "#MetricsWindowMonth"
    WINDOW_YEAR_BUTTON = "#MetricsWindowYear"

    # Tab buttons
    TAB_API_BUTTON = "#MetricsTabApi"
    TAB_UI_BUTTON = "#MetricsTabUi"
    TAB_DOMAIN_BUTTON = "#MetricsTabDomain"
    TAB_PIPELINE_HEALTH_BUTTON = "#MetricsTabPipelineHealth"
    TAB_FLOWS_BUTTON = "#MetricsTabFlows"
    TAB_GAUGES_BUTTON = "#MetricsTabGauges"
    TAB_LATENCY_BUTTON = "#MetricsTabLatency"

    # Per-section table IDs
    TOP_TABLE_API = "#MetricsTopTableApi"
    TOP_TABLE_UI = "#MetricsTopTableUi"
    TOP_TABLE_DOMAIN = "#MetricsTopTableDomain"

    # Per-section chart IDs
    CHART_API = "#MetricsChartApi"
    CHART_UI = "#MetricsChartUi"
    CHART_DOMAIN = "#MetricsChartDomain"

    # Global summary section (single 4-card grid at top of page)
    SUMMARY_SECTION = "#MetricsSummary"
    SUMMARY_GRID = "#MetricsSummaryGrid"
    SUMMARY_CARDS = "#MetricsSummaryGrid .summary-card"

    # Per-section top-events filter controls (resource dropdown + substring input)
    TOP_RESOURCE_FILTER_API = "#MetricsTopResourceFilter-api"
    TOP_RESOURCE_FILTER_UI = "#MetricsTopResourceFilter-ui"
    TOP_RESOURCE_FILTER_DOMAIN = "#MetricsTopResourceFilter-domain"
    TOP_DEVICE_FILTER_API = "#MetricsTopDeviceFilter-api"
    TOP_DEVICE_FILTER_UI = "#MetricsTopDeviceFilter-ui"
    TOP_DEVICE_FILTER_DOMAIN = "#MetricsTopDeviceFilter-domain"
    TOP_SUBSTRING_FILTER_API = "#MetricsTopSubstringFilter-api"
    TOP_SUBSTRING_FILTER_UI = "#MetricsTopSubstringFilter-ui"
    TOP_SUBSTRING_FILTER_DOMAIN = "#MetricsTopSubstringFilter-domain"

    # Pipeline Health card (always-visible standalone section above the tablist).
    PIPELINE_HEALTH_CARD = "#MetricsPipelineHealth"
    PIPELINE_HEALTH_CHART = "#MetricsPipelineHealthChart"
    PIPELINE_HEALTH_LEGEND = "#MetricsPipelineHealthLegend"
    PIPELINE_HEALTH_LEGEND_SWATCH_FETCH_DESKTOP = (
        "#MetricsPipelineHealthLegend .swatch--fetch-desktop"
    )
    PIPELINE_HEALTH_LEGEND_SWATCH_FETCH_MOBILE = (
        "#MetricsPipelineHealthLegend .swatch--fetch-mobile"
    )
    PIPELINE_HEALTH_LEGEND_SWATCH_BEACON_DESKTOP = (
        "#MetricsPipelineHealthLegend .swatch--beacon-desktop"
    )
    PIPELINE_HEALTH_LEGEND_SWATCH_BEACON_MOBILE = (
        "#MetricsPipelineHealthLegend .swatch--beacon-mobile"
    )
    PIPELINE_HEALTH_BAR_FETCH_DESKTOP = (
        "#MetricsPipelineHealthChart .MetricsPipelineHealthBar--fetch-desktop"
    )
    PIPELINE_HEALTH_BAR_FETCH_MOBILE = (
        "#MetricsPipelineHealthChart .MetricsPipelineHealthBar--fetch-mobile"
    )
    PIPELINE_HEALTH_BAR_BEACON_DESKTOP = (
        "#MetricsPipelineHealthChart .MetricsPipelineHealthBar--beacon-desktop"
    )
    PIPELINE_HEALTH_BAR_BEACON_MOBILE = (
        "#MetricsPipelineHealthChart .MetricsPipelineHealthBar--beacon-mobile"
    )
    PIPELINE_HEALTH_LEGEND_SWATCH_SUPPRESSED = (
        "#MetricsPipelineHealthLegend .swatch--suppressed"
    )
    PIPELINE_HEALTH_LEGEND_ITEMS = "#MetricsPipelineHealthLegend li"
    PIPELINE_HEALTH_BAR_SUPPRESSED = (
        "#MetricsPipelineHealthChart .MetricsPipelineHealthBar--suppressed"
    )
    PIPELINE_HEALTH_X_LABELS = "#MetricsPipelineHealthChart .MetricsAxisLabelX"
    PIPELINE_HEALTH_X_LABEL_SUPPRESSED = (
        "#MetricsPipelineHealthChart .MetricsAxisLabelX.is-suppressed"
    )
    PIPELINE_HEALTH_EMPTY_STATE = "#MetricsPipelineHealthChart .MetricsEmptyState"

    # Flows tab (conversion funnels)
    FLOWS_PANEL = "#MetricsPanelFlows"
    FLOWS_GRID = "#MetricsFlowGrid"
    FLOWS_CARD = "#MetricsFlowGrid .flow-card"
    FLOWS_FUNNEL_STEP = "#MetricsFlowGrid .flow-card .funnel-step"
    FLOWS_CAUSE_PILL = "#MetricsFlowGrid .flow-card .cause-pill"
    FLOWS_CARD_EMPTY = "#MetricsFlowGrid .flow-card .flow-card-empty"
    FLOWS_FUNNEL_STEP_SUPPRESSED = (
        "#MetricsFlowGrid .flow-card .funnel-step.is-suppressed"
    )
    FLOWS_FUNNEL_STEP_SUPPRESSED_COUNT = (
        "#MetricsFlowGrid .flow-card .funnel-step.is-suppressed .step-count"
    )
    FLOWS_CAUSE_PILL_SUPPRESSED = (
        "#MetricsFlowGrid .flow-card .cause-pill.is-suppressed"
    )
    FLOWS_PANEL_ANNOUNCEMENT = "#MetricsPanelFlowsAnnouncement"
    FLOWS_TOOLBAR = "#MetricsPanelFlows .flows-toolbar"
    FLOWS_HEADING = "#MetricsFlowsHeading"
    FLOWS_COUNT = "#MetricsFlowsCount"
    FLOWS_HINT = "#MetricsFlowsHint"
    FLOWS_NOTICE = "#MetricsFlowsNotice"
    FLOWS_ACTION_ANNOUNCEMENT = "#MetricsFlowsActionAnnouncement"
    FLOWS_LIST_ERROR = "#MetricsFlowGrid .flows-list-error"
    FLOWS_CARD_INVALID = "#MetricsFlowGrid .flow-card[data-flow-state=invalid]"
    FLOWS_CARD_LOADING = "#MetricsFlowGrid .flow-card[data-flow-state=loading]"
    FLOWS_CARD_CUSTOM_BADGE = "#MetricsFlowGrid .flow-card .flow-badge.custom"
    FLOWS_DELETE_BUTTON = "#MetricsFlowGrid .flow-card .flow-delete-btn"
    FLOWS_EDIT_BUTTON = "#MetricsFlowGrid .flow-card .flow-edit-btn"
    FLOWS_NEW_BUTTON = "#MetricsFlowNewBtn"
    FLOWS_CONFIRM_GROUP = "#MetricsFlowGrid .flow-card [data-flow-confirm]"
    FLOWS_CONFIRM_BUTTON = "#MetricsFlowGrid .flow-card .flow-confirm-btn"
    FLOWS_CANCEL_BUTTON = "#MetricsFlowGrid .flow-card .flow-cancel-btn"
    FLOWS_ATTENTION = "#MetricsFlowGrid .flow-card .flow-attention"
    FLOWS_RETRY_BUTTON = "#MetricsFlowGrid .flow-card .flow-retry-btn"

    # Flow builder form (swaps in for the toolbar and grid inside the Flows panel)
    FLOW_BUILDER = "#MetricsFlowBuilderMount"
    FLOW_BUILDER_HEADING = "#MetricsFlowBuilderMount .flow-builder-heading"
    FLOW_BUILDER_SUMMARY = "#MetricsFlowBuilderMount .flow-builder-summary"
    FLOW_BUILDER_FORM = "#MetricsFlowBuilderMount form.flow-builder-form"
    FLOW_BUILDER_NAME_INPUT = "#MetricsFlowBuilderMount input[data-field=display_name]"
    FLOW_BUILDER_STEP = "#MetricsFlowBuilderMount .flow-builder-step"
    FLOW_BUILDER_ADD_BUTTON = "#MetricsFlowBuilderMount button[data-action=add]"
    # The step-level reason only: nested filter rows carry their own `.flow-builder-reason`.
    FLOW_BUILDER_ADD_REASON = (
        "#MetricsFlowBuilderMount .flow-builder-add ~ .flow-builder-reason"
    )
    FLOW_BUILDER_SAVE_BUTTON = (
        "#MetricsFlowBuilderMount .flow-builder-actions button[type=submit]"
    )
    FLOW_BUILDER_CANCEL_BUTTON = "#MetricsFlowBuilderMount button[data-action=cancel]"
    FLOW_BUILDER_DELETE_BUTTON = "#MetricsFlowBuilderMount button[data-action=delete]"
    FLOW_BUILDER_FORM_ERRORS = "#MetricsFlowBuilderMount .flow-builder-form-errors"
    FLOW_BUILDER_CATALOG_STATUS = "#MetricsFlowBuilderMount .flow-builder-status-text"
    FLOW_BUILDER_CATALOG_RETRY = (
        "#MetricsFlowBuilderMount .flow-builder-catalog .flow-builder-btn"
    )
    FLOW_BUILDER_CONFIRM = "#MetricsFlowBuilderMount .flow-builder-confirm"
    FLOW_BUILDER_CONFIRM_BUTTON = (
        "#MetricsFlowBuilderMount .flow-builder-confirm [data-confirm=confirm]"
    )
    FLOW_BUILDER_CONFIRM_SAFE_BUTTON = (
        "#MetricsFlowBuilderMount .flow-builder-confirm [data-confirm=safe]"
    )
    FLOW_BUILDER_CONFIRM_TITLE = "#MetricsFlowBuilderMount .flow-builder-confirm h4"
    FLOW_BUILDER_CONFIRM_BODY = "#MetricsFlowBuilderMount .flow-builder-confirm p"
    FLOW_BUILDER_SUMMARY_TITLE = "#MetricsFlowBuilderMount .flow-builder-summary-title"
    FLOW_BUILDER_SUMMARY_LINK = "#MetricsFlowBuilderMount .flow-builder-link"
    FLOW_BUILDER_NAME_ERROR = (
        "#MetricsFlowBuilderMount .flow-builder-field:has("
        "input[data-field=display_name]) > p.flow-builder-error"
    )
    # Nested filter and breakdown rows inside a step (scope with the step locator)
    FLOW_BUILDER_FILTER_ROW = (
        ".flow-builder-extras > .flow-builder-filters > .flow-builder-filter"
    )
    FLOW_BUILDER_BREAKDOWN = ".flow-builder-breakdown"
    # Relative to a `.flow-builder-breakdown` locator.
    FLOW_BUILDER_BREAKDOWN_FILTER_ROW = ".flow-builder-filters > .flow-builder-filter"
    FLOW_BUILDER_ADD_FILTER_BUTTON = "button[data-action=add-filter]"
    FLOW_BUILDER_ADD_BREAKDOWN_BUTTON = "button[data-action=add-breakdown]"
    FLOW_BUILDER_REMOVE_BREAKDOWN_BUTTON = "button[data-action=remove-breakdown]"
    FLOW_BUILDER_ADD_BREAKDOWN_FILTER_BUTTON = (
        "button[data-action=add-breakdown-filter]"
    )
    FLOW_BUILDER_REMOVE_FILTER_BUTTON = "button[data-action=remove-filter]"
    FLOW_BUILDER_REMOVE_BREAKDOWN_FILTER_BUTTON = (
        "button[data-action=remove-breakdown-filter]"
    )
    FLOW_BUILDER_FILTER_DIM = "[data-field=filter_dim]"
    FLOW_BUILDER_FILTER_VALUE = "[data-field=filter_value]"
    FLOW_BUILDER_BREAKDOWN_EVENT = "[data-field=breakdown_event_name]"
    FLOW_BUILDER_BREAKDOWN_GROUP_BY = "[data-field=breakdown_group_by]"
    FLOW_BUILDER_BREAKDOWN_FILTER_DIM = "[data-field=breakdown_filter_dim]"
    FLOW_BUILDER_BREAKDOWN_FILTER_VALUE = "[data-field=breakdown_filter_value]"
    FLOW_BUILDER_HINT = ".flow-builder-hint"
    FLOW_BUILDER_ERROR = ".flow-builder-error"
    FLOW_PREVIEW_REGION = ".flow-builder-preview"
    FLOW_PREVIEW_TITLE = ".flow-builder-preview .flow-builder-preview-title"
    FLOW_PREVIEW_BODY = ".flow-builder-preview .flow-builder-preview-body"
    FLOW_PREVIEW_PLACEHOLDER = ".flow-builder-preview .flow-builder-preview-placeholder"
    FLOW_PREVIEW_CARD = ".flow-builder-preview .flow-card"
    FLOW_PREVIEW_CARD_EMPTY = ".flow-builder-preview .flow-card .flow-card-empty"
    FLOW_PREVIEW_STEP_COUNT = ".flow-builder-preview .flow-card .step-count"
    FLOW_PREVIEW_ERROR = ".flow-builder-preview .flow-builder-preview-error"
    FLOW_PREVIEW_RETRY = ".flow-builder-preview .flow-builder-preview-error button"
    FLOW_PREVIEW_STATUS = ".flow-builder-preview .flow-builder-preview-status"
    FLOW_PREVIEW_LIVE_REGION = ".flow-builder-preview [aria-live=polite]"
    FLOWS_NEW_REASON = "#MetricsFlowNewReason"
    REFRESH_SPINNER = "#MetricsRefreshNowBtn .spinner"
    REFRESH_ICON = "#MetricsRefreshNowBtn .refresh-icon"

    # Gauges tab (2-column table; click a row to show that gauge's trend chart)
    GAUGES_PANEL = "#MetricsPanelGauges"
    GAUGES_GRID = "#MetricsGaugeGrid"
    GAUGES_TABLE = "#MetricsGaugeGrid .gauge-table"
    GAUGES_ROW = "#MetricsGaugeGrid .gauge-row"
    GAUGES_ROW_SUPPRESSED = "#MetricsGaugeGrid .gauge-row--suppressed"
    GAUGES_ROW_SELECTED = "#MetricsGaugeGrid .gauge-row--selected"
    GAUGES_DETAIL = "#MetricsGaugeGrid .gauge-detail"
    GAUGES_DETAIL_PROMPT = "#MetricsGaugeGrid .gauge-detail-prompt"
    GAUGES_DETAIL_CHART = "#MetricsGaugeGrid .gauge-detail svg.gauge-chart"
    GAUGES_PANEL_EMPTY_STATE = "#MetricsGaugeGrid .MetricsEmptyState"

    # Backend Performance / Latency tab (per-endpoint percentile table; click a
    # row to show that endpoint's multi-series latency-over-time chart).
    LATENCY_PANEL = "#MetricsPanelLatency"
    LATENCY_TABLE = "#MetricsLatencyTable"
    LATENCY_ROW = "#MetricsLatencyTable tbody tr.latency-row"
    LATENCY_ROW_SELECTED = "#MetricsLatencyTable tbody tr.latency-row--selected"
    LATENCY_EMPTY_ROW = "#MetricsLatencyTable tbody tr.MetricsLatencyEmptyRow"
    LATENCY_DETAIL_CONTAINER = "#MetricsLatencyChartContainer"
    LATENCY_DETAIL_PROMPT = "#MetricsLatencyChartContainer .latency-detail-prompt"
    LATENCY_DETAIL_CHART = "#MetricsLatencyChartContainer svg.latency-chart"
    LATENCY_DETAIL_CHART_LINE = (
        "#MetricsLatencyChartContainer svg.latency-chart polyline"
    )
    LATENCY_DETAIL_CHART_EMPTY_STATE = (
        "#MetricsLatencyChartContainer svg.latency-chart .MetricsEmptyState"
    )
    LATENCY_APPROXIMATE_NOTE = "#MetricsLatencyGrid .latency-approximate-note"
    LATENCY_DAILY_RESOLUTION_NOTE = "#MetricsLatencyGrid .latency-daily-note"


class AdminPortalLocators(GenericPageLocator):
    """A collector class for admin portal landing page locators.

    Selectors mirror the IDs defined in
    `backend/templates/admin_portal/index.html` and
    `backend/templates/admin_portal/_nav.html`.
    """

    # Page-level containers
    PORTAL_TITLE = "#AdminPortalTitle"
    PORTAL_SUBTITLE = "#AdminPortalSubtitle"
    QUICK_LINKS = "#AdminQuickLinks"

    # Navigation shell
    NAV = "#AdminNav"
    NAV_LINKS = "#AdminNav a"
    NAV_DASHBOARD = "#AdminNavDashboard"
    NAV_HEALTH = "#AdminNavHealth"
    NAV_SYSTEM_OPS = "#AdminNavSystemOps"
    NAV_WEBHOOKS = "#AdminNavWebhooks"
    NAV_WEBHOOKS_BADGE = "#AdminNavWebhooksBadge"
    NAV_DB_BROWSER = "#AdminNavDbBrowser"
    NAV_USER_ACTIONS = "#AdminNavUsers"
    NAV_UTUB_ACTIONS = "#AdminNavUtubActions"
    NAV_AUDIT_LOG = "#AdminNavAuditLog"
    NAV_METRICS = "#AdminNavMetrics"

    # Webhooks page. Per-card selectors are templates: format with
    # ``name=<destination name>`` (e.g. ``APL.WEBHOOK_CARD.format(name=CONTACT)``).
    WEBHOOKS_ROOT = "#AdminWebhooks"
    WEBHOOKS_BANNER = "#AdminWebhooksBanner"
    WEBHOOKS_BANNER_RETRY = "#AdminWebhooksBannerRetry"
    WEBHOOK_CARD = "#AdminWebhookCard-{name}"
    WEBHOOK_CHIP = "#AdminWebhookCard-{name} .admin-webhook-chip"
    WEBHOOK_LOCKED_BADGE = "#AdminWebhookCard-{name} .admin-locked-badge"
    WEBHOOK_NOTE = "#AdminWebhookCard-{name} .admin-webhook-note"
    WEBHOOK_HAS_URL = "#AdminWebhookCard-{name} .admin-webhook-has-url"
    WEBHOOK_FORM = "#AdminWebhookForm-{name}"
    WEBHOOK_URL_LABEL = "#AdminWebhookUrlLabel-{name}"
    WEBHOOK_URL_INPUT = "#AdminWebhookUrl-{name}"
    WEBHOOK_SAVE = "#AdminWebhookSave-{name}"
    WEBHOOK_TEST = "#AdminWebhookTest-{name}"
    WEBHOOK_TRY_AGAIN = "#AdminWebhookTryAgain-{name}"
    WEBHOOK_HINT = "#AdminWebhookHint-{name}"
    WEBHOOK_RESULT = "#AdminWebhookResult-{name}"
    WEBHOOK_STALE = "#AdminWebhookStale-{name}"
    WEBHOOK_RELOAD = "#AdminWebhookReload-{name}"
    WEBHOOK_REPLACE_ANYWAY = "#AdminWebhookReplaceAnyway-{name}"

    # Health dashboard page
    HEALTH_TITLE = "#AdminHealthTitle"
    HEALTH_SNAPSHOT_REGION = "#AdminHealthSnapshot"
    HEALTH_GRID = "#AdminHealthGrid"
    HEALTH_DATABASE_CARD = "#AdminHealthDatabase"
    HEALTH_DB_CONNECTIONS = "#AdminHealthDbConnections"
    HEALTH_FLUSH_LAG = "#AdminHealthFlushLag"
    HEALTH_SLOWEST_ENDPOINT = "#AdminHealthSlowestEndpoint"
    HEALTH_ERROR_RATE = "#AdminHealthErrorRate"
    HEALTH_BUSIEST_ENDPOINT = "#AdminHealthBusiestEndpoint"
    HEALTH_SYSTEM_RESOURCES = "#AdminHealthSystemResources"
    HEALTH_CPU_LOAD = "#AdminHealthCpuLoad"
    HEALTH_MEMORY = "#AdminHealthMemory"
    HEALTH_CAPTURED_AT = "#AdminHealthCapturedAt"

    # Ops actions (health page) + shared admin-action modal elements
    OPS_SECTION = "#AdminOpsSection"
    OPS_VERIFY_TABLES_BTN = "#AdminOpsVerifyTablesBtn"
    OPS_METRICS_FLUSH_BTN = "#AdminOpsMetricsFlushBtn"
    OPS_BACKUP_TRIGGER_BTN = "#AdminOpsBackupTriggerBtn"
    OPS_TRASH_PURGE_BTN = "#AdminOpsTrashPurgeBtn"
    OPS_CARD_DESC = ".admin-ops-card-desc"
    HEALTH_BACKUP_CARD = "#AdminHealthBackup"
    # Non-reloading actions render their result inline, immediately after the
    # triggering button (button-scoped via the adjacent-sibling combinator).
    ACTION_INLINE_RESULT = ".admin-action-inline-result"
    OPS_VERIFY_TABLES_RESULT = "#AdminOpsVerifyTablesBtn + .admin-action-inline-result"
    ACTION_CONFIRM_MODAL = "#confirmModal"
    ACTION_MODAL_TITLE = "#confirmModalTitle"
    ACTION_MODAL_SUBMIT = "#modalSubmit"
    ACTION_REASON_INPUT = "#AdminActionReasonInput"

    # Users search page
    USERS_TITLE = "#AdminUsersTitle"
    USER_SEARCH_INPUT = "#AdminUserSearchInput"
    USER_SEARCH_RESULTS = "#AdminUserSearchResults"
    USER_SEARCH_TABLE = "#AdminUserSearchTable"
    USER_SEARCH_ROW = "tr.admin-user-row"
    USER_SEARCH_EMPTY = "#AdminUserSearchEmpty"

    # UTub Actions list page (reuses the DB browser's table service)
    UTUB_TABLE_GRID = "#AdminUtubTableGrid"
    UTUB_TABLE_SEARCH = "#AdminUtubTableSearch"
    UTUB_ROW_LINK = "#AdminUtubTableGrid .admin-db-row-link"
    UTUB_CLICKABLE_ROW = "#AdminUtubTableGrid tbody tr.admin-clickable-row"
    UTUB_TABLE_EMPTY = "#AdminUtubTableEmpty"

    # UTub detail page (aggregated moderation surface)
    UTUB_DETAIL_TITLE = "#AdminUtubDetailTitle"
    UTUB_DETAIL_BREADCRUMB_ROOT = "#AdminUtubDetailBreadcrumb .admin-breadcrumb-root"
    UTUB_DETAIL_MEMBERS_HEADING = "#AdminUtubDetailMembersHeading"
    UTUB_DETAIL_URLS_HEADING = "#AdminUtubDetailUrlsHeading"
    UTUB_DETAIL_MEMBERS_TABLE = "#AdminUtubDetailMembersTable"
    UTUB_DETAIL_URLS_TABLE = "#AdminUtubDetailUrlsTable"
    UTUB_DETAIL_TAGS_PANEL = "#AdminUtubDetailTagsPanel"
    UTUB_DETAIL_TAGS_TABLE = "#AdminUtubDetailTagsTable"
    UTUB_DETAIL_NO_TAGS = "#AdminUtubDetailNoTags"
    UTUB_DETAIL_MEMBERS_SEARCH = "#AdminUtubDetailMembersSearch"
    UTUB_DETAIL_URLS_SEARCH = "#AdminUtubDetailUrlsSearch"
    UTUB_DETAIL_TAGS_SEARCH = "#AdminUtubDetailTagsSearch"
    UTUB_DETAIL_MEMBERS_PAGINATION = "#AdminUtubDetailMembersPagination"
    UTUB_DETAIL_URLS_PAGINATION = "#AdminUtubDetailUrlsPagination"
    UTUB_DETAIL_LOCKED_BADGE = ".admin-locked-badge"
    # Moderation controls on the UTub-detail page (page-agnostic, scoped by
    # data-admin-action value shared across the admin-actions controller).
    UTUB_DETAIL_MOD_LOCK_BTN = '[data-admin-action="utub-lock"]'
    UTUB_DETAIL_MOD_UNLOCK_BTN = '[data-admin-action="utub-unlock"]'
    UTUB_DETAIL_MOD_DELETE_BTN = '[data-admin-action="utub-delete"]'
    UTUB_DETAIL_MOD_MEMBER_REMOVE_BTN = '[data-admin-action="member-remove"]'
    UTUB_DETAIL_MOD_URL_DELETE_BTN = '[data-admin-action="url-delete"]'
    UTUB_DETAIL_MOD_URL_PURGE_BTN = '[data-admin-action="url-purge"]'
    UTUB_DETAIL_MOD_UTUB_TAG_DELETE_BTN = '[data-admin-action="utub-tag-delete"]'

    # User detail page
    USER_DETAIL_TITLE = "#AdminUserDetailTitle"
    USER_DETAIL_BREADCRUMB_ROOT = "#AdminUserDetailBreadcrumb .admin-breadcrumb-root"
    USER_DETAIL_USERNAME = "#AdminUserDetailUsername"
    # Read-only UTub memberships list (moderation buttons relocated to UTub-detail)
    USER_DETAIL_MEMBERSHIPS_TABLE = "#AdminUserMembershipsTable"
    USER_DETAIL_LOCKED_BADGE = ".admin-locked-badge"

    # User-detail info rows
    USER_DETAIL_EMAIL_VALIDATED = "#AdminUserDetailEmailValidated"
    # User-detail Suspended row and account-lifecycle action panel
    USER_DETAIL_SUSPENDED = "#AdminUserDetailSuspended"
    USER_DETAIL_ACCOUNT_ACTIONS = "#AdminUserAccountActions"
    USER_DETAIL_ACCOUNT_ACTIONS_HEADING = "#AdminUserAccountActionsHeading"
    USER_DETAIL_SELF_ACTIONS_NOTE = "#AdminUserSelfActionsNote"
    USER_DETAIL_ACCOUNT_SUSPEND_BTN = '[data-admin-action="user-suspend"]'
    USER_DETAIL_ACCOUNT_UNSUSPEND_BTN = '[data-admin-action="user-unsuspend"]'
    USER_DETAIL_ACCOUNT_KILL_SESSIONS_BTN = '[data-admin-action="user-kill-sessions"]'
    USER_DETAIL_ACCOUNT_FORCE_RESET_BTN = '[data-admin-action="user-force-reset"]'
    USER_DETAIL_ACCOUNT_FORCE_RESET_NA = "#AdminUserForceResetNA"
    USER_DETAIL_ACCOUNT_KILL_SESSIONS_RESULT = (
        '[data-admin-action="user-kill-sessions"] + .admin-action-inline-result'
    )
    USER_DETAIL_ACCOUNT_FORCE_RESET_RESULT = (
        '[data-admin-action="user-force-reset"] + .admin-action-inline-result'
    )
    # Account data actions (erase / OAuth unlink / email verification)
    USER_DETAIL_ERASED = "#AdminUserDetailErased"
    USER_DETAIL_ACCOUNT_ERASE_BTN = '[data-admin-action="user-erase"]'
    USER_DETAIL_ACCOUNT_ERASED_NA = "#AdminUserErasedNA"
    USER_DETAIL_ACCOUNT_EMAIL_VERIFY_BTN = '[data-admin-action="user-email-verify"]'
    USER_DETAIL_ACCOUNT_EMAIL_VERIFIED_NA = "#AdminUserEmailVerifiedNA"
    USER_DETAIL_ACCOUNT_EMAIL_RESEND_BTN = '[data-admin-action="user-email-resend"]'
    # OAuth identities panel
    USER_DETAIL_OAUTH_PANEL = "#AdminUserOauthIdentities"
    USER_DETAIL_OAUTH_TABLE = "#AdminUserOauthTable"
    USER_DETAIL_OAUTH_UNLINK_BTN = '[data-admin-action="oauth-unlink"]'
    USER_DETAIL_OAUTH_UNLINK_NA = "#AdminUserUnlinkNA"
    USER_DETAIL_NO_OAUTH = "#AdminUserNoOauthIdentities"

    # Admin-action modal alert banner (reason-required / server-error messages)
    ACTION_MODAL_ALERT_BANNER = "#HomeModalAlertBanner"

    # Audit log page
    AUDIT_LOG_TITLE = "#AdminAuditLogTitle"
    AUDIT_FILTER_ACTION = "#AdminAuditFilterAction"
    AUDIT_LOG_RESULTS = "#AdminAuditLogResults"
    AUDIT_LOG_TABLE = "#AdminAuditLogTable"
    AUDIT_LOG_ROW = "tr.admin-audit-row"
    AUDIT_METADATA_DETAILS = "details.admin-audit-metadata"
    AUDIT_LOG_EMPTY = "#AdminAuditLogEmpty"

    # DB browser pages
    DB_BROWSER_TITLE = "#AdminDbBrowserTitle"
    DB_TABLES = "#AdminDbTables"
    DB_TABLE_CARD = ".admin-quick-link-card"
    DB_TABLE_GRID = "#AdminDbTableGrid"
    DB_TABLE_EMPTY = "#AdminDbTableEmpty"
    DB_ROW_DETAIL = "#AdminDbRowDetail"
    DB_TABLE_SEARCH = "#AdminDbTableSearch"
    DB_SORT_LINK = ".admin-db-sort-link"


class SettingsPageLocators(GenericPageLocator):
    """A collector class for user settings page locators.

    Selectors mirror the IDs defined in
    `backend/templates/pages/settings.html` (the ARIA tablist + four
    placeholder tabpanels).
    """

    PAGE_ROOT = "#SettingsPage"
    TABLIST = "#SettingsTablist"

    # Tab buttons
    TAB_ACCOUNT_BUTTON = "#SettingsTabAccount"
    TAB_STATS_BUTTON = "#SettingsTabStats"
    TAB_PRIVACY_DATA_BUTTON = "#SettingsTabPrivacyData"
    TAB_UI_SETTINGS_BUTTON = "#SettingsTabUiSettings"

    # Tab panels
    PANEL_ACCOUNT = "#SettingsPanelAccount"
    PANEL_STATS = "#SettingsPanelStats"
    PANEL_PRIVACY_DATA = "#SettingsPanelPrivacyData"
    PANEL_UI_SETTINGS = "#SettingsPanelUiSettings"

    # Account-info panel cards (Account tab). Each value locator targets the
    # `data-account-info="…"` card's `.SettingsStatValue`, mirroring the
    # four-card grid in backend/templates/pages/settings.html.
    ACCOUNT_INFO_USERNAME_VALUE = (
        '#SettingsPanelAccount [data-account-info="username"] .SettingsStatValue'
    )
    ACCOUNT_INFO_EMAIL_VALUE = (
        '#SettingsPanelAccount [data-account-info="email"] .SettingsStatValue'
    )
    ACCOUNT_INFO_MEMBER_SINCE = (
        '#SettingsPanelAccount [data-account-info="member-since"] .SettingsStatValue'
    )
    ACCOUNT_INFO_EMAIL_STATUS = (
        '#SettingsPanelAccount [data-account-info="email-verified"] .SettingsStatValue'
    )

    # Change-username form (Account tab). Mirrors the ids rendered in
    # backend/templates/pages/settings.html and the data-* contract in
    # frontend/settings/change-username.ts.
    # The form now lives inside a collapsible <details> that defaults to closed;
    # click the summary to reveal the input/button before interacting.
    CHANGE_USERNAME_SUMMARY = (
        "#SettingsPanelAccount .SettingsChangeUsername .SettingsDisclosureSummary"
    )
    CHANGE_USERNAME_DETAILS = "#SettingsPanelAccount .SettingsChangeUsername"
    CHANGE_USERNAME_INPUT = "#SettingsNewUsername"
    CHANGE_USERNAME_BTN = "#SettingsChangeUsernameBtn"
    USERNAME_STATUS = "#SettingsUsernameStatus"
    USERNAME_INVALID_FEEDBACK = "#SettingsNewUsername ~ .invalid-feedback"
    # Navbar "Logged in as <username>" label; a successful rename refreshes it in
    # place (desktop-inline copy, visible above 992px).
    NAV_LOGGED_IN_AS_USERNAME = "#userLoggedInDesktop .navLoggedInAsUsername"

    # Change-password form (Account tab). Mirrors the ids rendered (gated by
    # `connected_accounts_has_password`) in backend/templates/pages/settings.html
    # and the data-* contract in frontend/settings/change-password.ts. The
    # section wrapper is always present; the OAuth-only note replaces the form
    # for password-less accounts.
    CHANGE_PASSWORD_SECTION = "#SettingsPanelAccount .SettingsChangePassword"
    # For password accounts the section is a collapsible <details> defaulting to
    # closed; click the summary to reveal the fields. (OAuth-only accounts render
    # a plain note in its place — no summary.)
    CHANGE_PASSWORD_SUMMARY = (
        "#SettingsPanelAccount .SettingsChangePassword .SettingsDisclosureSummary"
    )
    CHANGE_PASSWORD_CURRENT_INPUT = "#SettingsCurrentPassword"
    CHANGE_PASSWORD_NEW_INPUT = "#SettingsNewPassword"
    CHANGE_PASSWORD_CONFIRM_INPUT = "#SettingsConfirmNewPassword"
    CHANGE_PASSWORD_BTN = "#SettingsChangePasswordBtn"
    PASSWORD_STATUS = "#SettingsPasswordStatus"
    CHANGE_PASSWORD_OAUTH_NOTE = ".SettingsChangePasswordOAuthNote"

    # Change-email form (Account tab, Phase 3). Mirrors the ids rendered (gated
    # by `connected_accounts_has_password`) in backend/templates/pages/settings.html
    # and the data-* contract in frontend/settings/change-email.ts. For password
    # accounts it is a collapsible <details> defaulting to closed; OAuth-only
    # accounts render a plain <div> note (SettingsChangeEmailOAuthNote) with no
    # <details>/<summary> (DD-7). CHANGE_EMAIL_DETAILS is scoped to the <details>
    # element so it counts 0 for the OAuth-only plain-div fallback.
    CHANGE_EMAIL_DETAILS = "#SettingsPanelAccount details.SettingsChangeEmail"
    CHANGE_EMAIL_SUMMARY = (
        "#SettingsPanelAccount .SettingsChangeEmail .SettingsDisclosureSummary"
    )
    CHANGE_EMAIL_NEW_INPUT = "#SettingsNewEmail"
    CHANGE_EMAIL_CONFIRM_INPUT = "#SettingsConfirmNewEmail"
    CHANGE_EMAIL_CURRENT_PASSWORD_INPUT = "#SettingsChangeEmailCurrentPassword"
    CHANGE_EMAIL_BTN = "#SettingsChangeEmailBtn"
    EMAIL_STATUS = "#SettingsEmailStatus"
    # Field-error feedback nodes injected by change-email.ts's showFieldError()
    # as a sibling of the offending input (mirrors USERNAME_INVALID_FEEDBACK).
    EMAIL_INVALID_FEEDBACK = "#SettingsNewEmail ~ .invalid-feedback"
    CHANGE_EMAIL_CONFIRM_INVALID_FEEDBACK = (
        "#SettingsConfirmNewEmail ~ .invalid-feedback"
    )
    CHANGE_EMAIL_OAUTH_NOTE = ".SettingsChangeEmailOAuthNote"
    # In-form pending-change warning (DD-16) + account-info pending note (DD-6),
    # both server-rendered only when `account_pending_email` is set.
    CHANGE_EMAIL_PENDING_WARNING = ".SettingsChangeEmailPendingWarning"
    ACCOUNT_PENDING_EMAIL_NOTE = (
        '#SettingsPanelAccount [data-account-info="email"] '
        ".SettingsAccountPendingEmailNote"
    )

    # Stats panel cards (Stats tab). Each value locator targets the
    # `data-stat="…"` card's `.SettingsStatValue`, mirroring the template's
    # six-card grid in backend/templates/pages/settings.html.
    STAT_UTUBS_CREATED = (
        '#SettingsPanelStats [data-stat="utubs-created"] .SettingsStatValue'
    )
    STAT_MEMBER_OF = '#SettingsPanelStats [data-stat="member-of"] .SettingsStatValue'
    STAT_URLS_ADDED = '#SettingsPanelStats [data-stat="urls-added"] .SettingsStatValue'
    STAT_TAGS_CREATED = (
        '#SettingsPanelStats [data-stat="tags-created"] .SettingsStatValue'
    )
    STAT_TAGS_APPLIED = (
        '#SettingsPanelStats [data-stat="tags-applied"] .SettingsStatValue'
    )
    STAT_MEMBER_SINCE = (
        '#SettingsPanelStats [data-stat="member-since"] .SettingsStatValue'
    )

    # Cross-page locator: #userSettingsLink is rendered in the navbar on
    # /home (hidden on /settings). Placed here because
    # test_settings_nav_link_present_on_home lives in the settings_ui suite.
    SETTINGS_NAV_LINK = "#userSettingsLink"

    # Display tab (Phase 6). The theme segmented control + four view-pref
    # <select>s server-rendered in the `#SettingsPanelUiSettings` tabpanel of
    # backend/templates/pages/settings.html, plus the data-* contract read by
    # frontend/settings/display-preferences.ts. The panel/tab locators
    # (TAB_UI_SETTINGS_BUTTON / PANEL_UI_SETTINGS) already exist above.
    THEME_CONTROL = "#SettingsThemeControl"
    THEME_RADIO_LIGHT = f'{THEME_CONTROL} [role="radio"][data-theme-value="light"]'
    THEME_RADIO_DARK = f'{THEME_CONTROL} [role="radio"][data-theme-value="dark"]'
    THEME_RADIO_SYSTEM = f'{THEME_CONTROL} [role="radio"][data-theme-value="system"]'
    DEFAULT_VIEW_SELECT = "#SettingsDefaultViewSelect"
    DEFAULT_SORT_SELECT = "#SettingsDefaultSortSelect"
    DENSITY_SELECT = "#SettingsDensitySelect"
    DATE_FORMAT_SELECT = "#SettingsDateFormatSelect"
    # Success toast (write target for the instant-apply "Preferences saved"
    # message) and the panel-local error region.
    GLOBAL_STATUS_TOAST = "#SettingsGlobalStatusToast"
    UI_SETTINGS_STATUS = "#SettingsUiSettingsStatus"
    # The <html> root carrying the app-wide, server-stamped theme
    # (data-theme="{{ user_theme }}") — the pre-paint delivery this suite
    # asserts round-trips through the DB.
    HTML_ROOT = "html"

    # Connected Accounts section (Account tab). Mirrors
    # backend/templates/pages/settings.html:18-59 and the data-* contract
    # documented in frontend/settings/connected-accounts.ts.
    CONNECTED_ACCOUNTS_ROOT = "#SettingsConnectedAccounts"
    CONNECTED_ACCOUNTS_TITLE = f"{CONNECTED_ACCOUNTS_ROOT} .ConnectedAccountsTitle"
    LINK_STATUS_BANNER = "#SettingsLinkStatusBanner"
    ROW_GOOGLE = "#ConnectedAccountRowGoogle"
    ROW_GITHUB = "#ConnectedAccountRowGitHub"
    ROW_NAME = ".ConnectedAccountName"
    ROW_STATUS = ".ConnectedAccountStatus"
    ROW_LAST_METHOD_NOTE = ".ConnectedAccountLastMethodNote"
    ROW_LINK_BTN = ".ConnectedAccountLinkBtn"
    ROW_UNLINK_BTN = ".ConnectedAccountUnlinkBtn"
    ROW_PASSWORD_CONFIRM = ".ConnectedAccountPasswordConfirm"
    ROW_PASSWORD_INPUT = ".ConnectedAccountPasswordInput"
    ROW_PASSWORD_INPUT_GOOGLE = "#ConnectedAccountPasswordGoogle"
    ROW_PASSWORD_INPUT_GITHUB = "#ConnectedAccountPasswordGitHub"
    ROW_PASSWORD_CONTINUE_BTN = ".ConnectedAccountPasswordContinueBtn"
    ROW_PASSWORD_CANCEL_BTN = ".ConnectedAccountPasswordCancelBtn"

    # Account danger zone (Account tab, Phase 4) — self-service delete — plus the
    # non-destructive "Log out everywhere" security control that lives in the
    # account panel's security area (near `#SettingsConnectedAccounts`), NOT in the
    # Danger Zone. Mirrors the ids rendered in the `.SettingsDangerZone` block and
    # the `#SettingsLogoutEverywhere` block of backend/templates/pages/settings.html
    # plus the bespoke dark modals in its `{% block modal_extender %}`, and the
    # data-* contract documented in frontend/settings/account-removal.ts. The delete
    # re-auth password input bases on CHANGE_EMAIL_CURRENT_PASSWORD_INPUT's naming
    # convention; the re-auth button (`#SettingsDeleteReauthBtn`) renders only for
    # OAuth-only accounts (server-gated by `connected_accounts_has_password`), where
    # the password input + password-path submit button are absent.
    DANGER_ZONE = "#SettingsPanelAccount .SettingsDangerZone"
    DELETE_TRIGGER = "#SettingsDeleteBtn"

    # Export-my-data control (Privacy & Data tab). Non-destructive read: the
    # button triggers a fetch→Blob JSON download and the status region is an
    # aria-live alert. Mirrors the ids in the `#SettingsExportData` card of
    # backend/templates/pages/settings.html.
    EXPORT_DATA_BTN = "#SettingsExportDataBtn"
    EXPORT_STATUS = "#SettingsExportStatus"

    # Log out everywhere control + confirm modal (non-destructive, no re-auth: D-1).
    LOGOUT_EVERYWHERE_TRIGGER = "#SettingsLogoutEverywhereBtn"
    LOGOUT_EVERYWHERE_MODAL = "#SettingsLogoutEverywhereModal"
    LOGOUT_EVERYWHERE_SUBMIT_BTN = "#SettingsLogoutEverywhereSubmitBtn"
    LOGOUT_EVERYWHERE_ERROR = "#SettingsLogoutEverywhereError"
    LOGOUT_EVERYWHERE_CANCEL_BTN = (
        "#SettingsLogoutEverywhereModal .modal-footer .btn-secondary"
    )

    # Delete modal (irreversible erasure) — adds typed-username confirmation.
    DELETE_MODAL = "#SettingsDeleteModal"
    DELETE_CONFIRM_USERNAME_INPUT = "#SettingsDeleteConfirmUsername"
    DELETE_CURRENT_PASSWORD_INPUT = "#SettingsDeleteCurrentPassword"
    DELETE_REAUTH_BTN = "#SettingsDeleteReauthBtn"
    DELETE_SUBMIT_BTN = "#SettingsDeleteSubmitBtn"
    DELETE_ERROR = "#SettingsDeleteError"
    DELETE_CANCEL_BTN = "#SettingsDeleteModal .modal-footer .btn-secondary"
    DELETE_PASSWORD_INVALID_FEEDBACK = (
        "#SettingsDeleteCurrentPassword ~ .invalid-feedback"
    )


class TrashPanelLocators(GenericPageLocator):
    """A collector class for the Trash destination locators (desktop and mobile).

    Selectors mirror the IDs in `backend/templates/components/home/TrashPanel/`
    and the classes built by `frontend/home/trash/render.ts`.
    """

    # Deck entry
    SELECTOR = "#TrashSelector"
    SELECTOR_COUNT = "#TrashSelectorCount"

    # Panel and tabs
    PANEL = "#TrashPanel"
    TAB_URLS = "#TrashTabUrls"
    TAB_UTUBS = "#TrashTabUtubs"
    PANEL_URLS = "#TrashPanelUrls"
    PANEL_UTUBS = "#TrashPanelUtubs"

    # Rows and row actions
    ROWS_URLS = "#listTrashURLs .trashRow"
    ROWS_UTUBS = "#listTrashUTubs .trashRow"
    BUTTON_RESTORE = ".trashBtnRestore"
    BUTTON_PURGE = ".trashBtnPurge"
    CHIP_ORIGIN = ".chip-origin"

    # Panel-level controls and states
    BUTTON_EMPTY = "#TrashBtnEmpty"
    EMPTY_STATE_URLS = "#TrashUrlsEmptyState"
    EMPTY_STATE_UTUBS = "#TrashUtubsEmptyState"
    OUTCOME_BANNER = "#TrashOutcomeBanner"

    # Destination picker (inline listbox inside a row)
    DESTINATION_PICKER = ".trashDestinationPicker"
    DESTINATION_OPTION = ".trashDestinationOption[role='option']"
    DESTINATION_OPTION_ANY = ".trashDestinationOption"

    # Mobile layout: the tab row, the panels the Trash panel replaces, and the
    # swipe-restore layers of an armed row
    TAB_ROW = "#TrashTabRow"
    ROW_SWIPEABLE = ".trashRowSwipeable"
    ROW_SWIPE_CONTENT = ".trashRowContent"
    ROW_SWIPE_REVEAL = ".trashRowSwipeReveal"
    LEFT_PANEL = "#leftPanel"
    MEMBER_DECK = "#MemberDeck"

    # Confirm modal (shared #confirmModal)
    CONFIRM_MODAL = "#confirmModal"
    CONFIRM_MODAL_TITLE = "#confirmModalTitle"
    CONFIRM_MODAL_BODY = "#confirmModalBody"
    CONFIRM_MODAL_SUBMIT = "#modalSubmit"
    CONFIRM_MODAL_DISMISS = "#modalDismiss"
