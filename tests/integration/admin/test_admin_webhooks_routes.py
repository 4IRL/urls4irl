"""Integration tests for the admin webhooks JSON routes, against the hub stub.

GET  /admin/webhooks/state
POST /admin/webhooks/replace
POST /admin/webhooks/test
"""

from __future__ import annotations

import logging
from typing import Any, Tuple

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.exc import SQLAlchemyError

from backend import db
from backend.admin import webhooks_service
from backend.admin.constants import AdminActionErrorCodes
from backend.admin.notifs_hub_client import HubResult
from backend.models.audit_log import AuditLog
from backend.models.users import Users
from backend.utils.strings.admin_portal_strs import (
    ADMIN_ACTION_STRINGS,
    ADMIN_AUDIT_ACTIONS,
)
from backend.utils.strings.json_strs import STD_JSON_RESPONSE as STD_JSON
from tests.hub_stub import (
    ACTIVITY,
    CONTACT,
    KEY_FILES,
    MASKED_WEBHOOK_URL,
    OPS,
    HubEnv,
)
from tests.utils_for_test import get_csrf_token

pytestmark = pytest.mark.admin

STATE_URL = "/admin/webhooks/state"
REPLACE_URL = "/admin/webhooks/replace"
TEST_URL = "/admin/webhooks/test"
WEBHOOK_URL = "https://discord.com/api/webhooks/123/very-secret-token"
LOOKALIKE_URL = "https://discord.com.evil.example/x"
LOG_PREFIX = "notifs_hub lane=admin op="
CODES = AdminActionErrorCodes
STRINGS = ADMIN_ACTION_STRINGS

AdminClient = Tuple[FlaskClient, str, Users, Flask]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_state(client: FlaskClient, destination: str = CONTACT) -> Any:
    return client.get(STATE_URL, query_string={"destination": destination})


def _view(client: FlaskClient, destination: str = CONTACT) -> dict[str, Any]:
    response = _get_state(client, destination)
    assert response.status_code == 200
    return response.get_json()["destination"]


def _replace(
    client: FlaskClient,
    csrf: str,
    *,
    destination: str = CONTACT,
    url: str = WEBHOOK_URL,
    expected: str | None = None,
    overwrite: bool = False,
) -> Any:
    if expected is None:
        expected = _view(client, destination)["last_changed_at"]
    return client.post(
        REPLACE_URL,
        json={
            "destination": destination,
            "webhook_url": url,
            "expected_last_changed_at": expected,
            "overwrite": overwrite,
        },
        headers={"X-CSRFToken": csrf},
    )


def _test_send(client: FlaskClient, csrf: str, destination: str = CONTACT) -> Any:
    return client.post(
        TEST_URL, json={"destination": destination}, headers={"X-CSRFToken": csrf}
    )


def _audit_rows(app: Flask) -> list[AuditLog]:
    with app.app_context():
        rows = AuditLog.query.order_by(AuditLog.id).all()
        for row in rows:
            db.session.expunge(row)
        return rows


def _assert_error(response: Any, status: int, code: AdminActionErrorCodes) -> dict:
    assert response.status_code == status
    body = response.get_json()
    assert body[STD_JSON.STATUS] == STD_JSON.FAILURE
    assert body[STD_JSON.ERROR_CODE] == int(code)
    return body


@pytest.fixture
def admin(login_admin_user_with_register: AdminClient, notifs_hub: HubEnv):
    """(client, csrf, admin user, app, hub) with the app pointed at the stub."""
    client, csrf, user, app = login_admin_user_with_register
    return client, csrf, user, app, notifs_hub


# ---------------------------------------------------------------------------
# Auth gating
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("url", [STATE_URL, REPLACE_URL, TEST_URL])
def test_anonymous_is_401(client: FlaskClient, url: str):
    splash = client.get("/")
    csrf = get_csrf_token(splash.get_data(), meta_tag=True)

    response = client.open(
        url,
        method="GET" if url == STATE_URL else "POST",
        json=None if url == STATE_URL else {},
        headers={"X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize("url", [STATE_URL, REPLACE_URL, TEST_URL])
def test_non_admin_is_404(
    login_first_user_with_register: AdminClient, notifs_hub: HubEnv, url: str
):
    client, csrf, _, _ = login_first_user_with_register

    if url == STATE_URL:
        response = client.get(url, query_string={"destination": CONTACT})
    else:
        response = client.post(url, json={}, headers={"X-CSRFToken": csrf})

    assert response.status_code == 404
    assert notifs_hub.stub.recorded() == []


# ---------------------------------------------------------------------------
# Schema validation (400 INVALID_FORM_INPUT, never a hub call)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("destination", [OPS, "other", ""])
def test_state_rejects_other_destinations(admin, destination: str):
    client, _, _, _, hub = admin

    response = _get_state(client, destination)

    _assert_error(response, 400, CODES.INVALID_FORM_INPUT)
    assert hub.stub.recorded() == []


def test_state_requires_destination(admin):
    client, _, _, _, hub = admin

    response = client.get(STATE_URL)

    _assert_error(response, 400, CODES.INVALID_FORM_INPUT)
    assert hub.stub.recorded() == []


_VALID_BODY: dict[str, Any] = {
    "destination": CONTACT,
    "webhook_url": WEBHOOK_URL,
    "expected_last_changed_at": "2026-12-16T10:00:00Z",
    "overwrite": False,
}


@pytest.mark.parametrize(
    "overrides",
    [
        {"destination": OPS},
        {"destination": "other"},
        {"webhook_url": ""},
        {"webhook_url": "   "},
        {"webhook_url": "x" * 2049},
        {"webhook_url": 5},
        {"expected_last_changed_at": None},
        {"overwrite": "maybe"},
    ],
)
def test_replace_schema_failures(admin, overrides: dict[str, Any]):
    client, csrf, _, _, hub = admin

    response = client.post(
        REPLACE_URL,
        json={**_VALID_BODY, **overrides},
        headers={"X-CSRFToken": csrf},
    )

    body = _assert_error(response, 400, CODES.INVALID_FORM_INPUT)
    assert body[STD_JSON.MESSAGE] == "That request was not valid"
    assert STD_JSON.ERRORS in body
    assert hub.stub.recorded() == []


@pytest.mark.parametrize("field", list(_VALID_BODY))
def test_replace_missing_field(admin, field: str):
    client, csrf, _, _, hub = admin
    body = {key: value for key, value in _VALID_BODY.items() if key != field}

    response = client.post(REPLACE_URL, json=body, headers={"X-CSRFToken": csrf})

    _assert_error(response, 400, CODES.INVALID_FORM_INPUT)
    assert hub.stub.recorded() == []


@pytest.mark.parametrize("body", [{}, {"destination": OPS}, {"destination": 3}])
def test_test_route_schema_failures(admin, body: dict[str, Any]):
    client, csrf, _, _, hub = admin

    response = client.post(TEST_URL, json=body, headers={"X-CSRFToken": csrf})

    _assert_error(response, 400, CODES.INVALID_FORM_INPUT)
    assert hub.stub.recorded() == []


# ---------------------------------------------------------------------------
# State route
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scenario", "display_state", "can_replace", "can_test"),
    [
        ("active", "active", True, True),
        ("not_set_up", "not_set_up", True, False),
        ("app_disabled", "disabled", True, False),
        ("system_disabled", "disabled", True, False),
        ("operator_disabled", "disabled", False, False),
    ],
)
def test_state_derives_view(
    admin, scenario: str, display_state: str, can_replace: bool, can_test: bool
):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    response = _get_state(client)

    assert response.status_code == 200
    body = response.get_json()
    assert body[STD_JSON.STATUS] == STD_JSON.SUCCESS
    view = body["destination"]
    assert view["name"] == CONTACT
    assert view["label"] == "Contact form"
    assert view["display_state"] == display_state
    assert view["can_replace"] is can_replace
    assert view["can_test"] is can_test
    assert view["locked"] is (not can_replace)
    assert MASKED_WEBHOOK_URL not in response.get_data(as_text=True)
    assert "secrets" not in view


def test_state_for_the_activity_destination(admin):
    client, _, _, _, _ = admin

    assert _view(client, ACTIVITY)["label"] == "Activity"


@pytest.mark.parametrize(
    "options", [{}, {"bad_last_changed_by": True}, {"missing_pending": True}]
)
def test_state_unknown_views_are_locked(admin, options: dict[str, Any]):
    client, _, _, _, hub = admin
    scenario = "unknown_state" if not options else "active"
    hub.stub.set_scenario(CONTACT, scenario, **options)

    response = _get_state(client)

    assert response.status_code == 200
    view = response.get_json()["destination"]
    assert view["display_state"] == "unknown"
    assert view["locked"] is True
    assert view["can_replace"] is False
    assert view["can_test"] is False
    assert MASKED_WEBHOOK_URL not in response.get_data(as_text=True)


def test_state_list_400_is_502(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(OPS, "list_400")

    _assert_error(_get_state(client), 502, CODES.WEBHOOK_HUB_ERROR)


@pytest.mark.parametrize("scenario", ["hub_down", "redirect"])
def test_state_hub_down_is_503(admin, scenario: str):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(OPS, scenario)

    body = _assert_error(_get_state(client), 503, CODES.WEBHOOK_HUB_UNAVAILABLE)
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_HUB_UNAVAILABLE


def test_state_unconfigured_hub_is_503(admin):
    client, _, _, app, hub = admin
    app.config["NOTIFS_BASE_URL"] = None

    _assert_error(_get_state(client), 503, CODES.WEBHOOK_HUB_UNAVAILABLE)
    assert hub.stub.recorded() == []


@pytest.fixture
def empty_hub_list(monkeypatch: pytest.MonkeyPatch):
    """The hub answers the list without the requested destination."""
    monkeypatch.setattr(
        webhooks_service.hub_client,
        "list_app_destinations",
        lambda **_kwargs: HubResult(
            outcome="ok", status=200, body={"destinations": []}
        ),
    )


def test_missing_destination_is_502_on_state_replace_and_test(admin, empty_hub_list):
    client, csrf, _, _, hub = admin

    _assert_error(_get_state(client), 502, CODES.WEBHOOK_HUB_ERROR)
    _assert_error(
        _replace(client, csrf, expected="anything"), 502, CODES.WEBHOOK_HUB_ERROR
    )
    _assert_error(_test_send(client, csrf), 502, CODES.WEBHOOK_HUB_ERROR)
    assert hub.stub.recorded() == []


# ---------------------------------------------------------------------------
# Replace
# ---------------------------------------------------------------------------


def test_replace_success_returns_new_view_without_any_url(admin):
    client, csrf, user, app, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    response = _replace(client, csrf)

    assert response.status_code == 200
    text = response.get_data(as_text=True)
    assert WEBHOOK_URL not in text
    assert MASKED_WEBHOOK_URL not in text
    body = response.get_json()
    assert body[STD_JSON.STATUS] == STD_JSON.SUCCESS
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_REPLACE_SUCCESS
    assert body["destination"]["display_state"] == "active"
    assert body["destination"]["can_test"] is True
    patches = hub.stub.recorded("PATCH")
    assert len(patches) == 1
    assert patches[0].body == {
        "secrets": {"webhook_url": WEBHOOK_URL},
        "enabled": True,
    }
    rows = _audit_rows(app)
    assert [row.action for row in rows] == [ADMIN_AUDIT_ACTIONS.WEBHOOKS_REPLACE]
    assert rows[0].actor_id == user.id
    assert rows[0].log_metadata == {"destination": CONTACT, "outcome": "ok"}
    assert WEBHOOK_URL not in str(rows[0].log_metadata)


def test_replace_audit_failure_still_returns_the_hub_result(
    admin, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    client, csrf, _, app, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    def failing_commit() -> None:
        raise SQLAlchemyError("audit commit failed")

    monkeypatch.setattr(db.session, "commit", failing_commit)
    caplog.set_level(logging.ERROR)

    response = _replace(client, csrf)

    assert response.status_code == 200
    body = response.get_json()
    assert body[STD_JSON.STATUS] == STD_JSON.SUCCESS
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_REPLACE_SUCCESS
    assert len(hub.stub.recorded("PATCH")) == 1
    assert _audit_rows(app) == []
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.ERROR
    ]
    assert len(messages) == 1
    assert "audit write failed" in messages[0]
    assert CONTACT in messages[0]
    assert WEBHOOK_URL not in messages[0]


def test_replace_success_with_unknown_reply_returns_relisted_view(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")
    monkeypatch.setattr(
        webhooks_service.hub_client,
        "fill_destination",
        lambda *_args: HubResult(
            outcome="ok", status=200, body={"destination": {"name": CONTACT}}
        ),
    )

    response = _replace(client, csrf)

    assert response.status_code == 200
    body = response.get_json()
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_REPLACE_SUCCESS
    assert body["destination"]["display_state"] == "not_set_up"
    assert len(hub.stub.recorded("GET")) == 3


def test_replace_success_with_unknown_reply_and_failed_relist_stays_unknown(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")
    real_list = webhooks_service.hub_client.list_app_destinations
    filled: list[bool] = []

    def malformed_fill(*_args: Any) -> HubResult:
        filled.append(True)
        return HubResult(
            outcome="ok", status=200, body={"destination": {"name": CONTACT}}
        )

    def list_failing_after_fill(**kwargs: Any) -> HubResult:
        if filled:
            return HubResult(outcome="http_error", status=500)
        return real_list(**kwargs)

    monkeypatch.setattr(webhooks_service.hub_client, "fill_destination", malformed_fill)
    monkeypatch.setattr(
        webhooks_service.hub_client, "list_app_destinations", list_failing_after_fill
    )

    response = _replace(client, csrf)

    assert response.status_code == 200
    body = response.get_json()
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_REPLACE_SUCCESS
    assert body["destination"]["display_state"] == "unknown"


@pytest.mark.parametrize("scenario", ["app_disabled", "system_disabled"])
def test_replace_enables_a_disabled_destination(admin, scenario: str):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    response = _replace(client, csrf)

    assert response.status_code == 200
    assert response.get_json()["destination"]["display_state"] == "active"
    assert len(hub.stub.recorded("PATCH")) == 1


def test_replace_trims_the_url_before_sending(admin):
    client, csrf, _, _, hub = admin

    response = _replace(client, csrf, url=f"  {WEBHOOK_URL}  ")

    assert response.status_code == 200
    assert hub.stub.recorded("PATCH")[0].body["secrets"]["webhook_url"] == WEBHOOK_URL


@pytest.mark.parametrize(
    "url",
    [
        LOOKALIKE_URL,
        "http://discord.com/api/webhooks/1/x",
        "https://discord.com@evil.example/x",
        "https://discord.com:8443/api/webhooks/1/x",
        "https://example.com/api/webhooks/1/x",
    ],
)
def test_replace_allowlist_rejects_before_any_hub_call(admin, url: str):
    client, csrf, _, app, hub = admin

    response = _replace(client, csrf, url=url, expected="anything")

    body = _assert_error(response, 400, CODES.WEBHOOK_INVALID_URL)
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_INVALID_URL
    assert url not in response.get_data(as_text=True)
    assert hub.stub.recorded() == []
    rows = _audit_rows(app)
    assert rows[0].log_metadata == {
        "destination": CONTACT,
        "outcome": "WEBHOOK_INVALID_URL",
    }


def test_replace_stale_is_409_with_newer_view_and_no_patch(admin):
    client, csrf, _, _, hub = admin
    loaded = _view(client)["last_changed_at"]
    hub.stub.make_stale(CONTACT)

    response = _replace(client, csrf, expected=loaded)

    body = _assert_error(response, 409, CODES.WEBHOOK_CHANGED_SINCE_LOAD)
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_CHANGED_SINCE_LOAD
    assert body["destination"]["last_changed_by"] == "operator"
    assert body["destination"]["last_changed_at"] != loaded
    assert hub.stub.recorded("PATCH") == []


def test_replace_overwrite_patches_once_when_stale(admin):
    client, csrf, _, _, hub = admin
    loaded = _view(client)["last_changed_at"]
    hub.stub.make_stale(CONTACT)

    response = _replace(client, csrf, expected=loaded, overwrite=True)

    assert response.status_code == 200
    assert len(hub.stub.recorded("PATCH")) == 1


def test_replace_on_operator_disabled_is_403_with_no_patch(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "operator_disabled")

    response = _replace(client, csrf)

    body = _assert_error(response, 403, CODES.WEBHOOK_OPERATOR_LOCKED)
    assert body[STD_JSON.MESSAGE] == STRINGS.WEBHOOK_OPERATOR_LOCKED
    assert body["destination"]["locked"] is True
    assert hub.stub.recorded("PATCH") == []


def test_replace_lock_check_precedes_stale_check(admin):
    client, csrf, _, _, hub = admin
    loaded = _view(client)["last_changed_at"]
    hub.stub.lock_after_load(CONTACT)

    response = _replace(client, csrf, expected=loaded)

    body = _assert_error(response, 403, CODES.WEBHOOK_OPERATOR_LOCKED)
    assert body["destination"]["disabled_by"] == "operator"
    assert body["destination"]["last_changed_at"] != loaded
    assert hub.stub.recorded("PATCH") == []


@pytest.mark.parametrize("options", [{"bad_last_changed_by": True}, {}])
def test_replace_and_test_on_unknown_views_are_502(admin, options: dict[str, Any]):
    client, csrf, _, _, hub = admin
    scenario = "active" if options else "unknown_state"
    hub.stub.set_scenario(CONTACT, scenario, **options)
    loaded = _view(client)["last_changed_at"]

    _assert_error(_replace(client, csrf, expected=loaded), 502, CODES.WEBHOOK_HUB_ERROR)
    _assert_error(_test_send(client, csrf), 502, CODES.WEBHOOK_HUB_ERROR)
    assert hub.stub.recorded("PATCH") == []
    assert hub.stub.recorded("POST") == []


def test_replace_patch_403_returns_fresh_locked_view(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "patch_403_operator_disabled")

    response = _replace(client, csrf)

    body = _assert_error(response, 403, CODES.WEBHOOK_OPERATOR_LOCKED)
    assert body["destination"]["display_state"] == "disabled"
    assert body["destination"]["locked"] is True
    assert len(hub.stub.recorded("PATCH")) == 1
    # the helper's load, the flow's refetch, then the one fail-soft re-list
    assert len(hub.stub.recorded("GET")) == 3


def test_replace_patch_403_fail_soft_when_relist_fails(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "patch_403_operator_disabled", fail_next_list=True)

    response = _replace(client, csrf)

    body = _assert_error(response, 403, CODES.WEBHOOK_OPERATOR_LOCKED)
    assert "destination" not in body
    assert len(hub.stub.recorded("PATCH")) == 1


@pytest.mark.parametrize(
    ("scenario", "status", "code", "message"),
    [
        (
            "validation_rejection",
            400,
            CODES.WEBHOOK_INVALID_URL,
            STRINGS.WEBHOOK_INVALID_URL,
        ),
        (
            "ssrf_rejection",
            400,
            CODES.WEBHOOK_INVALID_URL,
            STRINGS.WEBHOOK_INVALID_URL_SSRF,
        ),
        (
            "could_not_be_resolved",
            400,
            CODES.WEBHOOK_INVALID_URL,
            STRINGS.WEBHOOK_INVALID_URL_SSRF,
        ),
        ("patch_400_other", 502, CODES.WEBHOOK_HUB_ERROR, STRINGS.WEBHOOK_HUB_ERROR),
        ("unmapped_error", 502, CODES.WEBHOOK_HUB_ERROR, STRINGS.WEBHOOK_HUB_ERROR),
        (
            "patch_5xx",
            503,
            CODES.WEBHOOK_HUB_UNAVAILABLE,
            STRINGS.WEBHOOK_HUB_UNAVAILABLE,
        ),
    ],
)
def test_replace_hub_error_mapping(
    admin, scenario: str, status: int, code: AdminActionErrorCodes, message: str
):
    client, csrf, _, app, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    response = _replace(client, csrf)

    body = _assert_error(response, status, code)
    assert body[STD_JSON.MESSAGE] == message
    text = response.get_data(as_text=True)
    for hub_text in (
        "brand_new_code",
        "invalid secrets",
        "public addresses",
        "unrelated",
        "registry unavailable",
        WEBHOOK_URL,
    ):
        assert hub_text not in text
    assert len(hub.stub.recorded("PATCH")) == 1
    assert _audit_rows(app)[0].log_metadata["outcome"] == code.name


@pytest.mark.parametrize(
    ("status", "hub_code"),
    [(409, None), (409, "destination_pending"), (403, "operator_disabled")],
)
def test_list_failures_with_send_or_patch_shapes_are_502(
    admin, monkeypatch: pytest.MonkeyPatch, status: int, hub_code: str | None
):
    """Only PATCH and send map 403/409 hub answers; a list failure is 502."""
    client, csrf, _, _, _ = admin
    monkeypatch.setattr(
        webhooks_service.hub_client,
        "list_app_destinations",
        lambda **_kwargs: HubResult(outcome="http_error", status=status, code=hub_code),
    )

    _assert_error(_get_state(client), 502, CODES.WEBHOOK_HUB_ERROR)
    _assert_error(
        _replace(client, csrf, expected="anything"), 502, CODES.WEBHOOK_HUB_ERROR
    )
    _assert_error(_test_send(client, csrf), 502, CODES.WEBHOOK_HUB_ERROR)


def test_replace_codeless_409_from_patch_is_502(admin, monkeypatch: pytest.MonkeyPatch):
    client, csrf, _, _, _ = admin
    monkeypatch.setattr(
        webhooks_service.hub_client,
        "fill_destination",
        lambda *_args: HubResult(outcome="http_error", status=409),
    )

    _assert_error(_replace(client, csrf), 502, CODES.WEBHOOK_HUB_ERROR)


def test_replace_hub_down_is_503_without_patch(admin):
    client, csrf, _, _, hub = admin
    loaded = _view(client)["last_changed_at"]
    hub.stub.set_scenario(OPS, "hub_down")

    response = _replace(client, csrf, expected=loaded)

    _assert_error(response, 503, CODES.WEBHOOK_HUB_UNAVAILABLE)
    assert hub.stub.recorded("PATCH") == []


# ---------------------------------------------------------------------------
# Test send
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scenario", "outcome", "http_status"),
    [
        ("active", "none", None),
        ("test_delivered", "delivered", 204),
        ("test_queued", "queued", None),
        ("test_dead", "dead", 404),
        ("test_none", "none", None),
    ],
)
def test_send_outcomes(admin, scenario: str, outcome: str, http_status: int | None):
    client, csrf, user, app, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    response = _test_send(client, csrf)

    assert response.status_code == 200
    body = response.get_json()
    assert body[STD_JSON.STATUS] == STD_JSON.SUCCESS
    assert body["outcome"] == outcome
    assert body.get("http_status") == http_status
    assert "pending" not in body[STD_JSON.MESSAGE].lower()
    sends = hub.stub.recorded("POST")
    assert len(sends) == 1
    assert sends[0].body["to"] == {"destination": CONTACT}
    rows = _audit_rows(app)
    assert [row.action for row in rows] == [ADMIN_AUDIT_ACTIONS.WEBHOOKS_TEST]
    assert rows[0].actor_id == user.id
    assert rows[0].log_metadata == {"destination": CONTACT, "outcome": outcome}


def test_send_on_not_set_up_is_409_without_send(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    _assert_error(_test_send(client, csrf), 409, CODES.WEBHOOK_NOT_SET_UP)
    assert hub.stub.recorded("POST") == []


@pytest.mark.parametrize("scenario", ["app_disabled", "system_disabled"])
def test_send_on_unlocked_disabled_is_409_without_send(admin, scenario: str):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    _assert_error(_test_send(client, csrf), 409, CODES.WEBHOOK_DISABLED)
    assert hub.stub.recorded("POST") == []


def test_send_on_operator_disabled_is_403_without_send(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "operator_disabled")

    body = _assert_error(_test_send(client, csrf), 403, CODES.WEBHOOK_OPERATOR_LOCKED)
    assert "destination" not in body
    assert hub.stub.recorded("POST") == []


@pytest.mark.parametrize(
    ("scenario", "status", "code"),
    [
        ("test_hub_409_disabled", 409, CODES.WEBHOOK_DISABLED),
        ("test_hub_409_pending", 409, CODES.WEBHOOK_NOT_SET_UP),
        ("send_403_operator_disabled", 403, CODES.WEBHOOK_OPERATOR_LOCKED),
        ("send_401", 502, CODES.WEBHOOK_HUB_ERROR),
        ("unmapped_error", 502, CODES.WEBHOOK_HUB_ERROR),
    ],
)
def test_send_hub_error_mapping(
    admin, scenario: str, status: int, code: AdminActionErrorCodes
):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    response = _test_send(client, csrf)

    body = _assert_error(response, status, code)
    assert "destination" not in body
    assert "brand_new_code" not in response.get_data(as_text=True)
    assert len(hub.stub.recorded("POST")) == 1


def test_send_hub_down_is_503(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(OPS, "hub_down")

    _assert_error(_test_send(client, csrf), 503, CODES.WEBHOOK_HUB_UNAVAILABLE)
    assert hub.stub.recorded("POST") == []


# ---------------------------------------------------------------------------
# Route-level log no-leak
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scenario", "hub_text"),
    [
        ("active", ""),
        ("validation_rejection", "invalid secrets.webhook_url"),
        ("patch_400_other", "something unrelated went wrong"),
        ("unmapped_error", "brand_new_code"),
    ],
)
def test_replace_logs_never_leak(
    admin, caplog: pytest.LogCaptureFixture, scenario: str, hub_text: str
):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)
    loaded = _view(client)["last_changed_at"]
    caplog.set_level(logging.INFO)

    _replace(client, csrf, expected=loaded)
    _replace(client, csrf, url=LOOKALIKE_URL, expected=loaded)

    messages = [record.getMessage() for record in caplog.records]
    assert any(LOG_PREFIX in message for message in messages)
    joined = "\n".join(messages)
    forbidden = [*KEY_FILES.values(), WEBHOOK_URL, MASKED_WEBHOOK_URL, LOOKALIKE_URL]
    if hub_text:
        forbidden.append(hub_text)
    for secret in forbidden:
        assert secret not in joined


def test_schema_rejection_logs_never_leak(admin, caplog: pytest.LogCaptureFixture):
    client, csrf, _, _, _ = admin
    caplog.set_level(logging.INFO)
    _get_state(client)  # produces a notifs_hub line

    client.post(
        REPLACE_URL,
        json={**_VALID_BODY, "webhook_url": "x" * 2049},
        headers={"X-CSRFToken": csrf},
    )

    messages = [record.getMessage() for record in caplog.records]
    assert any(LOG_PREFIX in message for message in messages)
    assert "x" * 100 not in "\n".join(messages)
