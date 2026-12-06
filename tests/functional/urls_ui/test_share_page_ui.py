import json

import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from tests.functional.locators import SharePageLocators as SPL
from tests.functional.playwright_assert_utils import assert_no_page_errors
from tests.functional.playwright_utils import (
    collect_page_errors,
    current_base_url,
    login_user_to_home_page,
)
from tests.functional.urls_ui.share_target_utils import (
    SHARED_URL,
    share_path,
    user_utub_ids,
)

pytestmark = pytest.mark.create_urls_ui

USER_ID_FOR_TEST = 1


def test_share_page_renders_styled_with_config_and_utub_data(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-in user with UTubs who shares a link
    WHEN /share lands on the standalone /share/add screen against built assets
    THEN the link card is visible and styled, the app config and the embedded UTub
        JSON are present, and no page or console errors occurred
    """
    login_user_to_home_page(app=provide_app, page=page, user_id=USER_ID_FOR_TEST)
    page_errors = collect_page_errors(page=page)
    console_errors: list[str] = []
    page.on(
        "console",
        lambda message: (
            console_errors.append(message.text) if message.type == "error" else None
        ),
    )

    page.goto(f"{current_base_url(page=page)}{share_path()}")

    expect(page).to_have_url(f"{current_base_url(page=page)}/share/add")
    link_card = page.locator(SPL.LINK_CARD)
    expect(link_card).to_be_visible()
    expect(page.locator(SPL.LINK_URL)).to_have_text(SHARED_URL)
    # Styled: share.css gives the panel a visible border (unstyled would be 0px).
    border_width = page.locator(".share-panel").evaluate(
        "element => getComputedStyle(element).borderTopWidth"
    )
    assert border_width == "2px"
    expect(page.locator("#app-config")).to_be_attached()
    embedded = json.loads(page.locator(SPL.UTUBS_DATA).text_content() or "[]")
    assert {utub["id"] for utub in embedded} == set(
        user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST)
    )
    assert_no_page_errors(page_errors=page_errors)
    assert console_errors == []
