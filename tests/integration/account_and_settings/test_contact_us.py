import json
import urllib.error
from pathlib import Path
from typing import Any, Tuple
from unittest import mock

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient

from backend import limiter
from backend.api_common.request_errors import max_length_message, min_length_message
from backend.contact.constants import CONTACT_FORM_CONSTANTS
from backend.models.contact_form_entries import ContactFormEntries
from backend.models.users import Users
from backend.schemas.contact import ContactResponseSchema
from backend.utils.all_routes import ROUTES
from backend.utils.strings.html_identifiers import IDENTIFIERS
from backend.utils.strings.json_strs import FIELD_REQUIRED_STR
from backend.utils.strings.json_strs import STD_JSON_RESPONSE as STD_JSON
from backend.utils.strings.url_validation_strs import USER_AGENT
from scripts import notifs_hub
from tests.integration.utils import assert_response_conforms_to_schema
from tests.utils_for_test import get_csrf_token

pytestmark = pytest.mark.account_and_support

MOCK_USER_AGENT = "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/45.0.2454.101 Safari/537.36"
HEADERS = {USER_AGENT: MOCK_USER_AGENT}
MOCK_SUBJECT = "Mock Contact Form Subject"
MOCK_CONTENT = "Mock Content" * 8
HUB_BASE_URL = "https://hub.example.test"
_HUB_ENV_NAMES = ("PRODUCTION", "NOTIFS_BASE_URL", "NOTIFS_KEY_DIR")
_KEY_FILES = ("delivery_key", "access_client_id", "access_client_secret")


def _hub_response(
    states: list[str] | None = None,
    status: int = 202,
    message_status: str = "delivered",
    duplicate: bool = False,
) -> mock.MagicMock:
    deliveries = [
        {"state": state} for state in (states if states is not None else ["delivered"])
    ]
    response = mock.MagicMock()
    response.status = status
    response.read.return_value = json.dumps(
        {
            "message": {"status": message_status, "deliveries": deliveries},
            "duplicate": duplicate,
        }
    ).encode()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def _arrange_hub_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, production: bool, keys: bool
) -> None:
    for name in _HUB_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    key_dir = tmp_path / "notifs"
    key_dir.mkdir()
    if keys:
        for name in _KEY_FILES:
            (key_dir / name).write_text("test-value\n")
    ledger_dir = tmp_path / "web-ledger"
    ledger_dir.mkdir()
    monkeypatch.setattr(notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(tmp_path / "x"))
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", ledger_dir)
    monkeypatch.setenv("NOTIFS_BASE_URL", HUB_BASE_URL)
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    if production:
        monkeypatch.setenv("PRODUCTION", "true")


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> mock.MagicMock:
    """Prod arrangement with every hub request answered `delivered` by default."""
    _arrange_hub_env(monkeypatch, tmp_path, production=True, keys=True)
    opener = mock.MagicMock(return_value=_hub_response())
    monkeypatch.setattr("urllib.request.OpenerDirector.open", opener)
    return opener


def _request_body(opener: mock.MagicMock, index: int) -> dict[str, Any]:
    return json.loads(opener.call_args_list[index].args[0].data.decode("utf-8"))


def _post_contact(client: FlaskClient, csrf: str):
    return client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={"subject": MOCK_SUBJECT, "content": MOCK_CONTENT},
        headers={**HEADERS, "X-CSRFToken": csrf},
    )


def test_contact_us_page_opens_logged_in_user(login_first_user_with_register):
    """
    GIVEN a logged in user
    WHEN they open the contact form page.
    THEN verify that the correct HTML is in the response.
    """

    client, _, _, _ = login_first_user_with_register

    contact_page_response = client.get(url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US))
    assert (
        '<h1 id="ContactTitle">Contact Us</h1>'.encode() in contact_page_response.data
    )


def test_contact_us_page_opens_anonymous_user(logged_out_app, client):
    """
    GIVEN an anonymous user
    WHEN they open the contact form page.
    THEN verify that the correct HTML is in the response.
    """
    contact_page_response = client.get(url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US))
    assert (
        '<h1 id="ContactTitle">Contact Us</h1>'.encode() in contact_page_response.data
    )


def test_contact_us_page_sends_notification_logged_in_user(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user sending a contact form entry
    WHEN they submit the contact form entry
    THEN verify that the contact form entry is saved in the database and all responses are valid
    """
    client, csrf, user, app = login_first_user_with_register

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={
            "subject": MOCK_SUBJECT,
            "content": MOCK_CONTENT,
        },
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 200
    assert response.content_type == "application/json"
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.SUCCESS
    assert response_json[STD_JSON.MESSAGE] == "Sent! Thanks for reaching out."
    hub.assert_called_once()

    with app.app_context():
        assert ContactFormEntries.query.count() == 1
        contact_form_entry: ContactFormEntries = ContactFormEntries.query.first()
        _assert_valid_contact_form_entry(
            entry=contact_form_entry,
            subject=MOCK_SUBJECT,
            content=MOCK_CONTENT,
            user_agent=MOCK_USER_AGENT,
        )


def test_contact_us_page_sends_notification_anonymous_user(
    hub: mock.MagicMock, logged_out_app, client
):
    """
    GIVEN a non-logged in user sending a contact form entry
    WHEN they submit the contact form entry
    THEN verify that the contact form entry is saved in the database and all responses are valid
    """

    csrf = get_csrf_token(
        client.get(url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US)).get_data(),
        meta_tag=True,
    )

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={
            "subject": MOCK_SUBJECT,
            "content": MOCK_CONTENT,
        },
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 200
    assert response.content_type == "application/json"
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.SUCCESS
    assert response_json[STD_JSON.MESSAGE] == "Sent! Thanks for reaching out."
    hub.assert_called_once()

    with logged_out_app.app_context():
        assert ContactFormEntries.query.count() == 1
        contact_form_entry: ContactFormEntries = ContactFormEntries.query.first()
        _assert_valid_contact_form_entry(
            entry=contact_form_entry,
            subject=MOCK_SUBJECT,
            content=MOCK_CONTENT,
            user_agent=MOCK_USER_AGENT,
        )


def test_contact_us_request_shape_and_delivered_flag(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user and a hub that confirms delivery
    WHEN they submit the contact form
    THEN one waited hub request is made with the contact key and no banner
    """
    client, csrf, user, app = login_first_user_with_register

    response = _post_contact(client, csrf)

    assert response.status_code == 200
    hub.assert_called_once()
    request = hub.call_args.args[0]
    assert request.full_url == f"{HUB_BASE_URL}/v1/messages?wait=10"
    assert hub.call_args.kwargs["timeout"] == 15.0
    with app.app_context():
        entry: ContactFormEntries = ContactFormEntries.query.first()
        assert entry.delivered is True
        body = _request_body(hub, 0)
        assert body["channel"] == "contact"
        assert body["idempotency_key"] == f"contact:{entry.id}"
        assert body["payload"] == {"kind": "contact_form"}
        text = body["display"]["body"]
        assert MOCK_SUBJECT in text and MOCK_CONTENT in text
        assert f"*Contact ID*: {entry.id}" in text
        assert f"*Username*: {user.username}" in text
        assert "TESTING NOTIFICATION" not in text


def test_contact_us_two_all_delivered_sets_flag(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    client, csrf, user, app = login_first_user_with_register
    hub.return_value = _hub_response(["delivered", "delivered"])

    assert _post_contact(client, csrf).status_code == 200

    hub.assert_called_once()
    with app.app_context():
        assert ContactFormEntries.query.first().delivered is True


def test_contact_us_anonymous_text_has_no_username(
    hub: mock.MagicMock, logged_out_app, client
):
    csrf = get_csrf_token(
        client.get(url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US)).get_data(),
        meta_tag=True,
    )

    assert _post_contact(client, csrf).status_code == 200

    assert "*Anonymous User*" in _request_body(hub, 0)["display"]["body"]


_UNCONFIRMED_CASES = [
    pytest.param(
        _hub_response(["pending"], message_status="pending"),
        "ok",
        "pending",
        id="pending",
    ),
    pytest.param(
        _hub_response(["dead"], message_status="pending"), "ok", "dead", id="dead"
    ),
    pytest.param(
        _hub_response(["delivered", "pending"], message_status="pending"),
        "ok",
        "delivered,pending",
        id="delivered_pending",
    ),
    pytest.param(
        _hub_response(["pending", "dead"], message_status="pending"),
        "ok",
        "pending,dead",
        id="pending_dead",
    ),
    pytest.param(
        _hub_response(["mystery"], message_status="pending"),
        "ok",
        "mystery",
        id="unknown_state",
    ),
    pytest.param(
        _hub_response([], message_status="unrouted"),
        "unrouted",
        "none",
        id="unrouted",
    ),
    pytest.param(
        _hub_response(["dead"], message_status="dead"),
        "status_dead",
        "dead",
        id="message_status_dead",
    ),
    pytest.param(
        _hub_response(["delivered"], duplicate=True),
        "duplicate",
        "delivered",
        id="duplicate",
    ),
    pytest.param(_hub_response(status=500), "http_500", "none", id="http_500"),
    pytest.param(TimeoutError("slow"), "timeout", "none", id="timeout"),
]


@pytest.mark.parametrize("contact_result, outcome, states", _UNCONFIRMED_CASES)
def test_contact_us_unconfirmed_delivery_saves_entry_and_alerts_ops(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    caplog: pytest.LogCaptureFixture,
    contact_result: Any,
    outcome: str,
    states: str,
):
    """
    GIVEN a hub that does not confirm delivery of a contact entry
    WHEN the user submits the contact form
    THEN the response is unchanged, the entry is saved undelivered and one ops alert is sent
    """
    client, csrf, user, app = login_first_user_with_register
    hub.side_effect = [contact_result, _hub_response(message_status="pending")]

    response = _post_contact(client, csrf)

    assert response.status_code == 200
    assert response.get_json()[STD_JSON.MESSAGE] == "Sent! Thanks for reaching out."
    assert hub.call_count == 2
    with app.app_context():
        entry: ContactFormEntries = ContactFormEntries.query.first()
        assert entry.delivered is False
        alert_request = hub.call_args_list[1].args[0]
        assert alert_request.full_url == f"{HUB_BASE_URL}/v1/messages"
        alert = _request_body(hub, 1)
        assert alert["channel"] == "ops"
        assert alert["idempotency_key"] == f"contact-undelivered:{entry.id}"
        assert alert["payload"] == {"kind": "contact_undelivered"}
        alert_text = alert["display"]["body"]
        assert f"Contact entry {entry.id} not confirmed delivered" in alert_text
        assert f"outcome={outcome}" in alert_text
        assert f"states={states}" in alert_text
        assert MOCK_SUBJECT not in alert_text
        assert MOCK_CONTENT not in alert_text
        assert user.username not in alert_text
        undelivered_lines = [
            record.getMessage()
            for record in caplog.records
            if "contact_undelivered entry_id=" in record.getMessage()
        ]
        assert len(undelivered_lines) == 1
        assert f"entry_id={entry.id} outcome={outcome}" in undelivered_lines[0]


@pytest.mark.parametrize(
    "alert_failure",
    [
        _hub_response(status=500),
        TimeoutError("slow"),
        RuntimeError("opener exploded"),
        urllib.error.URLError("down"),
    ],
)
def test_contact_us_failing_alert_changes_nothing_and_does_not_loop(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    alert_failure: Any,
):
    client, csrf, user, app = login_first_user_with_register
    hub.side_effect = [_hub_response(["dead"], message_status="pending"), alert_failure]

    response = _post_contact(client, csrf)

    assert response.status_code == 200
    assert hub.call_count == 2
    with app.app_context():
        assert ContactFormEntries.query.first().delivered is False


def test_contact_us_alert_writes_no_ledger_file(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    capsys: pytest.CaptureFixture[str],
):
    client, csrf, user, app = login_first_user_with_register
    hub.side_effect = [
        _hub_response(["dead"], message_status="pending"),
        _hub_response(),
    ]

    _post_contact(client, csrf)

    ledger_text = "".join(
        path.read_text() for path in notifs_hub.WEB_SEND_LEDGER_DIR.iterdir()
    )
    assert "lane=contact" in ledger_text
    assert "lane=ops" not in ledger_text
    assert "op=ledger" not in capsys.readouterr().err


def test_contact_us_missing_key_one_alert_line_and_no_requests(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
):
    client, csrf, user, app = login_first_user_with_register
    _arrange_hub_env(monkeypatch, tmp_path, production=True, keys=False)
    opener = mock.MagicMock()
    monkeypatch.setattr("urllib.request.OpenerDirector.open", opener)

    response = _post_contact(client, csrf)

    assert response.status_code == 200
    opener.assert_not_called()
    lines = capsys.readouterr().err.splitlines()
    contact_lines = [
        line for line in lines if "lane=contact" in line and "missing_key" in line
    ]
    ops_lines = [line for line in lines if "lane=ops" in line and "missing_key" in line]
    undelivered = [
        record
        for record in caplog.records
        if "contact_undelivered entry_id=" in record.getMessage()
    ]
    assert len(contact_lines) == 1
    assert len(ops_lines) == 1
    assert len(undelivered) == 1
    with app.app_context():
        assert ContactFormEntries.query.first().delivered is False


@pytest.mark.parametrize("production_value", [None, "false"])
def test_contact_us_outside_production_makes_no_request_and_no_alert(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    caplog: pytest.LogCaptureFixture,
    production_value: str | None,
):
    client, csrf, user, app = login_first_user_with_register
    _arrange_hub_env(monkeypatch, tmp_path, production=False, keys=True)
    if production_value is not None:
        monkeypatch.setenv("PRODUCTION", production_value)
    opener = mock.MagicMock()
    monkeypatch.setattr("urllib.request.OpenerDirector.open", opener)

    response = _post_contact(client, csrf)

    assert response.status_code == 200
    opener.assert_not_called()
    assert not [
        record
        for record in caplog.records
        if "contact_undelivered" in record.getMessage()
    ]
    with app.app_context():
        assert ContactFormEntries.query.count() == 1
        assert ContactFormEntries.query.first().delivered is False


@pytest.mark.parametrize(
    "empty_field, expected_error",
    [
        ("subject", min_length_message(CONTACT_FORM_CONSTANTS.MIN_SUBJECT_LENGTH)),
        ("content", FIELD_REQUIRED_STR),
    ],
)
def test_contact_us_page_form_empty_fields(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    empty_field: str,
    expected_error: str,
):
    client, csrf, user, app = login_first_user_with_register

    json_body = {
        "subject": MOCK_SUBJECT,
        "content": MOCK_CONTENT,
    }
    json_body[empty_field] = ""

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json=json_body,
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 400
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.FAILURE
    assert empty_field in response_json[STD_JSON.ERRORS]
    assert expected_error in response_json[STD_JSON.ERRORS][empty_field]
    hub.assert_not_called()

    with app.app_context():
        assert ContactFormEntries.query.count() == 0


@pytest.mark.parametrize(
    "missing_field",
    [
        "subject",
        "content",
    ],
)
def test_contact_us_page_form_missing_fields(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    missing_field: str,
):
    client, csrf, user, app = login_first_user_with_register

    json_body = {
        "subject": MOCK_SUBJECT,
        "content": MOCK_CONTENT,
    }
    json_body.pop(missing_field)

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json=json_body,
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 400
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.FAILURE
    assert missing_field in response_json[STD_JSON.ERRORS]
    assert FIELD_REQUIRED_STR in response_json[STD_JSON.ERRORS][missing_field]
    hub.assert_not_called()

    with app.app_context():
        assert ContactFormEntries.query.count() == 0


def test_contact_us_page_form_subject_too_short(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user submitting a contact form
    WHEN the subject is shorter than the minimum length
    THEN verify that a 400 response is returned with a min-length error for the subject field
    """
    client, csrf, user, app = login_first_user_with_register

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={
            "subject": "Hi",
            "content": MOCK_CONTENT,
        },
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 400
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.FAILURE
    assert "subject" in response_json[STD_JSON.ERRORS]
    expected_error = min_length_message(CONTACT_FORM_CONSTANTS.MIN_SUBJECT_LENGTH)
    assert expected_error in response_json[STD_JSON.ERRORS]["subject"]
    hub.assert_not_called()

    with app.app_context():
        assert ContactFormEntries.query.count() == 0


@pytest.mark.parametrize(
    "over_max_field, field_max_length",
    [
        ("subject", CONTACT_FORM_CONSTANTS.MAX_SUBJECT_LENGTH),
        ("content", CONTACT_FORM_CONSTANTS.MAX_CONTENT_LENGTH),
    ],
)
def test_contact_us_page_form_field_exceeds_max_length(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
    over_max_field: str,
    field_max_length: int,
):
    """
    GIVEN a logged in user submitting a contact form
    WHEN a field exceeds its maximum allowed length
    THEN verify that a 400 response is returned with a max-length error for that field
    """
    client, csrf, user, app = login_first_user_with_register

    json_body = {
        "subject": MOCK_SUBJECT,
        "content": MOCK_CONTENT,
    }
    json_body[over_max_field] = "a" * (field_max_length + 1)

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json=json_body,
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 400
    response_json = response.get_json()
    assert response_json[STD_JSON.STATUS] == STD_JSON.FAILURE
    assert over_max_field in response_json[STD_JSON.ERRORS]
    expected_error = max_length_message(field_max_length)
    assert expected_error in response_json[STD_JSON.ERRORS][over_max_field]
    hub.assert_not_called()

    with app.app_context():
        assert ContactFormEntries.query.count() == 0


def test_invalid_submissions_do_not_count_toward_rate_limit(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user who has submitted several invalid contact forms
    WHEN they submit a valid contact form after exceeding what would be the rate limit
    THEN verify the valid submission succeeds because invalid attempts are not rate-limited
    """
    client, csrf, user, app = login_first_user_with_register

    _enable_limiter(app)
    try:
        rate_limit_count = CONTACT_FORM_CONSTANTS.RATE_LIMIT_PER_HOUR + 1
        for _ in range(rate_limit_count):
            invalid_response = client.post(
                url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
                json={"subject": "", "content": ""},
                headers={**HEADERS, "X-CSRFToken": csrf},
            )
            assert invalid_response.status_code == 400

        valid_response = client.post(
            url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
            json={"subject": MOCK_SUBJECT, "content": MOCK_CONTENT},
            headers={**HEADERS, "X-CSRFToken": csrf},
        )

        assert valid_response.status_code == 200
        response_json = valid_response.get_json()
        assert response_json[STD_JSON.STATUS] == STD_JSON.SUCCESS
        hub.assert_called_once()

        with app.app_context():
            assert ContactFormEntries.query.count() == 1
    finally:
        _disable_limiter()


def test_valid_submissions_are_rate_limited(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user
    WHEN they submit RATE_LIMIT_PER_HOUR valid contact forms
    THEN verify the next valid submission returns 429 Too Many Requests
    """
    client, csrf, user, app = login_first_user_with_register

    _enable_limiter(app)
    try:
        for submission_idx in range(CONTACT_FORM_CONSTANTS.RATE_LIMIT_PER_HOUR):
            response = client.post(
                url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
                json={"subject": MOCK_SUBJECT, "content": MOCK_CONTENT},
                headers={**HEADERS, "X-CSRFToken": csrf},
            )
            assert response.status_code == 200, (
                f"Submission {submission_idx + 1} of "
                f"{CONTACT_FORM_CONSTANTS.RATE_LIMIT_PER_HOUR} should succeed"
            )

        rate_limited_response = client.post(
            url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
            json={"subject": MOCK_SUBJECT, "content": MOCK_CONTENT},
            headers={**HEADERS, "X-CSRFToken": csrf},
        )

        assert rate_limited_response.status_code == 429
        assert hub.call_count == CONTACT_FORM_CONSTANTS.RATE_LIMIT_PER_HOUR

        with app.app_context():
            assert (
                ContactFormEntries.query.count()
                == CONTACT_FORM_CONSTANTS.RATE_LIMIT_PER_HOUR
            )
    finally:
        _disable_limiter()


def test_contact_us_page_form_missing_csrf_token(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    client, csrf, user, app = login_first_user_with_register

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={
            "subject": MOCK_SUBJECT,
            "content": MOCK_CONTENT,
        },
        headers=HEADERS,
    )

    assert response.status_code == 403
    assert response.content_type == "text/html; charset=utf-8"
    assert IDENTIFIERS.HTML_403.encode() in response.data
    hub.assert_not_called()

    with app.app_context():
        assert ContactFormEntries.query.count() == 0


def _enable_limiter(app: Flask) -> None:
    """Enable the rate limiter with a properly initialized storage backend.

    Flask 3.x prevents ``before_request`` registration after the first request.
    We temporarily reset ``_got_first_request`` so ``limiter.init_app`` can
    register its ``before_request`` hook, then restore the flag.
    """
    original_first_request = app._got_first_request
    app._got_first_request = False
    app.config["RATELIMIT_ENABLED"] = True
    limiter.enabled = True
    limiter.init_app(app)
    app._got_first_request = original_first_request


def _disable_limiter() -> None:
    """Disable the rate limiter and clear its storage backend."""
    if limiter._storage is not None:
        limiter._storage.reset()
    limiter._storage = None
    limiter._limiter = None
    limiter.enabled = False
    limiter.initialized = False


def _assert_valid_contact_form_entry(
    entry: ContactFormEntries,
    subject: str,
    content: str,
    user_agent: str,
    delivered: bool = True,
):
    comparison_entry = ContactFormEntries(subject, content, user_agent)
    assert comparison_entry.user_id == entry.user_id
    assert comparison_entry.os == entry.os
    assert comparison_entry.browser == entry.browser
    assert comparison_entry.browser_version == entry.browser_version
    assert comparison_entry.device == entry.device
    assert delivered == entry.delivered
    assert comparison_entry.subject == entry.subject
    assert comparison_entry.content == entry.content
    assert comparison_entry.user_agent_hash == entry.user_agent_hash


def test_contact_us_response_conforms_to_schema(
    hub: mock.MagicMock,
    login_first_user_with_register: Tuple[FlaskClient, str, Users, Flask],
):
    """
    GIVEN a logged in user submitting a valid contact form
    WHEN the server processes the submission successfully
    THEN ensure the 200 JSON response conforms to ContactResponseSchema
    """
    client, csrf, user, app = login_first_user_with_register

    response = client.post(
        url_for(ROUTES.ACCOUNT_AND_SETTINGS.CONTACT_US_SUBMIT),
        json={
            "subject": MOCK_SUBJECT,
            "content": MOCK_CONTENT,
        },
        headers={**HEADERS, "X-CSRFToken": csrf},
    )

    assert response.status_code == 200
    response_json = response.get_json()

    assert_response_conforms_to_schema(
        response_json,
        ContactResponseSchema,
        {STD_JSON.STATUS, STD_JSON.MESSAGE},
    )
