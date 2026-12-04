/**
 * Init ordering for the home entry point: `initUTubRefreshOnFocus()` must run
 * immediately after `initVisibilityHandlers()` so focus restoration runs first.
 *
 * Every module `main.ts` imports is mocked; each mocked init records its name in
 * `callOrder`. Kept separate from main.test.ts so its app-store mock is not shared.
 */

const { callOrder, track } = vi.hoisted(() => {
  const order: string[] = [];
  return {
    callOrder: order,
    track: (name: string) =>
      vi.fn(() => {
        order.push(name);
      }),
  };
});

vi.mock("../lib/security-check.js", () => ({}));
vi.mock("../home/members/deck.js", () => ({}));
vi.mock("../home/tags/deck.js", () => ({}));

vi.mock("../lib/globals.js", () => ({
  // jQuery's real .ready is asynchronous; run the callback synchronously.
  $: () => ({ ready: (callback: () => void) => callback() }),
}));
vi.mock("../store/app-store.js", () => ({
  getState: () => ({ preferences: {} }),
  subscribe: vi.fn(),
}));

vi.mock("../lib/register-sw.js", () => ({
  registerServiceWorker: track("registerServiceWorker"),
}));
vi.mock("../home/share-target/state.js", () => ({
  loadInitialShareState: track("loadInitialShareState"),
}));
vi.mock("../home/share-target/chooser.js", () => ({
  initShareChooser: track("initShareChooser"),
}));

vi.mock("../lib/initial-state.js", () => ({
  loadInitialUtubState: track("loadInitialUtubState"),
  loadInitialPreferencesState: track("loadInitialPreferencesState"),
}));
vi.mock("../lib/jquery-plugins.js", () => ({
  registerJQueryPlugins: track("registerJQueryPlugins"),
}));
vi.mock("../lib/csrf.js", () => ({ setupCSRF: track("setupCSRF") }));
vi.mock("../lib/cookie-banner.js", () => ({
  initCookieBanner: track("initCookieBanner"),
}));
vi.mock("../lib/metrics-client.js", () => ({
  initMetricsClient: track("initMetricsClient"),
}));
vi.mock("../lib/tooltips.js", () => ({
  initTooltips: track("initTooltips"),
}));

vi.mock("../home/btns-forms.js", () => ({
  initBtnsForms: track("initBtnsForms"),
}));
vi.mock("../home/visibility.js", () => ({
  initVisibilityHandlers: track("initVisibilityHandlers"),
}));
vi.mock("../home/navbar.js", () => ({ initNavbar: track("initNavbar") }));
vi.mock("../home/mobile.js", () => ({
  initMobileLayout: track("initMobileLayout"),
}));
vi.mock("../home/window-events.js", () => ({
  initWindowEvents: track("initWindowEvents"),
}));
vi.mock("../home/collapsible-decks.js", () => ({
  initCollapsibleDecks: track("initCollapsibleDecks"),
}));
vi.mock("../home/left-panel-toggle.js", () => ({
  initLeftPanelToggle: track("initLeftPanelToggle"),
}));
vi.mock("../home/utubs/deck.js", () => ({
  setUTubEventListenersOnInitialPageLoad: track(
    "setUTubEventListenersOnInitialPageLoad",
  ),
}));
vi.mock("../home/search/cross-utub-search.js", () => ({
  initCrossUtubSearch: track("initCrossUtubSearch"),
}));
vi.mock("../home/utubs/create.js", () => ({
  setCreateUTubEventListeners: track("setCreateUTubEventListeners"),
}));
vi.mock("../home/tags/unselect-all.js", () => ({
  initUnselectAllTags: track("initUnselectAllTags"),
}));
vi.mock("../home/tags/update-all.js", () => ({
  initUpdateAllTags: track("initUpdateAllTags"),
}));
vi.mock("../home/urls/deck.js", () => ({
  initURLDeck: track("initURLDeck"),
}));
vi.mock("../home/urls/bulk-actions/index.js", () => ({
  initBulkActions: track("initBulkActions"),
}));
vi.mock("../home/urls/cards/swipe.js", () => ({
  initSwipe: track("initSwipe"),
}));
vi.mock("../home/utubs/header-fit.js", () => ({
  initURLDeckHeaderFit: track("initURLDeckHeaderFit"),
}));
vi.mock("../home/utubs/selection-indicator.js", () => ({
  initUTubSelectionIndicator: track("initUTubSelectionIndicator"),
}));
vi.mock("../home/tags/sheet.js", () => ({
  initTagSheet: track("initTagSheet"),
}));
vi.mock("../home/tags/drag-drop.js", () => ({
  initTagDragDrop: track("initTagDragDrop"),
}));
vi.mock("../home/tags/tags.js", () => ({
  initTagMatchMode: track("initTagMatchMode"),
}));
vi.mock("../home/urls/cards/filtering.js", () => ({
  applyDefaultDensity: track("applyDefaultDensity"),
  applyDefaultViewMode: track("applyDefaultViewMode"),
}));
vi.mock("../home/members/transfer-picker.js", () => ({
  initTransferPicker: track("initTransferPicker"),
}));
vi.mock("../home/onboarding/nudges.js", () => ({
  initOnboardingNudges: track("initOnboardingNudges"),
}));
vi.mock("../home/share-notice.js", () => ({
  initShareNoLinkNotice: track("initShareNoLinkNotice"),
}));
vi.mock("../home/panel-settings/index.js", () => ({
  initPanelSettings: track("initPanelSettings"),
}));
vi.mock("../home/urls/settings-section.js", () => ({
  registerUrlsSettingsSection: track("registerUrlsSettingsSection"),
}));
vi.mock("../home/urls/personal-settings-section.js", () => ({
  registerUrlsPersonalSettingsSection: track(
    "registerUrlsPersonalSettingsSection",
  ),
}));
vi.mock("../home/utubs/list-settings-section.js", () => ({
  registerUtubListSettingsSection: track("registerUtubListSettingsSection"),
}));
vi.mock("../home/utubs/pins-section.js", () => ({
  registerUtubPinsSection: track("registerUtubPinsSection"),
}));
vi.mock("../home/members/list-settings-section.js", () => ({
  registerMembersListSettingsSection: track(
    "registerMembersListSettingsSection",
  ),
}));
vi.mock("../home/members/permissions-settings-section.js", () => ({
  registerMembersPermissionsSettingsSection: track(
    "registerMembersPermissionsSettingsSection",
  ),
}));
vi.mock("../home/tags/personal-settings-section.js", () => ({
  registerTagsPersonalSettingsSection: track(
    "registerTagsPersonalSettingsSection",
  ),
}));
vi.mock("../home/tags/display-subscriptions.js", () => ({
  initTagDisplaySubscriptions: track("initTagDisplaySubscriptions"),
}));
vi.mock("../home/urls/deck-view-attrs.js", () => ({
  initUrlDeckPolicyAttrs: track("initUrlDeckPolicyAttrs"),
}));
vi.mock("../home/members/policy-attrs.js", () => ({
  initMemberDeckPolicyAttrs: track("initMemberDeckPolicyAttrs"),
}));
vi.mock("../home/members/overflow-menu.js", () => ({
  initMemberOverflowMenu: track("initMemberOverflowMenu"),
}));
vi.mock("../home/members/invite-link-panel.js", () => ({
  initInviteLinkPanel: track("initInviteLinkPanel"),
}));
vi.mock("../home/tags/policy-attrs.js", () => ({
  initTagPolicyAttrs: track("initTagPolicyAttrs"),
}));
vi.mock("../home/utubs/refresh-on-focus.js", () => ({
  initUTubRefreshOnFocus: track("initUTubRefreshOnFocus"),
}));
vi.mock("../home/trash/count.js", () => ({
  loadInitialTrashCount: track("loadInitialTrashCount"),
  renderTrashCount: track("renderTrashCount"),
}));
vi.mock("../home/trash/tabs.js", () => ({
  initTrashTabs: track("initTrashTabs"),
}));
vi.mock("../home/trash/panel.js", () => ({
  initTrashPanel: track("initTrashPanel"),
}));
vi.mock("../home/trash/actions.js", () => ({
  initTrashActions: track("initTrashActions"),
}));

import "../main.js";

describe("main.ts init order", () => {
  it("runs initUTubRefreshOnFocus immediately after initVisibilityHandlers", () => {
    const visibilityIndex = callOrder.indexOf("initVisibilityHandlers");

    expect(visibilityIndex).toBeGreaterThanOrEqual(0);
    expect(callOrder.indexOf("initUTubRefreshOnFocus")).toBe(
      visibilityIndex + 1,
    );
  });

  it("loads the share state after the UTub state", () => {
    expect(callOrder.indexOf("loadInitialShareState")).toBe(
      callOrder.indexOf("loadInitialUtubState") + 1,
    );
  });

  it("runs initShareChooser after initMetricsClient and before initTooltips", () => {
    const chooserIndex = callOrder.indexOf("initShareChooser");

    expect(chooserIndex).toBe(callOrder.indexOf("initMetricsClient") + 1);
    expect(chooserIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(chooserIndex).toBeLessThan(
      callOrder.indexOf("initOnboardingNudges"),
    );
  });

  it("runs initTagDragDrop after initURLDeck and initTagSheet", () => {
    const dragIndex = callOrder.indexOf("initTagDragDrop");

    expect(dragIndex).toBeGreaterThanOrEqual(0);
    expect(dragIndex).toBeGreaterThan(callOrder.indexOf("initURLDeck"));
    expect(dragIndex).toBeGreaterThan(callOrder.indexOf("initTagSheet"));
  });

  it("starts the deck policy attributes right after initURLDeck", () => {
    expect(callOrder.indexOf("initUrlDeckPolicyAttrs")).toBe(
      callOrder.indexOf("initURLDeck") + 1,
    );
  });

  it("starts the member deck policy attributes right after the URL deck's", () => {
    expect(callOrder.indexOf("initMemberDeckPolicyAttrs")).toBe(
      callOrder.indexOf("initUrlDeckPolicyAttrs") + 1,
    );
  });

  it("starts the invite link panel right after the member deck policy attributes", () => {
    expect(callOrder.indexOf("initInviteLinkPanel")).toBe(
      callOrder.indexOf("initMemberDeckPolicyAttrs") + 1,
    );
  });

  it("starts the member overflow menu right after the invite link panel", () => {
    expect(callOrder.indexOf("initMemberOverflowMenu")).toBe(
      callOrder.indexOf("initInviteLinkPanel") + 1,
    );
  });

  it("starts the tag policy attributes right after the member overflow menu", () => {
    expect(callOrder.indexOf("initTagPolicyAttrs")).toBe(
      callOrder.indexOf("initMemberOverflowMenu") + 1,
    );
  });

  it("runs initPanelSettings after the decks and tag sheet, before tooltips and nudges", () => {
    const panelSettingsIndex = callOrder.indexOf("initPanelSettings");

    expect(panelSettingsIndex).toBeGreaterThan(
      callOrder.indexOf("initCollapsibleDecks"),
    );
    expect(panelSettingsIndex).toBeGreaterThan(
      callOrder.indexOf("initTagSheet"),
    );
    expect(panelSettingsIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(panelSettingsIndex).toBeLessThan(
      callOrder.indexOf("initOnboardingNudges"),
    );
  });

  it("registers the URLs settings section next to initPanelSettings, before tooltips and nudges", () => {
    const registerIndex = callOrder.indexOf("registerUrlsSettingsSection");

    expect(registerIndex).toBe(callOrder.indexOf("initPanelSettings") + 1);
    expect(registerIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(registerIndex).toBeLessThan(
      callOrder.indexOf("initOnboardingNudges"),
    );
  });

  it("registers the personal URLs section right after the shared URLs section", () => {
    const personalIndex = callOrder.indexOf(
      "registerUrlsPersonalSettingsSection",
    );

    expect(personalIndex).toBe(
      callOrder.indexOf("registerUrlsSettingsSection") + 1,
    );
    expect(personalIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(personalIndex).toBeLessThan(
      callOrder.indexOf("initOnboardingNudges"),
    );
  });

  it("registers the Tags personal section and starts the display subscriptions after initPanelSettings, before tooltips and nudges", () => {
    const panelSettingsIndex = callOrder.indexOf("initPanelSettings");
    for (const name of [
      "registerTagsPersonalSettingsSection",
      "initTagDisplaySubscriptions",
    ]) {
      const index = callOrder.indexOf(name);
      expect(index).toBeGreaterThan(panelSettingsIndex);
      expect(index).toBeLessThan(callOrder.indexOf("initTooltips"));
      expect(index).toBeLessThan(callOrder.indexOf("initOnboardingNudges"));
    }
    expect(callOrder.indexOf("initTagDisplaySubscriptions")).toBeGreaterThan(
      callOrder.indexOf("initTagMatchMode"),
    );
  });

  it("registers the UTub list section after initPanelSettings, before tooltips and nudges", () => {
    const listIndex = callOrder.indexOf("registerUtubListSettingsSection");

    expect(listIndex).toBeGreaterThan(callOrder.indexOf("initPanelSettings"));
    expect(listIndex).toBe(
      callOrder.indexOf("registerUrlsPersonalSettingsSection") + 1,
    );
    expect(listIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(listIndex).toBeLessThan(callOrder.indexOf("initOnboardingNudges"));
  });

  it("registers the Pinned UTubs section right after the UTub list section", () => {
    expect(callOrder.indexOf("registerUtubPinsSection")).toBe(
      callOrder.indexOf("registerUtubListSettingsSection") + 1,
    );
  });

  it("registers the Members section right after the Pinned UTubs section, before tooltips and nudges", () => {
    const membersIndex = callOrder.indexOf(
      "registerMembersListSettingsSection",
    );

    expect(membersIndex).toBe(callOrder.indexOf("registerUtubPinsSection") + 1);
    expect(membersIndex).toBeLessThan(callOrder.indexOf("initTooltips"));
    expect(membersIndex).toBeLessThan(
      callOrder.indexOf("initOnboardingNudges"),
    );
  });
});
