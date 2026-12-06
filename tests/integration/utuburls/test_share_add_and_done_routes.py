"""Integration tests for ``GET /share/add`` (stash peek) and ``POST /share/done``."""

from __future__ import annotations

import time
from typing import Any

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response

from backend.metrics.events import EventName
from backend.share_target.constants import (
    SHARE_TARGET_RATE_LIMIT,
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
)
from backend.utils.all_routes import ROUTES
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.email_validation_strs import EMAILS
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
    assert LINK not in page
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
