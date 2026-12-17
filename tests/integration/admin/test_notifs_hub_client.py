import re
from typing import Any

import pytest
from flask import Flask

from backend.admin import notifs_hub_client as hub_client
from backend.admin.notifs_hub_client import (
    HubResult,
    fill_destination,
    list_app_destinations,
    send_test,
)
from tests.hub_stub import (
    ACTIVITY,
    CONTACT,
    KEY_FILES,
    MASKED_WEBHOOK_URL,
    HubEnv,
)

pytestmark = pytest.mark.admin

WEBHOOK_URL = "https://discord.com/api/webhooks/123/very-secret-token"
LOG_PREFIX = "notifs_hub lane=admin op="


def _fill(app: Flask, name: str = CONTACT, url: str = WEBHOOK_URL) -> HubResult:
    with app.app_context():
        return fill_destination(name, url)


def _list(app: Flask, **kwargs: Any) -> HubResult:
    with app.app_context():
        return list_app_destinations(**kwargs)


def _send(app: Flask, name: str = CONTACT) -> HubResult:
    with app.app_context():
        return send_test(name)


def test_list_sends_all_headers_and_parses_body(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a configured hub stub
    WHEN the destinations are listed
    THEN bearer, Access headers and the UA are sent and the body is parsed
    """
    result = _list(app)

    assert result.outcome == "ok"
    assert result.status == 200
    assert result.body is not None
    assert [dest["name"] for dest in result.body["destinations"]][:2] == [
        CONTACT,
        ACTIVITY,
    ]
    request = notifs_hub.stub.recorded("GET")[0]
    assert request.headers["Authorization"] == f"Bearer {KEY_FILES['delivery_key']}"
    assert request.headers["CF-Access-Client-Id"] == KEY_FILES["access_client_id"]
    assert (
        request.headers["CF-Access-Client-Secret"] == KEY_FILES["access_client_secret"]
    )
    assert request.headers["User-Agent"] == "urls4irl-notifs-hub/1"


def test_key_files_are_reread_every_call(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a first call that used one key
    WHEN the key file is rewritten
    THEN the next call sends the new bearer without a restart
    """
    _list(app)
    notifs_hub.write_keys(delivery_key="rotated-key")
    _list(app)

    first, second = notifs_hub.stub.recorded("GET")
    assert first.headers["Authorization"] == f"Bearer {KEY_FILES['delivery_key']}"
    assert second.headers["Authorization"] == "Bearer rotated-key"


def test_redirect_is_refused_on_every_op(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a hub that answers 302 (Access bad-token shape)
    WHEN list, fill and send are called
    THEN each is http_error and no second request is made
    """
    notifs_hub.stub.set_scenario(CONTACT, "redirect")

    results = [_list(app), _fill(app), _send(app)]

    assert [(res.outcome, res.status) for res in results] == [("http_error", 302)] * 3
    assert len(notifs_hub.stub.requests) == 3


def test_list_timeout_keyword_gives_timeout(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a held list response and no override
    WHEN list is called with timeout_seconds=0.2
    THEN the outcome is timeout
    """
    notifs_hub.stub.hold_next("list")

    result = _list(app, timeout_seconds=0.2)

    assert result.outcome == "timeout"
    assert result.status is None


def test_timeout_override_seam_wins_over_keyword(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN the test-only override of 0.2 s and a held send
    WHEN the 15 s test send and a list with a long keyword timeout are called
    THEN both time out quickly
    """
    app.config["NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS"] = 0.2
    notifs_hub.stub.hold_next("send")
    send_result = _send(app)
    notifs_hub.stub.hold_next("list")
    list_result = _list(app, timeout_seconds=30.0)

    assert send_result.outcome == "timeout"
    assert list_result.outcome == "timeout"


def test_override_seam_defaults_to_none_in_base_config():
    from backend.config import Config

    assert Config.NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS is None
    assert Config.NOTIFS_ALLOW_HTTP_BASE_URL is False


def test_connection_failure_is_error(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a hub that closes the connection
    WHEN list is called
    THEN the outcome is error
    """
    notifs_hub.stub.set_scenario(CONTACT, "hub_down", close=True)

    assert _list(app).outcome == "error"


def test_hub_5xx_is_http_error(app: Flask, notifs_hub: HubEnv):
    notifs_hub.stub.set_scenario(CONTACT, "hub_down")

    result = _list(app)

    assert (result.outcome, result.status) == ("http_error", 503)


@pytest.mark.parametrize(
    "cause", ["no_dir", "empty_file", "missing_file", "no_base_url", "http_refused"]
)
def test_unconfigured_causes_make_no_request(
    app: Flask, notifs_hub: HubEnv, cause: str
):
    """
    GIVEN each way the client can be unconfigured
    WHEN list, fill and send are called
    THEN every result is unconfigured and the stub saw no request
    """
    if cause == "no_dir":
        app.config["NOTIFS_KEY_DIR"] = str(notifs_hub.key_dir / "nope")
    elif cause == "empty_file":
        (notifs_hub.key_dir / "delivery_key").write_text("\n", encoding="utf-8")
    elif cause == "missing_file":
        (notifs_hub.key_dir / "access_client_secret").unlink()
    elif cause == "no_base_url":
        app.config["NOTIFS_BASE_URL"] = None
    else:
        app.config["NOTIFS_ALLOW_HTTP_BASE_URL"] = False

    results = [_list(app), _fill(app), _send(app)]

    assert [res.outcome for res in results] == ["unconfigured"] * 3
    assert notifs_hub.stub.requests == []


def test_unset_key_dir_is_unconfigured(app: Flask, notifs_hub: HubEnv):
    app.config["NOTIFS_KEY_DIR"] = None

    assert _list(app).outcome == "unconfigured"
    assert notifs_hub.stub.requests == []


def test_fill_body_is_exactly_the_contract_shape(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a not-set-up destination
    WHEN it is filled
    THEN the PATCH body is exactly secrets.webhook_url plus enabled, no kind
    """
    notifs_hub.stub.set_scenario(CONTACT, "not_set_up")

    result = _fill(app)

    assert result.outcome == "ok"
    assert result.body is not None and result.body["destination"]["state"] == "active"
    request = notifs_hub.stub.recorded("PATCH")[0]
    assert request.path == f"/v1/apps/urls4irl/destinations/{CONTACT}"
    assert request.body == {"secrets": {"webhook_url": WEBHOOK_URL}, "enabled": True}


def test_send_test_body_and_fresh_idempotency_key(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN a delivering destination
    WHEN two test messages are sent
    THEN each carries the contract body and a different idempotency key
    """
    notifs_hub.stub.set_scenario(CONTACT, "test_delivered")

    first, second = _send(app), _send(app)

    assert first.outcome == second.outcome == "ok"
    assert first.status == 202
    posts = notifs_hub.stub.recorded("POST")
    assert posts[0].path == "/v1/messages?wait=10"
    body = posts[0].body
    assert body["app_id"] == "urls4irl"
    assert body["to"] == {"destination": CONTACT}
    assert body["channel"] == "test"
    assert body["critical"] is False
    assert body["payload"] == {"source": "urls4irl-admin-webhooks"}
    assert body["display"]["title"] == "urls4irl webhook test"
    assert CONTACT in body["display"]["body"]
    assert body["idempotency_key"] != posts[1].body["idempotency_key"]


@pytest.mark.parametrize(
    ("scenario", "expected_kind"),
    [
        ("validation_rejection", "invalid_url"),
        ("ssrf_rejection", "ssrf"),
        ("could_not_be_resolved", "ssrf"),
        ("patch_400_other", "other"),
    ],
)
def test_fill_400_error_kind(
    app: Flask, notifs_hub: HubEnv, scenario: str, expected_kind: str
):
    """
    GIVEN each hub 400 message on fill
    WHEN the fill fails
    THEN error_kind is classified in the client, with no hub text on the result
    """
    notifs_hub.stub.set_scenario(CONTACT, scenario)

    result = _fill(app)

    assert (result.outcome, result.status) == ("http_error", 400)
    assert result.error_kind == expected_kind
    assert result.code is None
    assert result.body is None


def _patch_400(app: Flask, monkeypatch: pytest.MonkeyPatch, payload: Any) -> HubResult:
    class FakeResponse:
        status_code = 400

        def json(self) -> Any:
            return payload

    monkeypatch.setattr(
        hub_client.requests, "request", lambda *args, **kwargs: FakeResponse()
    )
    return _fill(app)


@pytest.mark.parametrize(
    "payload",
    [
        {"error": "invalid secrets.webhook_url", "code": "some_code"},
        {"code": "x"},
        {"no_error": True},
        {"error": 5},
        {"error": None},
        ["not", "a", "dict"],
    ],
)
def test_fill_400_with_code_or_odd_body_is_other(
    app: Flask, notifs_hub: HubEnv, monkeypatch: pytest.MonkeyPatch, payload: Any
):
    """
    GIVEN a 400 carrying a code, or no/non-string error, or a non-object body
    WHEN the fill fails
    THEN error_kind is other
    """
    result = _patch_400(app, monkeypatch, payload)

    assert result.outcome == "http_error"
    assert result.error_kind == "other"


def test_fill_400_with_code_keeps_code(
    app: Flask, notifs_hub: HubEnv, monkeypatch: pytest.MonkeyPatch
):
    result = _patch_400(app, monkeypatch, {"error": "x", "code": "operator_disabled"})

    assert result.code == "operator_disabled"


def test_error_kind_is_none_outside_a_fill_400(app: Flask, notifs_hub: HubEnv):
    """
    GIVEN ok, non-400 error, timeout and 400s on list and send
    WHEN each result is read
    THEN error_kind is None
    """
    stub = notifs_hub.stub
    ok_result = _fill(app)
    stub.set_scenario(CONTACT, "patch_5xx")
    server_error = _fill(app)
    stub.set_scenario(CONTACT, "patch_403_operator_disabled")
    forbidden = _fill(app)
    stub.set_scenario(CONTACT, "active")
    stub.hold_next("patch")
    app.config["NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS"] = 0.2
    timed_out = _fill(app)
    app.config["NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS"] = None
    stub.set_scenario(CONTACT, "list_400")
    list_400 = _list(app)

    assert ok_result.outcome == "ok"
    assert server_error.status == 503
    assert (forbidden.status, forbidden.code) == (403, "operator_disabled")
    assert timed_out.outcome == "timeout"
    assert (list_400.outcome, list_400.status) == ("http_error", 400)
    for result in (ok_result, server_error, forbidden, timed_out, list_400):
        assert result.error_kind is None


def test_unmapped_code_is_surfaced(app: Flask, notifs_hub: HubEnv):
    notifs_hub.stub.set_scenario(CONTACT, "unmapped_error")

    result = _fill(app)

    assert (result.status, result.code, result.error_kind) == (
        418,
        "brand_new_code",
        None,
    )


def test_logs_one_line_per_call_and_never_leaks(
    app: Flask, notifs_hub: HubEnv, caplog: pytest.LogCaptureFixture
):
    """
    GIVEN list, fill, a failing fill and send
    WHEN the calls run
    THEN one structured line per call exists and no secret, URL or masked URL is logged
    """
    stub = notifs_hub.stub
    list_result = _list(app)
    _fill(app)
    stub.set_scenario(CONTACT, "validation_rejection")
    _fill(app)
    stub.set_scenario(CONTACT, "test_delivered")
    _send(app)

    # The stub's list does carry the masked string, so the no-leak checks bite.
    assert list_result.body is not None
    assert MASKED_WEBHOOK_URL in str(list_result.body)

    hub_lines = [
        record.getMessage()
        for record in caplog.records
        if LOG_PREFIX in record.getMessage()
    ]
    assert len(hub_lines) == 4
    pattern = (
        r"notifs_hub lane=admin op=(destination_list|destination_fill|test_send) "
        r"destination=\S+ outcome=(ok|http_error) status=(\d+|-) duration_ms=\d+"
    )
    for line in hub_lines:
        assert re.fullmatch(pattern, line), line
    assert "outcome=ok status=200" in hub_lines[0]
    assert "op=destination_fill destination=urls4irl_contact outcome=ok" in hub_lines[1]
    assert "outcome=http_error status=400" in hub_lines[2]
    assert "op=test_send" in hub_lines[3] and "status=202" in hub_lines[3]

    everything = "\n".join(record.getMessage() for record in caplog.records)
    for secret in (
        *KEY_FILES.values(),
        WEBHOOK_URL,
        "very-secret-token",
        MASKED_WEBHOOK_URL,
        "invalid secrets.webhook_url",
    ):
        assert secret not in everything
    assert caplog.records and all(
        record.levelname == "INFO"
        for record in caplog.records
        if "outcome=ok" in record.getMessage()
    )
    assert any(
        record.levelname == "WARNING"
        for record in caplog.records
        if "outcome=http_error" in record.getMessage()
    )
