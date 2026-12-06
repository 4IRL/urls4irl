import json
import re

import pytest
from flask import Flask
from playwright.sync_api import Locator, Page, expect

from tests.functional.db_utils import (
    create_many_utubs_for_share_picker,
    set_utub_locked_state,
)
from tests.functional.locators import SharePageLocators as SPL
from tests.functional.locators import SplashPageLocators as SplashLocators
from tests.functional.playwright_assert_utils import assert_no_page_errors
from tests.functional.playwright_utils import (
    collect_page_errors,
    current_base_url,
    input_login_fields,
    login_user_to_home_page,
)
from tests.functional.urls_ui.share_target_utils import (
    SHARED_TITLE,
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


def _open_share_screen(*, app: Flask, page: Page) -> None:
    login_user_to_home_page(app=app, page=page, user_id=USER_ID_FOR_TEST)
    page.goto(f"{current_base_url(page=page)}{share_path()}")
    expect(page.locator(SPL.LINK_CARD)).to_be_visible()


def _pick_first_row_and_save(*, page: Page) -> int:
    first_row = page.locator(SPL.UTUB_ROW).first
    utub_id = int(first_row.get_attribute("data-utub-id") or "0")
    first_row.click()
    expect(page.locator(SPL.FORM)).to_be_visible()
    expect(page.locator(SPL.TITLE_INPUT)).to_have_value(SHARED_TITLE)
    page.locator(SPL.SAVE).click()
    return utub_id


def test_share_page_picker_lists_users_utubs(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-in user with UTubs who shares a link
    WHEN the share screen loads
    THEN the picker lists exactly the user's UTubs and the form is hidden until a pick
    """
    _open_share_screen(app=provide_app, page=page)

    rows = page.locator(SPL.UTUB_ROW)
    listed = {
        int(rows.nth(index).get_attribute("data-utub-id") or "0")
        for index in range(rows.count())
    }
    assert listed == set(user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST))
    expect(page.locator(SPL.FORM)).to_be_hidden()
    expect(page.locator(SPL.SAVE)).to_have_attribute("aria-disabled", "true")


def test_share_page_pick_save_shows_saved_and_clears_stash(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-in user on the share screen
    WHEN they pick a UTub and save
    THEN the Saved view appears with the Open link to that UTub, and reloading
        /share/add shows the no-link card (the save cleared the stash)
    """
    _open_share_screen(app=provide_app, page=page)
    utub_id = _pick_first_row_and_save(page=page)

    expect(page.locator(SPL.SAVED)).to_be_visible()
    expect(page.locator(SPL.HEADING)).to_be_focused()
    expect(page.locator(SPL.OPEN)).to_have_attribute("href", f"/home?UTubID={utub_id}")
    expect(page.locator(SPL.CLOSE_HINT)).to_be_hidden()

    page.reload()
    expect(page.locator(SPL.NO_LINK_CARD)).to_be_visible()


def test_share_page_done_with_stubbed_close_shows_fallback_hint(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the Saved view
    WHEN Done is pressed and window.close leaves the window open
    THEN the fallback hint is revealed
    """
    _open_share_screen(app=provide_app, page=page)
    page.evaluate("window.close = () => undefined")
    _pick_first_row_and_save(page=page)
    expect(page.locator(SPL.SAVED)).to_be_visible()

    page.locator(SPL.DONE).click()

    expect(page.locator(SPL.CLOSE_HINT)).to_be_visible()


@pytest.mark.mobile_ui
def test_share_page_touch_pick_does_not_focus_title(
    page_mobile_portrait: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a touch phone on the share screen
    WHEN a picker row is tapped
    THEN the form is visible and the title input does not take focus
        (the soft keyboard would cover the form)
    """
    page = page_mobile_portrait
    _open_share_screen(app=provide_app, page=page)

    page.locator(SPL.UTUB_ROW).first.tap()

    expect(page.locator(SPL.FORM)).to_be_visible()
    focused_id = page.evaluate("document.activeElement && document.activeElement.id")
    assert focused_id != "ShareTitle"


def _row(*, page: Page, utub_id: int) -> Locator:
    return page.locator(f"{SPL.UTUB_ROW}[data-utub-id='{utub_id}']")


def _rendered_ids(*, page: Page) -> list[int]:
    rows = page.locator(SPL.UTUB_ROW)
    return [
        int(rows.nth(index).get_attribute("data-utub-id") or "0")
        for index in range(rows.count())
    ]


def _wait_for_stash_cleared(*, page: Page) -> None:
    """Revisit /share/add until the no-link card shows. The Done/Open clear is a
    fire-and-forget keepalive request by design, so it may land just after the
    navigation that triggered it; the stash is only guaranteed to be gone shortly
    after, never synchronously."""
    for _ in range(10):
        page.goto(f"{current_base_url(page=page)}/share/add")
        if page.locator(SPL.NO_LINK_CARD).count() == 1:
            break
        page.wait_for_timeout(200)
    expect(page.locator(SPL.NO_LINK_CARD)).to_be_visible()


def test_share_page_picker_caps_chunk_pins_first_and_shows_more(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a user with more than 20 UTubs, some pinned and some locked
    WHEN the share screen loads, the user searches, then presses Show more
    THEN pinned rows sort first, only 20 rows render, search finds a UTub beyond
        the first chunk, and Show more appends the rest
    """
    created = create_many_utubs_for_share_picker(
        provide_app,
        user_id=USER_ID_FOR_TEST,
        total=30,
        pinned_count=2,
        locked_count=2,
    )
    _open_share_screen(app=provide_app, page=page)

    initial = _rendered_ids(page=page)
    assert len(initial) == 20
    assert set(initial[:2]) == set(created["pinned"])
    expect(page.locator(SPL.SHOW_MORE)).to_be_visible()

    beyond = next(utub_id for utub_id in created["all"] if utub_id not in initial)
    beyond_name = f"ShareUtub {created['all'].index(beyond):02d}"
    page.locator(SPL.SEARCH).fill(beyond_name)
    expect(_row(page=page, utub_id=beyond)).to_be_visible()
    expect(page.locator(SPL.UTUB_ROW)).to_have_count(1)

    page.locator(SPL.SEARCH).fill("no such utub zzz")
    expect(page.locator(SPL.NO_MATCHES)).to_be_visible()

    page.locator(SPL.SEARCH).fill("")
    expect(page.locator(SPL.UTUB_ROW)).to_have_count(20)
    page.locator(SPL.SHOW_MORE).click()
    assert len(_rendered_ids(page=page)) > 20
    expect(_row(page=page, utub_id=beyond)).to_be_attached()


def test_share_page_locked_row_is_disabled(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a UTub the user is in that is locked
    WHEN the share screen loads and the locked row is clicked
    THEN the row is aria-disabled and no form opens
    """
    utub_id = user_utub_ids(app=provide_app, user_id=USER_ID_FOR_TEST)[0]
    set_utub_locked_state(provide_app, utub_id, True)
    _open_share_screen(app=provide_app, page=page)

    row = _row(page=page, utub_id=utub_id)
    expect(row).to_have_attribute("aria-disabled", "true")
    # Playwright's click waits for "enabled"; an aria-disabled row never is, so
    # dispatch the click the way a user's tap would reach the handler.
    row.dispatch_event("click")
    expect(page.locator(SPL.FORM)).to_be_hidden()


def test_share_page_forced_locked_save_shows_message_and_clears_pick(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a picked UTub that gets locked after the page loaded
    WHEN Save is pressed
    THEN the form-level note is focused, the row is aria-disabled and the form collapses
    """
    _open_share_screen(app=provide_app, page=page)
    first_row = page.locator(SPL.UTUB_ROW).first
    utub_id = int(first_row.get_attribute("data-utub-id") or "0")
    first_row.click()
    expect(page.locator(SPL.FORM)).to_be_visible()
    set_utub_locked_state(provide_app, utub_id, True)

    page.locator(SPL.SAVE).click()

    expect(page.locator(SPL.FORM_NOTE)).to_be_visible()
    expect(page.locator(SPL.FORM_NOTE)).to_be_focused()
    expect(_row(page=page, utub_id=utub_id)).to_have_attribute("aria-disabled", "true")
    expect(page.locator(SPL.FORM)).to_be_hidden()


def test_share_page_duplicate_shows_open_link_that_clears_stash(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a link already saved into a UTub
    WHEN the same link is shared again and saved to that UTub
    THEN the duplicate note offers "Open in <UTub>", and following it clears the stash
    """
    _open_share_screen(app=provide_app, page=page)
    utub_id = _pick_first_row_and_save(page=page)
    expect(page.locator(SPL.SAVED)).to_be_visible()

    page.goto(f"{current_base_url(page=page)}{share_path()}")
    expect(page.locator(SPL.LINK_CARD)).to_be_visible()
    _row(page=page, utub_id=utub_id).click()
    page.locator(SPL.SAVE).click()

    link = page.locator(f"{SPL.FORM_NOTE} a")
    expect(link).to_be_visible()
    expect(page.locator(SPL.FORM_NOTE)).to_be_focused()
    expect(link).to_have_attribute("href", f"/home?UTubID={utub_id}")

    # The stash clear (POST /share/done) is fire-and-forget and races the /home
    # request the link navigates to: sessions are server-side read-modify-write,
    # so a /home that read the session before the clear landed writes the stash
    # back and it never clears. Hold the /home request until the clear responded.
    clear_responded: list[bool] = []
    page.on(
        "response",
        lambda response: (
            clear_responded.append(True)
            if response.url.endswith("/share/done")
            else None
        ),
    )

    def _hold_home_until_cleared(route) -> None:
        for _ in range(100):
            if clear_responded:
                break
            page.wait_for_timeout(50)
        route.continue_()

    page.route("**/home?UTubID=*", _hold_home_until_cleared)
    link.click()
    expect(page).to_have_url(re.compile(rf"/home\?UTubID={utub_id}"))

    _wait_for_stash_cleared(page=page)
    expect(page.locator(SPL.OPEN_APP)).to_be_visible()


def test_share_page_signed_out_detour_keeps_link_out_of_url(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN a signed-out user who shares a link
    WHEN they land on the splash, log in, and come back
    THEN the URL never carries the link and /share/add shows the form populated
    """
    base_url = current_base_url(page=page)
    page.goto(f"{base_url}{share_path()}")

    assert "example.com" not in page.url
    assert "next=%2Fshare%2Fadd" in page.url or "next=/share/add" in page.url

    # The splash opens the login modal itself for a share detour.
    expect(page.locator(SplashLocators.LOGIN_MODAL)).to_be_visible()
    expect(page.locator("#ShareLinkWaitingNote")).to_be_visible()
    expect(page.locator("#GoogleOAuthLogin")).to_have_attribute(
        "href", re.compile(r"next=(%2F|/)share(%2F|/)add$")
    )
    password_input = input_login_fields(page=page)
    password_input.press("Enter")

    expect(page).to_have_url(f"{base_url}/share/add")
    expect(page.locator(SPL.LINK_URL)).to_have_text(SHARED_URL)
    page.locator(SPL.UTUB_ROW).first.click()
    expect(page.locator(SPL.TITLE_INPUT)).to_have_value(SHARED_TITLE)


def test_share_page_done_then_reload_shows_no_link(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the Saved view
    WHEN Done is pressed and the page is reloaded
    THEN the no-link card is shown (the stash is gone)
    """
    _open_share_screen(app=provide_app, page=page)
    page.evaluate("window.close = () => undefined")
    _pick_first_row_and_save(page=page)
    page.locator(SPL.DONE).click()
    expect(page.locator(SPL.CLOSE_HINT)).to_be_visible()

    page.reload()

    expect(page.locator(SPL.NO_LINK_CARD)).to_be_visible()


def test_share_page_open_then_reload_shows_no_link(
    page: Page, create_test_utubmembers, provide_app: Flask
):
    """
    GIVEN the Saved view
    WHEN Open is followed and /share/add is visited again
    THEN the no-link card is shown (the stash is gone)
    """
    _open_share_screen(app=provide_app, page=page)
    utub_id = _pick_first_row_and_save(page=page)
    page.locator(SPL.OPEN).click()
    expect(page).to_have_url(re.compile(rf"/home\?UTubID={utub_id}"))

    _wait_for_stash_cleared(page=page)
