from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.config import ConfigTestUI
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS as UTS
from tests.functional.admin_webhooks_ui.playwright_utils import (
    MIN_TOUCH_TARGET_PX,
    VALID_WEBHOOK_URL,
    active_element_id,
    element,
    element_height,
    fill_url,
    open_webhooks_page,
    result_id,
    stale_id,
)
from tests.functional.locators import AdminPortalLocators as APL
from tests.hub_stub import ACTIVITY, CONTACT, HubStub

pytestmark = pytest.mark.admin_webhooks_ui

NAV_ORDER_IDS: list[str] = [
    APL.NAV_DASHBOARD.removeprefix("#"),
    APL.NAV_HEALTH.removeprefix("#"),
    APL.NAV_SYSTEM_OPS.removeprefix("#"),
    APL.NAV_WEBHOOKS.removeprefix("#"),
]


@dataclass(frozen=True)
class CardCase:
    """What a card shows for one stub scenario."""

    scenario: str
    chip: str
    save_label: str
    save_enabled: bool
    test_enabled: bool
    note: str
    locked: bool = False
    has_url: bool = True
    hint: str = ""
    options: dict[str, Any] = field(default_factory=dict)


CARD_CASES: dict[str, CardCase] = {
    "not_set_up": CardCase(
        scenario="not_set_up",
        chip=UTS.ADMIN_WEBHOOK_STATE_NOT_SET_UP,
        save_label=UTS.ADMIN_WEBHOOK_SAVE_LABEL,
        save_enabled=True,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_NOT_SET_UP_NOTE,
        has_url=False,
        hint=UTS.ADMIN_WEBHOOK_TEST_HINT,
    ),
    "active": CardCase(
        scenario="active",
        chip=UTS.ADMIN_WEBHOOK_STATE_ACTIVE,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_LABEL,
        save_enabled=True,
        test_enabled=True,
        note="",
    ),
    "app_disabled": CardCase(
        scenario="app_disabled",
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_AND_ENABLE_LABEL,
        save_enabled=True,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_DISABLED_NOTE,
        hint=UTS.ADMIN_WEBHOOK_TEST_HINT,
    ),
    "system_disabled": CardCase(
        scenario="system_disabled",
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_AND_ENABLE_LABEL,
        save_enabled=True,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_DISABLED_NOTE,
        hint=UTS.ADMIN_WEBHOOK_TEST_HINT,
    ),
    "operator_disabled": CardCase(
        scenario="operator_disabled",
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_LABEL,
        save_enabled=False,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_LOCKED_NOTE,
        locked=True,
        hint=UTS.ADMIN_WEBHOOK_LOCKED_HINT,
    ),
    "disabled_pending_app": CardCase(
        scenario="disabled_pending",
        options={"disabled_by": "app"},
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_SAVE_AND_ENABLE_LABEL,
        save_enabled=True,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_DISABLED_PENDING_NOTE,
        has_url=False,
        hint=UTS.ADMIN_WEBHOOK_TEST_HINT,
    ),
    "disabled_pending_operator": CardCase(
        scenario="disabled_pending",
        options={"disabled_by": "operator"},
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_LABEL,
        save_enabled=False,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_LOCKED_NOTE,
        locked=True,
        has_url=False,
        hint=UTS.ADMIN_WEBHOOK_LOCKED_HINT,
    ),
    "disabled_by_null": CardCase(
        scenario="disabled_pending",
        options={"disabled_by": None},
        chip=UTS.ADMIN_WEBHOOK_STATE_DISABLED,
        save_label=UTS.ADMIN_WEBHOOK_REPLACE_LABEL,
        save_enabled=False,
        test_enabled=False,
        note=UTS.ADMIN_WEBHOOK_LOCKED_NOTE,
        locked=True,
        has_url=False,
        hint=UTS.ADMIN_WEBHOOK_LOCKED_HINT,
    ),
}


@pytest.mark.parametrize("case_name", list(CARD_CASES))
def test_card_renders_state_chip_note_and_controls(
    case_name: str,
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub reports a destination in one of the supported states
    WHEN an admin opens the Webhooks page
    THEN the card shows that state's chip, note, label, hint and enabled controls
    """
    case = CARD_CASES[case_name]
    stub.set_scenario(CONTACT, case.scenario, **case.options)
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )

    card = element(page, APL.WEBHOOK_CARD, CONTACT)
    expect(card).to_be_visible()
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(case.chip)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_have_text(case.save_label)
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_enabled(
        enabled=case.save_enabled
    )
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_be_enabled(
        enabled=case.save_enabled
    )
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_enabled(
        enabled=case.test_enabled
    )
    note = element(page, APL.WEBHOOK_NOTE, CONTACT)
    if case.note:
        expect(note).to_contain_text(case.note)
    else:
        expect(note).to_have_count(0)
    expect(element(page, APL.WEBHOOK_LOCKED_BADGE, CONTACT)).to_have_count(
        1 if case.locked else 0
    )
    expect(element(page, APL.WEBHOOK_HAS_URL, CONTACT)).to_have_count(
        1 if case.has_url else 0
    )
    if case.has_url:
        expect(element(page, APL.WEBHOOK_HAS_URL, CONTACT)).to_have_text(
            UTS.ADMIN_WEBHOOK_HAS_URL_LABEL
        )
    hint = element(page, APL.WEBHOOK_HINT, CONTACT)
    if case.hint:
        expect(hint).to_be_visible()
        expect(hint).to_have_text(case.hint)
    else:
        expect(hint).to_be_hidden()
    # The second card is untouched by the first one's scenario
    expect(element(page, APL.WEBHOOK_CHIP, ACTIVITY)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_ACTIVE
    )


def test_disabled_card_shows_the_hub_reason(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a destination the app disabled with a reason
    WHEN an admin opens the page
    THEN the note carries the reason text
    """
    stub.set_scenario(CONTACT, "app_disabled")
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    expect(element(page, APL.WEBHOOK_NOTE, CONTACT)).to_contain_text(
        UTS.ADMIN_WEBHOOK_DISABLED_REASON.format(reason="disabled for test")
    )


def test_unknown_state_card_is_inert_with_try_again(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub returns a state urls4irl does not recognise
    WHEN an admin opens the page
    THEN the card says Unknown, every control is disabled and Try again shows
    """
    stub.set_scenario(CONTACT, "unknown_state")
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    expect(element(page, APL.WEBHOOK_CHIP, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_STATE_UNKNOWN
    )
    expect(element(page, APL.WEBHOOK_SAVE, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TEST, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_URL_INPUT, CONTACT)).to_be_disabled()
    expect(element(page, APL.WEBHOOK_TRY_AGAIN, CONTACT)).to_be_visible()
    expect(element(page, APL.WEBHOOK_HINT, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_UNKNOWN_HINT
    )


@pytest.mark.parametrize("scenario", ["hub_down", "redirect"])
def test_hub_down_on_load_shows_banner_and_no_fake_state(
    scenario: str,
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN the hub cannot be read (503, or a redirect from Access)
    WHEN an admin opens the page
    THEN a banner says so, every card is Unknown and the nav shows no badge
    """
    stub.set_scenario(CONTACT, scenario)
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    banner = page.locator(APL.WEBHOOKS_BANNER)
    expect(banner).to_be_visible()
    expect(banner).to_contain_text(UTS.ADMIN_WEBHOOK_HUB_BANNER)
    for name in (CONTACT, ACTIVITY):
        expect(element(page, APL.WEBHOOK_CHIP, name)).to_have_text(
            UTS.ADMIN_WEBHOOK_STATE_UNKNOWN
        )
        expect(element(page, APL.WEBHOOK_SAVE, name)).to_be_disabled()
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_have_count(0)


def test_nav_order_and_badge_with_a_pending_destination(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN one destination has no webhook yet
    WHEN an admin opens the page
    THEN the nav lists Dashboard, Health, System Operations, Webhooks in order
         and the Webhooks link carries a badge
    """
    stub.set_scenario(ACTIVITY, "not_set_up")
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    ids: list[str] = page.locator(APL.NAV_LINKS).evaluate_all(
        "links => links.map(link => link.id)"
    )
    assert ids[: len(NAV_ORDER_IDS)] == NAV_ORDER_IDS
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_have_count(1)
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_contain_text("1")


def test_no_nav_badge_when_nothing_is_pending(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN both destinations are set up (the badge cache starts empty per test)
    WHEN an admin opens the page
    THEN the Webhooks nav link has no badge
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    expect(page.locator(APL.NAV_WEBHOOKS)).to_be_visible()
    expect(page.locator(APL.NAV_WEBHOOKS_BADGE)).to_have_count(0)


def test_form_contract_url_input_without_name_and_novalidate(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an active card
    WHEN the page loads
    THEN the URL input is type=url with no name, and its form has novalidate
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    url_input = element(page, APL.WEBHOOK_URL_INPUT, CONTACT)
    expect(url_input).to_have_attribute("type", "url")
    assert url_input.get_attribute("name") is None
    assert element(page, APL.WEBHOOK_FORM, CONTACT).get_attribute("novalidate") == ""
    expect(element(page, APL.WEBHOOK_URL_LABEL, CONTACT)).to_have_text(
        UTS.ADMIN_WEBHOOK_URL_LABEL_REPLACE
    )


def test_enter_in_empty_input_shows_message_with_focus_and_no_navigation(
    page: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN an active card with an empty URL input
    WHEN the admin presses Enter in the input
    THEN the result region says to enter a URL and holds focus, there is no
         alert, no hub call and the page URL is unchanged
    """
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    url_before = page.url
    requests_before = len(stub.recorded())
    element(page, APL.WEBHOOK_URL_INPUT, CONTACT).press("Enter")

    result = element(page, APL.WEBHOOK_RESULT, CONTACT)
    expect(result).to_have_text(UTS.ADMIN_WEBHOOK_EMPTY_INPUT)
    assert active_element_id(page) == result_id(CONTACT)
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_hidden()
    assert page.url == url_before
    assert len(stub.recorded()) == requests_before


def test_phone_touch_targets_are_at_least_44px(
    page_mobile_portrait: Page,
    create_test_users,
    provide_app: Flask,
    provide_port: int,
    provide_config: ConfigTestUI,
    stub: HubStub,
) -> None:
    """
    GIVEN a phone-sized viewport and an open stale warning
    WHEN the card is measured
    THEN Replace, Send test, the URL input, Reload and Replace anyway are at
         least 44px tall
    """
    page = page_mobile_portrait
    open_webhooks_page(
        app=provide_app, page=page, port=provide_port, config=provide_config
    )
    stub.make_stale(CONTACT)
    fill_url(page, CONTACT, VALID_WEBHOOK_URL)
    element(page, APL.WEBHOOK_SAVE, CONTACT).click()
    expect(element(page, APL.WEBHOOK_STALE, CONTACT)).to_be_visible()

    for template in (
        APL.WEBHOOK_SAVE,
        APL.WEBHOOK_TEST,
        APL.WEBHOOK_URL_INPUT,
        APL.WEBHOOK_RELOAD,
        APL.WEBHOOK_REPLACE_ANYWAY,
    ):
        height = element_height(element(page, template, CONTACT))
        assert height >= MIN_TOUCH_TARGET_PX, f"{template} is {height}px tall"
    assert active_element_id(page) == stale_id(CONTACT)
