"""Integration tests for the ``GET /share`` Android share-target route."""

from __future__ import annotations

from typing import Any

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response

from backend import db
from backend.metrics.events import EventName
from backend.models.utub_urls import Utub_Urls
from backend.models.utubs import Utubs
from backend.share_target.constants import (
    SHARE_TARGET_RATE_LIMIT,
    SHARE_TARGET_SESSION_KEY,
)
from backend.utils.all_routes import ROUTES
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
    find_counter_keys,
    parse_dims,
    sum_counter_values,
)

pytestmark = pytest.mark.urls

LINK = "https://example.com/article?id=7"
TITLE = "A Secret Title"
NO_LINK_TEXT = "just words, no link here"


def _url(app: Flask, endpoint: str, **params: str) -> str:
    """Build a URL outside a request (anonymous clients have no preserved context)."""
    with app.test_request_context():
        return url_for(endpoint, **params)


def _share(
    client: FlaskClient,
    *,
    url: str | None = None,
    text: str | None = None,
    title: str | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    params = {
        key: value
        for key, value in (("url", url), ("text", text), ("title", title))
        if value is not None
    }
    return client.get(
        _url(client.application, ROUTES.SHARE_TARGET.SHARE, **params),
        headers={**NON_XHR_HEADERS, **(headers or {})},
    )


def _stash(client: FlaskClient) -> dict[str, Any] | None:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY)


def _without_received_at(stash: dict[str, Any] | None) -> dict[str, Any]:
    assert stash is not None
    assert isinstance(stash.pop("received_at"), int)
    return stash


def _row_counts(app: Flask) -> tuple[int, int]:
    with app.app_context():
        return (
            db.session.query(Utubs).count(),
            db.session.query(Utub_Urls).count(),
        )


def _share_add_url(app: Flask) -> str:
    return _url(app, ROUTES.SHARE_TARGET.SHARE_ADD)


def _splash_next_url(app: Flask) -> str:
    return _url(app, ROUTES.SPLASH.SPLASH_PAGE, next=_share_add_url(app))


def test_logged_in_valid_link_redirects_to_share_add_and_stashes_it(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    """
    GIVEN a signed-in user
    WHEN they share a link with a title
    THEN they get a 302 to /share/add (link absent) and the session holds the stash
    """
    with logged_in_as(app, CREATOR_ID) as (client, _):
        response = _share(client, url=LINK, title=TITLE)
        stash = _stash(client)

    assert response.status_code == 302
    assert response.headers["Location"] == _share_add_url(app)
    assert "?" not in response.headers["Location"]
    assert _without_received_at(stash) == {
        "kind": "link",
        "url": LINK,
        "title": TITLE,
    }


def test_anonymous_valid_link_redirects_to_splash_with_share_add_next(
    app: Flask,
) -> None:
    """
    GIVEN a signed-out visitor
    WHEN they share a link
    THEN they get a 302 to /?next=/share/add with no link in Location, stash set
    """
    client = anonymous_client(app)
    response = _share(client, url=LINK)

    assert response.status_code == 302
    assert response.headers["Location"] == _splash_next_url(app)
    assert response.headers["Location"] == "/?next=/share/add"
    assert "example.com" not in response.headers["Location"]
    assert _without_received_at(_stash(client)) == {
        "kind": "link",
        "url": LINK,
        "title": "",
    }


def test_link_inside_text_is_extracted(app: Flask) -> None:
    client = anonymous_client(app)
    _share(client, text=f"Look at this: {LINK}.", title="t")
    stash = _without_received_at(_stash(client))
    assert stash["url"] == LINK
    assert stash["title"] == "t"


@pytest.mark.parametrize(
    "params",
    [
        {"text": NO_LINK_TEXT},
        {},
        {"url": "javascript:alert(1)"},
        {"url": "ftp://example.com/x"},
        {"text": "see https:///nohost"},
    ],
)
def test_no_valid_link_stashes_no_link(app: Flask, params: dict[str, str]) -> None:
    client = anonymous_client(app)
    response = _share(client, **params)

    assert response.status_code == 302
    assert _without_received_at(_stash(client)) == {"kind": "no_link"}


def test_second_share_overwrites_the_first(app: Flask) -> None:
    client = anonymous_client(app)
    _share(client, url=LINK, title=TITLE)
    _share(client, text=NO_LINK_TEXT)
    assert _without_received_at(_stash(client)) == {"kind": "no_link"}

    _share(client, url="https://second.example/")
    stash = _without_received_at(_stash(client))
    assert stash["url"] == "https://second.example/"
    assert stash["title"] == ""


@pytest.mark.parametrize("signed_in", [True, False])
def test_response_headers_are_no_store_and_no_referrer(
    every_user_makes_a_unique_utub, app: Flask, signed_in: bool
) -> None:
    if signed_in:
        with logged_in_as(app, CREATOR_ID) as (client, _):
            response = _share(client, url=LINK)
    else:
        response = _share(anonymous_client(app), url=LINK)

    assert response.status_code == 302
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_share_creates_no_utub_or_url_rows(
    every_user_makes_a_unique_utub, app: Flask
) -> None:
    before = _row_counts(app)
    with logged_in_as(app, CREATOR_ID) as (client, _):
        _share(client, url=LINK, title=TITLE)
    _share(anonymous_client(app), url=LINK)
    assert _row_counts(app) == before


def test_post_is_method_not_allowed(app: Flask) -> None:
    response = anonymous_client(app).post(
        _url(app, ROUTES.SHARE_TARGET.SHARE), headers=NON_XHR_HEADERS
    )
    assert response.status_code == 405


@pytest.mark.parametrize(
    ("params", "outcome"),
    [
        ({"url": LINK, "title": TITLE}, "valid_url"),
        ({"text": NO_LINK_TEXT, "title": TITLE}, "no_url"),
        ({"url": "javascript:alert(1)", "title": TITLE}, "invalid_url"),
    ],
)
@pytest.mark.parametrize("signed_in", [True, False])
def test_one_event_per_share_with_exact_dims(
    metrics_enabled_app,
    provide_metrics_redis,
    every_user_makes_a_unique_utub,
    app: Flask,
    params: dict[str, str],
    outcome: str,
    signed_in: bool,
) -> None:
    """
    GIVEN metrics enabled
    WHEN one share arrives for each outcome and auth state
    THEN exactly one event carries the closed dims and nothing from the payload
    """
    if signed_in:
        with logged_in_as(app, CREATOR_ID) as (client, _):
            assert _share(client, **params).status_code == 302
    else:
        assert _share(anonymous_client(app), **params).status_code == 302

    keys = find_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED)
    assert len(keys) == 1
    assert (
        sum_counter_values(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED) == 1
    )
    dims = parse_dims(keys[0])
    assert set(dims) == {"outcome", "auth_state", "device_type"}
    assert dims["outcome"] == outcome
    assert dims["auth_state"] == ("signed_in" if signed_in else "signed_out")

    raw_key = keys[0].decode()
    for secret in (LINK, "example.com", TITLE, "javascript"):
        assert secret not in raw_key
    for value in dims.values():
        assert "example" not in str(value)
        assert TITLE not in str(value)


def test_forced_rate_limit_is_a_smoke_check_only(
    metrics_enabled_app, provide_metrics_redis, app: Flask
) -> None:
    """
    GIVEN a request forced into the 429 handler (the limiter is not consulted)
    WHEN it shares a link
    THEN no stash is written and no event is emitted
    """
    client = anonymous_client(app)
    response = _share(client, url=LINK, headers={"X-Force-Rate-Limit": "1"})

    assert response.status_code == 429
    assert _stash(client) is None
    assert (
        count_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED) == 0
    )


def test_real_limiter_trips_on_the_thirty_first_share(
    metrics_enabled_app, provide_metrics_redis, app: Flask
) -> None:
    """
    GIVEN the real limiter at SHARE_TARGET_RATE_LIMIT
    WHEN a client shares 30 links and then a 31st
    THEN the 31st is a 429, the stash is still the 30th share and 30 events exist
    """
    allowed = int(SHARE_TARGET_RATE_LIMIT.split(" ")[0])
    assert allowed == 30
    client = anonymous_client(app)
    enable_limiter(app)
    try:
        for index in range(allowed):
            response = _share(client, url=f"https://example.com/{index}")
            assert response.status_code == 302
        limited = _share(client, url="https://example.com/rejected")
    finally:
        disable_limiter()

    assert limited.status_code == 429
    assert (
        _without_received_at(_stash(client))["url"]
        == f"https://example.com/{allowed - 1}"
    )
    assert (
        sum_counter_values(provide_metrics_redis, EventName.SHARE_TARGET_RECEIVED)
        == allowed
    )
