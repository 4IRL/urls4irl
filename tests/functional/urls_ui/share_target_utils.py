import re
from urllib.parse import urlencode

from flask import Flask
from playwright.sync_api import Locator, Page, Request, expect

from backend.models.utub_members import Utub_Members
from tests.functional.locators import HomePageLocators as HPL
from tests.functional.playwright_utils import current_base_url

SHARED_URL = "https://example.com/shared-page"
SHARED_URL_VISIBLE = "example.com/shared-page"
SHARED_TITLE = "Shared Page Title"

_UTUB_FETCH_PATH = re.compile(r"/utubs/(\d+)$")


def user_utub_ids(*, app: Flask, user_id: int) -> list[int]:
    """UTub ids this user is a member of, ascending."""
    with app.app_context():
        return [
            member.utub_id
            for member in Utub_Members.query.filter(Utub_Members.user_id == user_id)
            .order_by(Utub_Members.utub_id)
            .all()
        ]


def share_path(
    *, url: str | None = SHARED_URL, title: str | None = SHARED_TITLE
) -> str:
    params: dict[str, str] = {}
    if url is not None:
        params["url"] = url
    if title is not None:
        params["title"] = title
    return f"/share?{urlencode(params)}"


def open_share(
    *,
    page: Page,
    url: str | None = SHARED_URL,
    title: str | None = SHARED_TITLE,
) -> None:
    """Visit /share as an installed app's share sheet would and wait for the
    chooser banner on the bare /home it redirects to."""
    page.goto(f"{current_base_url(page=page)}{share_path(url=url, title=title)}")
    page.wait_for_url("**/home")
    expect(page.locator(HPL.SHARE_BANNER)).to_be_visible()


def utub_row(*, page: Page, utub_id: int) -> Locator:
    return page.locator(f"{HPL.SELECTORS_UTUB}[utubid='{utub_id}']")


def record_utub_fetches(*, page: Page) -> list[int]:
    """Start collecting the id of every GET /utubs/<id> the page issues. The
    returned list grows as requests fire."""
    fetched: list[int] = []

    def on_request(request: Request) -> None:
        if request.method != "GET":
            return
        match = _UTUB_FETCH_PATH.search(request.url.split("?")[0])
        if match:
            fetched.append(int(match.group(1)))

    page.on("request", on_request)
    return fetched


def pickable_utub_ids(*, page: Page) -> list[int]:
    """Ids of chooser rows that are visible and not locked, in DOM order."""
    return [
        int(raw)
        for raw in page.locator(
            f"{HPL.SELECTORS_UTUB}:not({HPL.SHARE_LOCKED_UTUB}):not(.hidden)"
        ).evaluate_all("els => els.map(el => el.getAttribute('utubid'))")
    ]


def expect_form_prefilled(*, page: Page, title: str = SHARED_TITLE) -> None:
    expect(page.locator(HPL.WRAP_URL_CREATE)).to_be_visible()
    expect(page.locator(HPL.INPUT_URL_STRING_CREATE)).to_have_value(
        re.compile(re.escape(SHARED_URL_VISIBLE))
    )
    expect(page.locator(HPL.INPUT_URL_TITLE_CREATE)).to_have_value(title)
