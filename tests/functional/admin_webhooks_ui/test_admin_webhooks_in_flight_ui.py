from __future__ import annotations

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.config import ConfigTestUI
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS as UTS
from tests.functional.admin_webhooks_ui.playwright_utils import (
    VALID_WEBHOOK_URL,
    active_element_id,
    element,
    fill_url,
    open_webhooks_page,
    result_id,
    wait_for_stub_requests,
)
from tests.functional.locators import AdminPortalLocators as APL
from tests.hub_stub import CONTACT, HubStub

pytestmark = pytest.mark.admin_webhooks_ui

TIMEOUT_OVERRIDE_KEY = "NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS"
SHORT_CLIENT_TIMEOUT_SECONDS = 0.5


def test_save_in_flight_disables_buttons_and_focuses_result_until_released(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub holds the next PATCH
    WHEN the admin clicks Save
    THEN "Saving..." shows, focus is on the result region (not the disabled
         button), Save and Send test are disabled until the PATCH is released,
         then the card is restored
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    stub.hold_next("patch")
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_SAVING)
    assert active_element_id(page) == result_id(CONTACT)
    assert wait_for_stub_requests(stub, method="PATCH", count=1)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    # Typed text is never lost while busy
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_be_enabled()

    stub.release("patch")
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_REPLACE_SUCCESS)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_enabled()
    assert active_element_id(page) == result_id(CONTACT)


def test_send_test_in_flight_shows_progress_and_disables_save(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub holds the next send
    WHEN the admin clicks Send test
    THEN "Sending test..." shows with focus on the result region, Save and
         Send test are disabled, and the delivered message replaces it on release
    """
    stub.set_scenario(CONTACT, "test_delivered")
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    stub.hold_next("send")
    element(page, APL.WEBHOOK_TEST, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_SENDING_TEST)
    assert active_element_id(page) == result_id(CONTACT)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()

    assert wait_for_stub_requests(stub, method="POST", count=1)
    stub.release("send")
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_TEST_DELIVERED.format(status=204))
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_enabled()


def test_reload_in_flight_cannot_be_double_clicked(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an open stale warning and the hub holding the next list
    WHEN the admin clicks Reload and then tries Reload and Replace anyway again
    THEN "Checking..." shows with focus on the result region and the hub still
         saw only one more list
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    stub.make_stale(CONTACT)
    fill_url(page, CONTACT)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_visible()
    lists_before = len(stub.recorded("GET"))

    stub.hold_next("list")
    reload_button = element(page, APL.WEBHOOK_RELOAD, CONTACT)
    replace_anyway = element(page, APL.WEBHOOK_REPLACE_ANYWAY, CONTACT)
    reload_button.click()

    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_CHECKING
    )
    assert active_element_id(page) == result_id(CONTACT)
    assert wait_for_stub_requests(stub, method="GET", count=lists_before + 1)
    expect(reload_button).to_be_disabled()
    expect(replace_anyway).to_be_disabled()
    reload_button.click(force=True)
    replace_anyway.click(force=True)
    assert len(stub.recorded("GET")) == lists_before + 1
    assert stub.recorded("PATCH") == []

    stub.release("list")
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_hidden()
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_be_focused()
    # "Checking..." is cleared, and nothing late was submitted
    expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text("")
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
    assert len(stub.recorded("GET")) == lists_before + 1
    assert stub.recorded("PATCH") == []


def test_save_with_slow_hub_times_out_to_the_hub_down_message_and_keeps_input(
    page: Page,
    create_test_users,
    provide_app: Flask,
    running_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub client timeout is overridden to 0.5 s and the hub holds a list
    WHEN the admin saves
    THEN the hub-down message shows and the typed URL is kept
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    running_app.config[TIMEOUT_OVERRIDE_KEY] = SHORT_CLIENT_TIMEOUT_SECONDS
    stub.hold_next("list")
    try:
        fill_url(page, CONTACT)
        element(page, APL.WEBHOOK_SAVE, CONTACT).click()
        expect(element(page, APL.WEBHOOK_RESULT, CONTACT)).to_have_text(
            UTS.ADMIN_WEBHOOK_HUB_DOWN_RESULT
        )
        expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_have_value(
            VALID_WEBHOOK_URL
        )
        expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled()
        assert stub.recorded("PATCH") == []
    finally:
        stub.release("list")
        running_app.config[TIMEOUT_OVERRIDE_KEY] = None


def test_try_again_in_flight_shows_progress_and_keeps_focus_on_result(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an Unknown card and the hub holding the next list
    WHEN the admin clicks Try again (and the hub recovers meanwhile)
    THEN "Checking..." shows with focus on the result region, and after the
         real card renders focus is still on the result region
    """
    stub.set_scenario(CONTACT, "unknown_state")
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    lists_before = len(stub.recorded("GET"))
    stub.hold_next("list")
    element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT).click()

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_CHECKING)
    assert active_element_id(page) == result_id(CONTACT)
    expect(element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT)).to_be_disabled()
    assert wait_for_stub_requests(stub, method="GET", count=lists_before + 1)

    stub.set_scenario(CONTACT, "active")
    stub.release("list")
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_ACTIVE
    )
    expect(result).to_have_text("")
    expect(element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT)).to_be_hidden()
    assert active_element_id(page) == result_id(CONTACT)
