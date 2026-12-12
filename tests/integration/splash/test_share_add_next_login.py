"""The ``next=/share/add`` login allowlist entry, splash hint and authenticated branch.

The exact ``/share/add`` path is the only share-related ``next`` ever honoured: the
link itself stays in the server-side session stash, never in a URL.
"""

from __future__ import annotations

from unittest import mock

import pytest
from flask import Flask, redirect, url_for
from flask.testing import FlaskClient
from flask.wrappers import Response

from backend.utils.all_routes import OAUTH_ROUTES, ROUTES
from backend.utils.strings.splash_form_strs import LOGIN_FORM
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS
from tests.integration.splash import test_oauth_github as github_module
from tests.integration.splash import test_oauth_google as google_module
from tests.integration.splash.test_share_target_login import (
    LINK,
    SHARE_ADD_PATH,
    TITLE,
    _share_anonymously,
    _stash,
)
from tests.models_for_test import valid_user_3
from tests.utils_for_test import get_csrf_token

pytestmark = pytest.mark.splash

WAITING_LINE = UI_TEST_STRINGS.SHARE_TARGET_LOGIN_WAITING


def _password_login(
    client: FlaskClient, next_value: str | list[str] | None
) -> Response:
    with client.application.test_request_context():
        splash_url = url_for(ROUTES.SPLASH.SPLASH_PAGE)
        login_kwargs = {} if next_value is None else {"next": next_value}
        login_url = url_for(ROUTES.SPLASH.LOGIN, **login_kwargs)
    csrf_token_str = get_csrf_token(client.get(splash_url).data, meta_tag=True)
    return client.post(
        login_url,
        json={
            LOGIN_FORM.USERNAME: valid_user_3[LOGIN_FORM.USERNAME],
            LOGIN_FORM.PASSWORD: valid_user_3[LOGIN_FORM.PASSWORD],
        },
        headers={"X-CSRFToken": csrf_token_str},
    )


def test_password_login_next_share_add_redirects_there_and_keeps_stash(
    app: Flask, client: FlaskClient, every_user_makes_a_unique_utub
) -> None:
    """
    GIVEN an anonymous share
    WHEN the user logs in with next=/share/add
    THEN redirectUrl is exactly /share/add and the stash survives
    """
    _share_anonymously(client, url=LINK, title=TITLE)
    response = _password_login(client, SHARE_ADD_PATH)

    assert response.status_code == 200
    assert response.json["redirectUrl"] == SHARE_ADD_PATH
    assert _stash(client) is not None


@pytest.mark.parametrize(
    "bad_next",
    ["/share/add?x=1", "/share/add/", "//evil", "/share#x", "/share/add#frag"],
)
def test_password_login_near_miss_next_falls_back_to_home(
    app: Flask, client: FlaskClient, every_user_makes_a_unique_utub, bad_next: str
) -> None:
    """
    GIVEN a login carrying a near-miss of the share-add next
    WHEN the login succeeds
    THEN the fail-closed allowlist falls back to /home
    """
    response = _password_login(client, bad_next)

    assert response.status_code == 200
    with app.test_request_context():
        assert response.json["redirectUrl"] == url_for(ROUTES.UTUBS.HOME)


@pytest.mark.parametrize(
    "repeated_next",
    [
        [SHARE_ADD_PATH, SHARE_ADD_PATH],
        [SHARE_ADD_PATH, "/elsewhere"],
        ["/elsewhere", SHARE_ADD_PATH],
        ["/invite/sometoken", "/invite/sometoken"],
        ["/invite/sometoken", "/elsewhere"],
        ["/home?UTubID=1", "/home?UTubID=1"],
        ["/home?UTubID=1", "/elsewhere"],
    ],
)
def test_password_login_repeated_next_falls_back_to_home(
    app: Flask,
    client: FlaskClient,
    every_user_makes_a_unique_utub,
    repeated_next: list[str],
) -> None:
    """
    GIVEN a login carrying a repeated next for the share, invite or UTub target
    WHEN the login succeeds
    THEN the ambiguous next is rejected and the redirect is /home
    """
    response = _password_login(client, repeated_next)

    assert response.status_code == 200
    with app.test_request_context():
        assert response.json["redirectUrl"] == url_for(ROUTES.UTUBS.HOME)


@mock.patch(google_module._AUTHORIZE_ACCESS_TOKEN_TARGET)
@mock.patch(google_module._AUTHORIZE_REDIRECT_TARGET)
def test_google_callback_next_share_add_redirects_there(
    mock_authorize_redirect: mock.MagicMock,
    mock_authorize_access_token: mock.MagicMock,
    app: Flask,
    load_login_page,
) -> None:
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

    login = client.get(url_for(OAUTH_ROUTES.GOOGLE_LOGIN, next=SHARE_ADD_PATH))
    assert login.status_code == 302
    callback = client.get(
        google_module._callback_url(
            code=google_module._FAKE_CODE, state=google_module._FAKE_STATE
        )
    )

    assert callback.status_code == 302
    assert callback.headers["Location"] == SHARE_ADD_PATH
    assert _stash(client) is not None


@mock.patch(github_module._AUTHORIZE_ACCESS_TOKEN_TARGET)
@mock.patch(github_module._GITHUB_GET_TARGET)
@mock.patch(github_module._AUTHORIZE_REDIRECT_TARGET)
def test_github_callback_next_share_add_redirects_there(
    mock_authorize_redirect: mock.MagicMock,
    mock_github_get: mock.MagicMock,
    mock_authorize_access_token: mock.MagicMock,
    app: Flask,
    load_login_page,
) -> None:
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

    login = client.get(url_for(OAUTH_ROUTES.GITHUB_LOGIN, next=SHARE_ADD_PATH))
    assert login.status_code == 302
    callback = client.get(
        github_module._callback_url(
            code=github_module._FAKE_CODE, state=github_module._FAKE_STATE
        )
    )

    assert callback.status_code == 302
    assert callback.headers["Location"] == SHARE_ADD_PATH
    assert _stash(client) is not None


def test_anonymous_splash_with_share_next_opens_login_and_shows_the_line(
    app: Flask, client: FlaskClient
) -> None:
    """
    GIVEN an anonymous visitor
    WHEN the splash page is requested with next=/share/add
    THEN it asks for the login modal and shows the waiting line; other values do not
    """
    with app.test_request_context():
        splash_url = url_for(ROUTES.SPLASH.SPLASH_PAGE)
    page = client.get(splash_url, query_string={"next": SHARE_ADD_PATH}).get_data(
        as_text=True
    )
    assert 'data-auth-modal-hint="login"' in page
    assert WAITING_LINE in page

    for other in ("/home", "/share/add?x=1", "/share/add/", "//evil"):
        other_page = client.get(splash_url, query_string={"next": other}).get_data(
            as_text=True
        )
        assert "data-auth-modal-hint" not in other_page
        assert WAITING_LINE not in other_page

    plain = client.get(splash_url).get_data(as_text=True)
    assert WAITING_LINE not in plain


def test_authenticated_splash_next_share_add_redirects_to_share_add(
    app: Flask, client: FlaskClient, every_user_makes_a_unique_utub
) -> None:
    """
    GIVEN a signed-in, validated user
    WHEN they GET /?next=/share/add
    THEN they land on /share/add; an extra arg or a near-miss next goes to /home
    """
    assert _password_login(client, None).status_code == 200
    with app.test_request_context():
        splash_url = url_for(ROUTES.SPLASH.SPLASH_PAGE)
        home_url = url_for(ROUTES.UTUBS.HOME)

    ok = client.get(splash_url, query_string={"next": SHARE_ADD_PATH})
    assert ok.status_code == 302
    assert ok.headers["Location"] == SHARE_ADD_PATH

    extra = client.get(splash_url, query_string={"next": SHARE_ADD_PATH, "x": "1"})
    assert extra.headers["Location"] == home_url

    near_miss = client.get(splash_url, query_string={"next": "/share/add/"})
    assert near_miss.headers["Location"] == home_url

    for repeated in (
        [SHARE_ADD_PATH, SHARE_ADD_PATH],
        [SHARE_ADD_PATH, "/elsewhere"],
        ["/elsewhere", SHARE_ADD_PATH],
    ):
        duplicate = client.get(splash_url, query_string={"next": repeated})
        assert duplicate.status_code == 302
        assert duplicate.headers["Location"] == home_url
