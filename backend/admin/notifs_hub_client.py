"""App-key client for the 4irl-notifs hub's destination endpoints.

Used by the admin webhooks screen. Every call re-reads the three key files from
``NOTIFS_KEY_DIR`` (never cached), refuses redirects, and logs one
``notifs_hub lane=admin ...`` line with no key, Access value, webhook URL or
request/response body. The raw hub error text never leaves this module: only the
classified ``error_kind`` of a failed fill does.
"""

import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import requests
from flask import current_app

from backend.app_logger import info_log, warning_log
from backend.utils.notifs_hub_credentials import (
    APP_ID,
    USER_AGENT,
    Credentials,
    read_credentials,
)

LIST_TIMEOUT_SECONDS = 5.0
FILL_TIMEOUT_SECONDS = 5.0
SEND_TIMEOUT_SECONDS = 15.0
SEND_WAIT_SECONDS = 10

HubOutcome = Literal["ok", "http_error", "timeout", "error", "unconfigured"]
ErrorKind = Literal["invalid_url", "ssrf", "other"]


@dataclass(frozen=True)
class HubResult:
    outcome: HubOutcome
    status: int | None = None
    code: str | None = None
    body: dict[str, Any] | None = None
    error_kind: ErrorKind | None = None


def _resolve_config() -> tuple[Credentials, str] | None:
    """Return credentials and the base URL, or ``None`` when unconfigured."""
    base_url = current_app.config.get("NOTIFS_BASE_URL")
    key_dir = current_app.config.get("NOTIFS_KEY_DIR")
    if not base_url or not key_dir:
        return None
    base_url = base_url.rstrip("/")
    lowered = base_url.lower()
    is_https = lowered.startswith("https://")
    is_allowed_http = bool(
        current_app.config.get("NOTIFS_ALLOW_HTTP_BASE_URL")
    ) and lowered.startswith("http://")
    if not (is_https or is_allowed_http):
        return None
    credentials = read_credentials(Path(key_dir))
    if credentials is None:
        return None
    return credentials, base_url


def _classify_fill_error(parsed: dict[str, Any] | None) -> ErrorKind:
    """Classify a code-less fill 400 from the hub's error text (never stored)."""
    error_text = parsed.get("error") if parsed else None
    if not isinstance(error_text, str):
        return "other"
    if "resolve" in error_text:
        return "ssrf"
    if error_text.startswith("invalid secrets.webhook_url"):
        return "invalid_url"
    return "other"


def _parse_json_object(response: requests.Response) -> dict[str, Any] | None:
    try:
        parsed = response.json()
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _log_call(
    *,
    op: str,
    destination: str | None,
    result: HubResult,
    started: float,
) -> None:
    duration_ms = int((time.monotonic() - started) * 1000)
    line = (
        f"notifs_hub lane=admin op={op} destination={destination or '-'} "
        f"outcome={result.outcome} "
        f"status={result.status if result.status is not None else '-'} "
        f"duration_ms={duration_ms}"
    )
    if result.outcome == "ok":
        info_log(line)
    else:
        warning_log(line)


def _call(
    *,
    op: str,
    destination: str | None,
    method: str,
    path: str,
    default_timeout: float,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    ok_statuses: tuple[int, ...] = (200,),
    timeout_seconds: float | None = None,
) -> HubResult:
    started = time.monotonic()
    result = _perform(
        op=op,
        method=method,
        path=path,
        timeout=default_timeout if timeout_seconds is None else timeout_seconds,
        json_body=json_body,
        params=params,
        ok_statuses=ok_statuses,
    )
    _log_call(op=op, destination=destination, result=result, started=started)
    return result


def _perform(
    *,
    op: str,
    method: str,
    path: str,
    timeout: float,
    json_body: dict[str, Any] | None,
    params: dict[str, Any] | None,
    ok_statuses: tuple[int, ...],
) -> HubResult:
    resolved = _resolve_config()
    if resolved is None:
        return HubResult(outcome="unconfigured")
    credentials, base_url = resolved
    override = current_app.config.get("NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS")
    if override is not None:
        timeout = override
    headers = {
        "Authorization": f"Bearer {credentials.key}",
        "CF-Access-Client-Id": credentials.access_client_id,
        "CF-Access-Client-Secret": credentials.access_client_secret,
        "User-Agent": USER_AGENT,
    }
    try:
        response = requests.request(
            method,
            base_url + path,
            headers=headers,
            json=json_body,
            params=params,
            timeout=timeout,
            allow_redirects=False,
        )
    except requests.Timeout:
        return HubResult(outcome="timeout")
    except requests.RequestException, ValueError:
        return HubResult(outcome="error")

    parsed = _parse_json_object(response)
    if response.status_code in ok_statuses:
        return HubResult(outcome="ok", status=response.status_code, body=parsed)
    code = parsed.get("code") if parsed else None
    code = code if isinstance(code, str) else None
    error_kind: ErrorKind | None = None
    if op == "destination_fill" and response.status_code == 400:
        error_kind = "other" if code is not None else _classify_fill_error(parsed)
    return HubResult(
        outcome="http_error",
        status=response.status_code,
        code=code,
        error_kind=error_kind,
    )


def list_app_destinations(
    *, timeout_seconds: float = LIST_TIMEOUT_SECONDS
) -> HubResult:
    """GET the app's destinations."""
    return _call(
        op="destination_list",
        destination=None,
        method="GET",
        path=f"/v1/apps/{APP_ID}/destinations",
        default_timeout=LIST_TIMEOUT_SECONDS,
        timeout_seconds=timeout_seconds,
    )


def fill_destination(name: str, webhook_url: str) -> HubResult:
    """PATCH a destination's webhook URL and enable it."""
    return _call(
        op="destination_fill",
        destination=name,
        method="PATCH",
        path=f"/v1/apps/{APP_ID}/destinations/{name}",
        default_timeout=FILL_TIMEOUT_SECONDS,
        json_body={"secrets": {"webhook_url": webhook_url}, "enabled": True},
    )


def send_test(name: str) -> HubResult:
    """POST a test message to a destination (the hub waits up to 10 s)."""
    body = {
        "app_id": APP_ID,
        "to": {"destination": name},
        "channel": "test",
        "idempotency_key": str(uuid.uuid4()),
        "critical": False,
        "payload": {"source": "urls4irl-admin-webhooks"},
        "display": {
            "title": "urls4irl webhook test",
            "body": f"Test message for the {name} destination.",
        },
    }
    return _call(
        op="test_send",
        destination=name,
        method="POST",
        path="/v1/messages",
        params={"wait": SEND_WAIT_SECONDS},
        default_timeout=SEND_TIMEOUT_SECONDS,
        json_body=body,
        ok_statuses=(202,),
    )
