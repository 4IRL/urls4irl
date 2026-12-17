from __future__ import annotations

from typing import Any

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.config import ConfigTestUI
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS as UTS
from tests.functional.admin_webhooks_ui.playwright_utils import (
    SLOW_TIMEOUT_MS,
    VALID_WEBHOOK_URL,
    active_element_id,
    element,
    fill_url,
    open_webhooks_page,
    result_id,
    stale_id,
    url_input_id,
)
from tests.functional.locators import AdminPortalLocators as APL
from tests.hub_stub import ACTIVITY, CONTACT, HubStub

pytestmark = pytest.mark.admin_webhooks_ui

STATE_ROUTE_FRAGMENT = "/admin/webhooks/state"


def _open(
    *,
    page: Page,
    app: Flask,
    port: int,
    config: ConfigTestUI,
) -> None:
    open_webhooks_page(app=app, page=page, port=port, config=config)


def test_save_on_not_set_up_turns_card_active_and_clears_input(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the only not-set-up destination (the nav shows a badge)
    WHEN the admin saves a valid webhook URL
    THEN the card turns Active, the input is cleared, the success message holds
         focus, Send test is enabled and the nav badge is gone
    """
    stub.set_scenario(CONTACT, "not_set_up")
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_have_count(1)

    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_ACTIVE
    )
    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_REPLACE_SUCCESS)
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value("")
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_enabled()
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_REPLACE_LABEL
    )
    assert active_element_id(page) == result_id(CONTACT)
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_have_count(0)
    patches = stub.recorded("PATCH")
    assert len(patches) == 1
    assert patches[0].body == {
        "secrets": {"webhook_url": VALID_WEBHOOK_URL},
        "enabled": True,
    }


def test_save_keeps_badge_when_another_destination_is_still_pending(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN both destinations are not set up
    WHEN the admin saves one of them
    THEN the badge stays and counts the remaining one
    """
    stub.set_scenario(CONTACT, "not_set_up")
    stub.set_scenario(ACTIVITY, "not_set_up")
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_contain_text("2")

    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_ACTIVE
    )
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_contain_text("1")


@pytest.mark.parametrize(
    ("scenario", "message"),
    [
        ("validation_rejection", UTS.ADMIN_WEBHOOK_INVALID_URL),
        ("ssrf_rejection", UTS.ADMIN_WEBHOOK_INVALID_URL_SSRF),
        ("could_not_be_resolved", UTS.ADMIN_WEBHOOK_INVALID_URL_SSRF),
        ("unmapped_error", UTS.ADMIN_WEBHOOK_HUB_ERROR),
        ("patch_400_other", UTS.ADMIN_WEBHOOK_HUB_ERROR),
        ("patch_5xx", UTS.ADMIN_WEBHOOK_HUB_DOWN_RESULT),
    ],
)
def test_save_rejection_shows_curated_message_with_focus(
    scenario: str,
    message: str,
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub refuses a webhook URL in one of its ways
    WHEN the admin saves
    THEN the result region shows the curated message (never hub text) and
         holds focus, and the typed URL is kept
    """
    stub.set_scenario(CONTACT, scenario)
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(message)
    assert active_element_id(page) == result_id(CONTACT)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value(
        VALID_WEBHOOK_URL
    )


def test_save_with_hub_down_keeps_the_typed_url(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub goes down after the page loaded
    WHEN the admin saves
    THEN the hub-down message shows and the typed URL is kept
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    stub.set_scenario(CONTACT, "hub_down")
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_HUB_DOWN_RESULT
    )
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value(
        VALID_WEBHOOK_URL
    )
    assert active_element_id(page) == result_id(CONTACT)


@pytest.mark.parametrize("options", [{}, {"fail_next_list": True}])
def test_operator_lock_on_save_shows_locked_message_and_locks_the_card(
    options: dict[str, Any],
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an operator disables the destination when the app tries to save
    WHEN the admin saves (the re-read either returns the fresh view or fails
         and the page falls back to a state read)
    THEN the curated locked message holds focus and the card re-renders locked
    """
    stub.set_scenario(CONTACT, "patch_403_operator_disabled", **options)
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    expect(element(page, APL.WEBHOOK_LOCKED_BADGE, CONTACT)).to_have_count(1)
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_LOCKED_RESULT
    )
    assert active_element_id(page) == result_id(CONTACT)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_HINT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_LOCKED_HINT
    )


def test_locked_after_load_save_rerenders_card_locked_from_the_403_body(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a page loaded while the destination was active, then an operator
          disables it
    WHEN the admin saves
    THEN no PATCH is sent and the card re-renders locked with Save and Send
         test disabled
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    stub.lock_after_load(CONTACT)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    expect(element(page, APL.WEBHOOK_LOCKED_BADGE, CONTACT)).to_have_count(1)
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_LOCKED_RESULT
    )
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    assert stub.recorded("PATCH") == []


def test_locked_after_load_send_test_rerenders_card_locked_via_state_read(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a page loaded while the destination was active, then an operator
          disables it
    WHEN the admin sends a test
    THEN the card re-renders locked after a state read and no message is sent
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    stub.lock_after_load(CONTACT)
    with page.expect_response(lambda response: STATE_ROUTE_FRAGMENT in response.url):
        element(page, APL.WEBHOOK_TEST, CONTACT).click()

    expect(element(page, APL.WEBHOOK_LOCKED_BADGE, CONTACT)).to_have_count(1)
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_LOCKED_RESULT
    )
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    assert stub.recorded("POST") == []


def _open_stale_warning(page: Page, stub: HubStub) -> None:
    stub.make_stale(CONTACT)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_visible()


def test_stale_save_opens_warning_focused_and_disables_save_and_test(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the destination changed after the page loaded
    WHEN the admin saves
    THEN the stale warning opens with focus, the result region is empty, Save
         and Send test are disabled and nothing was written
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    _open_stale_warning(page, stub)

    assert active_element_id(page) == stale_id(CONTACT)
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text("")
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_contain_text(
        UTS.ADMIN_WEBHOOK_STALE_HEADING
    )
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    assert stub.recorded("PATCH") == []


def test_stale_reload_reenables_clears_result_and_focuses_input(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an open stale warning
    WHEN the admin clicks Reload (discard what I typed)
    THEN the warning closes, the input is empty and focused, the result region
         is empty and Save and Send test are enabled again
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    _open_stale_warning(page, stub)
    # A failed Reload leaves the hub-down message in the result region (warning
    # stays open); the successful Reload must then clear it.
    stub.set_scenario(CONTACT, "hub_down")
    element(page, APL.WEBHOOK_RELOAD, CONTACT).click()
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_HUB_DOWN_RESULT
    )
    stub.set_scenario(CONTACT, "active")
    element(page, APL.WEBHOOK_RELOAD, CONTACT).click()

    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_hidden()
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value("")
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text("")
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_enabled()
    assert active_element_id(page) == url_input_id(CONTACT)
    assert stub.recorded("PATCH") == []


def test_stale_replace_anyway_saves_once_and_focuses_result(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an open stale warning
    WHEN the admin clicks Replace anyway
    THEN the webhook is written exactly once, the warning closes and the
         success message holds focus
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    _open_stale_warning(page, stub)
    element(page, APL.WEBHOOK_REPLACE_ANYWAY, CONTACT).click()

    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_REPLACE_SUCCESS
    )
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_hidden()
    assert active_element_id(page) == result_id(CONTACT)
    assert len(stub.recorded("PATCH")) == 1
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()


def test_reload_with_hub_down_keeps_input_and_open_warning(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an open stale warning and a typed URL
    WHEN the hub goes down and the admin clicks Reload
    THEN the hub-down message shows, the typed URL is kept and the warning
         stays open
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    _open_stale_warning(page, stub)
    stub.set_scenario(CONTACT, "hub_down")
    element(page, APL.WEBHOOK_RELOAD, CONTACT).click()

    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_HUB_DOWN_RESULT
    )
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value(
        VALID_WEBHOOK_URL
    )
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_visible()
    assert active_element_id(page) == result_id(CONTACT)


@pytest.mark.parametrize(
    ("scenario", "message", "check_not_pending_word"),
    [
        ("test_delivered", UTS.ADMIN_WEBHOOK_TEST_DELIVERED.format(status=204), False),
        ("test_queued", UTS.ADMIN_WEBHOOK_TEST_QUEUED, True),
        ("test_none", UTS.ADMIN_WEBHOOK_TEST_NONE, False),
        ("unmapped_error", UTS.ADMIN_WEBHOOK_HUB_ERROR, False),
        ("test_hub_409_disabled", UTS.ADMIN_WEBHOOK_DISABLED, False),
        ("test_hub_409_pending", UTS.ADMIN_WEBHOOK_NOT_SET_UP, False),
    ],
)
def test_send_test_outcome_messages_appear_in_the_live_region(
    scenario: str,
    message: str,
    check_not_pending_word: bool,
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an active destination whose test delivery ends in a given way
    WHEN the admin clicks Send test
    THEN the matching curated message appears in the live result region with
         focus (a queued delivery never says "pending")
    """
    stub.set_scenario(CONTACT, scenario)
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    element(page, APL.WEBHOOK_TEST, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(message)
    expect(result).to_have_attribute("aria-live", "polite")
    if check_not_pending_word:
        assert "pending" not in (result.text_content() or "").lower()
    assert active_element_id(page) == result_id(CONTACT)


def test_dead_test_flips_card_to_disabled_and_keeps_the_dead_message(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an active destination whose test delivery is dead (the hub then
          disables it)
    WHEN the admin clicks Send test
    THEN the card shows Disabled with Send test disabled and the dead message
         is still shown
    """
    stub.set_scenario(CONTACT, "test_dead")
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    element(page, APL.WEBHOOK_TEST, CONTACT).click()

    dead_message = UTS.ADMIN_WEBHOOK_TEST_DEAD.format(status=404)
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_DISABLED
    )
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_contain_text(dead_message)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_REPLACE_AND_ENABLE_LABEL
    )


def test_dead_result_race_shows_note_then_flips_after_recheck(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a dead test delivery the hub only reflects one list later
    WHEN the admin clicks Send test
    THEN the card first shows the dead message plus the short note with the chip
         still Active, then flips to Disabled (Send test disabled) with the dead
         message still shown
    """
    stub.set_scenario(CONTACT, "test_dead", flip_delay_lists=1)
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    # Record the chip text at the instant the recheck note first appears, in the
    # page itself, so a slow host between our reads cannot miss the transient state.
    page.evaluate(
        """(arg) => {
            const root = document.querySelector(arg.root);
            new MutationObserver(() => {
                const result = document.querySelector(arg.result);
                const chip = document.querySelector(arg.chip);
                if (!("chipAtNote" in root.dataset) && result && chip
                    && result.textContent.includes(arg.note)) {
                    root.dataset.chipAtNote = chip.textContent.trim();
                }
            }).observe(root, {childList: true, subtree: true, characterData: true});
        }""",
        {
            "root": APL.WEBHOOKS_ROOT,
            "result": APL.WEBHOOK_RESULT.format(name=CONTACT),
            "chip": APL.WEBHOOK_CHIP.format(name=CONTACT),
            "note": UTS.ADMIN_WEBHOOK_DEAD_RECHECK_NOTE,
        },
    )
    element(page, APL.WEBHOOK_TEST, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    dead_message = UTS.ADMIN_WEBHOOK_TEST_DEAD.format(status=404)
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_DISABLED, timeout=SLOW_TIMEOUT_MS
    )
    assert (
        page.locator(APL.WEBHOOKS_ROOT).get_attribute("data-chip-at-note")
        == UTS.ADMIN_WEBHOOK_STATE_ACTIVE
    )
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    expect(result).to_contain_text(dead_message)
    expect(result).not_to_contain_text(UTS.ADMIN_WEBHOOK_DEAD_RECHECK_NOTE)


def test_failed_state_read_after_dead_test_renders_unknown_then_try_again_recovers(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a dead test whose follow-up state read fails (fail_lists_after_send)
    WHEN the admin clicks Send test
    THEN the card renders Unknown with disabled controls and Try again, the
         dead message stays with the refresh-failed note, and Try again after
         the hub recovers re-renders the real card
    """
    stub.set_scenario(CONTACT, "test_dead", fail_lists_after_send=50)
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    element(page, APL.WEBHOOK_TEST, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_UNKNOWN
    )
    expect(result).to_contain_text(UTS.ADMIN_WEBHOOK_TEST_DEAD.format(status=404))
    expect(result).to_contain_text(UTS.ADMIN_WEBHOOK_REFRESH_FAILED)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT)).to_be_visible()

    stub.set_scenario(CONTACT, "system_disabled")
    element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT).click()

    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_DISABLED
    )
    expect(element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT)).to_be_hidden()
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
    expect(result).to_have_text("")
    assert active_element_id(page) == result_id(CONTACT)


def test_other_destination_card_is_not_affected_by_an_action(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN both cards active
    WHEN the admin saves the contact destination
    THEN the activity card's result region stays empty
    """
    _open(page=page, app=provide_app, port=provide_port, config=provide_config)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_REPLACE_SUCCESS
    )
    expect(element(page, APL.WEBHOOK_RESULT, ACTIVITY)).to_have_text("")
    expect(element(page, APL.WEBHOOK_SAVE, ACTIVITY)).to_be_enabled()
