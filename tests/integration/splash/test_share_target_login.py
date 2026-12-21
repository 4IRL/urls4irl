"""A share made while signed out survives password, OAuth and email-validation logins.

``/share`` stashes the link in the server session and redirects an anonymous visitor to
the splash page. Every login path must leave that stash alone so it is still there for
``/share/add``; bare ``/home`` neither renders nor consumes it.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Generator
from unittest import mock

import pytest
from flask import Flask, g, redirect, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response

from backend import db
from backend.models.users import Users
from backend.share_target.constants import (
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
)
from backend.utils.all_routes import OAUTH_ROUTES, ROUTES
from backend.utils.strings.splash_form_strs import LOGIN_FORM, REGISTER_FORM
from scripts import notifs_hub
from tests.integration.short_links.short_link_helpers import NON_XHR_HEADERS
from tests.integration.splash import test_oauth_github as github_module
from tests.integration.splash import test_oauth_google as google_module
from tests.integration.splash.conftest import (
    patch_email_confirmation_spy,
    register_json,
)
from tests.models_for_test import valid_user_3
from tests.utils_for_test import get_csrf_token

pytestmark = pytest.mark.splash

LINK = "https://example.com/shared?id=9"
TITLE = "Shared While Signed Out"
PASSWORD = "SharePass1234"
SHARE_ADD_PATH = "/share/add"


def _share_anonymously(client: FlaskClient, **params: str) -> None:
    with client.application.test_request_context():
        share_url = url_for(ROUTES.SHARE_TARGET.SHARE, **params)
        splash_url = url_for(ROUTES.SPLASH.SPLASH_PAGE, next=SHARE_ADD_PATH)
    response = client.get(share_url, headers=NON_XHR_HEADERS)
    assert response.status_code == 302
    assert response.headers["Location"] == splash_url
    assert "example.com" not in response.headers["Location"]


def _stash(client: FlaskClient) -> dict[str, Any] | None:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY)


def _expire_stash(client: FlaskClient) -> None:
    with client.session_transaction() as session:
        stash = session[SHARE_TARGET_SESSION_KEY]
        stash["received_at"] = int(time.time()) - SHARE_TARGET_STASH_MAX_AGE_SECONDS - 5
        session[SHARE_TARGET_SESSION_KEY] = stash


def _home_page(client: FlaskClient) -> str:
    with client.application.test_request_context():
        home_url = url_for(ROUTES.UTUBS.HOME)
    response = client.get(home_url)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _assert_no_share_markup(page: str) -> None:
    for marker in (
        'id="share-data"',
        'id="ShareTargetBanner"',
        'id="ShareNoLinkNotice"',
        'id="shareTargetAnnouncement"',
    ):
        assert marker not in page
    assert LINK not in page


def _assert_home_leaves_stash(client: FlaskClient, page: str) -> None:
    """Bare /home no longer renders or consumes the share; /share/add owns it."""
    _assert_no_share_markup(page)
    stash = _stash(client)
    assert stash is not None
    assert stash["url"] == LINK


# --------------------------------------------------------------------------- #
# Splash `next=/share/add` gate
# --------------------------------------------------------------------------- #

SHARE_WAITING_MARKER = b'id="ShareLinkWaitingNote"'


def test_splash_share_add_next_opens_login_line(app: Flask) -> None:
    """
    GIVEN an anonymous visitor
    WHEN they load / with only next=/share/add
    THEN the login modal shows the share-waiting line and the login hint
    """
    response = app.test_client().get(f"/?next={SHARE_ADD_PATH}")

    assert response.status_code == 200
    assert SHARE_WAITING_MARKER in response.data
    assert b'data-auth-modal-hint="login"' in response.data


@pytest.mark.parametrize(
    "query",
    [
        f"next={SHARE_ADD_PATH}&x=1",
        f"next={SHARE_ADD_PATH}&email_change_status=confirmed",
        f"next={SHARE_ADD_PATH}/",
        f"next={SHARE_ADD_PATH}%3Fx%3D1",
        f"next={SHARE_ADD_PATH}&next={SHARE_ADD_PATH}",
        f"next={SHARE_ADD_PATH}&next=/elsewhere",
        f"next=/elsewhere&next={SHARE_ADD_PATH}",
    ],
)
def test_splash_share_add_next_with_extra_params_does_not_open_login_line(
    app: Flask, query: str
) -> None:
    """
    GIVEN an anonymous visitor
    WHEN they load / with next=/share/add plus a sibling param, or a non-exact next
    THEN the share-waiting line and login hint are not rendered
    """
    response = app.test_client().get(f"/?{query}")

    assert response.status_code == 200
    assert SHARE_WAITING_MARKER not in response.data
    assert b'data-auth-modal-hint="login"' not in response.data


# --------------------------------------------------------------------------- #
# Password login
# --------------------------------------------------------------------------- #


def test_share_survives_password_login(
    app: Flask, client: FlaskClient, every_user_makes_a_unique_utub
) -> None:
    """
    GIVEN an anonymous share
    WHEN the user logs in with a password (no next) and opens /home
    THEN /home renders the shared link, and a second /home renders none
    """
    _share_anonymously(client, url=LINK, title=TITLE)
    with app.test_request_context():
        splash_url = url_for(ROUTES.SPLASH.SPLASH_PAGE)
        login_url = url_for(ROUTES.SPLASH.LOGIN)
        home_url = url_for(ROUTES.UTUBS.HOME)
    splash_response = client.get(splash_url)
    csrf_token_str = get_csrf_token(splash_response.data, meta_tag=True)
    login_response = client.post(
        login_url,
        json={
            LOGIN_FORM.USERNAME: valid_user_3[LOGIN_FORM.USERNAME],
            LOGIN_FORM.PASSWORD: valid_user_3[LOGIN_FORM.PASSWORD],
        },
        headers={"X-CSRFToken": csrf_token_str},
    )
    assert login_response.status_code == 200
    assert login_response.json["redirectUrl"] == home_url
    assert _stash(client) is not None

    _assert_home_leaves_stash(client, _home_page(client))
    _assert_home_leaves_stash(client, _home_page(client))


# --------------------------------------------------------------------------- #
# Google / GitHub login
# --------------------------------------------------------------------------- #


@mock.patch(google_module._AUTHORIZE_ACCESS_TOKEN_TARGET)
@mock.patch(google_module._AUTHORIZE_REDIRECT_TARGET)
def test_share_survives_google_login(
    mock_authorize_redirect: mock.MagicMock,
    mock_authorize_access_token: mock.MagicMock,
    app: Flask,
    load_login_page,
) -> None:
    """
    GIVEN an anonymous share and a linked Google user
    WHEN the Google login completes through the callback
    THEN the callback redirects to bare /home and /home renders the shared link
    """
    mock_authorize_redirect.return_value = redirect(
        google_module._MOCK_CONSENT_REDIRECT_URL
    )
    mock_authorize_access_token.return_value = google_module._build_mocked_token(
        subject=google_module._EXISTING_SUBJECT, email=google_module._EXISTING_EMAIL
    )
    google_module._seed_existing_oauth_user(
        app,
        subject=google_module._EXISTING_SUBJECT,
        email=google_module._EXISTING_EMAIL,
        username=google_module._EXISTING_USERNAME,
    )
    client, _ = load_login_page
    _share_anonymously(client, url=LINK, title=TITLE)

    assert client.get(url_for(OAUTH_ROUTES.GOOGLE_LOGIN)).status_code == 302
    callback = client.get(
        google_module._callback_url(
            code=google_module._FAKE_CODE, state=google_module._FAKE_STATE
        )
    )

    assert callback.status_code == 302
    assert callback.headers["Location"] == url_for(ROUTES.UTUBS.HOME)
    assert _stash(client) is not None
    _assert_home_leaves_stash(client, _home_page(client))


@mock.patch(github_module._AUTHORIZE_ACCESS_TOKEN_TARGET)
@mock.patch(github_module._GITHUB_GET_TARGET)
@mock.patch(github_module._AUTHORIZE_REDIRECT_TARGET)
def test_share_survives_github_login(
    mock_authorize_redirect: mock.MagicMock,
    mock_github_get: mock.MagicMock,
    mock_authorize_access_token: mock.MagicMock,
    app: Flask,
    load_login_page,
) -> None:
    """
    GIVEN an anonymous share and a linked GitHub user
    WHEN the GitHub login completes through the callback
    THEN the callback redirects to bare /home and /home renders the shared link
    """
    mock_authorize_redirect.return_value = redirect(
        github_module._MOCK_CONSENT_REDIRECT_URL
    )
    mock_authorize_access_token.return_value = github_module._FAKE_TOKEN
    mock_github_get.side_effect = github_module._default_github_get_side_effect(
        github_id=github_module._EXISTING_GITHUB_ID,
        login=github_module._EXISTING_LOGIN,
        email=github_module._EXISTING_EMAIL,
    )
    github_module._seed_existing_oauth_user(
        app,
        subject=github_module._EXISTING_SUBJECT,
        email=github_module._EXISTING_EMAIL,
        username=github_module._EXISTING_USERNAME,
    )
    client, _ = load_login_page
    _share_anonymously(client, url=LINK, title=TITLE)

    assert client.get(url_for(OAUTH_ROUTES.GITHUB_LOGIN)).status_code == 302
    callback = client.get(
        github_module._callback_url(
            code=github_module._FAKE_CODE, state=github_module._FAKE_STATE
        )
    )

    assert callback.status_code == 302
    assert callback.headers["Location"] == url_for(ROUTES.UTUBS.HOME)
    assert _stash(client) is not None
    _assert_home_leaves_stash(client, _home_page(client))


# --------------------------------------------------------------------------- #
# Email-validation link
# --------------------------------------------------------------------------- #


def _identity(index: int) -> dict[str, str]:
    """A register identity that never collides with the mock users."""
    email = f"sharetarget{index}@email.com"
    return {
        REGISTER_FORM.USERNAME: f"ShareTarget{index}",
        REGISTER_FORM.EMAIL: email,
        REGISTER_FORM.CONFIRM_EMAIL: email,
        REGISTER_FORM.PASSWORD: PASSWORD,
        REGISTER_FORM.CONFIRM_PASSWORD: PASSWORD,
    }


@pytest.fixture
def notified(monkeypatch) -> Generator[threading.Event, None, None]:
    """Stub the confirmation send and the welcome notification POST."""
    patch_email_confirmation_spy(monkeypatch)
    event = threading.Event()

    def _send(*args: Any, **kwargs: Any) -> object:
        event.set()
        return notifs_hub.SendResult(True, "ok")

    with mock.patch(
        "backend.extensions.notifications.notifications.notifs_hub.send_message",
        side_effect=_send,
    ):
        yield event


def _stored_validation_token(app: Flask, identity: dict[str, str]) -> str:
    with app.app_context():
        db.session.expire_all()
        user = Users.query.filter(
            Users.email == identity[REGISTER_FORM.EMAIL].lower()
        ).one()
        return user.email_confirm.validation_token


def _register(client: FlaskClient, csrf: str, identity: dict[str, str]) -> None:
    response = client.post(
        url_for(ROUTES.SPLASH.REGISTER),
        json=register_json(identity),
        headers={"X-CSRFToken": csrf},
    )
    assert response.status_code == 200


def _validate(client: FlaskClient, token: str) -> Response:
    """GET the validation link as a fresh page load (stale login cache cleared)."""
    with client.application.test_request_context():
        g.pop("_login_user", None)
    return client.get(
        url_for(ROUTES.SPLASH.VALIDATE_EMAIL, token=token), follow_redirects=True
    )


def test_share_survives_email_validation_link(
    app: Flask, load_register_page, notified: threading.Event
) -> None:
    """
    GIVEN an anonymous share, then a registration in the same browser session
    WHEN the account's email-validation link is opened in that session
    THEN the user lands on bare /home and it renders the shared link
    """
    client, csrf = load_register_page
    _share_anonymously(client, url=LINK, title=TITLE)
    identity = _identity(1)
    _register(client, csrf, identity)

    response = _validate(client, _stored_validation_token(app, identity))

    assert len(response.history) == 1
    assert response.history[0].location == url_for(ROUTES.UTUBS.HOME)
    assert response.status_code == 200
    _assert_home_leaves_stash(client, response.get_data(as_text=True))


def test_expired_share_is_not_rendered_after_email_validation(
    app: Flask, load_register_page, notified: threading.Event
) -> None:
    """
    GIVEN an anonymous share that then ages past the max age before validation
    WHEN the validation link is opened
    THEN bare /home renders no share
    """
    client, csrf = load_register_page
    _share_anonymously(client, url=LINK, title=TITLE)
    identity = _identity(2)
    _register(client, csrf, identity)
    _expire_stash(client)

    response = _validate(client, _stored_validation_token(app, identity))

    assert response.status_code == 200
    _assert_no_share_markup(response.get_data(as_text=True))
