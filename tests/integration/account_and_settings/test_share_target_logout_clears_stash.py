"""Every ``logout_user`` site drops a pending Android share from the session.

Covers the four sites: ``users.logout`` (also exercised in the urls marker's home
handoff tests), password account deletion, log-out-everywhere, and the OAuth-proof
account-deletion callback.
"""

from __future__ import annotations

from typing import Any, Tuple

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient

from backend.models.users import Users
from backend.share_target.constants import SHARE_TARGET_SESSION_KEY
from backend.utils.all_routes import ROUTES
from backend.utils.strings import model_strs
from backend.utils.strings.splash_form_strs import LOGIN_FORM
from tests.integration.account_and_settings import (
    test_account_removal_oauth_proof as oauth_proof,
)
from tests.integration.account_and_settings.conftest import (
    _OAUTH_ONLY_EMAIL,
    _OAUTH_ONLY_GOOGLE_SUBJECT,
)
from tests.integration.short_links.short_link_helpers import NON_XHR_HEADERS
from tests.models_for_test import valid_user_1

pytestmark = pytest.mark.account_and_support

LINK = "https://example.com/pending-share"


def _share(client: FlaskClient) -> None:
    response = client.get(
        url_for(ROUTES.SHARE_TARGET.SHARE, url=LINK), headers=NON_XHR_HEADERS
    )
    assert response.status_code == 302
    assert _stash(client) is not None


def _stash(client: FlaskClient) -> dict[str, Any] | None:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY)


def test_password_account_delete_clears_the_stash(
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
) -> None:
    client, csrf_token, user, _ = login_first_user_with_register
    _share(client)

    response = client.delete(
        url_for(ROUTES.USERS.DELETE_ACCOUNT, user_id=user.id),
        json={
            "currentPassword": valid_user_1[model_strs.PASSWORD],
            "confirmUsername": valid_user_1[LOGIN_FORM.USERNAME],
        },
        headers={"X-CSRFToken": csrf_token},
    )

    assert response.status_code == 200
    assert _stash(client) is None


def test_logout_everywhere_clears_the_stash(
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
) -> None:
    client, csrf_token, user, _ = login_first_user_with_register
    _share(client)

    response = client.post(
        url_for(ROUTES.USERS.LOGOUT_EVERYWHERE, user_id=user.id),
        headers={"X-CSRFToken": csrf_token},
    )

    assert response.status_code == 200
    assert _stash(client) is None


def test_oauth_proof_account_delete_callback_clears_the_stash(
    oauth_only_google_user_logged_in: Tuple[FlaskClient, str, Users, Flask],
) -> None:
    client, csrf_token, user, _ = oauth_only_google_user_logged_in
    _share(client)
    assert (
        oauth_proof._initiate_oauth_delete(
            client, csrf_token, user.id, user.username
        ).status_code
        == 200
    )

    callback = oauth_proof._drive_google_proof_callback(
        client, subject=_OAUTH_ONLY_GOOGLE_SUBJECT, email=_OAUTH_ONLY_EMAIL
    )

    assert callback.status_code == 302
    assert callback.location == url_for(ROUTES.SPLASH.SPLASH_PAGE)
    assert _stash(client) is None
