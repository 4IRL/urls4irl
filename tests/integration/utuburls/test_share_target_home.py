"""Integration tests for the /home handoff of a pending Android share."""

from __future__ import annotations

import time
from html import unescape
from typing import Any

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response

from backend.share_target.constants import (
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
)
from backend.utils.all_routes import ROUTES
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS
from backend.utils.strings.utub_strs import (
    MOBILE_PANEL_QUERY_PARAM,
    UTUB_ID_QUERY_PARAM,
)
from tests.integration.share_target_helpers import (
    has_share_banner,
    has_share_notice,
    parse_share_data,
)
from tests.integration.short_links.short_link_helpers import (
    CREATOR_ID,
    NON_XHR_HEADERS,
    logged_in_as,
)

pytestmark = pytest.mark.urls

LINK = "https://example.com/article?id=7"
TITLE = "A Shared Title"
NO_LINK_TEXT = "just words, no link here"
OTHER_USERS_UTUB_ID = 2
CREATORS_UTUB_ID = 1


def _share(client: FlaskClient, **params: str) -> Response:
    return client.get(
        url_for(ROUTES.SHARE_TARGET.SHARE, **params), headers=NON_XHR_HEADERS
    )


def _home(client: FlaskClient, query: str = "") -> Response:
    return client.get(url_for(ROUTES.UTUBS.HOME) + query)


def _stash(client: FlaskClient) -> dict[str, Any] | None:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY)


def _set_stash(client: FlaskClient, stash: Any) -> None:
    with client.session_transaction() as session:
        session[SHARE_TARGET_SESSION_KEY] = stash


def _page(response: Response) -> str:
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_link_share_renders_once_then_null(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user who shared a link and title
    WHEN /home renders twice
    THEN the first render carries the exact payload and the banner, the second
        renders null with no banner, and the stash is gone
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK, title=TITLE)
        first = _page(_home(client))
        second = _page(_home(client))
        stash_after = _stash(client)

    assert parse_share_data(first) == {"url": LINK, "title": TITLE}
    assert has_share_banner(first)
    assert not has_share_notice(first)
    assert parse_share_data(second) is None
    assert not has_share_banner(second)
    assert stash_after is None


def test_no_link_share_renders_notice_once(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user who shared text with no link
    WHEN /home renders twice
    THEN the first shows the dismissible notice with the constant text and a null
        payload, and the second shows nothing
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, text=NO_LINK_TEXT)
        first = _page(_home(client))
        second = _page(_home(client))

    assert has_share_notice(first)
    # Jinja escapes the apostrophe, so compare the decoded page text
    assert unescape(first).count(UI_TEST_STRINGS.SHARE_TARGET_NO_LINK_NOTICE) == 1
    assert 'data-bs-dismiss="alert"' in first
    assert parse_share_data(first) is None
    assert not has_share_banner(first)
    assert not has_share_notice(second)
    assert UI_TEST_STRINGS.SHARE_TARGET_NO_LINK_NOTICE not in unescape(second)


def test_non_dict_stash_renders_nothing(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _set_stash(client, "not-a-dict")
        page = _page(_home(client))

    assert parse_share_data(page) is None
    assert not has_share_banner(page)
    assert not has_share_notice(page)


def test_no_stash_renders_null_and_nothing_else(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    with logged_in_as(app, CREATOR_ID) as (client, _):
        page = _page(_home(client))

    assert parse_share_data(page) is None
    assert not has_share_banner(page)
    assert not has_share_notice(page)
    assert 'id="shareTargetAnnouncement"' not in page


def test_link_share_renders_live_region_and_chooser_markup(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK)
        page = _page(_home(client))

    for element_id in (
        "ShareTargetBanner",
        "ShareTargetCancel",
        "ShareTargetUrl",
        "ShareTargetPrompt",
        "ShareTargetNoUTubs",
        "ShareTargetConfirm",
        "shareTargetAnnouncement",
    ):
        assert f'id="{element_id}"' in page
    confirm_tag = page.split('id="ShareTargetConfirm"', 1)[1].split(">", 1)[0]
    assert 'aria-disabled="true"' in confirm_tag


def test_expired_stash_renders_nothing_and_is_consumed(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a stash older than the max age
    WHEN /home renders
    THEN it renders null with no banner or notice, and the stash is dropped
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK)
        stash = _stash(client)
        assert stash is not None
        stash["received_at"] = int(time.time()) - SHARE_TARGET_STASH_MAX_AGE_SECONDS - 5
        _set_stash(client, stash)
        page = _page(_home(client))
        stash_after = _stash(client)

    assert parse_share_data(page) is None
    assert not has_share_banner(page)
    assert not has_share_notice(page)
    assert stash_after is None


@pytest.mark.parametrize(
    "overrides",
    [
        {"received_at": None},
        {"received_at": "soon"},
        {"received_at": True},
        {"url": 5},
        {"url": None},
        {"title": None},
        {"kind": "unknown"},
        {"url": "javascript:alert(1)"},
        {"url": "ftp://example.com/file"},
    ],
)
def test_malformed_stash_renders_nothing(
    every_user_makes_a_unique_utub, app: Flask, overrides: dict[str, Any]
) -> None:
    """
    GIVEN a valid link stash with one field made malformed (wrong type, unknown kind,
        or a URL failing re-validation)
    WHEN /home renders
    THEN it renders null with no banner or notice
    """
    malformed = {
        "kind": "link",
        "url": LINK,
        "title": "t",
        "received_at": int(time.time()),
        **overrides,
    }
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _set_stash(client, malformed)
        page = _page(_home(client))
        stash_after = _stash(client)

    assert parse_share_data(page) is None
    assert not has_share_banner(page)
    assert not has_share_notice(page)
    assert stash_after is None


def test_invalid_utubid_redirect_does_not_consume_the_stash(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a pending share and a user who is not a member of the requested UTub
    WHEN they hit /home?UTubID=<foreign utub> (a redirect branch)
    THEN the redirect leaves the stash, and the following bare /home consumes it
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK, title=TITLE)
        redirect_response = _home(
            client, f"?{UTUB_ID_QUERY_PARAM}={OTHER_USERS_UTUB_ID}"
        )
        stash_after_redirect = _stash(client)
        bare = _page(_home(client))
        home_url = url_for(ROUTES.UTUBS.HOME)

    assert redirect_response.status_code == 302
    assert redirect_response.headers["Location"] == home_url
    assert stash_after_redirect is not None
    assert parse_share_data(bare) == {"url": LINK, "title": TITLE}
    assert has_share_banner(bare)


@pytest.mark.parametrize(
    "query",
    [
        f"?{UTUB_ID_QUERY_PARAM}={CREATORS_UTUB_ID}",
        f"?{MOBILE_PANEL_QUERY_PARAM}=utubs",
    ],
)
def test_utubid_and_panel_only_renders_leave_the_stash(
    every_user_makes_a_unique_utub, app: Flask, query: str
) -> None:
    """
    GIVEN a pending share
    WHEN /home renders with a member UTubID or a panel-only query
    THEN the page shows no payload or banner and leaves the stash, and the next bare
        /home renders it
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK)
        with_query = _page(_home(client, query))
        stash_after_query = _stash(client)
        bare = _page(_home(client))

    assert parse_share_data(with_query) is None
    assert not has_share_banner(with_query)
    assert stash_after_query is not None
    assert parse_share_data(bare) == {"url": LINK, "title": ""}


def test_unknown_home_query_param_still_404s_and_keeps_the_stash(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK)
        response = _home(client, "?url=https://example.com")
        stash_after = _stash(client)

    assert response.status_code == 404
    assert stash_after is not None


def test_logout_clears_the_stash(every_user_makes_a_unique_utub, app: Flask) -> None:
    """
    GIVEN a pending share
    WHEN the user logs out
    THEN the stash is gone from the session
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK)
        assert _stash(client) is not None
        client.get(url_for(ROUTES.USERS.LOGOUT))
        stash_after_logout = _stash(client)

    assert stash_after_logout is None


def test_url_is_escaped_in_banner_and_json_in_share_data(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a shared URL containing <, " and '
    WHEN /home renders it
    THEN the banner text is HTML-escaped (no raw markup) and #share-data round-trips
        the exact URL through JSON
    """
    tricky = "https://example.com/p?q=<b>x</b>&a=\"y\"&c='z'"
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=tricky)
        page = _page(_home(client))

    assert parse_share_data(page) == {"url": tricky, "title": ""}
    assert "<b>x</b>" not in page
    assert "&lt;b&gt;x&lt;/b&gt;" in page
    assert "&#34;y&#34;" in page
    assert "&#39;z&#39;" in page
