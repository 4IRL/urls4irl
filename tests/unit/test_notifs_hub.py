"""Unit tests for scripts/notifs_hub.py, the stdlib hub heartbeat client."""

from __future__ import annotations

import email.message
import io
import json
import urllib.error
import urllib.request
import urllib.response
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from scripts import notifs_hub
from tests.unit.stdlib_only_utils import assert_module_is_stdlib_only

pytestmark = pytest.mark.unit

_KEY = "dak_supersecretkey"
_CLIENT_ID = "client-id-value"
_CLIENT_SECRET = "client-secret-value"
_BASE_URL = "https://hub.example.test"
_ENV_NAMES = ("PRODUCTION", "NOTIFS_BASE_URL", "NOTIFS_KEY_DIR", "NOTIFICATION_URL")


def _write_key_dir(key_dir: Path, *, key: str = _KEY) -> None:
    key_dir.mkdir(exist_ok=True)
    (key_dir / "delivery_key").write_text(key + "\n")
    (key_dir / "access_client_id").write_text(_CLIENT_ID + "\n")
    (key_dir / "access_client_secret").write_text(_CLIENT_SECRET + "\n")


def _ok_response(status: int = 200) -> MagicMock:
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in _ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(tmp_path / "no-dump")
    )


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    key_dir = tmp_path / "notifs"
    _write_key_dir(key_dir)
    monkeypatch.setenv("PRODUCTION", "true")
    monkeypatch.setenv("NOTIFS_BASE_URL", _BASE_URL)
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    return key_dir


@pytest.fixture
def urlopen(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock(return_value=_ok_response())
    monkeypatch.setattr("urllib.request.OpenerDirector.open", mock)
    return mock


def _sent_request(urlopen_mock: MagicMock) -> Any:
    return urlopen_mock.call_args.args[0]


def test_ping_success_url_headers_and_log(
    configured: Path, urlopen: MagicMock, capsys: pytest.CaptureFixture[str]
):
    """
    GIVEN a configured production environment
    WHEN a success ping is sent
    THEN it POSTs the success URL with the three auth headers and logs ok.
    """
    assert notifs_hub.ping("daily_backup") is True
    request = _sent_request(urlopen)
    assert request.full_url == f"{_BASE_URL}/v1/heartbeats/urls4irl/daily_backup"
    assert request.get_method() == "POST"
    assert request.data == b""
    assert request.get_header("Cf-access-client-id") == _CLIENT_ID
    assert request.get_header("Cf-access-client-secret") == _CLIENT_SECRET
    assert request.get_header("Authorization") == f"Bearer {_KEY}"
    err = capsys.readouterr().err
    assert (
        "notifs_hub lane=heartbeat check=daily_backup path=hub kind=success outcome=ok"
        in err
    )


def test_ping_sends_an_explicit_user_agent(configured: Path, urlopen: MagicMock):
    """
    GIVEN a configured production environment
    WHEN a ping is sent
    THEN it carries the module's own User-Agent, never urllib's default
    "Python-urllib/x.y", which Cloudflare blocks with a 403 (error 1010) before
    Access sees the request (#1058).
    """
    notifs_hub.ping("daily_backup")
    user_agent = _sent_request(urlopen).get_header("User-agent")
    assert user_agent == notifs_hub.USER_AGENT
    assert not user_agent.startswith("Python-urllib")


class _RecordingHttpsHandler(urllib.request.HTTPSHandler):
    """Answers every https request with a 200 and records the headers as sent.

    Subclasses HTTPSHandler so ``build_opener`` replaces the real one (no network),
    and its inherited request preprocessing still adds the opener's default headers.
    """

    def __init__(self) -> None:
        super().__init__()
        self.sent_headers: list[dict[str, str]] = []

    def https_open(self, request: urllib.request.Request) -> urllib.response.addinfourl:
        self.sent_headers.append(dict(request.header_items()))
        response = urllib.response.addinfourl(
            io.BytesIO(b""), email.message.Message(), request.full_url, 200
        )
        response.msg = "OK"  # type: ignore[attr-defined]
        return response


def test_ping_user_agent_survives_the_real_opener(
    configured: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN the real redirect-refusing opener, with only the network replaced
    WHEN a ping is sent
    THEN exactly one User-Agent goes out and it is the module's own, so the
    opener's "Python-urllib" default never reaches Cloudflare.
    """
    recorder = _RecordingHttpsHandler()
    real_build_opener = urllib.request.build_opener
    monkeypatch.setattr(
        "urllib.request.build_opener",
        lambda *handlers: real_build_opener(*handlers, recorder),
    )
    assert notifs_hub.ping("daily_backup") is True
    [headers] = recorder.sent_headers
    user_agents = [
        value for name, value in headers.items() if name.lower() == "user-agent"
    ]
    assert user_agents == [notifs_hub.USER_AGENT]


def test_ping_fail_url(configured: Path, urlopen: MagicMock, capsys):
    """
    GIVEN a configured production environment
    WHEN a fail ping is sent
    THEN the URL ends in /fail and the log kind is fail.
    """
    assert notifs_hub.ping("daily_backup", fail=True) is True
    assert _sent_request(urlopen).full_url.endswith("/daily_backup/fail")
    assert "kind=fail outcome=ok" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (
            urllib.error.HTTPError(_BASE_URL, 401, "Unauthorized", {}, None),  # type: ignore[arg-type]
            "http_401",
        ),
        (
            urllib.error.HTTPError(_BASE_URL, 404, "Not Found", {}, None),  # type: ignore[arg-type]
            "http_404",
        ),
        (urllib.error.URLError("connection refused"), "error"),
        (urllib.error.URLError(TimeoutError("timed out")), "timeout"),
        (TimeoutError("timed out"), "timeout"),
        (OSError("boom"), "error"),
        (ValueError("bad header"), "error"),
    ],
)
def test_ping_failures_return_false_and_log(
    configured: Path, urlopen: MagicMock, capsys, error: Exception, outcome: str
):
    """
    GIVEN urlopen raising a transport or HTTP error
    WHEN a ping is sent
    THEN it returns False, never raises, and logs the outcome.
    """
    urlopen.side_effect = error
    assert notifs_hub.ping("metrics_flush") is False
    assert f"outcome={outcome}" in capsys.readouterr().err


def test_ping_non_200_success_status_is_false(
    configured: Path, urlopen: MagicMock, capsys
):
    """
    GIVEN the hub answering 204
    WHEN a ping is sent
    THEN only 200 counts as success.
    """
    urlopen.return_value = _ok_response(204)
    assert notifs_hub.ping("metrics_flush") is False
    assert "outcome=http_204" in capsys.readouterr().err


def test_key_is_reread_on_every_call(configured: Path, urlopen: MagicMock):
    """
    GIVEN two pings with the delivery key rewritten between them
    WHEN the second ping is sent
    THEN it carries the new bearer.
    """
    notifs_hub.ping("metrics_flush")
    assert _sent_request(urlopen).get_header("Authorization") == f"Bearer {_KEY}"
    (configured / "delivery_key").write_text("dak_rotated\n")
    notifs_hub.ping("metrics_flush")
    assert _sent_request(urlopen).get_header("Authorization") == "Bearer dak_rotated"


@pytest.mark.parametrize("missing", ["directory", "delivery_key", "empty_secret"])
def test_missing_key_material_gives_missing_key(
    configured: Path, urlopen: MagicMock, capsys, missing: str
):
    """
    GIVEN a missing directory, a missing file, or an empty file
    WHEN a ping is sent
    THEN the outcome is missing_key with zero requests.
    """
    if missing == "directory":
        for child in configured.iterdir():
            child.unlink()
        configured.rmdir()
    elif missing == "delivery_key":
        (configured / "delivery_key").unlink()
    else:
        (configured / "access_client_secret").write_text("\n")
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    assert "outcome=missing_key" in capsys.readouterr().err


@pytest.mark.parametrize("value", [None, "false", "TRUE", "1", ""])
def test_production_gate_is_exact_true(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    value: str | None,
):
    """
    GIVEN PRODUCTION not exactly "true", all key files and NOTIFICATION_URL present
    WHEN a ping is sent
    THEN zero requests are made and one skip line is logged.
    """
    monkeypatch.setenv("NOTIFICATION_URL", "https://discord.example.test/hook")
    if value is None:
        monkeypatch.delenv("PRODUCTION")
    else:
        monkeypatch.setenv("PRODUCTION", value)
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    err = capsys.readouterr().err
    assert err.count("outcome=skip") == 1


def test_env_resolves_from_dump_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, urlopen: MagicMock
):
    """
    GIVEN PRODUCTION, NOTIFS_BASE_URL and NOTIFS_KEY_DIR only in the env dump
    WHEN a ping is sent
    THEN the key is read and the request is made.
    """
    key_dir = tmp_path / "notifs"
    _write_key_dir(key_dir)
    dump = tmp_path / "container_environment"
    dump.write_text(
        f"PRODUCTION=true\nNOTIFS_BASE_URL={_BASE_URL}\nNOTIFS_KEY_DIR={key_dir}\n"
    )
    monkeypatch.setattr(notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(dump))
    assert notifs_hub.ping("metrics_flush") is True
    assert _sent_request(urlopen).full_url.startswith(_BASE_URL)


def test_trailing_slash_base_url_is_normalised(
    configured: Path, urlopen: MagicMock, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN NOTIFS_BASE_URL with a trailing slash
    WHEN a ping is sent
    THEN the request URL has no doubled slash.
    """
    monkeypatch.setenv("NOTIFS_BASE_URL", f"{_BASE_URL}/")
    assert notifs_hub.ping("daily_backup") is True
    assert (
        _sent_request(urlopen).full_url
        == f"{_BASE_URL}/v1/heartbeats/urls4irl/daily_backup"
    )


def test_env_dump_skips_comments_blanks_and_malformed_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, urlopen: MagicMock
):
    """
    GIVEN a dump with comments, blank lines and lines without '=' around the real entries
    WHEN a ping is sent
    THEN the real entries are still resolved and the request is made.
    """
    key_dir = tmp_path / "notifs"
    _write_key_dir(key_dir)
    dump = tmp_path / "container_environment"
    dump.write_text(
        "# a comment\n"
        "\n"
        "   \n"
        "not-an-assignment\n"
        "PRODUCTION=true\n"
        "# NOTIFS_BASE_URL=https://commented.example.test\n"
        f"NOTIFS_BASE_URL={_BASE_URL}\n"
        "=novalue-key\n"
        f"NOTIFS_KEY_DIR={key_dir}\n"
    )
    monkeypatch.setattr(notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(dump))
    assert notifs_hub.ping("metrics_flush") is True
    assert _sent_request(urlopen).full_url.startswith(_BASE_URL)


def test_empty_env_value_overrides_the_dump(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys,
):
    """
    GIVEN NOTIFS_BASE_URL set to "" in the environment and a real value in the dump
    WHEN a ping is sent
    THEN the empty env value wins (the dump is not consulted) and no request is made.
    """
    dump = tmp_path / "container_environment"
    dump.write_text(f"NOTIFS_BASE_URL={_BASE_URL}\n")
    monkeypatch.setattr(notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(dump))
    monkeypatch.setenv("NOTIFS_BASE_URL", "")
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    assert "outcome=error" in capsys.readouterr().err


def test_unset_base_url_is_error_without_request(
    configured: Path, urlopen: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN key files present but NOTIFS_BASE_URL unset
    WHEN a ping is sent
    THEN the outcome is error with zero requests.
    """
    monkeypatch.delenv("NOTIFS_BASE_URL")
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    assert "outcome=error" in capsys.readouterr().err


@pytest.mark.parametrize(
    "base_url",
    ["http://hub.example.test", "ftp://hub.example.test", "hub.example.test"],
)
def test_non_https_base_url_is_error_without_request(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    base_url: str,
):
    """
    GIVEN a NOTIFS_BASE_URL that is not https
    WHEN a ping is sent
    THEN the outcome is error with zero requests and no secret in the log.
    """
    monkeypatch.setenv("NOTIFS_BASE_URL", base_url)
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    err = capsys.readouterr().err
    assert "outcome=error" in err
    assert "must use https" in err
    assert _KEY not in err
    assert _CLIENT_SECRET not in err


def test_uppercase_https_scheme_is_accepted(
    configured: Path, urlopen: MagicMock, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN a NOTIFS_BASE_URL whose scheme is upper case HTTPS
    WHEN a ping is sent
    THEN the request is made.
    """
    monkeypatch.setenv("NOTIFS_BASE_URL", "HTTPS://hub.example.test")
    assert notifs_hub.ping("metrics_flush") is True
    urlopen.assert_called_once()


def test_ping_builds_its_opener_with_the_redirect_refusing_handler(
    configured: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN a configured production environment
    WHEN a ping is sent
    THEN the opener is built with the redirect-refusing handler.
    """
    opener = MagicMock()
    opener.open.return_value = _ok_response()
    build_opener = MagicMock(return_value=opener)
    monkeypatch.setattr("urllib.request.build_opener", build_opener)
    assert notifs_hub.ping("metrics_flush") is True
    build_opener.assert_called_once_with(notifs_hub._RefuseRedirects)


class _RedirectingHttpsHandler(urllib.request.HTTPSHandler):
    """Answers every https request with a 302 and records the URLs it was asked for.

    Subclasses HTTPSHandler so ``build_opener`` replaces the real one (no network).
    """

    def __init__(self) -> None:
        super().__init__()
        self.requested: list[str] = []

    def https_open(self, request: urllib.request.Request) -> urllib.response.addinfourl:
        self.requested.append(request.full_url)
        message = email.message.Message()
        message["Location"] = "https://login.example.test/cdn-cgi/access/login"
        response = urllib.response.addinfourl(
            io.BytesIO(b""), message, request.full_url, 302
        )
        response.msg = "Found"  # type: ignore[attr-defined]
        return response


def test_redirect_is_refused_and_never_followed():
    """
    GIVEN a hub answering 302 to another host
    WHEN a request goes through the redirect-refusing opener
    THEN an HTTPError 302 is raised and only the original URL was requested.
    """
    handler = _RedirectingHttpsHandler()
    opener = urllib.request.build_opener(notifs_hub._RefuseRedirects, handler)
    request = urllib.request.Request(f"{_BASE_URL}/v1/heartbeats/urls4irl/x", data=b"")
    with pytest.raises(urllib.error.HTTPError) as raised:
        opener.open(request, timeout=1)
    assert raised.value.code == 302
    assert handler.requested == [f"{_BASE_URL}/v1/heartbeats/urls4irl/x"]


def test_ping_logs_a_redirect_as_http_302(configured: Path, urlopen: MagicMock, capsys):
    """
    GIVEN the opener raising the HTTPError a refused redirect produces
    WHEN a ping is sent
    THEN it returns False and logs outcome=http_302.
    """
    urlopen.side_effect = urllib.error.HTTPError(_BASE_URL, 302, "Found", {}, None)  # type: ignore[arg-type]
    assert notifs_hub.ping("metrics_flush") is False
    assert "outcome=http_302" in capsys.readouterr().err


def test_nothing_configured_is_missing_key(
    monkeypatch: pytest.MonkeyPatch, urlopen: MagicMock, capsys
):
    """
    GIVEN PRODUCTION=true with NOTIFS_BASE_URL and NOTIFS_KEY_DIR both unset
    WHEN a ping is sent
    THEN the outcome is missing_key (pins the check order) with zero requests.
    """
    monkeypatch.setenv("PRODUCTION", "true")
    assert notifs_hub.ping("metrics_flush") is False
    urlopen.assert_not_called()
    assert "outcome=missing_key" in capsys.readouterr().err


def test_safe_ping_swallows_exception_from_ping(
    configured: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN ping raising an unexpected exception
    WHEN safe_ping is called
    THEN it returns False and logs error with the secret masked.
    """

    def _boom(*args: Any, **kwargs: Any) -> bool:
        raise RuntimeError(f"leaked {_KEY}")

    monkeypatch.setattr(notifs_hub, "ping", _boom)
    assert notifs_hub.safe_ping("metrics_flush") is False
    err = capsys.readouterr().err
    assert "outcome=error" in err
    assert _KEY not in err


def test_logs_never_contain_key_or_secret(configured: Path, urlopen: MagicMock, capsys):
    """
    GIVEN transport errors whose text embeds the key and the Access secret
    WHEN pings fail
    THEN neither value reaches stderr.
    """
    urlopen.side_effect = urllib.error.URLError(f"bad {_KEY} and {_CLIENT_SECRET}")
    notifs_hub.ping("metrics_flush")
    urlopen.side_effect = OSError(f"{_CLIENT_SECRET}{_KEY}")
    notifs_hub.ping("metrics_flush", fail=True)
    err = capsys.readouterr().err
    assert err.count("outcome=error") == 2
    assert _KEY not in err
    assert _CLIENT_SECRET not in err


@pytest.mark.parametrize("scenario", ["ok", "skip", "http", "unconfigured"])
def test_cli_always_exits_zero(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
):
    """
    GIVEN each ping outcome
    WHEN the CLI runs
    THEN it exits 0.
    """
    if scenario == "skip":
        monkeypatch.delenv("PRODUCTION")
    elif scenario == "http":
        urlopen.side_effect = urllib.error.HTTPError(
            _BASE_URL,
            500,
            "err",
            {},
            None,  # type: ignore[arg-type]
        )
    elif scenario == "unconfigured":
        monkeypatch.delenv("NOTIFS_KEY_DIR")
    assert notifs_hub.main(["ping", "metrics_flush", "--fail"]) == 0


def test_cli_exits_zero_on_bad_arguments():
    """
    GIVEN no check name
    WHEN the CLI runs
    THEN it still exits 0.
    """
    assert notifs_hub.main(["ping"]) == 0


def test_module_is_stdlib_only():
    """
    GIVEN scripts/notifs_hub.py
    WHEN it is loaded without the project root on sys.path
    THEN no third-party or project module is imported.
    """
    assert_module_is_stdlib_only(
        Path(notifs_hub.__file__),
        ("requests", "redis", "flask", "backend", "yaml", "sqlalchemy"),
    )


def test_module_reads_no_notification_url():
    """
    GIVEN scripts/notifs_hub.py
    WHEN its source is scanned
    THEN it never names NOTIFICATION_URL (the webhook env is not the hub's concern).
    """
    assert "NOTIFICATION_URL" not in Path(notifs_hub.__file__).read_text()


# --- ops lane: send_message / lookup_message ---------------------------------

_KEY_ID = "daily:BACKUP:failed:scheduled:2026-11-28:1800000000"


@pytest.fixture(autouse=True)
def ledger(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "notifs-ops-sends.log"
    monkeypatch.setattr(notifs_hub, "OPS_SEND_LEDGER", path)
    return path


def _json_response(
    status: int, body: dict[str, Any] | bytes | None = None
) -> MagicMock:
    response = _ok_response(status)
    if isinstance(body, bytes):
        response.read.return_value = body
    else:
        response.read.return_value = json.dumps(body or {}).encode()
    return response


def _accepted(message_status: str = "pending", duplicate: bool = False) -> MagicMock:
    return _json_response(
        202, {"message": {"status": message_status}, "duplicate": duplicate}
    )


def _send(text: str = "hello", **overrides: Any) -> notifs_hub.SendResult:
    params: dict[str, Any] = {"idempotency_key": _KEY_ID, "kind": "daily_step"}
    params.update(overrides)
    return notifs_hub.send_message(text, **params)


def _sent_body(urlopen_mock: MagicMock) -> dict[str, Any]:
    return json.loads(_sent_request(urlopen_mock).data.decode("utf-8"))


def test_send_url_method_headers_and_exact_body(
    configured: Path, urlopen: MagicMock, ledger: Path
):
    """
    GIVEN a configured production environment
    WHEN a message with newline, tab, CR and a quote is sent
    THEN the POST carries the auth headers and the exact JSON body, text intact.
    """
    urlopen.return_value = _accepted()
    text = 'line1\nline2\tx\r"quoted"'
    result = _send(text)
    assert result == notifs_hub.SendResult(True, "ok")
    request = _sent_request(urlopen)
    assert request.full_url == f"{_BASE_URL}/v1/messages"
    assert request.get_method() == "POST"
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Cf-access-client-id") == _CLIENT_ID
    assert request.get_header("Cf-access-client-secret") == _CLIENT_SECRET
    assert request.get_header("Authorization") == f"Bearer {_KEY}"
    assert request.get_header("User-agent") == notifs_hub.USER_AGENT
    assert _sent_body(urlopen) == {
        "app_id": "urls4irl",
        "channel": "ops",
        "idempotency_key": _KEY_ID,
        "payload": {"kind": "daily_step"},
        "display": {"body": text},
    }


def test_send_truncates_on_a_multibyte_boundary(configured: Path, urlopen: MagicMock):
    """
    GIVEN text of 3-byte characters longer than 4096 bytes
    WHEN it is sent
    THEN the body is valid UTF-8, at most 4096 bytes and ends in an ellipsis.
    """
    urlopen.return_value = _accepted()
    _send("€" * 3000)
    body_text = _sent_body(urlopen)["display"]["body"]
    assert body_text == "€" * 1364 + "…"
    assert len(body_text.encode("utf-8")) == 4095


def test_send_truncates_four_byte_characters_without_splitting_one(
    configured: Path, urlopen: MagicMock
):
    """
    GIVEN text of 4-byte characters longer than 4096 bytes
    WHEN it is sent
    THEN the cut lands on a character boundary (no replacement characters).
    """
    urlopen.return_value = _accepted()
    _send("\U0001f600" * 2000)
    body_text = _sent_body(urlopen)["display"]["body"]
    assert body_text == "\U0001f600" * 1023 + "…"
    assert len(body_text.encode("utf-8")) <= 4096


def test_send_scrubs_before_cutting(configured: Path, urlopen: MagicMock):
    """
    GIVEN an ESC followed by over-length text
    WHEN it is sent
    THEN the ESC is a space, and the result is cut to at most 4096 bytes with an ellipsis.
    """
    urlopen.return_value = _accepted()
    _send("\x1b" + "a" * 5000)
    body_text = _sent_body(urlopen)["display"]["body"]
    assert body_text.startswith(" a")
    assert body_text.endswith("…")
    assert len(body_text.encode("utf-8")) <= 4096


@pytest.mark.parametrize(
    ("character", "expected"),
    [
        ("\x1f", " "),
        ("\x20", " "),
        ("\x9f", " "),
        ("\xa0", "\xa0"),
        (" ", " "),
    ],
)
def test_send_scrub_boundaries(
    configured: Path, urlopen: MagicMock, character: str, expected: str
):
    """
    GIVEN a character at the edge of the refused control ranges
    WHEN it is sent between two letters
    THEN only U+0000-U+001F and U+007F-U+009F (minus tab/LF/CR) are replaced.
    """
    urlopen.return_value = _accepted()
    _send(f"a{character}b")
    assert _sent_body(urlopen)["display"]["body"] == f"a{expected}b"


def test_timeout_seconds_is_forwarded(configured: Path, urlopen: MagicMock):
    """
    GIVEN an explicit timeout and the default
    WHEN a message is sent and a key looked up
    THEN the opener receives that timeout, the default otherwise.
    """
    urlopen.return_value = _accepted()
    _send(timeout_seconds=3.0)
    assert urlopen.call_args.kwargs["timeout"] == 3.0
    _send()
    assert urlopen.call_args.kwargs["timeout"] == notifs_hub.DEFAULT_TIMEOUT_SECONDS
    notifs_hub.lookup_message(_KEY_ID, timeout_seconds=5.0)
    assert urlopen.call_args.kwargs["timeout"] == 5.0
    notifs_hub.lookup_message(_KEY_ID)
    assert urlopen.call_args.kwargs["timeout"] == notifs_hub.DEFAULT_TIMEOUT_SECONDS


def test_empty_kind_and_channel_keep_the_tokens_parseable(
    configured: Path, urlopen: MagicMock, ledger: Path, capsys
):
    """
    GIVEN an empty kind and an empty (refused) channel
    WHEN messages are sent
    THEN the log lines have "_" tokens, never an empty one.
    """
    urlopen.return_value = _accepted()
    _send(kind="")
    assert "channel=ops kind=_ idempotency_key=" in ledger.read_text()
    _send(channel="")
    err = capsys.readouterr().err
    assert "lane=_ op=send" in err
    assert "channel=_ kind=daily_step" in err


def test_closed_stderr_still_writes_the_ledger(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    ledger: Path,
):
    """
    GIVEN a stderr whose write raises
    WHEN a message is sent
    THEN the send result is unchanged and the ledger line is still written.
    """

    class _BrokenStream:
        def write(self, _text: str) -> int:
            raise OSError("closed")

        def flush(self) -> None:
            raise OSError("closed")

    urlopen.return_value = _accepted()
    monkeypatch.setattr("sys.stderr", _BrokenStream())
    assert _send() == notifs_hub.SendResult(True, "ok")
    assert "outcome=ok" in ledger.read_text()


def test_send_does_not_cut_text_that_fits(configured: Path, urlopen: MagicMock):
    """
    GIVEN text of exactly 4096 bytes
    WHEN it is sent
    THEN it arrives uncut.
    """
    urlopen.return_value = _accepted()
    _send("a" * 4096)
    assert _sent_body(urlopen)["display"]["body"] == "a" * 4096


def test_send_scrubs_control_characters_and_surrogates(
    configured: Path, urlopen: MagicMock
):
    """
    GIVEN text with ESC, NUL, VT, DEL, a C1 control and a lone surrogate
    WHEN it is sent
    THEN the controls are spaces, the surrogate is dropped, the body is valid UTF-8.
    """
    urlopen.return_value = _accepted()
    _send("a\x1b[31mb\x00c\x0bd\x7fe\x85f\ud800g\th\ni\rj")
    raw = _sent_request(urlopen).data
    raw.decode("utf-8")
    body_text = json.loads(raw)["display"]["body"]
    assert body_text == "a [31mb c d e fg\th\ni\rj"
    assert len(body_text.encode("utf-8")) <= 4096


@pytest.mark.parametrize("text", ["", "   ", "\x00\x1b \x7f", "\ud800", "\t\n\r"])
def test_send_blank_after_scrub_sends_nothing(
    configured: Path, urlopen: MagicMock, text: str
):
    """
    GIVEN text that is blank once scrubbed
    WHEN it is sent
    THEN no request is made and the outcome is error.
    """
    assert _send(text) == notifs_hub.SendResult(False, "error")
    urlopen.assert_not_called()


@pytest.mark.parametrize("value", [None, "false", "TRUE", "1", ""])
def test_send_production_gate_is_exact_true(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    ledger: Path,
    value: str | None,
):
    """
    GIVEN PRODUCTION not exactly "true", key files and NOTIFICATION_URL present
    WHEN a message is sent and a key looked up
    THEN there are zero requests, one skip line each and no ledger line.
    """
    monkeypatch.setenv("NOTIFICATION_URL", "https://discord.example.test/hook")
    if value is None:
        monkeypatch.delenv("PRODUCTION")
    else:
        monkeypatch.setenv("PRODUCTION", value)
    assert _send() == notifs_hub.SendResult(False, "skip")
    assert notifs_hub.lookup_message(_KEY_ID) == notifs_hub.LookupResult("skip", ())
    urlopen.assert_not_called()
    err = capsys.readouterr().err
    assert err.count("outcome=skip") == 2
    assert not ledger.exists()


def test_send_rereads_the_key_per_call(configured: Path, urlopen: MagicMock):
    """
    GIVEN a key rotated between two sends
    WHEN both are sent
    THEN each request carries the key on disk at that moment.
    """
    urlopen.return_value = _accepted()
    _send()
    assert _sent_request(urlopen).get_header("Authorization") == f"Bearer {_KEY}"
    _write_key_dir(configured, key="dak_rotated")
    _send()
    assert _sent_request(urlopen).get_header("Authorization") == "Bearer dak_rotated"


def test_send_missing_key_base_url_and_invalid_inputs_make_no_request(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    ledger: Path,
):
    """
    GIVEN each local failure in turn
    WHEN a message is sent
    THEN no request is made and the outcome is the documented one.
    """
    assert _send(idempotency_key="has space") == notifs_hub.SendResult(False, "error")
    assert _send(idempotency_key="") == notifs_hub.SendResult(False, "error")
    assert _send(idempotency_key="k" * 201) == notifs_hub.SendResult(False, "error")
    assert _send(idempotency_key="line\n") == notifs_hub.SendResult(False, "error")
    monkeypatch.setenv("NOTIFS_BASE_URL", "http://hub.example.test")
    assert _send() == notifs_hub.SendResult(False, "error")
    monkeypatch.delenv("NOTIFS_BASE_URL")
    assert _send() == notifs_hub.SendResult(False, "error")
    monkeypatch.delenv("NOTIFS_KEY_DIR")
    assert _send() == notifs_hub.SendResult(False, "missing_key")
    urlopen.assert_not_called()
    ledger_lines = ledger.read_text().splitlines()
    assert len(ledger_lines) == 7
    assert "outcome=missing_key" in ledger_lines[-1]


@pytest.mark.parametrize(
    ("message_status", "duplicate", "accepted", "outcome"),
    [
        ("pending", False, True, "ok"),
        ("delivered", False, True, "ok"),
        ("pending", True, True, "duplicate"),
        ("delivered", True, True, "duplicate"),
        ("unrouted", False, False, "unrouted"),
        ("unrouted", True, False, "unrouted"),
        ("dead", False, False, "status_dead"),
        ("release_failed", False, False, "status_release_failed"),
        ("partial", True, False, "status_partial"),
        ("scheduled", True, False, "status_scheduled"),
        ("cancelled", True, False, "status_cancelled"),
    ],
)
def test_send_classifies_the_message_status(
    configured: Path,
    urlopen: MagicMock,
    capsys,
    message_status: str,
    duplicate: bool,
    accepted: bool,
    outcome: str,
):
    """
    GIVEN a 202 carrying each message status, new or duplicate
    WHEN a message is sent
    THEN accepted is true only for pending/delivered and the outcome names the status.
    """
    urlopen.return_value = _accepted(message_status, duplicate)
    assert _send() == notifs_hub.SendResult(accepted, outcome)
    assert f"outcome={outcome} " in capsys.readouterr().err


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": {}},
        {"message": "x"},
        {"message": {"status": 5}},
        {"message": {"status": ""}},
        b"not json",
    ],
)
def test_send_202_without_a_status_is_status_unknown(
    configured: Path, urlopen: MagicMock, body: Any
):
    """
    GIVEN a 202 with no usable message status
    WHEN a message is sent
    THEN the outcome is status_unknown and not accepted.
    """
    urlopen.return_value = _json_response(202, body)
    assert _send() == notifs_hub.SendResult(False, "status_unknown")


def test_send_non_202_success_status_is_http_code(configured: Path, urlopen: MagicMock):
    """
    GIVEN the hub answering 200 to a send
    WHEN a message is sent
    THEN it is not accepted (http_200).
    """
    urlopen.return_value = _json_response(200, {"message": {"status": "pending"}})
    assert _send() == notifs_hub.SendResult(False, "http_200")


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (urllib.error.HTTPError(_BASE_URL, 400, "Bad", {}, None), "http_400"),  # type: ignore[arg-type]
        (urllib.error.HTTPError(_BASE_URL, 401, "Unauth", {}, None), "http_401"),  # type: ignore[arg-type]
        (urllib.error.HTTPError(_BASE_URL, 500, "Boom", {}, None), "http_500"),  # type: ignore[arg-type]
        (urllib.error.HTTPError(_BASE_URL, 302, "Found", {}, None), "http_302"),  # type: ignore[arg-type]
        (urllib.error.URLError("refused"), "error"),
        (urllib.error.URLError(TimeoutError("t")), "timeout"),
        (TimeoutError("t"), "timeout"),
        (OSError("boom"), "error"),
        (RuntimeError("unexpected"), "error"),
    ],
)
def test_send_failures_are_outcomes_never_raised(
    configured: Path, urlopen: MagicMock, error: Exception, outcome: str
):
    """
    GIVEN a transport, HTTP or unexpected error
    WHEN a message is sent
    THEN it returns not-accepted with the outcome and never raises.
    """
    urlopen.side_effect = error
    assert _send() == notifs_hub.SendResult(False, outcome)


def test_send_redirect_is_refused_and_never_followed():
    """
    GIVEN the redirect-refusing handler
    WHEN it is asked to build a redirect request
    THEN it declines, so a 3xx surfaces as an HTTP error.
    """
    handler = notifs_hub._RefuseRedirects()
    assert handler.redirect_request() is None


def test_send_writes_one_log_line_and_one_ledger_line(
    configured: Path,
    urlopen: MagicMock,
    capsys: pytest.CaptureFixture[str],
    ledger: Path,
):
    """
    GIVEN a production send
    WHEN it is accepted
    THEN stderr and the ledger each carry the same single ops line.
    """
    urlopen.return_value = _accepted()
    _send()
    err_lines = [
        line for line in capsys.readouterr().err.splitlines() if "lane=ops" in line
    ]
    ledger_lines = ledger.read_text().splitlines()
    assert err_lines == ledger_lines
    [line] = ledger_lines
    assert line.startswith("notifs_hub lane=ops op=send ts=")
    assert (
        f"channel=ops kind=daily_step idempotency_key={_KEY_ID} path=hub "
        "outcome=ok duration_ms="
    ) in line
    assert line.endswith("error=")


def test_failed_sends_are_ledgered_too(
    configured: Path, urlopen: MagicMock, ledger: Path
):
    """
    GIVEN a failing and an unrouted send
    WHEN they are sent
    THEN each leaves exactly one ledger line with its outcome.
    """
    urlopen.side_effect = urllib.error.HTTPError(_BASE_URL, 500, "x", {}, None)  # type: ignore[arg-type]
    _send()
    urlopen.side_effect = None
    urlopen.return_value = _accepted("unrouted")
    _send()
    lines = ledger.read_text().splitlines()
    assert len(lines) == 2
    assert "outcome=http_500" in lines[0]
    assert "outcome=unrouted" in lines[1]


def test_unwritable_ledger_is_swallowed(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys,
):
    """
    GIVEN a ledger whose directory does not exist
    WHEN a message is sent
    THEN the send still returns its result, no directory is created and one
    op=ledger error line is logged.
    """
    missing = tmp_path / "no-such-dir" / "ledger.log"
    monkeypatch.setattr(notifs_hub, "OPS_SEND_LEDGER", missing)
    urlopen.return_value = _accepted()
    assert _send() == notifs_hub.SendResult(True, "ok")
    assert not missing.parent.exists()
    err = capsys.readouterr().err
    assert err.count("op=ledger outcome=error") == 1


def test_send_log_lines_never_contain_key_or_secret(
    configured: Path, urlopen: MagicMock, capsys, ledger: Path
):
    """
    GIVEN transport errors embedding the bearer key and Access secret
    WHEN sends and a lookup fail
    THEN neither value reaches stderr or the ledger.
    """
    urlopen.side_effect = urllib.error.URLError(f"bad {_KEY} and {_CLIENT_SECRET}")
    _send()
    notifs_hub.lookup_message(_KEY_ID)
    urlopen.side_effect = OSError(f"{_CLIENT_SECRET}{_KEY}")
    _send()
    combined = capsys.readouterr().err + ledger.read_text()
    assert _KEY not in combined
    assert _CLIENT_SECRET not in combined
    # three stderr lines, and the two send lines again in the ledger
    assert combined.count("outcome=error") == 5


def test_free_form_tokens_stay_on_one_line(
    configured: Path, urlopen: MagicMock, capsys, ledger: Path
):
    """
    GIVEN a key, kind and channel with spaces, newlines and control characters and
    an error text spanning lines
    WHEN the send is refused locally, and again when the transport fails
    THEN each attempt is one line with "_" in the tokens and a flat error text.
    """
    _send(idempotency_key="a b\nc\x1bd", kind="my job\n2")
    urlopen.side_effect = OSError("line1\nline2\x1b[0m\rline3")
    _send()
    urlopen.assert_called_once()
    lines = ledger.read_text().splitlines()
    assert len(lines) == 2
    assert (
        "channel=ops kind=my_job_2 idempotency_key=a_b_c_d path=hub outcome=error"
        in lines[0]
    )
    assert "error=OSError: line1 line2 [0m line3" in lines[1]
    assert len(capsys.readouterr().err.splitlines()) == 2


def test_lookup_ok_with_states_url_and_headers(
    configured: Path, urlopen: MagicMock, capsys, ledger: Path
):
    """
    GIVEN the hub answering 200 with two deliveries
    WHEN a key with reserved characters is looked up
    THEN the GET is URL-encoded, authenticated, returns the states and is not ledgered.
    """
    urlopen.return_value = _json_response(
        200, {"message": {"deliveries": [{"state": "sent"}, {"state": "dead"}, {}]}}
    )
    result = notifs_hub.lookup_message("a&b=c d")
    assert result == notifs_hub.LookupResult("ok", ("sent", "dead"))
    request = _sent_request(urlopen)
    assert request.get_method() == "GET"
    assert request.full_url == (
        f"{_BASE_URL}/v1/messages?app_id=urls4irl&idempotency_key=a%26b%3Dc+d"
    )
    assert request.get_header("Authorization") == f"Bearer {_KEY}"
    assert request.get_header("Cf-access-client-id") == _CLIENT_ID
    assert request.get_header("User-agent") == notifs_hub.USER_AGENT
    assert "lane=ops op=lookup" in capsys.readouterr().err
    assert not ledger.exists()


def test_lookup_free_form_key_logs_one_line(
    configured: Path, urlopen: MagicMock, capsys
):
    """
    GIVEN a lookup key holding spaces and newlines
    WHEN it is looked up
    THEN the log is one line with "_" in the key token.
    """
    urlopen.return_value = _json_response(200, {})
    notifs_hub.lookup_message("a b\nc")
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 1
    assert "idempotency_key=a_b_c " in lines[0]


@pytest.mark.parametrize("body", [{}, {"message": {}}, b"junk"])
def test_lookup_200_without_deliveries_is_ok_with_no_states(
    configured: Path, urlopen: MagicMock, body: Any
):
    """
    GIVEN a 200 with no usable deliveries
    WHEN a key is looked up
    THEN the outcome is ok with no states.
    """
    urlopen.return_value = _json_response(200, body)
    assert notifs_hub.lookup_message(_KEY_ID) == notifs_hub.LookupResult("ok", ())


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (urllib.error.HTTPError(_BASE_URL, 404, "NF", {}, None), "not_found"),  # type: ignore[arg-type]
        (urllib.error.HTTPError(_BASE_URL, 401, "NA", {}, None), "http_401"),  # type: ignore[arg-type]
        (urllib.error.HTTPError(_BASE_URL, 503, "NA", {}, None), "http_503"),  # type: ignore[arg-type]
        (urllib.error.URLError("refused"), "error"),
        (TimeoutError("t"), "timeout"),
        (RuntimeError("x"), "error"),
    ],
)
def test_lookup_errors_are_outcomes_never_raised(
    configured: Path, urlopen: MagicMock, error: Exception, outcome: str
):
    """
    GIVEN a 404 or a transport error
    WHEN a key is looked up
    THEN it returns the outcome with no states and never raises.
    """
    urlopen.side_effect = error
    assert notifs_hub.lookup_message(_KEY_ID) == notifs_hub.LookupResult(outcome, ())


def test_lookup_non_200_status_is_http_code(configured: Path, urlopen: MagicMock):
    """
    GIVEN the hub answering 204 to a lookup
    WHEN a key is looked up
    THEN the outcome is http_204.
    """
    urlopen.return_value = _json_response(204)
    assert notifs_hub.lookup_message(_KEY_ID) == notifs_hub.LookupResult("http_204", ())


def test_lookup_missing_key_and_base_url(
    configured: Path, urlopen: MagicMock, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN no base URL, then no key directory
    WHEN a key is looked up
    THEN no request is made and the outcomes are error then missing_key.
    """
    monkeypatch.delenv("NOTIFS_BASE_URL")
    assert notifs_hub.lookup_message(_KEY_ID).outcome == "error"
    monkeypatch.delenv("NOTIFS_KEY_DIR")
    assert notifs_hub.lookup_message(_KEY_ID).outcome == "missing_key"
    urlopen.assert_not_called()


# --- web lanes: channels, wait, delivery states, web ledger -------------------


@pytest.fixture(autouse=True)
def web_ledger_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "weblogs"
    directory.mkdir()
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", directory)
    return directory


def _with_states(*states: str, message_status: str = "pending") -> MagicMock:
    return _json_response(
        202,
        {
            "message": {
                "status": message_status,
                "deliveries": [{"state": state} for state in states],
            }
        },
    )


def _err_lines(capsys: pytest.CaptureFixture[str]) -> list[str]:
    return [line for line in capsys.readouterr().err.splitlines() if line]


def test_send_wait_url_with_and_without_wait(configured: Path, urlopen: MagicMock):
    """
    GIVEN a configured production environment
    WHEN a send uses wait 10 and then no wait
    THEN the URLs are /v1/messages?wait=10 and /v1/messages.
    """
    urlopen.return_value = _accepted()
    _send(channel="contact", wait_seconds=10, timeout_seconds=15.0)
    assert _sent_request(urlopen).full_url == f"{_BASE_URL}/v1/messages?wait=10"
    _send(channel="contact")
    assert _sent_request(urlopen).full_url == f"{_BASE_URL}/v1/messages"


@pytest.mark.parametrize(
    "wait_seconds, timeout_seconds",
    [(-1, 15.0), (11, 30.0), ("3", 15.0), (True, 15.0), (5, 5.0), (5, 4.0)],
)
def test_send_invalid_wait_or_timeout_is_refused_locally(
    configured: Path,
    urlopen: MagicMock,
    wait_seconds: Any,
    timeout_seconds: float,
):
    """
    GIVEN an out-of-range, non-int or not-below-timeout wait
    WHEN a message is sent
    THEN the outcome is error and no request is made.
    """
    result = _send(
        channel="contact", wait_seconds=wait_seconds, timeout_seconds=timeout_seconds
    )
    assert result == notifs_hub.SendResult(False, "error")
    urlopen.assert_not_called()


@pytest.mark.parametrize(
    "response, outcome, accepted, states",
    [
        (_with_states("delivered"), "ok", True, ("delivered",)),
        (_with_states("pending"), "ok", True, ("pending",)),
        (
            _with_states("delivered", "pending"),
            "ok",
            True,
            ("delivered", "pending"),
        ),
        (_with_states(), "ok", True, ()),
        (_accepted(), "ok", True, ()),
        (
            _with_states("dead", message_status="dead"),
            "status_dead",
            False,
            ("dead",),
        ),
        (
            _with_states(message_status="unrouted"),
            "unrouted",
            False,
            (),
        ),
        (
            _json_response(202, {"message": {"deliveries": [{"state": "pending"}]}}),
            "status_unknown",
            False,
            ("pending",),
        ),
    ],
)
def test_send_202_outcomes_carry_delivery_states(
    configured: Path,
    urlopen: MagicMock,
    response: MagicMock,
    outcome: str,
    accepted: bool,
    states: tuple[str, ...],
):
    """
    GIVEN a 202 with assorted message statuses and deliveries
    WHEN the send returns
    THEN every outcome carries the parsed delivery states.
    """
    urlopen.return_value = response
    assert _send(channel="contact") == notifs_hub.SendResult(accepted, outcome, states)


def test_send_duplicate_202_carries_delivery_states(
    configured: Path, urlopen: MagicMock
):
    """
    GIVEN a duplicate 202 with a delivered delivery
    WHEN the send returns
    THEN the outcome is duplicate with the states.
    """
    urlopen.return_value = _json_response(
        202,
        {
            "message": {"status": "delivered", "deliveries": [{"state": "delivered"}]},
            "duplicate": True,
        },
    )
    assert _send(channel="contact") == notifs_hub.SendResult(
        True, "duplicate", ("delivered",)
    )


def test_send_non_202_and_transport_failures_carry_no_states(
    configured: Path, urlopen: MagicMock
):
    """
    GIVEN a 200 and a transport timeout
    WHEN sent
    THEN both carry an empty states tuple.
    """
    urlopen.return_value = _json_response(200)
    assert _send(channel="contact").delivery_states == ()
    urlopen.side_effect = TimeoutError("slow")
    result = _send(channel="contact")
    assert result == notifs_hub.SendResult(False, "timeout", ())


def test_send_unknown_channel_is_refused_to_stderr_only(
    configured: Path,
    urlopen: MagicMock,
    capsys: pytest.CaptureFixture[str],
    ledger: Path,
    web_ledger_dir: Path,
):
    """
    GIVEN a channel outside KNOWN_CHANNELS (with whitespace in it)
    WHEN a message is sent
    THEN no request is made, no ledger is written and the lane token is sanitised.
    """
    result = _send(channel="bad chan")
    assert result == notifs_hub.SendResult(False, "error")
    urlopen.assert_not_called()
    assert not ledger.exists()
    assert list(web_ledger_dir.iterdir()) == []
    [line] = _err_lines(capsys)
    assert line.startswith("notifs_hub lane=bad_chan op=send ")
    assert "outcome=error" in line


def test_web_sends_log_their_lane_and_land_in_the_daily_web_ledger(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    ledger: Path,
    web_ledger_dir: Path,
):
    """
    GIVEN web sends on two UTC days (just before and after midnight)
    WHEN they are sent
    THEN each lane token is the channel, each line lands in its own day's file and
    the ops ledger is untouched.
    """
    urlopen.return_value = _accepted()
    before_midnight = 1_800_000_000 - (1_800_000_000 % 86400) - 1
    monkeypatch.setattr(notifs_hub.time, "time", lambda: before_midnight)
    _send(channel="activity")
    monkeypatch.setattr(notifs_hub.time, "time", lambda: before_midnight + 1)
    _send(channel="contact")
    before_file = notifs_hub.web_send_ledger_path(before_midnight)
    after_file = notifs_hub.web_send_ledger_path(before_midnight + 1)
    assert before_file != after_file
    assert before_file.parent == web_ledger_dir
    assert before_file.name.startswith("notifs-web-sends-")
    [activity_line] = before_file.read_text().splitlines()
    [contact_line] = after_file.read_text().splitlines()
    assert activity_line.startswith("notifs_hub lane=activity op=send ")
    assert contact_line.startswith("notifs_hub lane=contact op=send ")
    assert not ledger.exists()
    assert "lane=activity" in capsys.readouterr().err


def test_ops_sends_never_touch_the_web_ledger(
    configured: Path, urlopen: MagicMock, ledger: Path, web_ledger_dir: Path
):
    """
    GIVEN an ops send
    WHEN it completes
    THEN only the ops ledger has a line.
    """
    urlopen.return_value = _accepted()
    _send()
    assert len(ledger.read_text().splitlines()) == 1
    assert list(web_ledger_dir.iterdir()) == []


def test_ledger_false_logs_to_stderr_only(
    configured: Path,
    urlopen: MagicMock,
    capsys: pytest.CaptureFixture[str],
    ledger: Path,
    web_ledger_dir: Path,
):
    """
    GIVEN an ops send with ledger=False
    WHEN it completes
    THEN the line is on stderr and no ledger is written.
    """
    urlopen.return_value = _accepted()
    _send(ledger=False)
    assert not ledger.exists()
    assert list(web_ledger_dir.iterdir()) == []
    [line] = _err_lines(capsys)
    assert line.startswith("notifs_hub lane=ops op=send ")


def test_web_sends_skip_outside_production_without_a_ledger(
    urlopen: MagicMock, web_ledger_dir: Path
):
    """
    GIVEN no production environment
    WHEN a web send is made
    THEN it is a skip with no request and no ledger file.
    """
    assert _send(channel="contact") == notifs_hub.SendResult(False, "skip")
    urlopen.assert_not_called()
    assert list(web_ledger_dir.iterdir()) == []


@pytest.mark.parametrize(
    "channel, lane", [("ops", "ops"), ("activity", "activity"), ("contact", "contact")]
)
def test_ledger_write_failure_logs_the_senders_lane(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    channel: str,
    lane: str,
):
    """
    GIVEN ledger directories that do not exist
    WHEN a send on each lane is made
    THEN one op=ledger outcome=error line carries that lane and no directory is made.
    """
    missing = tmp_path / "gone"
    monkeypatch.setattr(notifs_hub, "OPS_SEND_LEDGER", missing / "ops.log")
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", missing / "web")
    urlopen.return_value = _accepted()
    _send(channel=channel)
    errors = [line for line in _err_lines(capsys) if "op=ledger" in line]
    assert len(errors) == 1
    assert errors[0].startswith(f"notifs_hub lane={lane} op=ledger outcome=error ")
    assert not missing.exists()


def test_ops_line_is_byte_identical_for_a_pinned_ts(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """
    GIVEN a pinned clock
    WHEN an ops send is made
    THEN the line has the original Step 6 shape (no delivery_states token).
    """
    urlopen.return_value = _accepted()
    monkeypatch.setattr(notifs_hub.time, "time", lambda: 1_800_000_000)
    monkeypatch.setattr(notifs_hub.time, "monotonic", lambda: 5.0)
    _send()
    [line] = _err_lines(capsys)
    assert line == (
        "notifs_hub lane=ops op=send ts=1800000000 channel=ops kind=daily_step "
        f"idempotency_key={_KEY_ID} path=hub outcome=ok duration_ms=0 error="
    )


def test_delivery_states_token_only_on_waited_sends(
    configured: Path, urlopen: MagicMock, capsys: pytest.CaptureFixture[str]
):
    """
    GIVEN waited and unwaited sends
    WHEN logged
    THEN delivery_states= sits right before error= only for the waited ones.
    """
    urlopen.return_value = _with_states("delivered", "pending")
    _send(channel="contact", wait_seconds=10, timeout_seconds=15.0)
    urlopen.return_value = _accepted()
    _send(channel="contact", wait_seconds=10, timeout_seconds=15.0)
    _send(channel="contact")
    first, second, third = _err_lines(capsys)
    assert " delivery_states=delivered,pending error=" in first
    assert " delivery_states=none error=" in second
    assert "delivery_states" not in third


def test_waited_ledger_failure_line_carries_states_before_error(
    configured: Path,
    urlopen: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    """
    GIVEN a missing web ledger directory
    WHEN a waited contact send is made
    THEN the op=ledger line carries delivery_states before error=.
    """
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", tmp_path / "gone")
    urlopen.return_value = _with_states("pending")
    _send(channel="contact", wait_seconds=10, timeout_seconds=15.0)
    [line] = [entry for entry in _err_lines(capsys) if "op=ledger" in entry]
    assert "delivery_states=pending error=" in line


def test_lookup_lane_default_and_explicit(
    configured: Path, urlopen: MagicMock, capsys: pytest.CaptureFixture[str]
):
    """
    GIVEN lookups with no lane, activity and contact
    WHEN logged
    THEN the lane token is ops by default, otherwise the given lane.
    """
    urlopen.return_value = _json_response(200, {"message": {}})
    notifs_hub.lookup_message(_KEY_ID)
    notifs_hub.lookup_message("activity:abc", lane="activity")
    notifs_hub.lookup_message("contact:1", lane="contact")
    ops_line, activity_line, contact_line = _err_lines(capsys)
    assert ops_line.startswith("notifs_hub lane=ops op=lookup ts=")
    assert activity_line.startswith("notifs_hub lane=activity op=lookup ts=")
    assert contact_line.startswith("notifs_hub lane=contact op=lookup ts=")


def test_lookup_unknown_lane_is_refused_locally(configured: Path, urlopen: MagicMock):
    """
    GIVEN a lane outside KNOWN_CHANNELS
    WHEN a key is looked up
    THEN the outcome is error and no request is made.
    """
    assert notifs_hub.lookup_message(_KEY_ID, lane="nope") == notifs_hub.LookupResult(
        "error", ()
    )
    urlopen.assert_not_called()


@pytest.mark.parametrize(
    "value, expected",
    [
        (None, False),
        ("false", False),
        ("TRUE", False),
        ("1", False),
        ("", False),
        ("true", True),
    ],
)
def test_hub_enabled_is_exact_true(
    monkeypatch: pytest.MonkeyPatch, value: str | None, expected: bool
):
    """
    GIVEN assorted PRODUCTION values
    WHEN hub_enabled is read
    THEN only the exact string "true" enables it.
    """
    if value is not None:
        monkeypatch.setenv("PRODUCTION", value)
    assert notifs_hub.hub_enabled() is expected
