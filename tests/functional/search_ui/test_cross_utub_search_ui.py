import pytest
from flask import Flask
from playwright.sync_api import Page, expect

from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS as UTS
from tests.functional.db_utils import create_test_cross_utub_searchable_data
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_utils import (
    clear_then_send_keys,
    login_user_to_home_page,
    wait_then_click_element,
    wait_then_get_element,
    wait_until_hidden,
    wait_until_in_focus,
    wait_until_visible_css_selector,
)
from tests.functional.search_ui.playwright_utils import (
    open_cross_search_settings,
    open_cross_search_via_shortcut,
    open_cross_search_via_trigger,
    type_cross_search_query,
    wait_for_cross_search_group_count,
    wait_for_cross_search_history,
    wait_for_cross_search_no_results,
    wait_for_cross_search_results,
)

pytestmark = pytest.mark.search_ui

USER_ID_FOR_TEST = 1
QUERY_TERM = UTS.CROSS_SEARCH_QUERY_TERM
NO_MATCH_TERM = UTS.CROSS_SEARCH_NO_MATCH_TERM
# Floor for the mobile search-input rendered width: comfortably above the broken
# ~28px single-row collapse, but below the ~388px a full-width input yields on the
# 420px mobile-portrait viewport, leaving slack for padding/rounding.
MOBILE_INPUT_MIN_WIDTH_PX = 200
# 44px (2.75rem) minimum touch-target dimension.
MOBILE_TOUCH_TARGET_MIN_PX = 44


@pytest.fixture
def logged_in_with_cross_search_data(create_test_users, provide_app: Flask):
    """Seeds the two-UTub cross-search scenario and logs the user into /home."""
    app = provide_app
    seeded = create_test_cross_utub_searchable_data(app, USER_ID_FOR_TEST)
    yield app, seeded


def _login(*, app: Flask, page: Page) -> None:
    login_user_to_home_page(app=app, page=page, user_id=USER_ID_FOR_TEST)
    # The cross-search trigger only un-hides once initCrossUtubSearch() runs and
    # the synchronously-loaded UTub state is non-empty; wait for the UTub deck to
    # have rendered selectors so the module has initialized.
    wait_until_visible_css_selector(page=page, css_selector=HPL.SELECTORS_UTUB)


def test_trigger_opens_cross_search_and_focuses_input(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN a logged-in user with >=1 UTub
    WHEN they click the navbar cross-search trigger
    THEN search mode becomes visible and the input is focused
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)

    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()
    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)


def test_shortcut_opens_cross_search_and_focuses_input(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN a logged-in user with >=1 UTub
    WHEN they press Cmd/Ctrl+K
    THEN search mode becomes visible and the input is focused
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_shortcut(page=page)

    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()
    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)


def test_typing_shows_grouped_results_across_utubs(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode open and two UTubs each holding a matching URL
    WHEN the user types the shared query term
    THEN >=2 grouped result sections render, each with >=1 hit card
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)

    wait_for_cross_search_results(page=page)
    groups = wait_for_cross_search_group_count(page=page, minimum_count=2)
    assert len(groups) >= 2


def test_clicking_result_navigates_to_source_utub_and_highlights_card(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN grouped results are showing
    WHEN the user clicks a result card
    THEN search mode closes, the LHS is restored, the source UTub is selected,
        and the matched URL card is highlighted
    """
    app, seeded = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    first_card = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_HIT_CARD
    )
    target_utub_id = first_card.get_attribute("data-utub-id")
    target_utub_url_id = first_card.get_attribute("data-utub-url-id")
    assert target_utub_id is not None
    assert target_utub_url_id is not None
    first_card.click()

    # Search mode closes and the LHS (UTub deck) is restored.
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    wait_until_visible_css_selector(page=page, css_selector=HPL.UTUB_DECK)

    # The source UTub is now the active selector.
    active_selector = wait_then_get_element(
        page=page,
        css_selector=f"{HPL.SELECTORS_UTUB}.active[utubid='{target_utub_id}']",
    )
    assert active_selector is not None

    # The matched URL card is selected/highlighted in the URL deck.
    selected_card = wait_then_get_element(
        page=page,
        css_selector=f"{HPL.ROWS_URLS}[utuburlid='{target_utub_url_id}'][urlselected='true']",
    )
    assert selected_card is not None


def test_browser_back_after_result_click_restores_search_results(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the user searched, then clicked a result card and landed in the source
        UTub
    WHEN they press the browser Back button
    THEN cross-UTub search mode re-opens with the prior query and the grouped
        results render again; pressing Back once more leaves search for /home
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    first_card = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_HIT_CARD
    )
    first_card.click()

    # Landed in the source UTub: search closed, the UTub deck (LHS) restored.
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    wait_until_visible_css_selector(page=page, css_selector=HPL.UTUB_DECK)

    # Browser Back returns to the search results (re-running the query).
    page.go_back()
    wait_until_visible_css_selector(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    restored_input = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_INPUT
    )
    expect(restored_input).to_have_value(QUERY_TERM)
    wait_for_cross_search_results(page=page)

    # Backing past the search entry leaves search mode (a non-search history
    # entry exits the overlay rather than stranding it open).
    page.go_back()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_hidden()


def test_no_results_shows_distinct_message(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode open
    WHEN the user types a term that matches nothing
    THEN the distinct no-results message is shown
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=NO_MATCH_TERM)

    wait_for_cross_search_no_results(page=page)
    no_results = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_NO_RESULTS
    )
    assert no_results is not None
    expect(no_results).to_contain_text(UTS.CROSS_SEARCH_NO_RESULTS_TEXT)


def test_deselecting_tag_field_still_yields_results(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN results are showing for a term matching via title AND url
    WHEN the user deselects the 'tag' field
    THEN the search re-runs and >=1 result still renders
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    open_cross_search_settings(page=page)

    tag_checkbox_selector = (
        f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} "
        ".crossSearchFieldRow[data-field='tag'] .crossSearchFieldInclude"
    )
    wait_then_click_element(page=page, css_selector=tag_checkbox_selector)

    # Field change re-runs the search; gate on results settling.
    wait_for_cross_search_results(page=page)
    groups = wait_for_cross_search_group_count(page=page, minimum_count=2)
    assert len(groups) >= 2


def test_reordering_fields_keeps_results(page: Page, logged_in_with_cross_search_data):
    """
    GIVEN results are showing
    WHEN the user reorders fields (title-first)
    THEN the search re-runs and results still render
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    open_cross_search_settings(page=page)

    title_up_selector = (
        f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} "
        ".crossSearchFieldRow[data-field='title'] .crossSearchFieldUp"
    )
    wait_then_click_element(page=page, css_selector=title_up_selector)

    wait_for_cross_search_results(page=page)
    groups = wait_for_cross_search_group_count(page=page, minimum_count=2)
    assert len(groups) >= 2


def test_escape_closes_cross_search(page: Page, logged_in_with_cross_search_data):
    """
    GIVEN search mode is open with the input focused
    WHEN the user presses Escape
    THEN search mode closes
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    # Focus the input before sending ESC so the keydown lands on a focused
    # element (per the flake-hardening rule).
    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)
    page.keyboard.press("Escape")

    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_hidden()


def test_cross_search_input_is_usable_width_on_mobile(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN a logged-in user on a narrow (mobile) viewport
    WHEN they open cross-UTub search mode
    THEN the search input is laid out full-width on its own row rather than being
        squeezed toward zero width by the inline field controls sharing its row
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    search_input = wait_then_get_element(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)
    bounding_box = search_input.bounding_box()
    assert bounding_box is not None
    # Pre-fix the input collapsed to ~28px on a 420px-wide viewport. A usable
    # full-width input is far wider; assert a generous floor well above the break.
    assert bounding_box["width"] >= MOBILE_INPUT_MIN_WIDTH_PX
    # Touch-target height floor for the input on mobile.
    assert bounding_box["height"] >= MOBILE_TOUCH_TARGET_MIN_PX


def test_trigger_stays_magnifier_and_tracks_aria_expanded(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the navbar search trigger shows the magnifying glass when closed
    WHEN search mode opens
    THEN the trigger stays a plain magnifier (the back arrow is the one visible
        close affordance) and only aria-expanded flips, reverting on close
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    trigger = page.locator(HPL.CROSS_SEARCH_TRIGGER)
    expect(page.locator(HPL.CROSS_SEARCH_TRIGGER_OPEN_ICON).first).to_be_visible()
    expect(trigger).to_have_attribute("aria-expanded", "false")

    open_cross_search_via_trigger(page=page)

    expect(page.locator(HPL.CROSS_SEARCH_TRIGGER_OPEN_ICON).first).to_be_visible()
    expect(trigger).to_have_attribute("aria-expanded", "true")
    expect(trigger).to_have_attribute("aria-label", UTS.CROSS_SEARCH_TRIGGER_LABEL)
    expect(trigger).to_have_attribute("title", UTS.CROSS_SEARCH_TRIGGER_LABEL)
    expect(page.locator(HPL.CROSS_SEARCH_BACK)).to_be_visible()
    expect(page.locator(HPL.CROSS_SEARCH_INPUT)).to_have_attribute(
        "placeholder", UTS.CROSS_SEARCH_INPUT_PLACEHOLDER
    )

    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)
    page.keyboard.press("Escape")
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    expect(trigger).to_have_attribute("aria-expanded", "false")


def test_back_arrow_closes_search_and_returns_focus(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode is open
    WHEN the user clicks the leading back arrow
    THEN search closes and focus returns to the navbar trigger
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    back = page.locator(HPL.CROSS_SEARCH_BACK)
    expect(back).to_have_attribute("aria-label", UTS.CROSS_SEARCH_BACK_LABEL)
    back.click()

    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)


@pytest.mark.mobile_ui
def test_back_arrow_is_a_touch_target_and_closes_search_on_mobile(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode is open on a 420px touch viewport
    WHEN the back arrow is measured and tapped
    THEN it is at least 44px square, sits left of the input, and closes search
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    back_box = page.locator(HPL.CROSS_SEARCH_BACK).bounding_box()
    input_box = page.locator(HPL.CROSS_SEARCH_INPUT).bounding_box()
    assert back_box is not None and input_box is not None
    assert back_box["width"] >= MOBILE_TOUCH_TARGET_MIN_PX
    assert back_box["height"] >= MOBILE_TOUCH_TARGET_MIN_PX
    assert back_box["x"] + back_box["width"] <= input_box["x"] + 1

    page.locator(HPL.CROSS_SEARCH_BACK).tap()

    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    wait_until_in_focus(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)


def _history_length(*, page: Page) -> int:
    return page.evaluate("window.history.length")


def _tag_page_instance(*, page: Page) -> None:
    """Marks the live document so a later navigation (a fresh document) is detectable."""
    page.evaluate("window.searchHistoryProbe = true")


def _wait_until_page_navigated_away(*, page: Page) -> None:
    """Waits for the document to be replaced. The entry before /home is the splash
    page, which redirects an authenticated user straight back to /home, so the URL
    cannot tell a leave from a stay; a fresh document losing the tag can."""
    page.wait_for_function("() => window.searchHistoryProbe !== true")


def test_opening_search_pushes_one_entry_and_closing_pops_it(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN a logged-in user on /home
    WHEN search opens and then closes via the back arrow, Escape or the trigger
    THEN each open adds exactly one same-URL entry and each in-page close pops
        it, so the history stack never accumulates stale entries
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)
    baseline = _history_length(page=page)
    url_before = page.url

    open_cross_search_via_trigger(page=page)
    assert _history_length(page=page) == baseline + 1
    assert page.url == url_before
    page.locator(HPL.CROSS_SEARCH_BACK).click()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    # back() is async: the pop lands as history.length stays but the index moves;
    # a second open must replace the forward entry, not stack on it.
    open_cross_search_via_trigger(page=page)
    assert _history_length(page=page) == baseline + 1
    page.keyboard.press("Escape")
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    open_cross_search_via_trigger(page=page)
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    open_cross_search_via_trigger(page=page)
    assert _history_length(page=page) == baseline + 1


@pytest.mark.mobile_ui
def test_browser_back_closes_search_and_stays_in_app(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search is open on a mobile viewport
    WHEN the user presses the browser Back button
    THEN the overlay closes, the page stays on /home, and a second Back leaves
        normally (the stack was not polluted)
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)
    assert "/home" in page.url

    open_cross_search_via_trigger(page=page)
    _tag_page_instance(page=page)
    page.go_back()

    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    assert "/home" in page.url
    expect(page.locator(HPL.HEADER_UTUB_DECK).first).to_be_visible()
    assert page.evaluate("window.searchHistoryProbe === true")

    page.go_back()
    _wait_until_page_navigated_away(page=page)


@pytest.mark.mobile_ui
def test_close_then_back_leaves_the_app_without_a_ghost_entry(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search was opened and closed with the back arrow
    WHEN the user presses the browser Back button once
    THEN they leave /home (the closed overlay left no entry behind)
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    page.locator(HPL.CROSS_SEARCH_BACK).tap()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    # Let the self-initiated pop settle before the user's own Back.
    expect(page.locator(HPL.HEADER_UTUB_DECK).first).to_be_visible()
    assert "/home" in page.url
    _tag_page_instance(page=page)

    page.go_back()
    _wait_until_page_navigated_away(page=page)


@pytest.mark.mobile_ui
def test_browser_back_closes_options_modal_first_then_overlay(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the search options modal is open over the search overlay
    WHEN the user presses the browser Back button twice
    THEN the first Back closes only the modal, the second closes the overlay,
        and the page stays on /home throughout
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    open_cross_search_settings(page=page)

    page.go_back()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_SETTINGS_MODAL)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()
    assert "/home" in page.url

    page.go_back()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    assert "/home" in page.url


def test_options_modal_done_pops_its_entry_and_keeps_overlay(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the options modal is open over the overlay
    WHEN the user presses Done, then browser Back
    THEN the modal closes with the overlay still open, and Back then closes the
        overlay (the modal's entry was consumed exactly once)
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    open_cross_search_settings(page=page)
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_SETTINGS_DONE)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_SETTINGS_MODAL)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    page.go_back()
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    assert "/home" in page.url


def test_escape_closes_options_modal_before_overlay(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the options modal is open over the overlay
    WHEN the user presses Escape twice
    THEN the first closes only the modal and the second closes the overlay
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    open_cross_search_settings(page=page)

    page.keyboard.press("Escape")
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_SETTINGS_MODAL)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    page.keyboard.press("Escape")
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)


def test_reload_with_search_open_leaves_no_ghost_overlay(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search is open (its entry carries the marker) and the page reloads
    WHEN the page comes back
    THEN the overlay is closed and the stale marker was stripped, not reopened
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    page.reload()
    wait_until_visible_css_selector(page=page, css_selector=HPL.SELECTORS_UTUB)

    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_hidden()
    marker = page.evaluate("window.history.state?.crossSearchOpen === true")
    assert marker is False


def test_submit_button_runs_search(page: Page, logged_in_with_cross_search_data):
    """
    GIVEN search mode is open with a typed query
    WHEN the user clicks the submit button (rather than pressing Enter)
    THEN the search runs and grouped results render
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)

    search_input = wait_then_get_element(page=page, css_selector=HPL.CROSS_SEARCH_INPUT)
    clear_then_send_keys(locator=search_input, input_text=QUERY_TERM)

    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_SUBMIT)
    wait_for_cross_search_results(page=page)


def test_submit_button_morphs_to_refresh_and_re_runs(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode is open and a query has been submitted, returning results
    WHEN the submit button morphs to the Refresh glyph
    THEN clicking it re-runs the unchanged query and results still render
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    # With the query unchanged since submit, the button shows the Refresh glyph
    # (the search glyph is hidden via the `.hidden` display:none class).
    wait_until_visible_css_selector(
        page=page, css_selector=HPL.CROSS_SEARCH_REFRESH_ICON
    )
    expect(page.locator(HPL.CROSS_SEARCH_SUBMIT_ICON).first).to_be_hidden()

    # Clicking Refresh re-runs the same query; results still render.
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_SUBMIT)
    wait_for_cross_search_results(page=page)


def test_clear_button_clears_input_text(page: Page, logged_in_with_cross_search_data):
    """
    GIVEN search mode is open with a typed query showing results
    WHEN the user clicks the in-input clear (circle-×) button
    THEN the input text is cleared and the clear button hides again
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    # The clear button is visible once the input has text.
    expect(page.locator(HPL.CROSS_SEARCH_CLEAR_INPUT).first).to_be_visible()

    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_CLEAR_INPUT)

    # The input is now empty and the clear button is hidden again.
    cleared_input = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_INPUT
    )
    expect(cleared_input).to_have_value("")
    expect(page.locator(HPL.CROSS_SEARCH_CLEAR_INPUT).first).to_be_hidden()


def test_trigger_toggles_search_closed(page: Page, logged_in_with_cross_search_data):
    """
    GIVEN search mode is open
    WHEN the user taps the navbar search trigger again
    THEN search mode closes (the trigger toggles open/closed)
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_hidden()


def test_closing_search_on_mobile_restores_left_panel(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode is open on a mobile viewport with no UTub selected
    WHEN the user closes search via the navbar trigger
    THEN the left panel (UTub deck) is shown again rather than an empty screen
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)

    expect(page.locator(HPL.HEADER_UTUB_DECK).first).to_be_visible()


def test_return_home_in_hamburger_closes_search(
    page_mobile_portrait: Page, logged_in_with_cross_search_data
):
    """
    GIVEN search mode is open on a mobile viewport
    WHEN the user opens the hamburger dropdown and taps "Return Home"
    THEN search mode closes and the left panel (UTub deck) is restored
    """
    page = page_mobile_portrait
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    open_cross_search_via_trigger(page=page)
    expect(page.locator(HPL.CROSS_SEARCH_MODE).first).to_be_visible()

    # The Return Home item only surfaces while search is open; open the hamburger
    # and click it.
    wait_then_click_element(page=page, css_selector=HPL.NAVBAR_TOGGLER)
    wait_then_click_element(page=page, css_selector=HPL.NAV_RETURN_HOME)

    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)
    expect(page.locator(HPL.HEADER_UTUB_DECK).first).to_be_visible()


def test_recent_search_history_renders_reruns_and_clears(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the user performs a search then closes and re-opens search mode
    WHEN the input is empty
    THEN the recent-searches history list renders with the prior query,
        clicking the history row re-runs the search, and clicking clear
        removes the history list
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    # Perform a search so an entry lands in history.
    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    # Close and re-open with an empty input.
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)

    open_cross_search_via_trigger(page=page)
    wait_for_cross_search_history(page=page)

    history_row = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_HISTORY_ROW
    )
    expect(history_row).to_contain_text(QUERY_TERM)

    # Clicking the history row re-runs the saved search.
    history_row.click()
    wait_for_cross_search_results(page=page)

    # Re-open empty again and clear the history.
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)

    open_cross_search_via_trigger(page=page)
    wait_for_cross_search_history(page=page)
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_HISTORY_CLEAR)

    # The history list element is removed from the DOM.
    expect(page.locator(HPL.CROSS_SEARCH_HISTORY_LIST)).to_have_count(0)


def test_deleting_a_recent_search_removes_it(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the user performs a search then closes and re-opens search mode
    WHEN they click the per-row trash button for the only recent search
    THEN that entry is removed and, being the last one, the history list is gone
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)

    # Perform a search so an entry lands in history.
    open_cross_search_via_trigger(page=page)
    type_cross_search_query(page=page, term=QUERY_TERM)
    wait_for_cross_search_results(page=page)

    # Close and re-open with an empty input to surface the history list.
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_TRIGGER)
    wait_until_hidden(page=page, css_selector=HPL.CROSS_SEARCH_MODE)

    open_cross_search_via_trigger(page=page)
    wait_for_cross_search_history(page=page)

    history_row = wait_then_get_element(
        page=page, css_selector=HPL.CROSS_SEARCH_HISTORY_ROW
    )
    assert history_row is not None

    # Click the per-row trash button for the only row.
    wait_then_click_element(page=page, css_selector=HPL.CROSS_SEARCH_HISTORY_DELETE)

    # It was the last entry, so the whole history list is removed from the DOM.
    expect(page.locator(HPL.CROSS_SEARCH_HISTORY_LIST)).to_have_count(0)


_LUMINANCE_JS = """(selector) => {
    const element = document.querySelector(selector);
    if (!element) return null;
    const channels = getComputedStyle(element).color.match(/[\\d.]+/g).map(Number);
    const [red, green, blue] = channels.slice(0, 3).map((channel) => {
        const unit = channel / 255;
        return unit <= 0.03928 ? unit / 12.92 : Math.pow((unit + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}"""
# On the white light-theme panel, text at least this dark is legible; the broken
# whitesmoke text measured ~0.91.
MAX_LIGHT_TEXT_LUMINANCE = 0.4


def test_search_options_modal_text_is_dark_on_light_theme(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the light theme and the cross-UTub search options modal open
    WHEN the intro, a field label and a priority arrow are measured
    THEN their text colour is dark enough to read on the white surface and the close X is not inverted
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)
    page.evaluate("document.documentElement.setAttribute('data-theme', 'light')")

    open_cross_search_via_trigger(page=page)
    open_cross_search_settings(page=page)
    wait_until_visible_css_selector(
        page=page, css_selector=f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} .crossSearchFieldUp"
    )

    selectors = [
        f"{HPL.CROSS_SEARCH_SETTINGS_MODAL} .crossSearchSettingsIntro",
        f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} .crossSearchFieldLabel",
        f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} .crossSearchFieldDown",
    ]
    for selector in selectors:
        luminance = page.evaluate(_LUMINANCE_JS, selector)
        assert luminance is not None, selector
        assert luminance < MAX_LIGHT_TEXT_LUMINANCE, f"{selector}: {luminance:.2f}"

    close_filter = page.evaluate(
        "(selector) => getComputedStyle(document.querySelector(selector)).filter",
        f"{HPL.CROSS_SEARCH_SETTINGS_MODAL} .btn-close",
    )
    assert close_filter == "none"


DESKTOP_VIEWPORT = {"width": 1280, "height": 900}


def test_navbar_trigger_label_visible_on_desktop(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN a desktop-width viewport (>= 992px)
    WHEN the home page renders the navbar search trigger
    THEN the text label next to the magnifier is visible
    """
    app, _ = logged_in_with_cross_search_data
    page.set_viewport_size(DESKTOP_VIEWPORT)
    _login(app=app, page=page)

    expect(page.locator(f"{HPL.CROSS_SEARCH_TRIGGER} b")).to_be_visible()


def test_search_options_modal_close_is_inverted_on_dark_theme(
    page: Page, logged_in_with_cross_search_data
):
    """
    GIVEN the dark theme and the cross-UTub search options modal open
    WHEN the close X is measured
    THEN its filter inverts the dark glyph so it is visible on the dark surface
    """
    app, _ = logged_in_with_cross_search_data
    _login(app=app, page=page)
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")

    open_cross_search_via_trigger(page=page)
    open_cross_search_settings(page=page)
    wait_until_visible_css_selector(
        page=page, css_selector=f"{HPL.CROSS_SEARCH_FIELD_CONTROLS} .crossSearchFieldUp"
    )

    close_filter = page.evaluate(
        "(selector) => getComputedStyle(document.querySelector(selector)).filter",
        f"{HPL.CROSS_SEARCH_SETTINGS_MODAL} .btn-close",
    )
    assert "invert" in close_filter
