import type { Mock } from "vitest";

import { clearOpenForm } from "../../../lib/modal-tracking.js";
import {
  initMetricsClient,
  resetMetricsClient,
} from "../../../lib/metrics-client.js";
import { resetStore, setState } from "../../../store/app-store.js";
import { UI_EVENTS } from "../../../types/metrics-events.js";
import { makeUtubSummaryItem } from "../../../__tests__/helpers/utub-summary.js";

vi.mock("../../mobile.js", () => ({
  isMobile: () => false,
  isCoarsePointer: () => false,
  setMobileUIWhenUTubDeckSelected: vi.fn(),
  setMobileUIWhenUTubNotSelectedOrUTubDeleted: vi.fn(),
}));
vi.mock("../../utubs/selectors.js", () => ({ selectUTub: vi.fn() }));
vi.mock("../../urls/cards/create.js", () => ({
  createURLShowInputPrefilled: vi.fn(),
}));
vi.mock("../../onboarding/nudges.js", () => ({ maybeShowNextTip: vi.fn() }));
vi.mock("../../collapsible-decks.js", () => ({
  refreshDeckHeaderDisclosure: vi.fn(),
}));

import { _resetShareChooserForTests, initShareChooser } from "../chooser.js";

interface BeaconEvent {
  event_name: string;
  dimensions: Record<string, unknown>;
}

function render(): void {
  document.body.innerHTML = `
    <div id="UTubDeck">
      <div id="ShareTargetBanner" class="hidden">
        <button id="ShareTargetCancel" type="button">Cancel</button>
        <p id="ShareTargetPrompt"></p>
        <p id="ShareTargetNoUTubs" class="hidden"></p>
        <button id="ShareTargetConfirm" type="button" aria-disabled="true"></button>
      </div>
      <div id="listUTubs">
        <span class="UTubSelector" utubid="1" tabindex="0"><b class="UTubName">Alpha</b></span>
      </div>
      <div id="TrashSelectorWrap"></div>
    </div>`;
  setState({
    utubs: [makeUtubSummaryItem({ id: 1, name: "Alpha" })],
    pendingShare: { url: "https://example.com", title: "" },
  });
}

describe("share chooser navigation away (real metrics client)", () => {
  let sendBeaconMock: Mock;

  async function beaconEvents(): Promise<BeaconEvent[]> {
    const blob = sendBeaconMock.mock.calls[0][1] as Blob;
    return JSON.parse(await blob.text()).events;
  }

  beforeEach(() => {
    resetStore();
    resetMetricsClient();
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockReturnValue({
        matches: false,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      }),
    );
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: vi.fn().mockResolvedValue({ status: "Success", accepted: 1 }),
      } as unknown as Response),
    );
    sendBeaconMock = vi.fn(() => true);
    Object.defineProperty(navigator, "sendBeacon", {
      value: sendBeaconMock,
      configurable: true,
      writable: true,
    });
    initMetricsClient();
  });

  afterEach(() => {
    _resetShareChooserForTests();
    clearOpenForm();
    resetMetricsClient();
    vi.unstubAllGlobals();
    delete (navigator as Partial<Navigator>).sendBeacon;
    document.body.innerHTML = "";
    document.body.className = "";
  });

  it("beacons UI_FORM_CANCEL share_target_choose with trigger=navigation while choosing", async () => {
    render();
    initShareChooser();

    window.dispatchEvent(new Event("pagehide"));

    expect(sendBeaconMock).toHaveBeenCalledOnce();
    const cancel = (await beaconEvents()).find(
      (entry) => entry.event_name === UI_EVENTS.UI_FORM_CANCEL,
    );
    expect(cancel?.dimensions.form).toBe("share_target_choose");
    expect(cancel?.dimensions.trigger).toBe("navigation");
  });

  it("reports no navigation cancel once the chooser was cancelled", async () => {
    render();
    initShareChooser();
    document
      .getElementById("ShareTargetCancel")
      ?.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));

    window.dispatchEvent(new Event("pagehide"));

    const events = await beaconEvents();
    const navigationCancel = events.find(
      (entry) => entry.dimensions.trigger === "navigation",
    );
    expect(navigationCancel).toBeUndefined();
    const buttonCancel = events.find(
      (entry) => entry.dimensions.trigger === "cancel_button",
    );
    expect(buttonCancel?.dimensions.form).toBe("share_target_choose");
  });
});
