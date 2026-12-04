import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_utils import (
    current_base_url,
    login_user_to_home_page,
    wait_until_in_focus,
)

pytestmark = pytest.mark.home_ui

_USER_ID_FOR_TEST = 1
_NO_LINK_SHARE_PATH = "/share?text=words+without+a+link"
_NOTICE = "#ShareNoLinkNotice"
_NOTICE_DISMISS = "#ShareNoLinkNotice [data-bs-dismiss='alert']"
_BODY_PATH = "/home"


def _share_without_link_and_land_on_home(*, page: Page, app: Flask) -> None:
    login_user_to_home_page(app=app, page=page, user_id=_USER_ID_FOR_TEST)
    page.goto(f"{current_base_url(page=page)}{_NO_LINK_SHARE_PATH}")
    page.wait_for_url(f"**{_BODY_PATH}")
    expect(page.locator(_NOTICE)).to_be_visible()
    expect(page.locator(_NOTICE)).to_contain_text(
        UI_TEST_STRINGS.SHARE_TARGET_NO_LINK_NOTICE
    )


def _dismiss(*, page: Page, by_keyboard: bool) -> None:
    dismiss_button = page.locator(_NOTICE_DISMISS)
    if by_keyboard:
        dismiss_button.focus()
        page.keyboard.press("Enter")
    else:
        dismiss_button.click()
    expect(page.locator(_NOTICE)).to_have_count(0)


@pytest.mark.parametrize("by_keyboard", [False, True], ids=["mouse", "keyboard"])
def test_dismiss_no_link_notice_focuses_first_utub(
    page: Page, create_test_users, create_test_utubs, provide_app: Flask, by_keyboard
):
    """
    GIVEN a user with UTubs who shared text containing no link
    WHEN they dismiss the warning notice by mouse or by keyboard
    THEN the notice is gone and focus lands on the first UTub row
    """
    _share_without_link_and_land_on_home(page=page, app=provide_app)

    _dismiss(page=page, by_keyboard=by_keyboard)

    wait_until_in_focus(page=page, css_selector=f"{HPL.SELECTORS_UTUB} >> nth=0")


@pytest.mark.parametrize("by_keyboard", [False, True], ids=["mouse", "keyboard"])
def test_dismiss_no_link_notice_without_utubs_focuses_create_button(
    page: Page, create_test_users, provide_app: Flask, by_keyboard
):
    """
    GIVEN a user with no UTubs who shared text containing no link
    WHEN they dismiss the warning notice by mouse or by keyboard
    THEN the notice is gone and focus lands on the create-UTub button
    """
    _share_without_link_and_land_on_home(page=page, app=provide_app)

    _dismiss(page=page, by_keyboard=by_keyboard)

    wait_until_in_focus(page=page, css_selector=HPL.BUTTON_UTUB_CREATE)


def test_no_link_notice_does_not_return_after_reload(
    page: Page, create_test_users, provide_app: Flask
):
    """
    GIVEN a no-link notice that was just shown
    WHEN the page reloads
    THEN the notice is not shown again (the stash was consumed)
    """
    _share_without_link_and_land_on_home(page=page, app=provide_app)

    page.reload()
    page.wait_for_load_state("load")

    expect(page.locator(_NOTICE)).to_have_count(0)
