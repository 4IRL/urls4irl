"""Integration tests for ``GET /share/add`` (stash peek) and ``POST /share/done``."""

from __future__ import annotations

import html
import json
import re
import time
from datetime import datetime, timezone
from typing import Any

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response
from markupsafe import escape

from backend import db
from backend.metrics.events import EventName
from backend.models.utub_members import Utub_Members
from backend.models.utubs import Utubs
from backend.share_target.constants import (
    SHARE_TARGET_RATE_LIMIT,
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
)
from backend.utils.all_routes import ROUTES
from backend.utils.constants import CONSTANTS
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.email_validation_strs import EMAILS
from backend.utils.strings.model_strs import MODELS
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS
from tests.integration.invite_links.invite_route_helpers import (
    disable_limiter,
    enable_limiter,
)
from tests.integration.short_links.short_link_helpers import (
    CREATOR_ID,
    NON_XHR_HEADERS,
    anonymous_client,
    logged_in_as,
)
from tests.integration.system.metrics_helpers import (
    count_counter_keys,
    sum_counter_values,
)
from tests.utils_for_test import get_csrf_token

pytestmark = pytest.mark.urls

LINK = "https://example.com/article?id=7"
TITLE = "A Secret Title"
APP_WIDE_SESSION_KEYS = {"csrf_token", "nonce"}


def _url(app: Flask, endpoint: str, **params: str) -> str:
    with app.test_request_context():
        return url_for(endpoint, **params)


def _get_add(client: FlaskClient) -> Response:
    return client.get(
        _url(client.application, ROUTES.SHARE_TARGET.SHARE_ADD),
        headers=NON_XHR_HEADERS,
    )


def _post_done(client: FlaskClient, csrf: str | None = None) -> Response:
    headers = {} if csrf is None else {"X-CSRFToken": csrf}
    return client.post(
        _url(client.application, ROUTES.SHARE_TARGET.CLEAR_SHARE), headers=headers
    )


def _put_stash(client: FlaskClient, **overrides: Any) -> dict[str, Any]:
    stash: dict[str, Any] = {
        "kind": "link",
        "url": LINK,
        "title": TITLE,
        "received_at": int(time.time()),
    }
    stash.update(overrides)
    with client.session_transaction() as session:
        session[SHARE_TARGET_SESSION_KEY] = stash
    return stash


def _session_snapshot(client: FlaskClient) -> dict[str, Any]:
    with client.session_transaction() as session:
        return dict(session)


def _share_keys(snapshot: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in snapshot.items()
        if "share" in key.lower() and key not in APP_WIDE_SESSION_KEYS
    }


def _csrf(client: FlaskClient) -> str:
    response = client.get(_url(client.application, ROUTES.SPLASH.SPLASH_PAGE))
    return get_csrf_token(response.get_data(), meta_tag=True)


# --------------------------------------------------------------------------- #
# GET /share/add
# --------------------------------------------------------------------------- #


def test_share_add_anonymous_redirects_to_splash_with_next(app: Flask) -> None:
    """
    GIVEN a signed-out visitor
    WHEN they GET /share/add
    THEN they are redirected to the splash page with next=/share/add (built by us)
    """
    client = anonymous_client(app)
    _put_stash(client)
    response = _get_add(client)

    assert response.status_code == 302
    assert response.headers["Location"] == "/?next=/share/add"
    assert "example.com" not in response.headers["Location"]


@pytest.mark.parametrize("stash_kind", ["valid", "none", "expired", "malformed"])
def test_share_add_renders_and_never_writes_the_stash(
    every_user_makes_a_unique_utub, app: Flask, stash_kind: str
) -> None:
    """
    GIVEN a signed-in user with a valid, absent, expired or malformed stash
    WHEN they GET /share/add
    THEN it renders 200 with no-store + no-referrer and the stash is untouched
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        if stash_kind == "valid":
            _put_stash(client)
        elif stash_kind == "expired":
            _put_stash(
                client,
                received_at=int(time.time()) - SHARE_TARGET_STASH_MAX_AGE_SECONDS - 5,
            )
        elif stash_kind == "malformed":
            with client.session_transaction() as session:
                session[SHARE_TARGET_SESSION_KEY] = "not-a-dict"
        before = _session_snapshot(client)
        response = _get_add(client)
        after = _session_snapshot(client)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert (
        response.headers[CONFIG_ENVS.REFERRER_POLICY]
        == CONFIG_ENVS.NO_REFERRER_POLICY_VALUE
    )
    assert (SHARE_TARGET_SESSION_KEY in before) == (SHARE_TARGET_SESSION_KEY in after)
    assert before.get(SHARE_TARGET_SESSION_KEY) == after.get(SHARE_TARGET_SESSION_KEY)
    assert _share_keys(before) == _share_keys(after)
    assert set(after) - set(before) <= APP_WIDE_SESSION_KEYS | {
        EMAILS.EMAIL_VALIDATED_SESS_KEY
    }
    page = response.get_data(as_text=True)
    assert (html.escape(LINK) in page) == (stash_kind == "valid")
    expected_state = "link" if stash_kind == "valid" else "no_link"
    assert f'data-share-state="{expected_state}"' in page


def test_share_add_emits_no_metric(
    metrics_enabled_app,
    provide_metrics_redis,
    every_user_makes_a_unique_utub,
    app: Flask,
) -> None:
    """
    GIVEN metrics enabled and a stashed share
    WHEN a signed-in user loads /share/add
    THEN no share_target_received event is recorded
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _put_stash(client)
        assert _get_add(client).status_code == 200

    assert (
        count_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED) == 0
    )


def test_share_add_unvalidated_session_redirects_to_splash_stash_retained(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN an authenticated session whose email-validated flag is falsy
    WHEN they GET /share/add
    THEN they are redirected to the bare splash page and the stash is retained
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        stash = _put_stash(client)
        with client.session_transaction() as session:
            session[EMAILS.EMAIL_VALIDATED_SESS_KEY] = False
        response = _get_add(client)
        retained = _session_snapshot(client).get(SHARE_TARGET_SESSION_KEY)

    assert response.status_code == 302
    assert response.headers["Location"] == _url(app, ROUTES.SPLASH.SPLASH_PAGE)
    assert retained == stash


def test_share_add_stale_unvalidated_account_is_redirected(
    stale_session_unvalidated_user,
) -> None:
    """
    GIVEN a stale session for an account whose email is not validated
    WHEN they GET /share/add
    THEN they get a redirect (to the splash page), never the screen
    """
    client, _, app = stale_session_unvalidated_user
    response = _get_add(client)

    assert response.status_code == 302
    assert response.headers["Location"].startswith(_url(app, ROUTES.SPLASH.SPLASH_PAGE))


def test_share_add_rate_limit_shares_the_share_constant(app: Flask) -> None:
    """
    GIVEN the real limiter at SHARE_TARGET_RATE_LIMIT
    WHEN a client hits /share/add past the limit
    THEN the extra request is a 429 (same bucket constant as /share)
    """
    allowed = int(SHARE_TARGET_RATE_LIMIT.split(" ")[0])
    client = anonymous_client(app)
    enable_limiter(app)
    try:
        for _ in range(allowed):
            assert _get_add(client).status_code == 302
        limited = _get_add(client)
    finally:
        disable_limiter()

    assert limited.status_code == 429


# --------------------------------------------------------------------------- #
# POST /share/done
# --------------------------------------------------------------------------- #


def test_share_done_clears_a_stash_and_returns_204(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user with a stash
    WHEN they POST /share/done with a CSRF token
    THEN 204, an empty body, no-store, and the stash is gone
    """
    with logged_in_as(app, CREATOR_ID) as (client, csrf):
        _put_stash(client)
        response = _post_done(client, csrf)
        stash = _session_snapshot(client).get(SHARE_TARGET_SESSION_KEY)

    assert response.status_code == 204
    assert response.get_data() == b""
    assert response.headers["Cache-Control"] == "no-store"
    assert stash is None


def test_share_done_without_a_stash_is_still_204(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    with logged_in_as(app, CREATOR_ID) as (client, csrf):
        response = _post_done(client, csrf)

    assert response.status_code == 204
    assert response.get_data() == b""


def test_share_done_anonymous_is_204_and_clears(app: Flask) -> None:
    client = anonymous_client(app)
    csrf = _csrf(client)
    _put_stash(client)
    response = _post_done(client, csrf)

    assert response.status_code == 204
    assert _session_snapshot(client).get(SHARE_TARGET_SESSION_KEY) is None


def test_share_done_missing_csrf_is_403_and_stash_untouched(app: Flask) -> None:
    client = anonymous_client(app)
    _csrf(client)
    stash = _put_stash(client)
    response = _post_done(client)

    assert response.status_code == 403
    assert _session_snapshot(client).get(SHARE_TARGET_SESSION_KEY) == stash


def test_share_done_get_is_method_not_allowed(app: Flask) -> None:
    response = anonymous_client(app).get(
        _url(app, ROUTES.SHARE_TARGET.CLEAR_SHARE), headers=NON_XHR_HEADERS
    )
    assert response.status_code == 405


def test_share_done_rate_limit_trips_with_429(app: Flask) -> None:
    allowed = int(SHARE_TARGET_RATE_LIMIT.split(" ")[0])
    client = anonymous_client(app)
    csrf = _csrf(client)
    enable_limiter(app)
    try:
        for _ in range(allowed):
            assert _post_done(client, csrf).status_code == 204
        limited = _post_done(client, csrf)
    finally:
        disable_limiter()

    assert limited.status_code == 429


def test_share_done_records_api_hit_and_no_domain_event(
    metrics_enabled_app,
    provide_metrics_redis,
    every_user_makes_a_unique_utub,
    app: Flask,
) -> None:
    """
    GIVEN metrics enabled
    WHEN a signed-in user POSTs /share/done
    THEN one API_HIT is recorded for the endpoint and no share domain event fires
    """
    with logged_in_as(app, CREATOR_ID) as (client, csrf):
        _put_stash(client)
        before = sum_counter_values(provide_metrics_redis, EventName.API_HIT)
        assert _post_done(client, csrf).status_code == 204
        after = sum_counter_values(provide_metrics_redis, EventName.API_HIT)

    assert after - before == 1
    assert (
        count_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED) == 0
    )


@pytest.mark.parametrize("stash_kind", ["link", "no_link"])
def test_bare_home_renders_no_share_markup_and_leaves_stash(
    every_user_makes_a_unique_utub, app: Flask, stash_kind: str
) -> None:
    """
    GIVEN a signed-in user with a pending share stash in the session
    WHEN they load bare /home
    THEN no share markup renders and the stash is untouched (still peekable)
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        stash = _put_stash(client, kind=stash_kind)
        response = client.get(_url(app, ROUTES.UTUBS.HOME))
        after = _session_snapshot(client)

    assert response.status_code == 200
    page = response.get_data(as_text=True)
    for marker in (
        "ShareNoLinkNotice",
        "shareTargetAnnouncement",
        "share-data",
        "ShareTargetBanner",
    ):
        assert marker not in page
    assert LINK not in page
    assert after.get(SHARE_TARGET_SESSION_KEY) == stash


# --------------------------------------------------------------------------- #
# GET /share/add page shell (Step 3)
# --------------------------------------------------------------------------- #

_UTUBS_DATA_PATTERN = re.compile(
    r'<script id="share-utubs-data" type="application/json">(.*?)</script>', re.DOTALL
)


def _render_add(app: Flask, **stash_overrides: Any) -> str:
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _put_stash(client, **stash_overrides)
        response = _get_add(client)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _embedded_utubs(page: str) -> list[dict[str, Any]]:
    match = _UTUBS_DATA_PATTERN.search(page)
    assert match is not None
    return json.loads(match.group(1))


def test_share_add_link_card_utub_json_and_config(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user with a valid stash and one UTub
    WHEN they GET /share/add
    THEN the page carries the link card, the picker shell, the embedded UTub JSON,
        the app config, the CSP nonce on the module script and the search input
    """
    page = _render_add(app)

    assert 'id="ShareLinkCard"' in page
    assert html.escape(LINK) in page
    assert 'id="app-config"' in page
    assert 'id="ShareSearch" class="share-input" type="search"' in page
    assert 'for="ShareSearch"' in page
    assert f'placeholder="{CONSTANTS.STRINGS.SHARE_TARGET_SEARCH_PLACEHOLDER}"' in page
    assert 'placeholder="Search for UTubs"' in page
    assert re.search(
        r'<svg class="share-search-icon"[^>]*aria-hidden="true"', page, re.DOTALL
    )
    assert "M11.742 10.344a6.5 6.5 0 1 0-1.397 1.398" in page
    # src is empty when CI has no vite build, so only the nonce and type are asserted
    assert re.search(r'<script nonce="[^"]+" type="module" src="[^"]*"', page)
    utubs = _embedded_utubs(page)
    assert [utub[MODELS.ID] for utub in utubs] == [1]
    assert "ShareNoUtubsCard" not in page
    assert "ShareAllLockedCard" not in page
    assert "ShareNoLinkCard" not in page


def test_share_add_escapes_the_link_text(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a stash whose link carries markup-significant characters
    WHEN /share/add renders
    THEN the link appears HTML-escaped and never raw
    """
    hostile = 'https://example.com/a?x=<b>&y="q"\''
    page = _render_add(app, url=hostile)

    assert hostile not in page
    assert "<b>" not in page.split('id="ShareLinkUrl"', 1)[1].split("</p>", 1)[0]


def test_share_add_title_prefill_is_truncated_with_matching_maxlength(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a shared title longer than the max URL title length
    WHEN /share/add renders
    THEN the title input carries the truncated value and the matching maxlength
    """
    max_length = CONSTANTS.URLS.MAX_URL_TITLE_LENGTH
    page = _render_add(app, title="T" * (max_length + 25))

    assert f'value="{"T" * max_length}"' in page
    assert "T" * (max_length + 1) not in page
    assert f'maxlength="{max_length}"' in page
    assert f'maxlength="{CONSTANTS.TAGS.MAX_TAG_LENGTH}"' in page


def test_share_add_title_falls_back_to_the_hostname(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    page = _render_add(app, title="")

    assert 'value="example.com"' in page


def test_share_add_orders_pinned_utubs_first(
    every_user_in_every_utub, app: Flask
) -> None:
    """
    GIVEN a user in several UTubs who pinned one that is not first by default
    WHEN /share/add renders
    THEN the embedded JSON lists the pinned UTub first
    """
    default_order = [utub[MODELS.ID] for utub in _embedded_utubs(_render_add(app))]
    pin_id = default_order[-1]
    with app.app_context():
        membership = Utub_Members.query.filter(
            Utub_Members.user_id == CREATOR_ID, Utub_Members.utub_id == pin_id
        ).one()
        membership.pinned_at = datetime.now(timezone.utc)
        db.session.commit()

    utubs = _embedded_utubs(_render_add(app))

    assert len(utubs) > 1
    assert utubs[0][MODELS.ID] == pin_id
    assert utubs[0][MODELS.IS_PINNED] is True
    assert [utub[MODELS.ID] for utub in utubs[1:]] == default_order[:-1]


def test_share_add_no_utubs_card(register_multiple_users, app: Flask) -> None:
    """
    GIVEN a user with no UTubs
    WHEN /share/add renders
    THEN the no-UTubs card shows and no picker or form is rendered
    """
    page = _render_add(app)

    assert 'id="ShareNoUtubsCard"' in page
    assert UI_TEST_STRINGS.SHARE_TARGET_NO_UTUBS in page
    assert 'id="ShareSearch"' not in page
    assert 'id="ShareForm"' not in page


def test_share_add_all_locked_card(every_user_makes_a_unique_utub, app: Flask) -> None:
    """
    GIVEN a user whose UTubs are all locked
    WHEN /share/add renders
    THEN the all-locked card shows (not the no-UTubs card) and no picker is rendered
    """
    with app.app_context():
        for utub in Utubs.query.all():
            utub.is_locked = True
        db.session.commit()

    page = _render_add(app)

    assert 'id="ShareAllLockedCard"' in page
    assert UI_TEST_STRINGS.SHARE_TARGET_ALL_LOCKED in page
    assert "ShareNoUtubsCard" not in page
    assert 'id="ShareSearch"' not in page


@pytest.mark.parametrize("stash_kind", ["none", "no_link"])
def test_share_add_no_link_card_secondary_line_and_open_button(
    every_user_makes_a_unique_utub, app: Flask, stash_kind: str
) -> None:
    """
    GIVEN no usable stash (absent or a no-link share)
    WHEN /share/add renders
    THEN the single no-link card carries its message, the neutral secondary line and
        an "Open URLS4IRL" anchor to /home, with no picker or link card
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        if stash_kind == "no_link":
            _put_stash(client, kind="no_link")
        page = _get_add(client).get_data(as_text=True)

    assert 'id="ShareNoLinkCard"' in page
    assert str(escape(UI_TEST_STRINGS.SHARE_TARGET_NO_LINK_NOTICE)) in page
    assert str(escape(UI_TEST_STRINGS.SHARE_TARGET_NO_LINK_SECONDARY)) in page
    assert re.search(
        r'<a id="ShareOpenApp"[^>]*href="/home"[^>]*>\s*'
        + re.escape(UI_TEST_STRINGS.SHARE_TARGET_OPEN_APP),
        page,
    )
    assert "ShareLinkCard" not in page
    assert "ShareSearch" not in page


@pytest.mark.parametrize(
    "stash",
    [
        pytest.param(["not", "a", "dict"], id="non_dict"),
        pytest.param(
            {"kind": "link", "url": LINK, "title": TITLE}, id="no_received_at"
        ),
        pytest.param(
            {"kind": "link", "url": LINK, "title": TITLE, "received_at": True},
            id="bool_received_at",
        ),
        pytest.param(
            {"kind": "link", "url": LINK, "title": TITLE, "received_at": "12345"},
            id="non_int_received_at",
        ),
        pytest.param(
            {"kind": "bogus", "url": LINK, "title": TITLE, "received_at": 0},
            id="unknown_kind",
        ),
        pytest.param(
            {"kind": "link", "url": 5, "title": TITLE, "received_at": 0},
            id="non_str_url",
        ),
        pytest.param(
            {"kind": "link", "url": LINK, "title": None, "received_at": 0},
            id="non_str_title",
        ),
        pytest.param(
            {
                "kind": "link",
                "url": "javascript:alert(1)",
                "title": TITLE,
                "received_at": 0,
            },
            id="url_fails_revalidation",
        ),
    ],
)
def test_share_add_malformed_stash_fails_closed_to_no_link_card(
    every_user_makes_a_unique_utub, app: Flask, stash: Any
) -> None:
    """
    GIVEN a stash that is malformed in one specific way (received_at is fresh unless
        the case is about it)
    WHEN /share/add renders
    THEN it falls back to the no-link card and never echoes the link or title
    """
    if isinstance(stash, dict) and stash.get("received_at") == 0:
        stash["received_at"] = int(time.time())
    with logged_in_as(app, CREATOR_ID) as (client, _):
        with client.session_transaction() as session:
            session[SHARE_TARGET_SESSION_KEY] = stash
        response = _get_add(client)

    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'data-share-state="no_link"' in page
    assert 'id="ShareNoLinkCard"' in page
    assert "ShareLinkCard" not in page
    assert html.escape(LINK) not in page
    assert "javascript:alert" not in page
    assert TITLE not in page


def test_share_add_expired_session_heading_and_login_link(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user with a valid stash
    WHEN /share/add renders
    THEN a hidden focusable expired-session heading and the splash-detour login link
        (next=/share/add) are present for the frontend to reveal
    """
    page = _render_add(app)

    assert re.search(r'<section id="ShareExpired"[^>]*\bhidden\b', page)
    assert re.search(r'<h2 id="ShareExpiredHeading" tabindex="-1">', page)
    assert (
        'id="ShareExpiredLogin" class="share-secondary" href="/?next=/share/add"'
        in page
    )
