from __future__ import annotations

import pytest

from backend.extensions.notifications import notifications
from backend.extensions.notifications.notifications import contact_delivered
from scripts import notifs_hub

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "outcome, states, expected",
    [
        ("ok", ("delivered",), True),
        ("ok", ("delivered", "delivered"), True),
        ("ok", ("delivered", "pending"), False),
        ("ok", ("pending",), False),
        ("ok", ("dead",), False),
        ("ok", ("pending", "dead"), False),
        ("ok", ("mystery",), False),
        ("ok", (), False),
        ("unrouted", (), False),
        ("duplicate", ("delivered",), False),
        ("status_dead", ("dead",), False),
        ("http_500", (), False),
        ("timeout", (), False),
        ("missing_key", (), False),
        ("skip", (), False),
        ("error", (), False),
    ],
)
def test_contact_delivered_truth_table(
    outcome: str, states: tuple[str, ...], expected: bool
):
    """
    GIVEN a hub send result
    WHEN the contact flag rule is applied
    THEN only an ok result whose deliveries are all delivered is True.
    """
    accepted = outcome in {"ok", "duplicate"}
    result = notifs_hub.SendResult(accepted, outcome, states)

    assert contact_delivered(result) is expected


def test_timeout_constants_pass_to_the_client(monkeypatch: pytest.MonkeyPatch):
    """
    GIVEN a production-enabled client with a recording send_message
    WHEN a contact entry is sent and ends undelivered
    THEN the contact send waits 10 with a 15.0 timeout and the alert passes 5.0 with no ledger.
    """
    calls: list[dict[str, object]] = []

    def fake_send(text: str, **kwargs: object) -> notifs_hub.SendResult:
        calls.append(kwargs)
        return notifs_hub.SendResult(False, "http_500")

    monkeypatch.setattr(notifs_hub, "send_message", fake_send)
    monkeypatch.setattr(notifs_hub, "hub_enabled", lambda: True)
    monkeypatch.setattr(notifications, "error_log", lambda _msg: None)

    delivered = notifications.NotificationSender().send_contact_form_details(
        "subject", "content", 7, None
    )

    assert delivered is False
    assert calls[0]["wait_seconds"] == 10
    assert calls[0]["timeout_seconds"] == 15.0
    assert calls[0]["idempotency_key"] == "contact:7"
    assert calls[1]["timeout_seconds"] == 5.0
    assert calls[1]["ledger"] is False
    assert calls[1]["channel"] == "ops"


def test_timeouts_sit_under_the_gunicorn_default_worker_timeout():
    """
    GIVEN the two module timeout constants
    WHEN summed
    THEN they stay under gunicorn's 30 s default (a sanity check, not a total bound).
    """
    assert notifications.CONTACT_TIMEOUT_SECONDS == 15.0
    assert notifications.UNDELIVERED_ALERT_TIMEOUT_SECONDS == 5.0
    assert (
        notifications.CONTACT_TIMEOUT_SECONDS
        + notifications.UNDELIVERED_ALERT_TIMEOUT_SECONDS
        < 30
    )


def test_send_contact_form_details_never_raises(monkeypatch: pytest.MonkeyPatch):
    """
    GIVEN a client that raises
    WHEN a contact entry is sent
    THEN False is returned.
    """

    def boom(*args: object, **kwargs: object) -> notifs_hub.SendResult:
        raise RuntimeError("bug")

    monkeypatch.setattr(notifs_hub, "send_message", boom)

    assert (
        notifications.NotificationSender().send_contact_form_details("s", "c", 1, "u")
        is False
    )
