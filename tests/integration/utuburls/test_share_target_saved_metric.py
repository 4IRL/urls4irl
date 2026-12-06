"""Integration tests for the ``share_target_saved`` metric emitted by the create_url hook."""

from __future__ import annotations

import time
from unittest import mock

import pytest
from flask import url_for
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from backend import db
from backend.metrics.events import EventName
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
from tests.integration.system.metrics_helpers import (
    find_counter_keys,
    parse_dims,
    sum_counter_values,
)
from tests.utils_for_test import trash_utub_url

pytestmark = pytest.mark.urls

SHARED_LINK = "https://example.com/shared-article"
TITLE = "Shared title"
SHARE_HEADER = {SHARE_TARGET_SHARE_CLIENT_HEADER: SHARE_TARGET_SHARE_CLIENT_VALUE}
EMIT_PATH = "backend.urls.routes.record_event"


def _seed_stash(client: FlaskClient, url: str = SHARED_LINK) -> None:
    with client.session_transaction() as session:
        session[SHARE_TARGET_SESSION_KEY] = {
            "kind": "link",
            "url": url,
            "title": "",
            "received_at": int(time.time()),
        }


def _has_stash(client: FlaskClient) -> bool:
    with client.session_transaction() as session:
        return session.get(SHARE_TARGET_SESSION_KEY) is not None


def _post(
    client: FlaskClient,
    csrf_token: str,
    url_string: str = SHARED_LINK,
    title: str = TITLE,
    utub_id: int = 1,
    headers: dict[str, str] | None = None,
) -> TestResponse:
    return client.post(
        url_for(ROUTES.URLS.CREATE_URL, utub_id=utub_id),
        json={URL_FORM.URL_STRING: url_string, URL_FORM.URL_TITLE: title},
        headers={"X-CSRFToken": csrf_token, **(headers or {})},
    )


def _event_total(redis_client) -> int:
    return sum_counter_values(redis_client, EventName.SHARE_TARGET_SAVED)


def test_fresh_create_emits_one_event_revived_false(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    """
    GIVEN a stash and a share-client save of the stashed URL
    WHEN a fresh create returns 200
    THEN exactly one event with exact dims revived=false and no link data
    """
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client)

    response = _post(client, csrf_token, headers=SHARE_HEADER)

    assert response.status_code == 200
    keys = find_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_SAVED)
    assert len(keys) == 1
    assert _event_total(provide_metrics_redis) == 1
    dims = parse_dims(keys[0])
    assert set(dims) == {"revived", "device_type"}
    assert dims["revived"] == "false"
    raw_key = keys[0].decode()
    for secret in (SHARED_LINK, "example.com", TITLE):
        assert secret not in raw_key


def test_revive_emits_one_event_revived_true(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    client, csrf_token, _, app = login_first_user_without_register
    with app.app_context():
        utub_url: Utub_Urls = Utub_Urls.query.filter_by(utub_id=1).first()
        utub_url_id = utub_url.id
        url_string = Urls.query.get(utub_url.url_id).url_string
    trash_utub_url(app, utub_url_id, deleted_by=1)
    _seed_stash(client, url_string)

    response = _post(client, csrf_token, url_string, headers=SHARE_HEADER)

    assert response.status_code == 200
    assert response.json["revivedFromTrash"] is True
    keys = find_counter_keys(provide_metrics_redis, EventName.SHARE_TARGET_SAVED)
    assert len(keys) == 1
    assert _event_total(provide_metrics_redis) == 1
    assert parse_dims(keys[0])["revived"] == "true"


def test_no_header_emits_nothing(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client)

    assert _post(client, csrf_token).status_code == 200
    assert _event_total(provide_metrics_redis) == 0


def test_non_matching_url_emits_nothing(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register
    _seed_stash(client, "https://example.com/some-other-link")

    assert _post(client, csrf_token, headers=SHARE_HEADER).status_code == 200
    assert _event_total(provide_metrics_redis) == 0


def test_no_stash_emits_nothing(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    client, csrf_token, _, _ = login_first_user_without_register

    assert _post(client, csrf_token, headers=SHARE_HEADER).status_code == 200
    assert _event_total(provide_metrics_redis) == 0


def test_failed_saves_emit_nothing(
    metrics_enabled_app,
    provide_metrics_redis,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    """
    GIVEN a stash and share-client saves that fail (400, 404, 409, 403 locked)
    WHEN each returns a non-200
    THEN no event is emitted
    """
    client, csrf_token, _, app = login_first_user_without_register
    with app.app_context():
        existing = Urls.query.get(
            Utub_Urls.query.filter_by(utub_id=1).first().url_id
        ).url_string

    _seed_stash(client)
    assert _post(client, csrf_token, title="", headers=SHARE_HEADER).status_code == 400
    assert _post(client, csrf_token, utub_id=2, headers=SHARE_HEADER).status_code == 404

    _seed_stash(client, existing)
    assert _post(client, csrf_token, existing, headers=SHARE_HEADER).status_code == 409

    with app.app_context():
        utub = Utubs.query.get(1)
        utub.is_locked = True
        db.session.commit()
    _seed_stash(client)
    assert _post(client, csrf_token, headers=SHARE_HEADER).status_code == 403

    assert _event_total(provide_metrics_redis) == 0


def test_raising_record_event_is_swallowed_and_stash_still_cleared(
    metrics_enabled_app,
    add_one_url_to_each_utub_no_tags,
    login_first_user_without_register,
) -> None:
    client, csrf_token, _, app = login_first_user_without_register
    _seed_stash(client)

    with mock.patch(EMIT_PATH, side_effect=RuntimeError("boom")):
        response = _post(client, csrf_token, headers=SHARE_HEADER)

    assert response.status_code == 200
    with app.app_context():
        assert Urls.query.filter_by(url_string=SHARED_LINK).count() == 1
    assert not _has_stash(client)
