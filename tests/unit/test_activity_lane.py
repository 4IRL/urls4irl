from __future__ import annotations

import json
import threading
import urllib.error
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from flask import Flask

from backend.extensions.notifications import notifications
from backend.extensions.notifications.notifications import (
    NotificationSender,
    send_activity,
)
from scripts import notifs_hub

pytestmark = pytest.mark.unit

_BASE_URL = "https://hub.example.test"
_ENV_NAMES = ("PRODUCTION", "NOTIFS_BASE_URL", "NOTIFS_KEY_DIR", "NOTIFICATION_URL")


def _response(status: int = 202, body: dict[str, Any] | None = None) -> MagicMock:
    response = MagicMock()
    response.status = status
    response.read.return_value = json.dumps(
        body or {"message": {"status": "pending"}, "duplicate": False}
    ).encode()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


@pytest.fixture(autouse=True)
def _arrange(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    key_dir = tmp_path / "notifs"
    key_dir.mkdir()
    for name in ("delivery_key", "access_client_id", "access_client_secret"):
        (key_dir / name).write_text("test-value\n")
    ledger_dir = tmp_path / "web-ledger"
    ledger_dir.mkdir()
    monkeypatch.setattr(notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(tmp_path / "x"))
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", ledger_dir)
    monkeypatch.setenv("NOTIFS_BASE_URL", _BASE_URL)
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    monkeypatch.setenv("NOTIFICATION_URL", "https://discord.example.test/hook")


@pytest.fixture
def prod(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRODUCTION", "true")


@pytest.fixture
def urlopen(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=_response())
    monkeypatch.setattr("urllib.request.OpenerDirector.open", mock)
    return mock


@pytest.fixture
def sender() -> NotificationSender:
    return NotificationSender()


def _body(urlopen_mock: MagicMock, index: int = -1) -> dict[str, Any]:
    request = urlopen_mock.call_args_list[index].args[0]
    return json.loads(request.data.decode("utf-8"))


@pytest.mark.parametrize("production_value", [None, "false", "TRUE", "1"])
def test_outside_production_no_thread_no_request_one_skip_line(
    monkeypatch: pytest.MonkeyPatch,
    urlopen: MagicMock,
    sender: NotificationSender,
    capsys: pytest.CaptureFixture[str],
    production_value: str | None,
):
    if production_value is not None:
        monkeypatch.setenv("PRODUCTION", production_value)
    thread_mock = MagicMock()
    monkeypatch.setattr(notifications.threading, "Thread", thread_mock)

    sender.send_notification("hello")

    thread_mock.assert_not_called()
    urlopen.assert_not_called()
    lines = [
        line for line in capsys.readouterr().err.splitlines() if "lane=activity" in line
    ]
    assert len(lines) == 1
    assert "outcome=skip" in lines[0]


@pytest.mark.parametrize(
    "failure",
    [
        _response(500),
        urllib.error.URLError("boom"),
        TimeoutError("slow"),
        RuntimeError("opener exploded"),
    ],
)
def test_send_activity_failures_are_logged_never_raised(
    prod: None,
    urlopen: MagicMock,
    failure: Any,
    capsys: pytest.CaptureFixture[str],
):
    if isinstance(failure, Exception):
        urlopen.side_effect = failure
    else:
        urlopen.return_value = failure

    result = send_activity("hello", "activity:abc")

    assert result.accepted is False
    lines = [
        line for line in capsys.readouterr().err.splitlines() if "lane=activity" in line
    ]
    assert len(lines) == 1
    assert "outcome=skip" not in lines[0]
    assert "outcome=" in lines[0]


def test_send_activity_swallows_an_exception_from_the_client(
    prod: None, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    monkeypatch.setattr(
        notifs_hub, "send_message", MagicMock(side_effect=RuntimeError("bug"))
    )

    result = send_activity("hello", "activity:abc")

    assert result.accepted is False
    assert "Activity send failed | RuntimeError" in caplog.text


@pytest.mark.parametrize("failure", [_response(500), RuntimeError("down")])
def test_real_worker_thread_never_posts_to_discord_directly(
    prod: None,
    monkeypatch: pytest.MonkeyPatch,
    urlopen: MagicMock,
    sender: NotificationSender,
    failure: Any,
):
    if isinstance(failure, Exception):
        urlopen.side_effect = failure
    else:
        urlopen.return_value = failure
    started: list[threading.Thread] = []
    real_thread = threading.Thread

    def tracking_thread(*args: Any, **kwargs: Any) -> threading.Thread:
        thread = real_thread(*args, **kwargs)
        started.append(thread)
        return thread

    monkeypatch.setattr(notifications.threading, "Thread", tracking_thread)

    sender.send_notification("hello")
    for thread in started:
        thread.join(timeout=5.0)

    assert len(started) == 1
    assert not started[0].is_alive()
    assert urlopen.call_count == 1


def test_send_activity_posts_activity_channel_message(prod: None, urlopen: MagicMock):
    result = send_activity("hello", "activity:abc")

    assert result.accepted is True
    request = urlopen.call_args.args[0]
    assert request.full_url == f"{_BASE_URL}/v1/messages"
    body = _body(urlopen)
    assert body["channel"] == "activity"
    assert body["idempotency_key"] == "activity:abc"
    assert body["payload"] == {"kind": "activity"}
    assert body["display"] == {"body": "hello"}


def test_identical_text_gets_different_keys(
    prod: None, monkeypatch: pytest.MonkeyPatch, sender: NotificationSender
):
    sent_keys: list[str] = []
    monkeypatch.setattr(
        notifications,
        "send_activity",
        lambda _msg, key: sent_keys.append(key),
    )
    monkeypatch.setattr(
        notifications.threading,
        "Thread",
        lambda target, args, daemon: MagicMock(start=lambda: target(*args)),
    )

    sender.send_notification("same")
    sender.send_notification("same")

    assert len(sent_keys) == 2
    assert sent_keys[0] != sent_keys[1]
    assert all(key.startswith("activity:") for key in sent_keys)


def test_thread_sends_the_key_generated_on_the_request_thread(
    prod: None, monkeypatch: pytest.MonkeyPatch, sender: NotificationSender
):
    captured: dict[str, Any] = {}

    def fake_thread(target: Any, args: tuple[Any, ...], daemon: bool) -> MagicMock:
        captured["target"] = target
        captured["args"] = args
        captured["daemon"] = daemon
        return MagicMock()

    monkeypatch.setattr(notifications.threading, "Thread", fake_thread)

    sender.send_notification("hello")

    assert captured["target"] is notifications.send_activity
    assert captured["daemon"] is True
    message, key = captured["args"]
    assert message == "hello"
    assert key.startswith("activity:") and len(key) == len("activity:") + 32


@pytest.mark.parametrize(
    "setup,expected_code,expected_outcome",
    [
        ("accepted", 0, "outcome=ok"),
        ("http_500", 1, "outcome=http_500"),
        ("dev", 1, "outcome=skip"),
    ],
)
def test_cli_exit_codes(
    app: Flask,
    monkeypatch: pytest.MonkeyPatch,
    urlopen: MagicMock,
    setup: str,
    expected_code: int,
    expected_outcome: str,
):
    if setup != "dev":
        monkeypatch.setenv("PRODUCTION", "true")
    if setup == "http_500":
        urlopen.return_value = _response(500)

    result = app.test_cli_runner().invoke(args=["utils", "notifs-activity-test"])

    assert result.exit_code == expected_code
    assert expected_outcome in result.output
    assert "idempotency_key=activity:" in result.output
    if setup == "accepted":
        assert _body(urlopen)["display"]["body"] == "TEST: activity lane cutover"
    if setup == "dev":
        urlopen.assert_not_called()
