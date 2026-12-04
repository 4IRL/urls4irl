from __future__ import annotations

import re

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.models.utub_urls import Utub_Urls
from backend.utils.strings.url_strs import URL_REVIVED_FROM_TRASH
from tests.functional.db_utils import (
    add_tags_to_utub_url,
    get_utub_this_user_created,
    trash_utub_url,
)
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_assert_utils import assert_panel_visibility_mobile
from tests.functional.playwright_login_utils import (
    login_user_and_select_utub_by_utubid_mobile,
)
from tests.functional.playwright_utils import (
    Decks,
    get_url_row_by_id,
    login_user_to_home_page,
)
from tests.functional.urls_ui.playwright_utils import create_url
from tests.functional.urls_ui.share_target_utils import (
    expect_form_prefilled,
    open_share,
    record_utub_fetches,
    user_utub_ids,
    utub_row,
)
from tests.functional.utubs_ui.playwright_utils import create_utub

pytestmark = [pytest.mark.urls_ui, pytest.mark.mobile_ui]

USER_ID_FOR_TEST = 1


def test_mobile_readd_trashed_url_shows_restored_banner(
    page_mobile_portrait: Page, create_test_urls, provide_app: Flask
):
    """
    GIVEN a UTub holding a trashed URL that carried two tags, at a mobile viewport
    WHEN the user adds the same URL string through the create form
    THEN the trashed card is revived in place with both tag badges, and the
        success outcome banner reporting the restore is visible and fits inside
        the viewport width (no horizontal overflow)
    """
    page = page_mobile_portrait
    app = provide_app
    utub_id = get_utub_this_user_created(app, USER_ID_FOR_TEST).id
    with app.app_context():
        utub_url: Utub_Urls = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id
        ).first()
        utub_url_id = utub_url.id
        url_string = utub_url.standalone_url.url_string

    tag_ids = add_tags_to_utub_url(
        app, utub_id, utub_url_id, USER_ID_FOR_TEST, ["mrevivea", "mreviveb"]
    )
    trash_utub_url(app, utub_url_id, USER_ID_FOR_TEST, tag_ids)

    login_user_and_select_utub_by_utubid_mobile(
        app=app, page=page, user_id=USER_ID_FOR_TEST, utub_id=utub_id
    )
    assert_panel_visibility_mobile(page=page, visible_deck=Decks.URLS)
    expect(page.locator(f"{HPL.ROWS_URLS}[utuburlid='{utub_url_id}']")).to_have_count(0)

    create_url(page=page, url_title="Mobile Revived", url_string=url_string)

    # Revived in place under the trashed row's id, tags intact.
    url_row = get_url_row_by_id(page=page, utub_url_id=utub_url_id)
    expect(page.locator(f"{HPL.ROWS_URLS}[utuburlid='{utub_url_id}']")).to_have_count(1)
    expect(url_row.locator(HPL.TAG_BADGES)).to_have_count(2)

    banner = page.locator(HPL.URL_OUTCOME_BANNER)
    expect(banner).to_be_visible()
    expect(banner).to_have_class(re.compile(r"(^|\s)success(\s|$)"))
    expect(page.locator(HPL.URL_OUTCOME_BANNER_MESSAGE)).to_have_text(
        URL_REVIVED_FROM_TRASH
    )

    # The banner must sit fully inside the mobile viewport horizontally.
    viewport = page.viewport_size
    assert viewport is not None
    box = banner.bounding_box()
    assert box is not None
    assert box["x"] >= 0
    assert box["x"] + box["width"] <= viewport["width"]


def _mobile_login_and_share(*, app: Flask, page: Page) -> list[int]:
    login_user_to_home_page(app=app, page=page, user_id=USER_ID_FOR_TEST)
    open_share(page=page)
    return user_utub_ids(app=app, user_id=USER_ID_FOR_TEST)


def _expect_nav_buttons_present(*, page: Page) -> None:
    """The mobile deck-nav buttons live in the collapsed navbar menu, so
    'present' means not marked `hidden` (the UTub-list state)."""
    for nav_button in (
        HPL.MOBILE_NAV_MEMBERS,
        HPL.MOBILE_NAV_TAGS,
        HPL.MOBILE_NAV_URLS,
    ):
        expect(page.locator(nav_button)).not_to_have_class(
            re.compile(r"(^|\s)hidden(\s|$)")
        )


def _mobile_create_utub_while_choosing(*, page: Page) -> int:
    create_utub(page=page, utub_name="Mobile Share Target", utub_description="")
    page.locator(HPL.BUTTON_UTUB_SUBMIT_CREATE).click()
    picked = page.locator(HPL.SHARE_PICKED_UTUB)
    expect(picked).to_have_count(1)
    expect(picked).to_have_class(re.compile(r"(^|\s)active(\s|$)"))
    return int(picked.get_attribute("utubid") or "0")


def test_mobile_share_confirm_moves_to_url_panel_with_form_prefilled(
    page_mobile_portrait: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a shared link and the chooser on the mobile UTub panel
    WHEN the user picks a UTub and confirms
    THEN the URL panel shows with the add-URL form prefilled
    """
    page = page_mobile_portrait
    utub_ids = _mobile_login_and_share(app=provide_app, page=page)
    assert_panel_visibility_mobile(page=page, visible_deck=Decks.UTUBS)
    expect(page.locator(HPL.SHARE_BANNER)).to_be_visible()

    utub_row(page=page, utub_id=utub_ids[0]).click()
    page.locator(HPL.SHARE_CONFIRM).click()

    assert_panel_visibility_mobile(page=page, visible_deck=Decks.URLS)
    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(utub_ids[0])
    )


def test_mobile_share_create_utub_then_confirm_uses_active_branch(
    page_mobile_portrait: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the user created a UTub from the mobile chooser
    WHEN the UTub list panel is shown again and they confirm
    THEN the nav buttons were present, the URL panel shows with the form
        prefilled, and no second UTub fetch fired
    """
    page = page_mobile_portrait
    _mobile_login_and_share(app=provide_app, page=page)
    new_id = _mobile_create_utub_while_choosing(page=page)

    assert_panel_visibility_mobile(page=page, visible_deck=Decks.UTUBS)
    _expect_nav_buttons_present(page=page)

    page.wait_for_load_state("networkidle")
    fetched = record_utub_fetches(page=page)
    page.locator(HPL.SHARE_CONFIRM).click()

    assert_panel_visibility_mobile(page=page, visible_deck=Decks.URLS)
    expect_form_prefilled(page=page)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(new_id)
    )
    assert fetched == []


def test_mobile_share_cancel_after_create_keeps_nav_and_active_row_tappable(
    page_mobile_portrait: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the user created a UTub from the mobile chooser
    WHEN they cancel the chooser
    THEN the nav buttons stay visible and tapping the active row opens its URLs
    """
    page = page_mobile_portrait
    _mobile_login_and_share(app=provide_app, page=page)
    new_id = _mobile_create_utub_while_choosing(page=page)

    page.locator(HPL.SHARE_CANCEL).click()

    expect(page.locator(HPL.SHARE_BANNER)).to_be_hidden()
    _expect_nav_buttons_present(page=page)
    expect(page.locator(HPL.SHARE_CHOOSING_BODY)).to_have_count(0)
    utub_row(page=page, utub_id=new_id).click()
    assert_panel_visibility_mobile(page=page, visible_deck=Decks.URLS)
    expect(page.locator(HPL.SELECTOR_SELECTED_UTUB)).to_have_attribute(
        "utubid", str(new_id)
    )
