import re

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS as UTS
from tests.functional.db_utils import set_utub_locked_state
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_utils import (
    current_base_url,
    login_user_to_home_page,
    login_user_ui,
    wait_until_in_focus,
)
from tests.functional.urls_ui.share_target_utils import (
    SHARED_TITLE,
    SHARED_URL,
    expect_form_prefilled,
    open_share,
    pickable_utub_ids,
    record_utub_fetches,
    share_path,
    user_utub_ids,
    utub_row,
)
from tests.functional.utubs_ui.playwright_utils import create_utub

pytestmark = pytest.mark.create_urls_ui

USER_ID_FOR_TEST = 1
NEW_UTUB_NAME = "Shared Link Target"


def _login_and_share(*, app: Flask, page: Page) -> list[int]:
    login_user_to_home_page(app=app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)
    return user_utub_ids(app=app, user_id=USER_ID_FOR_TEST)


def _create_utub_while_choosing(*, page: Page) -> int:
    """Create a UTub from the chooser and return its id. It becomes both the
    active UTub and the pick."""
    create_utub(page=page, utub_name=NEW_UTUB_NAME, utub_description="")
    page.locator(HPL.BUTTON_UTUB_SUBMIT_CREATE).click()
    picked = page.locator(HPL.SHARE_PICKED_UTUB)
    expect(picked).to_have_count(1)
    expect(picked).to_have_class(re.compile(r"(^|\s)active(\s|$)"))
    return int(picked.get_attribute("utubid") or "0")


def test_share_confirm_prefills_form_and_adds_url(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-in user with several UTubs who shares a link
    WHEN they pick a UTub and press Confirm
    THEN the banner shows the link, Confirm names the pick, the add-URL form opens
        prefilled with the link and title, and submitting adds the card
    """
    utub_ids = _login_and_share(app=provide_app, page=page)
    target_id = utub_ids[0]

    expect(page.locator(HPL.SHARE_URL)).to_have_text(SHARED_URL)
    confirm = page.locator(HPL.SHARE_CONFIRM)
    expect(confirm).to_have_attribute("aria-disabled", "true")
    expect(confirm).to_contain_text(UTS.SHARE_TARGET_CONFIRM_PICK)

    utub_row(page=page, utub_id=target_id).click()
    expect(confirm).not_to_have_attribute("aria-disabled", "true")
    expect(confirm).to_contain_text(UTS.SHARE_TARGET_CONFIRM_ADD_TO)
    confirm.click()

    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(target_id)
    )
    expect(page.locator(HPL.SHARE_BANNER)).to_be_hidden()
    expect(page.locator(HPL.SHARE_CHOOSING_BODY)).to_have_count(0)
    wait_until_in_focus(page=page, css_selector=HPL.INPUT_URL_TITLE_CREATE)

    page.locator(HPL.BUTTON_URL_SUBMIT_CREATE).click()
    expect(page.locator(HPL.WRAP_URL_CREATE)).to_be_hidden()
    expect(page.locator(HPL.ROWS_URLS)).to_have_count(1)
    expect(page.locator(HPL.ROWS_URLS).locator(HPL.URL_TITLE_READ)).to_have_text(
        SHARED_TITLE
    )


def test_share_cancel_hides_banner_and_rows_select_normally(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the share chooser is showing
    WHEN the user presses Cancel
    THEN the banner hides and clicking a UTub row selects it as usual
    """
    utub_ids = _login_and_share(app=provide_app, page=page)

    page.locator(HPL.SHARE_CANCEL).click()
    expect(page.locator(HPL.SHARE_BANNER)).to_be_hidden()
    expect(page.locator(HPL.SHARE_CHOOSING_BODY)).to_have_count(0)

    utub_row(page=page, utub_id=utub_ids[0]).click()
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(utub_ids[0])
    )
    expect(page.locator(HPL.WRAP_URL_CREATE)).to_be_hidden()


def test_share_without_link_shows_notice_and_no_banner(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-in user
    WHEN they share text that holds no link
    THEN /home shows the no-link notice and no chooser banner
    """
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    page.goto(f"{current_base_url(page=page)}/share?text=just+words")
    page.wait_for_url("**/home")

    notice = page.locator(HPL.SHARE_NO_LINK_NOTICE)
    expect(notice).to_be_visible()
    expect(notice).to_contain_text(UTS.SHARE_TARGET_NO_LINK_NOTICE)
    expect(page.locator(HPL.SHARE_BANNER)).to_have_count(0)


def test_share_signed_out_logs_in_then_shows_chooser(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-out user who shares a link
    WHEN they land on the splash page and log in
    THEN /home shows the chooser banner for that link
    """
    page.goto(f"{current_base_url(page=page)}{share_path()}")
    page.wait_for_load_state("load")

    login_user_ui(page=page).press("Enter")
    page.wait_for_url("**/home")

    expect(page.locator(HPL.SHARE_BANNER)).to_be_visible()
    expect(page.locator(HPL.SHARE_URL)).to_have_text(SHARED_URL)


def test_share_with_no_utubs_shows_create_first_message(
    page: Page, create_test_users, provide_app: Flask
):
    """
    GIVEN a user with no UTubs who shares a link
    WHEN the chooser opens
    THEN it asks them to create a UTub first and focus sits on Cancel
    """
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)

    expect(page.locator(HPL.SHARE_NO_UTUBS)).to_have_text(UTS.SHARE_TARGET_NO_UTUBS)
    wait_until_in_focus(page=page, css_selector=HPL.SHARE_CANCEL)


def test_share_with_all_utubs_locked_shows_all_locked_message(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a user whose UTubs are all locked
    WHEN the chooser opens
    THEN it shows the all-locked message and focus sits on Cancel
    """
    for utub_id in user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST):
        set_utub_locked_state(provide_app, utub_id, True)
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)

    expect(page.locator(HPL.SHARE_NO_UTUBS)).to_have_text(UTS.SHARE_TARGET_ALL_LOCKED)
    wait_until_in_focus(page=page, css_selector=HPL.SHARE_CANCEL)


def test_share_locked_row_is_not_pickable_by_click_or_key(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN one of the user's UTubs is locked
    WHEN the chooser opens and the user clicks it or presses Space/Enter on it
    THEN it is never picked, and its Locked note is hidden from assistive tech
    """
    locked_id = user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST)[1]
    set_utub_locked_state(provide_app, locked_id, True)
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)

    locked_row = utub_row(page=page, utub_id=locked_id)
    expect(locked_row).to_have_attribute("aria-disabled", "true")
    expect(locked_row.locator(HPL.SHARE_LOCKED_NOTE)).to_have_attribute(
        "aria-hidden", "true"
    )

    locked_row.click(force=True)
    locked_row.focus()
    page.keyboard.press("Space")
    page.keyboard.press("Enter")
    # A pick on a pickable row afterwards proves the earlier input was handled
    # (and ignored) rather than not yet processed.
    pickable = pickable_utub_ids(page=page)
    utub_row(page=page, utub_id=pickable[0]).click()
    picked = page.locator(HPL.SHARE_PICKED_UTUB)
    expect(picked).to_have_count(1)
    expect(picked).to_have_attribute("utubid", str(pickable[0]))
    expect(locked_row).to_have_attribute("aria-checked", "false")


def test_share_keyboard_pick_and_confirm_loads_no_stray_utub(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a chooser with a locked row between pickable rows
    WHEN the user arrows down, then presses Enter on the picked row
    THEN the arrow skips the locked row, the prefilled form opens, and the Enter
        keyup loads no UTub other than the picked one
    """
    utub_ids = user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST)
    set_utub_locked_state(provide_app, utub_ids[1], True)
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)
    fetched = record_utub_fetches(page=page)

    pickable = pickable_utub_ids(page=page)
    assert len(pickable) >= 2
    assert utub_ids[1] not in pickable
    wait_until_in_focus(
        page=page, css_selector=f"{HPL.SELECTORS_UTUB}[utubid='{pickable[0]}']"
    )

    page.keyboard.press("ArrowDown")
    wait_until_in_focus(
        page=page, css_selector=f"{HPL.SELECTORS_UTUB}[utubid='{pickable[1]}']"
    )
    expect(page.locator(HPL.SHARE_PICKED_UTUB)).to_have_attribute(
        "utubid", str(pickable[1])
    )

    page.keyboard.press("Enter")
    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(pickable[1])
    )
    page.wait_for_load_state("networkidle")
    assert set(fetched) == {pickable[1]}


@pytest.mark.parametrize("origin", ["row", "cancel", "confirm"])
def test_share_escape_cancels_from_row_and_buttons(
    page: Page, create_test_utubmembers, provide_app: Flask, origin: str
):
    """
    GIVEN the chooser with a UTub picked
    WHEN the user presses Escape from a row, Cancel or Confirm
    THEN the chooser closes and focus lands on the first UTub row
    """
    utub_ids = _login_and_share(app=provide_app, page=page)
    utub_row(page=page, utub_id=utub_ids[0]).click()
    if origin == "row":
        utub_row(page=page, utub_id=utub_ids[0]).focus()
    elif origin == "cancel":
        page.locator(HPL.SHARE_CANCEL).focus()
    else:
        page.locator(HPL.SHARE_CONFIRM).focus()

    page.keyboard.press("Escape")

    expect(page.locator(HPL.SHARE_BANNER)).to_be_hidden()
    expect(page.locator(HPL.SHARE_CHOOSING_BODY)).to_have_count(0)
    wait_until_in_focus(page=page, css_selector=f"{HPL.SELECTORS_UTUB} >> nth=0")


def test_share_enter_on_cancel_exits_without_loading_a_utub(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the chooser is showing
    WHEN the user presses Enter on Cancel
    THEN it exits, focus lands on the first row and the Enter keyup loads no UTub
    """
    _login_and_share(app=provide_app, page=page)
    fetched = record_utub_fetches(page=page)

    page.locator(HPL.SHARE_CANCEL).focus()
    page.keyboard.press("Enter")

    expect(page.locator(HPL.SHARE_BANNER)).to_be_hidden()
    wait_until_in_focus(page=page, css_selector=f"{HPL.SELECTORS_UTUB} >> nth=0")
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_count(0)
    page.wait_for_load_state("networkidle")
    assert fetched == []


def test_share_enter_on_confirm_prefills_form_and_loads_no_stray_utub(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a UTub is picked in the chooser
    WHEN the user focuses Confirm and presses Enter
    THEN the prefilled form opens and the Enter keyup loads only the picked UTub
    """
    utub_ids = _login_and_share(app=provide_app, page=page)
    utub_row(page=page, utub_id=utub_ids[0]).click()
    fetched = record_utub_fetches(page=page)

    page.locator(HPL.SHARE_CONFIRM).focus()
    page.keyboard.press("Enter")

    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(utub_ids[0])
    )
    page.wait_for_load_state("networkidle")
    assert set(fetched) <= {utub_ids[0]}


def test_share_create_utub_while_choosing_keeps_layout_and_toggles_inert(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the chooser is open and the user created a UTub from it (now active)
    WHEN they try to collapse the UTub deck and the LHS, or open cross-UTub search
    THEN the banner and rows stay visible and those toggles are aria-disabled
    """
    _login_and_share(app=provide_app, page=page)
    _create_utub_while_choosing(page=page)

    for toggle in (
        HPL.HEADER_AND_CARET_UTUB_DECK,
        HPL.LHS_TOGGLE_SEAM_BTN,
        HPL.CROSS_SEARCH_TRIGGER,
    ):
        control = page.locator(toggle)
        expect(control).to_have_attribute("aria-disabled", "true")
        control.dispatch_event("click")

    expect(page.locator(HPL.SHARE_BANNER)).to_be_visible()
    expect(page.locator(HPL.SELECTORS_UTUB).first).to_be_visible()
    expect(page.locator(HPL.SHARE_CHOOSING_BODY)).to_have_count(1)


def test_share_confirm_is_blocked_while_utub_create_form_is_open(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a UTub is picked in the chooser
    WHEN the user opens the create-UTub form and a submit fails validation
    THEN Confirm stays aria-disabled while the form is visible
    """
    utub_ids = _login_and_share(app=provide_app, page=page)
    utub_row(page=page, utub_id=utub_ids[0]).click()
    confirm = page.locator(HPL.SHARE_CONFIRM)
    expect(confirm).not_to_have_attribute("aria-disabled", "true")

    page.locator(HPL.BUTTON_UTUB_CREATE).click()
    expect(page.locator(HPL.CREATE_UTUB_WRAP)).to_be_visible()
    expect(confirm).to_have_attribute("aria-disabled", "true")

    page.locator(HPL.BUTTON_UTUB_SUBMIT_CREATE).click()
    expect(page.locator(HPL.CREATE_UTUB_WRAP)).to_be_visible()
    expect(confirm).to_have_attribute("aria-disabled", "true")


def test_share_confirm_on_already_active_utub_prefills_without_refetch(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the user created a UTub from the chooser, so it is the active UTub
    WHEN they press Confirm
    THEN the form is prefilled and no second UTub fetch fires
    """
    _login_and_share(app=provide_app, page=page)
    new_id = _create_utub_while_choosing(page=page)
    page.wait_for_load_state("networkidle")
    fetched = record_utub_fetches(page=page)

    page.locator(HPL.SHARE_CONFIRM).click()

    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(new_id)
    )
    assert fetched == []
