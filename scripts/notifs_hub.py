"""Stdlib client for the 4irl-notifs hub's dead-man's-switch heartbeats.

The scheduled jobs in the workflow container (daily backup, metrics flush, gauge
sampler, purges) call ``safe_ping`` to check in with the hub; a job that fails
calls it with ``fail=True``. The workflow venv has only ``redis`` and
``psycopg2``, so this module uses the standard library alone.

Contracts:
- Never raises. ``ping`` returns ``True`` only on HTTP 200; ``safe_ping`` also
  swallows any exception from the ping path, so a job's exit code can never
  depend on the hub.
- Does nothing outside production: the ``PRODUCTION == "true"`` gate comes first
  and makes zero network calls otherwise.
- The delivery key and Access credentials are read from ``NOTIFS_KEY_DIR`` on
  every call (never cached), so a key rotated by a deploy is picked up without a
  restart. They never appear in any log line.
- Check order is fixed: ``PRODUCTION`` gate (``skip``), key directory
  (``missing_key``), base URL (``error``).
- ``PRODUCTION``, ``NOTIFS_BASE_URL`` and ``NOTIFS_KEY_DIR`` resolve from
  ``os.environ`` first, then from the ``/app/container_environment`` dump,
  because cron jobs do not inherit the compose environment.
- The network is reached only through an opener built per call with a handler
  that refuses redirects (a 3xx is ``outcome=http_<code>``, never followed), so
  tests patch ``urllib.request.OpenerDirector.open``. ``NOTIFS_BASE_URL`` must be
  ``https`` (otherwise ``outcome=error`` and no request is made).

Ops alerts (``lane=ops``):
- ``send_message(text, idempotency_key=, kind=, channel="ops")`` POSTs
  ``/v1/messages`` and returns ``SendResult(accepted, outcome)``; it never raises.
  ``accepted`` is true only for a 202 whose message status is ``pending`` or
  ``delivered`` (outcomes ``ok``/``duplicate``). Other outcomes: ``unrouted``,
  ``status_<status>``, ``http_<code>``, ``timeout``, ``error``, ``skip``,
  ``missing_key``.
- Text scrub (the hub answers 400 otherwise): control characters other than tab,
  LF and CR become spaces, characters that do not encode as UTF-8 are dropped,
  then the text is cut to 4096 UTF-8 bytes on a character boundary, ending in an
  ellipsis. Text that is blank after the scrub is refused locally (``error``).
- ``lookup_message(idempotency_key)`` GETs ``/v1/messages?app_id=&idempotency_key=``
  and returns ``LookupResult(outcome, delivery_states)``; a 404 is ``not_found``.
- Every send logs one ``notifs_hub lane=ops op=send ...`` stderr line (lookups log
  ``op=lookup``). Whitespace/control characters in key, kind and channel are ``_``
  in the line only. Every send attempt except ``skip`` is also appended to
  ``OPS_SEND_LEDGER`` (the weekly tally reads it). The ledger is append-only and
  UNBOUNDED: nothing prunes it, an operator may trim old lines by hand. The
  directory is never created and a write failure is logged, never raised.

CLI: ``python notifs_hub.py ping <check> [--fail]`` always exits 0.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, NamedTuple

APP_ID: str = "urls4irl"
CONTAINER_ENVIRONMENT_FILE: str = "/app/container_environment"
DEFAULT_TIMEOUT_SECONDS: float = 10.0
KEY_FILE_NAME: str = "delivery_key"
ACCESS_CLIENT_ID_FILE_NAME: str = "access_client_id"
ACCESS_CLIENT_SECRET_FILE_NAME: str = "access_client_secret"
MASK: str = "***"
# Cloudflare blocks urllib's default "Python-urllib/x.y" User-Agent with a 403
# (error 1010) before Access sees the request (#1058), so every ping names itself.
USER_AGENT: str = f"{APP_ID}-notifs-hub/1"
OPS_SEND_LEDGER: Path = Path("/app/workflow_logs/notifs-ops-sends.log")
DISPLAY_BODY_MAX_BYTES: int = 4096
ELLIPSIS: str = "…"
_ACCEPTED_STATUSES: frozenset[str] = frozenset({"pending", "delivered"})
_IDEMPOTENCY_KEY_RE = re.compile(r"[\x21-\x7e]{1,200}")
_TOKEN_UNSAFE_RE = re.compile(r"[\s\x00-\x1f\x7f-\x9f]")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f  ]")


class Credentials(NamedTuple):
    key: str
    access_client_id: str
    access_client_secret: str


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: a 3xx surfaces as ``HTTPError`` (``outcome=http_3xx``).

    Cloudflare Access answers a rejected token with a 302 to its login domain, and
    following it would re-send the bearer key and Access secret to that host.
    """

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


def _read_dump_value(name: str) -> str | None:
    """Return ``name`` from the container env dump, or ``None`` if absent."""
    try:
        with open(CONTAINER_ENVIRONMENT_FILE, encoding="utf-8") as dump_file:
            for raw_line in dump_file.read().splitlines():
                stripped_line = raw_line.strip()
                if not stripped_line or stripped_line.startswith("#"):
                    continue
                key, separator, value = stripped_line.partition("=")
                if separator and key.strip() == name:
                    return value
    except OSError:
        return None
    return None


def _resolve_env(name: str) -> str:
    """Return ``name`` from ``os.environ``, falling back to the dump ('' if unset)."""
    value = os.environ.get(name)
    if value is None:
        value = _read_dump_value(name)
    return value or ""


def _mask(text: str, secrets: tuple[str, ...]) -> str:
    """Replace every non-empty secret occurrence in ``text`` with a mask."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, MASK)
    return text.replace("\n", " ").replace("\r", " ")


def _log(*, check: str, fail: bool, outcome: str, error: str = "") -> None:
    kind = "fail" if fail else "success"
    print(
        f"notifs_hub lane=heartbeat check={check} path=hub kind={kind} "
        f"outcome={outcome} error={error}",
        file=sys.stderr,
    )


def _read_one(path: Path) -> str:
    """Read a single-line file, stripping one trailing newline ('' on any error)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, ValueError:
        return ""
    return text[:-1] if text.endswith("\n") else text


def read_credentials(key_dir: Path) -> Credentials | None:
    """Read the three credential files on every call; ``None`` if any is missing/empty."""
    key = _read_one(key_dir / KEY_FILE_NAME)
    access_client_id = _read_one(key_dir / ACCESS_CLIENT_ID_FILE_NAME)
    access_client_secret = _read_one(key_dir / ACCESS_CLIENT_SECRET_FILE_NAME)
    if not (key and access_client_id and access_client_secret):
        return None
    return Credentials(
        key=key,
        access_client_id=access_client_id,
        access_client_secret=access_client_secret,
    )


def ping(
    check: str, *, fail: bool = False, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
) -> bool:
    """POST a heartbeat for ``check``; ``True`` only on HTTP 200, never raises."""
    credentials: Credentials | None = None
    try:
        if _resolve_env("PRODUCTION") != "true":
            _log(check=check, fail=fail, outcome="skip")
            return False
        key_dir_value = _resolve_env("NOTIFS_KEY_DIR")
        if key_dir_value:
            credentials = read_credentials(Path(key_dir_value))
        if credentials is None:
            _log(check=check, fail=fail, outcome="missing_key", error="missing key")
            return False
        base_url = _resolve_env("NOTIFS_BASE_URL").rstrip("/")
        if not base_url:
            _log(
                check=check,
                fail=fail,
                outcome="error",
                error="NOTIFS_BASE_URL is not set",
            )
            return False
        if not base_url.lower().startswith("https://"):
            _log(
                check=check,
                fail=fail,
                outcome="error",
                error="NOTIFS_BASE_URL must use https",
            )
            return False
        path = f"/v1/heartbeats/{APP_ID}/{urllib.parse.quote(check, safe='')}"
        if fail:
            path += "/fail"
        request = urllib.request.Request(
            base_url + path,
            data=b"",
            method="POST",
            headers={
                "CF-Access-Client-Id": credentials.access_client_id,
                "CF-Access-Client-Secret": credentials.access_client_secret,
                "Authorization": f"Bearer {credentials.key}",
                "User-Agent": USER_AGENT,
            },
        )
        opener = urllib.request.build_opener(_RefuseRedirects)
        with opener.open(request, timeout=timeout_seconds) as response:
            status = response.status
        if status == 200:
            _log(check=check, fail=fail, outcome="ok")
            return True
        _log(check=check, fail=fail, outcome=f"http_{status}")
        return False
    except urllib.error.HTTPError as http_error:
        _log(
            check=check,
            fail=fail,
            outcome=f"http_{http_error.code}",
            error=_mask(str(http_error), _secrets_of(credentials)),
        )
    except TimeoutError as timeout_error:
        _log(
            check=check,
            fail=fail,
            outcome="timeout",
            error=_mask(str(timeout_error), _secrets_of(credentials)),
        )
    except urllib.error.URLError as url_error:
        is_timeout = isinstance(url_error.reason, TimeoutError)
        _log(
            check=check,
            fail=fail,
            outcome="timeout" if is_timeout else "error",
            error=_mask(str(url_error), _secrets_of(credentials)),
        )
    except (OSError, ValueError) as other_error:
        _log(
            check=check,
            fail=fail,
            outcome="error",
            error=_mask(str(other_error), _secrets_of(credentials)),
        )
    return False


def _secrets_of(credentials: Credentials | None) -> tuple[str, ...]:
    if credentials is None:
        return ()
    return (credentials.key, credentials.access_client_secret)


def safe_ping(
    check: str, *, fail: bool = False, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
) -> bool:
    """The entry point scheduled jobs call: ``ping`` that swallows every exception."""
    try:
        return ping(check, fail=fail, timeout_seconds=timeout_seconds)
    except Exception as unexpected_error:  # noqa: BLE001 - heartbeat must never break a job
        try:
            secrets = _secrets_of(
                read_credentials(Path(_resolve_env("NOTIFS_KEY_DIR") or "/nonexistent"))
            )
        except Exception:  # noqa: BLE001
            secrets = ()
        _log(
            check=check,
            fail=fail,
            outcome="error",
            error=_mask(
                f"{type(unexpected_error).__name__}: {unexpected_error}", secrets
            ),
        )
        return False


class SendResult(NamedTuple):
    accepted: bool
    outcome: str


class LookupResult(NamedTuple):
    outcome: str
    delivery_states: tuple[str, ...]


class _Prelude(NamedTuple):
    credentials: Credentials | None
    base_url: str
    outcome: str  # "" when the request may be built
    error: str


def _prelude() -> _Prelude:
    """Gate, credentials and base URL checks, in the fixed order."""
    if _resolve_env("PRODUCTION") != "true":
        return _Prelude(None, "", "skip", "")
    credentials: Credentials | None = None
    key_dir_value = _resolve_env("NOTIFS_KEY_DIR")
    if key_dir_value:
        credentials = read_credentials(Path(key_dir_value))
    if credentials is None:
        return _Prelude(None, "", "missing_key", "missing key")
    base_url = _resolve_env("NOTIFS_BASE_URL").rstrip("/")
    if not base_url:
        return _Prelude(credentials, "", "error", "NOTIFS_BASE_URL is not set")
    if not base_url.lower().startswith("https://"):
        return _Prelude(credentials, "", "error", "NOTIFS_BASE_URL must use https")
    return _Prelude(credentials, base_url, "", "")


def _scrub_text(text: str) -> str:
    """Make ``text`` valid for the hub's ``display.body`` (see module docstring)."""
    replaced = "".join(
        " " if _is_refused_control(character) else character for character in text
    )
    encoded = replaced.encode("utf-8", errors="ignore")
    if len(encoded) <= DISPLAY_BODY_MAX_BYTES:
        return encoded.decode("utf-8")
    ellipsis_bytes = ELLIPSIS.encode("utf-8")
    cut = encoded[: DISPLAY_BODY_MAX_BYTES - len(ellipsis_bytes)]
    return cut.decode("utf-8", errors="ignore") + ELLIPSIS


def _is_refused_control(character: str) -> bool:
    code_point = ord(character)
    if character in "\t\n\r":
        return False
    return code_point < 0x20 or 0x7F <= code_point <= 0x9F


def _token(value: str) -> str:
    """Single-line, whitespace-free form of ``value`` for a log token."""
    return _TOKEN_UNSAFE_RE.sub("_", value) or "_"


def _line_error(error: str) -> str:
    return _CONTROL_RE.sub(" ", error)


def _write_ops_line(
    *,
    op: str,
    channel: str,
    kind: str,
    idempotency_key: str,
    outcome: str,
    started: float,
    error: str,
    secrets: tuple[str, ...],
) -> None:
    """Log one ``lane=ops`` line; production sends are also appended to the ledger."""
    line = (
        f"notifs_hub lane=ops op={op} ts={int(time.time())} "
        f"channel={_token(channel)} kind={_token(kind)} "
        f"idempotency_key={_token(idempotency_key)} path=hub outcome={outcome} "
        f"duration_ms={int((time.monotonic() - started) * 1000)} "
        f"error={_line_error(_mask(error, secrets))}"
    )
    try:
        print(line, file=sys.stderr)
    except OSError, ValueError:
        pass  # a closed stderr must not cost the ledger line
    if op != "send" or outcome == "skip":
        return
    try:
        with open(OPS_SEND_LEDGER, "a", encoding="utf-8") as ledger:
            ledger.write(line + "\n")
    except OSError as ledger_error:
        print(
            f"notifs_hub lane=ops op=ledger outcome=error ts={int(time.time())} "
            f"error={_line_error(_mask(str(ledger_error), secrets))}",
            file=sys.stderr,
        )


def _classify_exception(exc: Exception) -> tuple[str, str]:
    """Return ``(outcome, error text)`` for a transport or HTTP failure."""
    if isinstance(exc, urllib.error.HTTPError):
        return f"http_{exc.code}", str(exc)
    if isinstance(exc, TimeoutError):
        return "timeout", str(exc)
    if isinstance(exc, urllib.error.URLError):
        is_timeout = isinstance(exc.reason, TimeoutError)
        return ("timeout" if is_timeout else "error"), str(exc)
    return "error", f"{type(exc).__name__}: {exc}"


def _headers(credentials: Credentials) -> dict[str, str]:
    return {
        "CF-Access-Client-Id": credentials.access_client_id,
        "CF-Access-Client-Secret": credentials.access_client_secret,
        "Authorization": f"Bearer {credentials.key}",
        "User-Agent": USER_AGENT,
    }


def _read_json_object(response: Any) -> dict[str, Any]:
    """Parse the response body as a JSON object ({} when it is anything else)."""
    try:
        parsed = json.loads(response.read())
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _send_once(
    *,
    text: str,
    idempotency_key: str,
    kind: str,
    channel: str,
    timeout_seconds: float,
    secrets_box: list[str],
) -> tuple[SendResult, str]:
    prelude = _prelude()
    if prelude.credentials is not None:
        secrets_box.extend(_secrets_of(prelude.credentials))
    if prelude.outcome:
        return SendResult(False, prelude.outcome), prelude.error
    credentials = prelude.credentials
    assert credentials is not None
    if not _IDEMPOTENCY_KEY_RE.fullmatch(idempotency_key):
        return SendResult(False, "error"), "invalid idempotency_key"
    body_text = _scrub_text(text)
    if not body_text.strip():
        return SendResult(False, "error"), "blank text"
    body = {
        "app_id": APP_ID,
        "channel": channel,
        "idempotency_key": idempotency_key,
        "payload": {"kind": kind},
        "display": {"body": body_text},
    }
    request = urllib.request.Request(
        prelude.base_url + "/v1/messages",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={**_headers(credentials), "Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(_RefuseRedirects)
    with opener.open(request, timeout=timeout_seconds) as response:
        status = response.status
        parsed = _read_json_object(response) if status == 202 else {}
    if status != 202:
        return SendResult(False, f"http_{status}"), ""
    message = parsed.get("message")
    message_status = message.get("status") if isinstance(message, dict) else None
    if not isinstance(message_status, str) or not message_status:
        return SendResult(False, "status_unknown"), ""
    if message_status == "unrouted":
        return SendResult(False, "unrouted"), ""
    if message_status in _ACCEPTED_STATUSES:
        duplicate = parsed.get("duplicate") is True
        return SendResult(True, "duplicate" if duplicate else "ok"), ""
    return SendResult(False, f"status_{message_status}"), ""


def send_message(
    text: str,
    *,
    idempotency_key: str,
    kind: str,
    channel: str = "ops",
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> SendResult:
    """POST an alert to the hub; never raises (every failure is a logged outcome)."""
    started = time.monotonic()
    secrets_box: list[str] = []
    error = ""
    try:
        result, error = _send_once(
            text=text,
            idempotency_key=idempotency_key,
            kind=kind,
            channel=channel,
            timeout_seconds=timeout_seconds,
            secrets_box=secrets_box,
        )
    except Exception as exc:  # noqa: BLE001 - an alert send must never raise
        outcome, error = _classify_exception(exc)
        result = SendResult(False, outcome)
    try:
        _write_ops_line(
            op="send",
            channel=channel,
            kind=kind,
            idempotency_key=idempotency_key,
            outcome=result.outcome,
            started=started,
            error=error,
            secrets=tuple(secrets_box),
        )
    except Exception:  # noqa: BLE001 - logging must never raise either
        pass
    return result


def _lookup_once(
    *, idempotency_key: str, timeout_seconds: float, secrets_box: list[str]
) -> tuple[LookupResult, str]:
    prelude = _prelude()
    if prelude.credentials is not None:
        secrets_box.extend(_secrets_of(prelude.credentials))
    if prelude.outcome:
        return LookupResult(prelude.outcome, ()), prelude.error
    credentials = prelude.credentials
    assert credentials is not None
    query = urllib.parse.urlencode(
        {"app_id": APP_ID, "idempotency_key": idempotency_key}
    )
    request = urllib.request.Request(
        f"{prelude.base_url}/v1/messages?{query}",
        method="GET",
        headers=_headers(credentials),
    )
    opener = urllib.request.build_opener(_RefuseRedirects)
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            status = response.status
            parsed = _read_json_object(response) if status == 200 else {}
    except urllib.error.HTTPError as http_error:
        if http_error.code == 404:
            return LookupResult("not_found", ()), ""
        raise
    if status != 200:
        return LookupResult(f"http_{status}", ()), ""
    message = parsed.get("message")
    deliveries = message.get("deliveries") if isinstance(message, dict) else None
    states: list[str] = []
    if isinstance(deliveries, list):
        for delivery in deliveries:
            state = delivery.get("state") if isinstance(delivery, dict) else None
            if isinstance(state, str):
                states.append(state)
    return LookupResult("ok", tuple(states)), ""


def lookup_message(
    idempotency_key: str, *, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS
) -> LookupResult:
    """Look a sent message up by its idempotency key; never raises."""
    started = time.monotonic()
    secrets_box: list[str] = []
    error = ""
    try:
        result, error = _lookup_once(
            idempotency_key=idempotency_key,
            timeout_seconds=timeout_seconds,
            secrets_box=secrets_box,
        )
    except Exception as exc:  # noqa: BLE001 - a lookup must never raise
        outcome, error = _classify_exception(exc)
        result = LookupResult(outcome, ())
    try:
        _write_ops_line(
            op="lookup",
            channel="-",
            kind="-",
            idempotency_key=idempotency_key,
            outcome=result.outcome,
            started=started,
            error=error,
            secrets=tuple(secrets_box),
        )
    except Exception:  # noqa: BLE001
        pass
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a hub heartbeat ping.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    ping_parser = subparsers.add_parser("ping", help="Ping a heartbeat check")
    ping_parser.add_argument("check")
    ping_parser.add_argument("--fail", action="store_true")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 0
    safe_ping(args.check, fail=args.fail)
    return 0


if __name__ == "__main__":
    sys.exit(main())
