"""Integration tests for the ``create_url`` share-client save hook (stash clear)."""

from __future__ import annotations

import time
from typing import Any
from unittest import mock

import pytest
from flask import url_for
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from backend import db
from backend.models.urls import Urls
from backend.models.utub_urls import Utub_Urls
from backend.models.utubs import Utubs
from backend.share_target.constants import (
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_SHARE_CLIENT_HEADER,
    SHARE_TARGET_SHARE_CLIENT_VALUE,
)
from backend.utils.all_routes import ROUTES
from backend.utils.strings.form_strs import URL_FORM
from tests.utils_for_test import trash_utub_url

pytestmark = pytest.mark.urls

SHARED_LINK = "https://example.com/shared-article"
TITLE = "Shared title"
SHARE_HEADER = {SHARE_TARGET_SHARE_CLIENT_HEADER: SHARE_TARGET_SHARE_CLIENT_VALUE}
CLEAR_PATH = "backend.urls.routes.clear_pending_share"


def _seed_stash(client: FlaskClient, url: str = SHARED_LINK) -> None:
    with client.session_transaction() as session:
        session[SHARE_TARGET_SESSION_KEY] = {
            "kind": "link",
            "url": url,
            "title": "",
            "received_at": int(time.time()),
        }


def _stash(client: FlaskClient) -> dict[str, Any] | None:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY)


def _post(
    client: FlaskClient,
    csrf_token: str,
    url_string: str = SHARED_LINK,
    title: str = TITLE,
    utub_id: int = 1,
    extra_headers: dict[str, str] | None = None,
) -> TestResponse:
    return client.post(
        url_for(ROUTES.URLS.CREATE_URL, utub_id=utub_id),
        json={URL_FORM.URL_STRING: url_string, URL_FORM.URL_TITLE: title},
        headers={"X-CSRFToken": csrf_token, **(extra_headers or {})},
    )


def test_header_and_matching_url_clears_stash_on_fresh_create(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN a stash and a share-client save of the stashed URL
    WHEN the create returns 200
    THEN the stash is cleared
    """
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client)

    response = _post(client, csrf_token, extra_headers=SHARE_HEADER)

    assert response.status_code == 200
    assert _stash(client) is None


def test_header_and_matching_url_clears_stash_on_revive(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN a stash for a URL trashed in the UTub
    WHEN a share-client save revives it
    THEN the stash is cleared
    """
    client, csrf_token, _, app = login_first_user_without_register
    with app.app_context():
        utub_url: Utub_Urls = Utub_Urls.query.filter_by(utub_id=1).first()
        utub_url_id = utub_url.id
        url_string = Urls.query.get(utub_url.url_id).url_string
    trash_utub_url(app, utub_url_id, deleted_by=1)
    _seed_stash(client, url_string)

    response = _post(client, csrf_token, url_string, extra_headers=SHARE_HEADER)

    assert response.status_code == 200
    assert response.json["revivedFromTrash"] is True
    assert _stash(client) is None


def test_no_header_leaves_stash_intact(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client)

    response = _post(client, csrf_token)

    assert response.status_code == 200
    assert _stash(client) is not None


@pytest.mark.parametrize("value", ["0", "true", "11", ""])
def test_header_with_other_value_leaves_stash_intact(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register, value: str
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client)

    response = _post(
        client,
        csrf_token,
        extra_headers={SHARE_TARGET_SHARE_CLIENT_HEADER: value},
    )

    assert response.status_code == 200
    assert _stash(client) is not None


def test_non_matching_url_leaves_stash_intact(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client, "https://example.com/some-other-link")

    response = _post(client, csrf_token, extra_headers=SHARE_HEADER)

    assert response.status_code == 200
    assert _stash(client) is not None


def test_failed_saves_leave_stash_intact(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN a stash and share-client saves that fail (400 blank title, 404 non-member,
        409 duplicate)
    WHEN each returns a non-200
    THEN the stash is untouched
    """
    client, csrf_token, _, app = login_first_user_without_register
    with app.app_context():
        existing = Urls.query.get(
            Utub_Urls.query.filter_by(utub_id=1).first().url_id
        ).url_string

    _seed_stash(client, SHARED_LINK)
    blank = _post(client, csrf_token, title="", extra_headers=SHARE_HEADER)
    assert blank.status_code == 400
    assert _stash(client) is not None

    non_member = _post(client, csrf_token, utub_id=2, extra_headers=SHARE_HEADER)
    assert non_member.status_code == 404
    assert _stash(client) is not None

    _seed_stash(client, existing)
    duplicate = _post(client, csrf_token, existing, extra_headers=SHARE_HEADER)
    assert duplicate.status_code == 409
    assert _stash(client) is not None


def test_locked_utub_save_leaves_stash_intact(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN a stash and a share-client save into a LOCKED UTub
    WHEN the create is rejected with 403
    THEN the stash is untouched
    """
    client, csrf_token, _, app = login_first_user_without_register
    with app.app_context():
        utub = Utubs.query.get(1)
        utub.is_locked = True
        db.session.commit()
    _seed_stash(client)

    response = _post(client, csrf_token, extra_headers=SHARE_HEADER)

    assert response.status_code == 403
    assert _stash(client) is not None


def test_no_stash_is_a_noop(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register

    response = _post(client, csrf_token, extra_headers=SHARE_HEADER)

    assert response.status_code == 200
    assert _stash(client) is None


def test_hook_exception_is_swallowed(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN clear_pending_share raises
    WHEN a share-client save succeeds
    THEN the response is still 200 and the URL was created
    """
    client, csrf_token, _, app = login_first_user_without_register
    _seed_stash(client)

    with mock.patch(CLEAR_PATH, side_effect=RuntimeError("boom")):
        response = _post(client, csrf_token, extra_headers=SHARE_HEADER)

    assert response.status_code == 200
    with app.app_context():
        assert Urls.query.filter_by(url_string=SHARED_LINK).count() == 1


def test_response_is_identical_with_and_without_header(
    add_one_url_to_each_utub_no_tags, login_first_user_without_register
) -> None:
    """
    GIVEN two distinct saves of equivalent shape, with and without the header
    WHEN both succeed
    THEN status and JSON keys/status/message match
    """
    client, csrf_token, _, _ = login_first_user_without_register

    plain = _post(client, csrf_token, "https://example.com/plain")
    shared = _post(
        client, csrf_token, "https://example.com/shared", extra_headers=SHARE_HEADER
    )

    assert plain.status_code == shared.status_code == 200
    assert plain.json["status"] == shared.json["status"]
    assert plain.json["message"] == shared.json["message"]
    assert sorted(plain.json) == sorted(shared.json)
