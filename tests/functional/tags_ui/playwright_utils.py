import json
import re

from flask import Flask
from playwright.sync_api import JSHandle, Locator, Page, Request, Route, expect

from tests.functional.db_utils import get_utub_this_user_created, set_utub_settings
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_assert_utils import (
    assert_not_visible_css_selector,
    assert_visible_css_selector,
)
from tests.functional.playwright_login_utils import (
    login_user_and_select_utub_by_utubid,
    login_user_and_select_utub_by_utubid_mobile,
)
from tests.functional.playwright_utils import (
    clear_then_send_keys,
    dispatch_pointer_drag,
    wait_for_animation_to_end_check_top_lhs_corner,
    wait_for_css_transitions_to_finish,
    wait_for_element_presence,
    wait_for_element_to_be_removed,
    wait_for_modal_ready,
    wait_then_click_element,
    wait_then_get_element,
    wait_then_get_elements,
    wait_until_hidden,
    wait_until_in_focus,
    wait_until_visible_css_selector,
)
from tests.functional.tags_ui.playwright_assert_utils import (
    assert_delete_utub_tag_modal_shown,
)
from tests.functional.urls_ui.playwright_utils import (
    enter_multi_select_mode,
    tap_url_checkbox,
)

SWIPE_COMMIT_PX = 220
SWIPE_SNAP_BACK_PX = 60
SWIPE_SNAP_BACK_STEP_DELAY_MS = 40


def open_tag_combobox(*, page: Page, url_id: int) -> None:
    url_selector = f"{HPL.ROWS_URLS}[utuburlid='{url_id}']"
    open_combobox_selector = f"{url_selector} {HPL.BUTTON_TAG_CREATE}"
    wait_then_click_element(page=page, css_selector=open_combobox_selector)
    combobox_input_selector = f"{url_selector} {HPL.INPUT_TAG_COMBOBOX}"
    wait_until_visible_css_selector(page=page, css_selector=combobox_input_selector)
    combobox_input = page.locator(combobox_input_selector).first
    if combobox_input.is_enabled():
        wait_until_in_focus(page=page, css_selector=combobox_input_selector)


def type_in_tag_combobox(*, page: Page, text: str) -> Locator:
    combobox_input_selector = f"{HPL.ROW_SELECTED_URL} {HPL.INPUT_TAG_COMBOBOX}"
    wait_then_click_element(page=page, css_selector=combobox_input_selector)
    wait_until_in_focus(page=page, css_selector=combobox_input_selector)
    combobox_input = page.locator(combobox_input_selector).first
    expect(combobox_input).to_be_visible()
    clear_then_send_keys(locator=combobox_input, input_text=text)
    return combobox_input


def _count_staged_chips(*, page: Page) -> int:
    chip_selector = f"{HPL.ROW_SELECTED_URL} {HPL.TAG_STAGED_CHIP}"
    return page.locator(chip_selector).count()


def _wait_for_staged_chip_count(*, page: Page, expected_count: int) -> None:
    chip_selector = f"{HPL.ROW_SELECTED_URL} {HPL.TAG_STAGED_CHIP}"
    expect(page.locator(chip_selector)).to_have_count(expected_count)


def _click_matching_option_label(
    *, page: Page, options_selector: str, target_text: str
) -> bool:
    options = page.locator(options_selector).all()
    matching_option = next(
        (
            option
            for option in options
            if option.inner_text().strip() == target_text.strip()
        ),
        None,
    )
    if matching_option is None or not matching_option.is_visible():
        return False
    matching_option.click()
    return True


def stage_tag_suggestion(*, page: Page, tag_text: str) -> None:
    chips_before = _count_staged_chips(page=page)
    type_in_tag_combobox(page=page, text=tag_text)
    options_selector = (
        f"{HPL.ROW_SELECTED_URL} {HPL.TAG_COMBOBOX_OPTION} .urlTagOptionLabel"
    )
    wait_then_get_element(page=page, css_selector=options_selector)
    page.wait_for_function(
        """({ selector, targetText }) => {
            const options = Array.from(document.querySelectorAll(selector));
            const match = options.find(
                (option) => option.textContent.trim() === targetText.trim()
            );
            if (!match || !match.offsetParent) return false;
            match.click();
            return true;
        }""",
        arg={"selector": options_selector, "targetText": tag_text},
    )
    _wait_for_staged_chip_count(page=page, expected_count=chips_before + 1)


def stage_new_tag(*, page: Page, text: str) -> None:
    chips_before = _count_staged_chips(page=page)
    type_in_tag_combobox(page=page, text=text)
    create_new_label_selector = (
        f"{HPL.ROW_SELECTED_URL} {HPL.TAG_COMBOBOX_CREATE_NEW} .urlTagOptionLabel"
    )
    wait_then_click_element(page=page, css_selector=create_new_label_selector)
    _wait_for_staged_chip_count(page=page, expected_count=chips_before + 1)


def submit_staged_tags(*, page: Page) -> None:
    submit_selector = f"{HPL.ROW_SELECTED_URL} {HPL.BUTTON_TAGS_SUBMIT_BATCH}"
    wait_then_click_element(page=page, css_selector=submit_selector)


def add_tag_to_url(*, page: Page, selected_url_id: int, tag_string: str) -> None:
    open_tag_combobox(page=page, url_id=selected_url_id)
    combobox_input = type_in_tag_combobox(page=page, text=tag_string)
    combobox_input.press("Enter")


def open_url_tag_input(*, page: Page, selected_url_id: int) -> None:
    open_tag_combobox(page=page, url_id=selected_url_id)


def get_delete_tag_button_on_hover(
    *, page: Page, tag_badge_selector: str, assert_visible: bool = True
) -> Locator:
    """Reveal a URL tag badge's delete "x" by hovering the badge (its only
    desktop reveal path) and return it once it has settled under the pointer.

    The "x" only shows while the pointer is over its badge, so anything that
    moves the badge after the hover collapses it again. Two things do:
    - The just-selected URL card is still running its ~200ms expand transition
      when selection helpers return. Its ease-in opening frames barely move, so
      Playwright's two-frame stability check can pass and park the pointer where
      the badge is about to leave.
    - Revealing the "x" can make Playwright scroll #mainPanel when it later
      hovers or clicks the "x", which slides the badge out from under the pointer.
    So wait for the card's transitions to finish before hovering, then scroll the
    revealed "x" into view and re-hover, so later actions on it need no scroll.
    """
    tag_badge = page.locator(tag_badge_selector).first
    delete_button = tag_badge.locator(HPL.BUTTON_TAG_DELETE)

    def hover_until_delete_button_settles() -> None:
        tag_badge.hover()
        expect(delete_button).to_be_visible()
        wait_for_css_transitions_to_finish(locator=tag_badge)

    wait_for_css_transitions_to_finish(locator=page.locator(HPL.ROW_SELECTED_URL).first)
    if not assert_visible:
        tag_badge.hover()
        return delete_button

    hover_until_delete_button_settles()
    delete_button.scroll_into_view_if_needed()
    hover_until_delete_button_settles()
    return delete_button


def get_tag_badge_selector_on_selected_url_by_tag_id(*, url_tag_id: int) -> str:
    return (
        f"{HPL.ROW_SELECTED_URL} {HPL.TAG_BADGES}"
        f"[{HPL.TAG_BADGE_ID_ATTRIB}='{url_tag_id}']"
    )


def get_utub_tag_filter_selector(*, utub_tag_id: int) -> str:
    return f"{HPL.TAG_FILTERS}[{HPL.TAG_BADGE_ID_ATTRIB}='{utub_tag_id}']"


def apply_tag_filter_based_on_id(*, page: Page, utub_tag_id: int) -> None:
    utub_tag_filter = get_utub_tag_filter_selector(utub_tag_id=utub_tag_id)
    wait_then_click_element(page=page, css_selector=utub_tag_filter)


def open_tag_name_filter(*, page: Page) -> Locator:
    wait_then_click_element(page=page, css_selector=HPL.BUTTON_TAG_NAME_FILTER)
    wait_until_visible_css_selector(page=page, css_selector=HPL.TAG_SEARCH_INPUT)
    wait_until_in_focus(page=page, css_selector=HPL.TAG_SEARCH_INPUT)
    return wait_then_get_element(page=page, css_selector=HPL.TAG_SEARCH_INPUT)


def swipe_tag_sheet_open(*, page: Page) -> None:
    handle = page.locator(HPL.TAG_SHEET_HANDLE).first
    bounding_box = handle.bounding_box()
    assert bounding_box is not None
    start_y = bounding_box["y"] + bounding_box["height"] / 2
    end_y = start_y - SWIPE_COMMIT_PX
    dispatch_pointer_drag(
        page=page, css_selector=HPL.TAG_SHEET_HANDLE, start_y=start_y, end_y=end_y
    )


def swipe_tag_sheet_up_below_threshold(*, page: Page) -> None:
    handle = page.locator(HPL.TAG_SHEET_HANDLE).first
    bounding_box = handle.bounding_box()
    assert bounding_box is not None
    start_y = bounding_box["y"] + bounding_box["height"] / 2
    end_y = start_y - SWIPE_SNAP_BACK_PX
    dispatch_pointer_drag(
        page=page,
        css_selector=HPL.TAG_SHEET_HANDLE,
        start_y=start_y,
        end_y=end_y,
        step_delay_ms=SWIPE_SNAP_BACK_STEP_DELAY_MS,
    )


def swipe_tag_sheet_closed(*, page: Page) -> None:
    handle = page.locator(HPL.TAG_SHEET_HANDLE).first
    bounding_box = handle.bounding_box()
    assert bounding_box is not None
    start_y = bounding_box["y"] + bounding_box["height"] / 2
    end_y = start_y + SWIPE_COMMIT_PX
    dispatch_pointer_drag(
        page=page, css_selector=HPL.TAG_SHEET_HANDLE, start_y=start_y, end_y=end_y
    )


def wait_until_tag_sheet_open(*, page: Page, timeout: int = 10) -> None:
    expect(page.locator(HPL.TAG_SHEET).first).to_have_class(
        re.compile(rf"(^|\s){re.escape(HPL.TAG_SHEET_OPEN_CLASS)}(\s|$)"),
        timeout=timeout * 1000,
    )
    wait_for_animation_to_end_check_top_lhs_corner(
        page=page, css_selector=HPL.TAG_SHEET
    )
    # The two-frame corner poll can pass on the near-zero-movement first frames of
    # the ease-in slide, so a forced tap right after could land mid-slide.
    wait_for_css_transitions_to_finish(locator=page.locator(HPL.TAG_SHEET).first)


def wait_until_tag_sheet_collapsed(*, page: Page, timeout: int = 10) -> None:
    expect(page.locator(HPL.TAG_SHEET).first).not_to_have_class(
        re.compile(rf"(^|\s){re.escape(HPL.TAG_SHEET_OPEN_CLASS)}(\s|$)"),
        timeout=timeout * 1000,
    )
    wait_for_animation_to_end_check_top_lhs_corner(
        page=page, css_selector=HPL.TAG_SHEET
    )
    wait_for_css_transitions_to_finish(locator=page.locator(HPL.TAG_SHEET).first)


def apply_tag_filter_by_id_and_get_shown_urls(
    *, page: Page, utub_tag_id: int
) -> list[Locator]:
    apply_tag_filter_based_on_id(page=page, utub_tag_id=utub_tag_id)
    url_row_locators = page.locator(HPL.ROWS_URLS).all()
    return [url_row for url_row in url_row_locators if url_row.is_visible()]


def get_visible_urls_and_urls_with_tag_text_by_tag_id(
    *, page: Page, tag_id: int
) -> tuple[int, int]:
    chip_selector = f'{HPL.TAG_FILTERS}[{HPL.TAG_BADGE_ID_ATTRIB}="{tag_id}"]'
    # Presence, not visibility, and text_content, not inner_text: the in-view span
    # is display:none (but still current) under the total-only and hidden styles.
    in_view_elem = wait_for_element_presence(
        page=page, css_selector=f"{chip_selector} {HPL.TAG_COUNT_IN_VIEW}"
    )
    total_elem = wait_for_element_presence(
        page=page, css_selector=f"{chip_selector} {HPL.TAG_COUNT_TOTAL}"
    )
    assert in_view_elem and total_elem
    return int(in_view_elem.text_content() or ""), int(total_elem.text_content() or "")


def click_open_update_utub_tags_btn(*, page: Page) -> None:
    assert_visible_css_selector(
        page=page, css_selector=HPL.WRAP_BUTTONS_CREATE_UNFILTER_UTUB_TAGS
    )
    assert_visible_css_selector(page=page, css_selector=HPL.UTUB_TAG_COUNT_WRAP)
    assert_visible_css_selector(
        page=page, css_selector=HPL.BUTTON_UPDATE_TAG_BTN_ALL_OPEN
    )
    assert_not_visible_css_selector(page=page, css_selector=HPL.UTUB_TAG_MENU_WRAP)
    assert_not_visible_css_selector(
        page=page, css_selector=HPL.WRAP_BUTTON_UPDATE_TAG_ALL_CLOSE
    )
    assert_not_visible_css_selector(page=page, css_selector=HPL.BUTTON_UTUB_TAG_DELETE)
    assert_not_visible_css_selector(
        page=page, css_selector=HPL.BUTTON_UPDATE_TAG_BTN_ALL_CLOSE
    )
    wait_then_click_element(page=page, css_selector=HPL.BUTTON_UPDATE_TAG_BTN_ALL_OPEN)
    assert_visible_css_selector(page=page, css_selector=HPL.UTUB_TAG_MENU_WRAP)
    assert_visible_css_selector(
        page=page, css_selector=HPL.WRAP_BUTTON_UPDATE_TAG_ALL_CLOSE
    )
    assert_not_visible_css_selector(page=page, css_selector=HPL.UTUB_TAG_COUNT_WRAP)
    assert_not_visible_css_selector(
        page=page, css_selector=HPL.WRAP_BUTTONS_CREATE_UNFILTER_UTUB_TAGS
    )
    assert_not_visible_css_selector(
        page=page, css_selector=HPL.BUTTON_UPDATE_TAG_BTN_ALL_OPEN
    )
    assert_visible_css_selector(page=page, css_selector=HPL.BUTTON_UTUB_TAG_DELETE)
    assert_visible_css_selector(
        page=page, css_selector=HPL.BUTTON_UPDATE_TAG_BTN_ALL_CLOSE
    )


def get_first_visible_tag_in_utub(*, page: Page) -> Locator:
    tags = wait_then_get_elements(page=page, css_selector=HPL.TAG_FILTERS)
    first_tag = tags[0]
    expect(first_tag).to_be_visible()
    return first_tag


def get_all_utub_tags_ids_in_utub(*, page: Page) -> list[str]:
    return [
        tag_locator.get_attribute(HPL.TAG_BADGE_ID_ATTRIB) or ""
        for tag_locator in wait_then_get_elements(
            page=page, css_selector=HPL.TAG_FILTERS
        )
    ]


def open_delete_utub_tag_confirm_modal_for_tag(
    *, page: Page, tag_id: str, app: Flask
) -> None:
    click_open_update_utub_tags_btn(page=page)
    delete_utub_tag_css_selector = (
        f"{HPL.TAG_FILTERS}[{HPL.TAG_BADGE_ID_ATTRIB}='{tag_id}']"
        f" > {HPL.UTUB_TAG_MENU_WRAP}"
        f" > {HPL.BUTTON_UTUB_TAG_DELETE}"
    )
    assert_visible_css_selector(page=page, css_selector=delete_utub_tag_css_selector)
    delete_tag_btn = wait_then_get_element(
        page=page, css_selector=delete_utub_tag_css_selector
    )
    assert delete_tag_btn
    delete_tag_btn.press("Enter")
    assert_delete_utub_tag_modal_shown(page=page, tag_id=int(tag_id), app=app)


def delete_utub_tag_elem(*, page: Page, tag_id: str, app: Flask) -> None:
    open_delete_utub_tag_confirm_modal_for_tag(page=page, tag_id=tag_id, app=app)
    # Wait for Bootstrap's show transition to complete before clicking submit.
    # Clicking mid-fade-in drops the click handler's modal.hide() call
    # (BS5 _isTransitioning guard), so the modal never becomes hidden.
    wait_for_modal_ready(page=page, modal_selector=HPL.HOME_MODAL)
    # Resolve the tag element BEFORE submitting: the delete response can remove it
    # from the DOM before a post-submit presence wait runs, which flaked as
    # "Locator expected to be attached" on a fast response.
    delete_utub_tag_css_selector = (
        f"{HPL.TAG_FILTERS}[{HPL.TAG_BADGE_ID_ATTRIB}='{tag_id}']"
    )
    utub_tag_locator = wait_for_element_presence(
        page=page, css_selector=delete_utub_tag_css_selector
    )
    wait_then_click_element(page=page, css_selector=HPL.BUTTON_MODAL_SUBMIT)
    expect(page.locator(HPL.BUTTON_MODAL_SUBMIT)).to_be_disabled()
    wait_until_hidden(page=page, css_selector=HPL.HOME_MODAL)
    wait_for_element_to_be_removed(page=page, locator=utub_tag_locator)


# --- Bulk multi-URL tag-apply helpers (Phase 2) -------------------------------
# The BULK combobox mounts in the stable `#bulkTagPickerMount` container (never a
# URL card), so these staging/submit helpers scope to that mount rather than
# `ROW_SELECTED_URL` like the per-URL combobox helpers above.

_BULK_PICKER_INPUT = f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.INPUT_TAG_COMBOBOX}"


def enter_multi_select_and_select_urls(*, page: Page, url_ids: list[int]) -> None:
    """Enter multi-select mode and tap each given row's 44px checkbox to build a
    live selection for a bulk action."""
    enter_multi_select_mode(page=page)
    for utub_url_id in url_ids:
        tap_url_checkbox(page=page, utub_url_id=utub_url_id)


def open_bulk_tag_picker(*, page: Page) -> None:
    """Click the registry-rendered "Add tags" bulk-action button and settle into
    the mounted BULK-mode picker (combobox input visible + focused)."""
    wait_then_click_element(page=page, css_selector=HPL.BUTTON_BULK_ADD_TAGS)
    wait_until_visible_css_selector(page=page, css_selector=_BULK_PICKER_INPUT)
    wait_until_in_focus(page=page, css_selector=_BULK_PICKER_INPUT)


def _count_staged_chips_in_picker(*, page: Page) -> int:
    chip_selector = f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.TAG_STAGED_CHIP}"
    return page.locator(chip_selector).count()


def _wait_for_staged_chip_count_in_picker(*, page: Page, expected_count: int) -> None:
    chip_selector = f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.TAG_STAGED_CHIP}"
    expect(page.locator(chip_selector)).to_have_count(expected_count)


def type_in_bulk_tag_combobox(*, page: Page, text: str) -> Locator:
    """Type into the BULK picker's combobox input (scoped to the mount)."""
    wait_then_click_element(page=page, css_selector=_BULK_PICKER_INPUT)
    wait_until_in_focus(page=page, css_selector=_BULK_PICKER_INPUT)
    combobox_input = page.locator(_BULK_PICKER_INPUT).first
    expect(combobox_input).to_be_visible()
    clear_then_send_keys(locator=combobox_input, input_text=text)
    return combobox_input


def stage_bulk_tag_suggestion(*, page: Page, tag_text: str) -> None:
    """Filter the BULK picker's existing-tag suggestions to `tag_text`, then stage
    the exact-match option as a chip. The find + click runs atomically in the
    browser so the 200ms debounce re-render cannot invalidate the matched option
    between finding and clicking it."""
    chips_before = _count_staged_chips_in_picker(page=page)
    type_in_bulk_tag_combobox(page=page, text=tag_text)
    options_selector = (
        f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.TAG_COMBOBOX_OPTION} "
        f"{HPL.TAG_COMBOBOX_OPTION_LABEL}"
    )
    wait_then_get_element(page=page, css_selector=options_selector)
    page.wait_for_function(
        """({ selector, targetText }) => {
            const options = Array.from(document.querySelectorAll(selector));
            const match = options.find(
                (option) => option.textContent.trim() === targetText.trim()
            );
            if (!match || !match.offsetParent) return false;
            match.click();
            return true;
        }""",
        arg={"selector": options_selector, "targetText": tag_text},
    )
    _wait_for_staged_chip_count_in_picker(page=page, expected_count=chips_before + 1)


def stage_bulk_new_tag(*, page: Page, text: str) -> None:
    """Type `text` into the BULK picker and stage it via the "Create tag" option
    (a brand-new tag not yet in the UTub becomes a chip)."""
    chips_before = _count_staged_chips_in_picker(page=page)
    type_in_bulk_tag_combobox(page=page, text=text)
    create_new_label_selector = (
        f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.TAG_COMBOBOX_CREATE_NEW} "
        f"{HPL.TAG_COMBOBOX_OPTION_LABEL}"
    )
    wait_then_click_element(page=page, css_selector=create_new_label_selector)
    _wait_for_staged_chip_count_in_picker(page=page, expected_count=chips_before + 1)


def submit_bulk_tags(*, page: Page) -> None:
    """Click the BULK picker's submit button."""
    submit_selector = f"{HPL.BULK_TAG_PICKER_MOUNT} {HPL.BUTTON_TAGS_SUBMIT_BATCH}"
    wait_then_click_element(page=page, css_selector=submit_selector)


def expect_badge_count_on_url_row(
    *, page: Page, utub_url_id: int, expected: int
) -> None:
    """Assert (auto-retrying) the `.tagBadge` count on a specific (not-necessarily-
    selected) URL row. Uses Playwright's retrying `to_have_count` rather than a
    snapshot `.count()` so a badge DOM update that trails the picker-hide or the
    initial deck render cannot flake the assertion."""
    badge_selector = f"{HPL.ROWS_URLS}[utuburlid='{utub_url_id}'] {HPL.TAG_BADGES}"
    expect(page.locator(badge_selector)).to_have_count(expected)


# --- Tag Deck -> URL card drag and drop -----------------------------------
#
# `drag_tag_onto_url` is the real (native) drag: Playwright's mouse-driven
# `drag_to` makes Chromium fire genuine dragstart/dragover/drop events with a
# real DataTransfer. The `dispatch_*` helpers below fire the same events
# synthetically with a real `DataTransfer`, so a test can pause between phases
# (assert the ring during a dragover, hold the POST, cancel with a dragend)
# which a native drag cannot do. They follow `_DISPATCH_POINTER_DRAG_JS` in
# `tests/functional/playwright_utils.py` as the precedent.

_START_TAG_DRAG_JS = """(chipSelector) => {
    const chip = document.querySelector(chipSelector);
    if (!chip) throw new Error('no tag chip for ' + chipSelector);
    const dataTransfer = new DataTransfer();
    chip.dispatchEvent(new DragEvent('dragstart', {
        bubbles: true, cancelable: true, dataTransfer,
    }));
    return dataTransfer;
}"""

_DISPATCH_DRAG_EVENT_JS = """({ dataTransfer, eventType, selector, relatedSelector }) => {
    const target = document.querySelector(selector);
    if (!target) throw new Error('no element for ' + selector);
    const relatedTarget = relatedSelector
        ? document.querySelector(relatedSelector)
        : null;
    if (relatedSelector && !relatedTarget)
        throw new Error('no related element for ' + relatedSelector);
    // Returns false when a listener called preventDefault (drop accepted).
    return target.dispatchEvent(new DragEvent(eventType, {
        bubbles: true, cancelable: true, dataTransfer, relatedTarget,
    }));
}"""


_START_LINK_DRAG_JS = """(linkSelector) => {
    const link = document.querySelector(linkSelector);
    if (!link) throw new Error('no link for ' + linkSelector);
    const dataTransfer = new DataTransfer();
    dataTransfer.setData('text/uri-list', link.href);
    dataTransfer.setData('text/plain', link.href);
    link.dispatchEvent(new DragEvent('dragstart', {
        bubbles: true, cancelable: true, dataTransfer,
    }));
    return dataTransfer;
}"""

_GET_COMPUTED_STYLE_JS = """({ selector, pseudo, properties }) => {
    const element = document.querySelector(selector);
    if (!element) throw new Error('no element for ' + selector);
    const style = getComputedStyle(element, pseudo);
    const result = {};
    for (const property of properties) result[property] = style[property];
    return result;
}"""


def get_computed_style(
    *, page: Page, css_selector: str, properties: list[str], pseudo: str | None = None
) -> dict[str, str]:
    """Computed style values (camelCase property names) of the first element
    matching `css_selector`, optionally of a pseudo-element such as `::after`."""
    return page.evaluate(
        _GET_COMPUTED_STYLE_JS,
        {"selector": css_selector, "pseudo": pseudo, "properties": properties},
    )


def get_card_height(*, page: Page, utub_url_id: int) -> float:
    return page.evaluate(
        "(selector) => document.querySelector(selector).getBoundingClientRect().height",
        get_url_card_selector(utub_url_id=utub_url_id),
    )


def dispatch_link_dragstart(*, page: Page, utub_url_id: int) -> JSHandle:
    """Fire `dragstart` on a card's `a.urlString` link (a foreign, non-tag drag)
    and return its `DataTransfer` handle."""
    return page.evaluate_handle(
        _START_LINK_DRAG_JS,
        f"{get_url_card_selector(utub_url_id=utub_url_id)} {HPL.URL_STRING_READ}",
    )


def get_url_card_selector(*, utub_url_id: int) -> str:
    return f"{HPL.ROWS_URLS}[utuburlid='{utub_url_id}']"


def drag_tag_onto_url(*, page: Page, utub_tag_id: int, utub_url_id: int) -> None:
    """Native drag of a Tag Deck chip onto a URL card (real browser drag)."""
    page.locator(get_utub_tag_filter_selector(utub_tag_id=utub_tag_id)).drag_to(
        page.locator(get_url_card_selector(utub_url_id=utub_url_id))
    )


def dispatch_tag_dragstart(*, page: Page, utub_tag_id: int) -> JSHandle:
    """Fire `dragstart` on a chip and return the shared `DataTransfer` handle to
    pass to the following `dispatch_tag_drag_event` calls."""
    return page.evaluate_handle(
        _START_TAG_DRAG_JS, get_utub_tag_filter_selector(utub_tag_id=utub_tag_id)
    )


def dispatch_tag_drag_event(
    *,
    page: Page,
    data_transfer: JSHandle,
    event_type: str,
    css_selector: str,
    related_css_selector: str | None = None,
) -> bool:
    """Fire one DragEvent of `event_type` on `css_selector` with the drag's
    `DataTransfer` (and `relatedTarget` = `related_css_selector`, when given).
    Returns False when a listener called `preventDefault`."""
    return page.evaluate(
        _DISPATCH_DRAG_EVENT_JS,
        {
            "dataTransfer": data_transfer,
            "eventType": event_type,
            "selector": css_selector,
            "relatedSelector": related_css_selector,
        },
    )


def dispatch_tag_dragover_on_url(
    *, page: Page, data_transfer: JSHandle, utub_url_id: int
) -> bool:
    return dispatch_tag_drag_event(
        page=page,
        data_transfer=data_transfer,
        event_type="dragover",
        css_selector=get_url_card_selector(utub_url_id=utub_url_id),
    )


def dispatch_tag_drop_on_url(
    *, page: Page, data_transfer: JSHandle, utub_url_id: int
) -> None:
    dispatch_tag_drag_event(
        page=page,
        data_transfer=data_transfer,
        event_type="drop",
        css_selector=get_url_card_selector(utub_url_id=utub_url_id),
    )


def dispatch_tag_dragend(
    *, page: Page, data_transfer: JSHandle, utub_tag_id: int
) -> None:
    dispatch_tag_drag_event(
        page=page,
        data_transfer=data_transfer,
        event_type="dragend",
        css_selector=get_utub_tag_filter_selector(utub_tag_id=utub_tag_id),
    )


def dispatch_tag_drag_and_drop(
    *, page: Page, utub_tag_id: int, utub_url_id: int
) -> None:
    """Full synthetic dragstart -> dragenter -> dragover -> drop -> dragend."""
    data_transfer = dispatch_tag_dragstart(page=page, utub_tag_id=utub_tag_id)
    card_selector = get_url_card_selector(utub_url_id=utub_url_id)
    for event_type in ("dragenter", "dragover", "drop"):
        dispatch_tag_drag_event(
            page=page,
            data_transfer=data_transfer,
            event_type=event_type,
            css_selector=card_selector,
        )
    dispatch_tag_dragend(
        page=page, data_transfer=data_transfer, utub_tag_id=utub_tag_id
    )


TAG_BATCH_URL_PATTERN = re.compile(r".*/tags/batch$")
_PREFLIGHT_URL_PATTERN = re.compile(r".*/utubs/\d+/urls/\d+$")
_HELD_MARKER_ATTR = "data-test-held-tag-posts"
# `ajaxCall` gives the tags/batch POST a 1s jQuery timeout. A held POST outlives
# that under full-suite load, so jQuery aborts it and the release never gets a
# response. Disabling the client timeout for this URL keeps the hold deterministic.
_NO_CLIENT_TIMEOUT_JS = """() => window.jQuery.ajaxPrefilter((options) => {
    if (/\\/tags\\/batch$/.test(options.url)) options.timeout = 0;
})"""
_ROUND_TRIP_JS = (
    "() => fetch(window.location.href, { method: 'HEAD' }).then((r) => r.status)"
)
_DISABLE_AJAX_TIMEOUT_JS = (
    "() => window.jQuery.ajaxPrefilter((options) => { options.timeout = 0; })"
)
_SETTLE_JS = (
    "() => new Promise((resolve) => setTimeout(() => requestAnimationFrame("
    "() => requestAnimationFrame(resolve)), 100))"
)


class TagBatchRoute:
    """Intercepts the `.../tags/batch` POST of a drop.

    Default mode counts and passes requests through. `hold=True` parks each
    request (the page shows a pending request) until `release()`; `status` set
    fulfils requests with that status and `body` instead of hitting the server,
    after `pass_through_first` requests went through untouched.

    A drop first sends a pre-flight GET of the URL, then the POST, so the GET is
    counted too: it is issued synchronously by the drop handler, which makes
    "nothing was sent" provable. `expect_nothing_sent` / `expect_post_count` run
    a same-page round trip first so every request the page already issued has
    reached this listener before the count is read.
    """

    def __init__(
        self,
        *,
        page: Page,
        hold: bool = False,
        status: int | None = None,
        body: dict | str | None = None,
        pass_through_first: int = 0,
    ) -> None:
        self._page = page
        self._hold = hold
        self._status = status
        self._body = body
        self._pass_through_first = pass_through_first
        self.request_count = 0
        self.preflight_count = 0
        self._held: list[Route] = []
        if hold:
            page.evaluate(_NO_CLIENT_TIMEOUT_JS)
        page.on("request", self._on_request)
        page.route(TAG_BATCH_URL_PATTERN, self._handle)
        if hold:
            # `ajaxCall` aborts a POST after its 5s timeout, which fires
            # `net::ERR_ABORTED` on a parked request when the test's steps
            # between hold and release run slow under load. Disable the
            # timeout for the held POST so only the test controls its lifetime.
            page.evaluate(_DISABLE_AJAX_TIMEOUT_JS)

    def _on_request(self, request: Request) -> None:
        if request.method == "GET" and _PREFLIGHT_URL_PATTERN.match(request.url):
            self.preflight_count += 1

    def _handle(self, route: Route) -> None:
        self.request_count += 1
        if self.request_count <= self._pass_through_first:
            route.continue_()
            return
        if self._hold:
            self._held.append(route)
            # Observable, auto-retrying "the POST is parked" signal.
            self._page.evaluate(
                "([attr, count]) => document.documentElement.setAttribute(attr, String(count))",
                [_HELD_MARKER_ATTR, len(self._held)],
            )
            return
        self._respond(route, self._status, self._body)

    @staticmethod
    def _respond(route: Route, status: int | None, body: dict | str | None) -> None:
        if status is None:
            route.continue_()
        elif isinstance(body, dict):
            route.fulfill(
                status=status, content_type="application/json", body=json.dumps(body)
            )
        else:
            route.fulfill(
                status=status, content_type="text/plain", body=body if body else ""
            )

    def wait_until_held(self, *, count: int = 1) -> None:
        expect(self._page.locator("html")).to_have_attribute(
            _HELD_MARKER_ATTR, str(count)
        )

    def release(
        self,
        *,
        index: int = 0,
        status: int | None = None,
        body: dict | str | None = None,
    ) -> None:
        """Let a parked request through (`status=None`) or fulfil it."""
        self._respond(self._held[index], status, body)

    def release_and_wait(
        self,
        *,
        index: int = 0,
        status: int | None = None,
        body: dict | str | None = None,
    ) -> None:
        """`release()`, then block until the page has fully received and handled
        the response.

        The response waiter is registered before the release so the response
        cannot be missed. After it arrives, the body is read to the end and the
        page's queued jQuery callbacks are run, so the caller's next step never
        races a response that is still in flight or half-processed under load.
        """
        # Readiness: the parked POST is still parked and the page has run the
        # callbacks queued by whatever the test did while it was held (opening
        # or typing in a combobox), so the release never races that work.
        self.wait_until_held(count=len(self._held))
        settle_page_tasks(page=self._page)
        with self._page.expect_response(
            lambda response: (
                bool(TAG_BATCH_URL_PATTERN.match(response.url))
                and response.request.method == "POST"
            )
        ) as response_info:
            self.release(index=index, status=status, body=body)
        response_info.value.finished()
        settle_page_tasks(page=self._page)

    def _round_trip(self) -> None:
        settle_page_tasks(page=self._page)
        self._page.evaluate(_ROUND_TRIP_JS)

    def expect_nothing_sent(self) -> None:
        """No pre-flight GET and no POST left the page for the drop."""
        self._round_trip()
        assert self.preflight_count == 0, "a drop sent the pre-flight GET"
        assert self.request_count == 0, "a drop sent the tags/batch POST"

    def expect_post_count(self, expected: int) -> None:
        self._round_trip()
        assert self.request_count == expected


def settle_page_tasks(*, page: Page) -> None:
    """Resolve after a macrotask and two animation frames in the page, so jQuery
    callbacks queued by an already-received response have run before an absence
    assertion (no banner / no selection) is made."""
    page.evaluate(_SETTLE_JS)


def expect_no_drag_marks_left(*, page: Page) -> None:
    """Deterministic post-drop signal (auto-retrying): no chip is being dragged
    and no card carries a drop ring, invalid state or hint."""
    expect(page.locator(".tagDragging")).to_have_count(0)
    expect(page.locator(".tagDropTarget")).to_have_count(0)
    expect(page.locator(".tagDropInvalid")).to_have_count(0)
    expect(page.locator("[data-drop-hint]")).to_have_count(0)
    expect(page.locator(".tagDropGhost")).to_have_count(0)
    expect(page.locator(".tagDropExisting")).to_have_count(0)


# --- Tag permissions (per-UTub, manager-set) ----------------------------------

TAG_PERMISSIONS_OWNER_ID = 1
TAG_PERMISSIONS_MEMBER_ID = 2


def set_tags_permissions(
    *,
    app: Flask,
    utub_id: int,
    members_can_tag: bool = True,
    members_can_delete_tags: bool = True,
) -> None:
    """Write both tag-permission switches straight into the UTub's settings (a
    manager flipping them from another tab), like members_ui `seed_policy`."""
    set_utub_settings(
        app,
        utub_id,
        {
            "tags": {
                "members_can_tag": members_can_tag,
                "members_can_delete_tags": members_can_delete_tags,
            }
        },
    )


def expect_can_tag(*, page: Page, allowed: bool) -> None:
    """The URL deck mirrors the viewer's effective tag permission (auto-retries)."""
    expect(page.locator(HPL.URL_DECK)).to_have_attribute(
        "data-can-tag", "true" if allowed else "false"
    )


def expect_can_delete_tags(*, page: Page, allowed: bool) -> None:
    expect(page.locator(HPL.TAG_DECK)).to_have_attribute(
        "data-can-delete-tags", "true" if allowed else "false"
    )


def login_member_into_owner_utub(
    *,
    app: Flask,
    page: Page,
    mobile: bool = False,
    can_tag: bool = True,
    can_delete_tags: bool = True,
) -> int:
    """Log the plain member in on the owner's UTub (the mock data makes every user
    a plain member of every UTub) and return the UTub id. Waits on the member's
    initial ``data-can-tag`` / ``data-can-delete-tags`` (the values the test seeded
    before login, defaulting to allowed) so a later settings write cannot land
    before the page learned that initial state."""
    utub_id = get_utub_this_user_created(app, TAG_PERMISSIONS_OWNER_ID).id
    if mobile:
        login_user_and_select_utub_by_utubid_mobile(
            app=app, page=page, user_id=TAG_PERMISSIONS_MEMBER_ID, utub_id=utub_id
        )
    else:
        login_user_and_select_utub_by_utubid(
            app=app, page=page, user_id=TAG_PERMISSIONS_MEMBER_ID, utub_id=utub_id
        )
    expect_can_tag(page=page, allowed=can_tag)
    expect_can_delete_tags(page=page, allowed=can_delete_tags)
    return utub_id


def select_url_row(*, page: Page, utub_url_id: int) -> Locator:
    """Select a URL card (desktop click) and return the selected row."""
    row = page.locator(get_url_card_selector(utub_url_id=utub_url_id))
    row.click()
    selected = page.locator(
        f"{get_url_card_selector(utub_url_id=utub_url_id)}[urlselected='true']"
    )
    expect(selected).to_be_visible()
    return selected
