"""Scenario-driven in-process stand-in for the 4irl-notifs hub's app endpoints.

A stdlib ``ThreadingHTTPServer`` on ``127.0.0.1:<free port>``. Because the Flask
app runs in the pytest worker process (integration and UI tests alike), the app
reaches this stub over loopback and test code switches scenarios directly.

Endpoints (shapes from the hub's delivery-api):
- ``GET   /v1/apps/urls4irl/destinations``
- ``PATCH /v1/apps/urls4irl/destinations/{name}``
- ``POST  /v1/messages?wait=10``
Any request missing one of the three auth headers or the User-Agent gets 401.

Scenarios are set per destination with ``set_scenario(name, scenario, **options)``;
see ``SCENARIOS``. Arm-after-load behaviours are explicit calls
(``make_stale``, ``lock_after_load``), never implicit.
"""

import json
import socket
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from flask import Flask

APP_ID = "urls4irl"
CONTACT = "urls4irl_contact"
ACTIVITY = "urls4irl_activity"
OPS = "urls4irl_ops"
MASKED_WEBHOOK_URL = "https://discord.com/****"
HELD_OPS = ("list", "patch", "send")
HOLD_SAFETY_CAP_SECONDS = 30.0
_BASE_TIMESTAMP = 1_798_000_000  # fixed epoch seconds; each change adds one

# Base row shape per scenario; scenarios not listed here are "active".
_NOT_SET_UP = {"not_set_up"}
_DISABLED_BY = {
    "app_disabled": "app",
    "system_disabled": "system",
    "operator_disabled": "operator",
}
SCENARIOS = frozenset(
    {
        "not_set_up",
        "active",
        "app_disabled",
        "system_disabled",
        "operator_disabled",
        "disabled_pending",
        "unknown_state",
        "hub_down",
        "stale",
        "locked_after_load",
        "validation_rejection",
        "ssrf_rejection",
        "could_not_be_resolved",
        "unmapped_error",
        "test_delivered",
        "test_queued",
        "test_dead",
        "test_none",
        "test_hub_409_disabled",
        "test_hub_409_pending",
        "patch_403_operator_disabled",
        "patch_400_other",
        "patch_5xx",
        "send_403_operator_disabled",
        "send_401",
        "list_400",
        "redirect",
    }
)
_PATCH_ERRORS: dict[str, tuple[int, dict[str, Any]]] = {
    "validation_rejection": (400, {"error": "invalid secrets.webhook_url"}),
    "ssrf_rejection": (
        400,
        {"error": "secrets.webhook_url must resolve to public addresses"},
    ),
    "could_not_be_resolved": (
        400,
        {"error": "secrets.webhook_url could not be resolved"},
    ),
    "unmapped_error": (418, {"error": "x", "code": "brand_new_code"}),
    "patch_403_operator_disabled": (
        403,
        {"error": "operator disabled", "code": "operator_disabled"},
    ),
    "patch_400_other": (400, {"error": "something unrelated went wrong"}),
    "patch_5xx": (503, {"error": "registry unavailable"}),
}
_SEND_ERRORS: dict[str, tuple[int, dict[str, Any]]] = {
    "unmapped_error": (418, {"error": "x", "code": "brand_new_code"}),
    "send_403_operator_disabled": (
        403,
        {"error": "operator disabled", "code": "operator_disabled"},
    ),
    "send_401": (401, {"error": "unauthorized"}),
    "test_hub_409_disabled": (409, {"error": "destination disabled"}),
    "test_hub_409_pending": (
        409,
        {"error": "destination pending", "code": "destination_pending"},
    ),
}
_DELIVERIES: dict[str, list[dict[str, Any]]] = {
    "test_delivered": [{"state": "delivered", "last_status_code": 204}],
    "test_queued": [{"state": "pending", "last_status_code": None}],
    "test_dead": [{"state": "dead", "last_status_code": 404, "dead_reason": "404"}],
    "test_none": [],
}


@dataclass
class RecordedRequest:
    method: str
    path: str
    body: Any
    headers: dict[str, str]


@dataclass
class _Destination:
    name: str
    scenario: str = "active"
    options: dict[str, Any] = field(default_factory=dict)
    state: str = "active"
    pending: bool = False
    enabled: bool = True
    disabled_by: str | None = None
    disabled_reason: str | None = None
    filled_by: str | None = "app"
    last_changed_by: str = "app"
    last_changed_at: str = ""
    # Lists to fail after a send (fail_lists_after_send) / lists before the dead flip.
    fail_lists_remaining: int = 0
    flip_lists_remaining: int | None = None
    fail_next_list: bool = False


class HubStub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._arrived = threading.Condition(self._lock)
        self._clock = 0
        self._holds: dict[str, bool] = {op: False for op in HELD_OPS}
        self._events = {op: threading.Event() for op in HELD_OPS}
        self.requests: list[RecordedRequest] = []
        self._destinations: dict[str, _Destination] = {}
        for name in (CONTACT, ACTIVITY, OPS):
            self._destinations[name] = _Destination(name=name)
            self.set_scenario(name, "active")
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._server.daemon_threads = True
        self._server.stub = self  # type: ignore[attr-defined]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    # ---- lifecycle -------------------------------------------------------
    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        for op in HELD_OPS:
            self._events[op].set()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    # ---- scenario control ------------------------------------------------
    def _next_timestamp(self) -> str:
        self._clock += 1
        return _rfc3339(_BASE_TIMESTAMP + self._clock)

    def set_scenario(self, name: str, scenario: str, **options: Any) -> None:
        if scenario not in SCENARIOS:
            raise ValueError(f"unknown stub scenario {scenario!r}")
        with self._lock:
            dest = self._destinations[name]
            dest.scenario = scenario
            dest.options = dict(options)
            dest.state, dest.pending, dest.enabled = "active", False, True
            dest.disabled_by = dest.disabled_reason = None
            dest.last_changed_by = "app"
            dest.last_changed_at = self._next_timestamp()
            dest.fail_lists_remaining = 0
            dest.flip_lists_remaining = None
            dest.fail_next_list = False
            if scenario in _NOT_SET_UP:
                dest.state, dest.pending, dest.enabled = "pending", True, False
            elif scenario in _DISABLED_BY:
                self._disable(dest, _DISABLED_BY[scenario])
            elif scenario == "disabled_pending":
                self._disable(dest, options.get("disabled_by", "app"))
                dest.pending = True
            elif scenario == "unknown_state":
                dest.state = "mystery"

    def _disable(self, dest: _Destination, disabled_by: str | None) -> None:
        dest.state, dest.enabled = "disabled", False
        dest.disabled_by = disabled_by
        dest.disabled_reason = "disabled for test"
        dest.last_changed_by = "operator" if disabled_by == "operator" else "app"

    def make_stale(self, name: str) -> None:
        """Every later list returns a newer change by an operator (until a fill)."""
        with self._lock:
            dest = self._destinations[name]
            dest.last_changed_by = "operator"
            dest.last_changed_at = self._next_timestamp()

    def lock_after_load(self, name: str) -> None:
        """Every later list returns the destination operator-disabled, newer."""
        with self._lock:
            dest = self._destinations[name]
            self._disable(dest, "operator")
            dest.last_changed_at = self._next_timestamp()

    def hold_next(self, op: str) -> None:
        """Block the next request of kind ``op`` until ``release(op)``."""
        with self._lock:
            self._events[op].clear()
            self._holds[op] = True

    def release(self, op: str) -> None:
        self._events[op].set()

    def wait_for_requests(self, count: int, timeout: float = 10.0) -> bool:
        """Wait until at least ``count`` requests have arrived."""
        with self._arrived:
            return self._arrived.wait_for(lambda: len(self.requests) >= count, timeout)

    def recorded(self, method: str | None = None) -> list[RecordedRequest]:
        with self._lock:
            return [
                recorded
                for recorded in self.requests
                if method in (None, recorded.method)
            ]

    # ---- request handling (called from handler threads) ------------------
    def _record(self, request: RecordedRequest) -> None:
        with self._arrived:
            self.requests.append(request)
            self._arrived.notify_all()

    def _maybe_hold(self, op: str) -> None:
        with self._lock:
            held = self._holds[op]
            self._holds[op] = False
        if held:
            self._events[op].wait(HOLD_SAFETY_CAP_SECONDS)

    def _view(self, dest: _Destination) -> dict[str, Any]:
        view: dict[str, Any] = {
            "id": f"dest-{dest.name}",
            "name": dest.name,
            "state": dest.state,
            "pending": dest.pending,
            "kind": "discord_webhook",
            "enabled": dest.enabled,
            "disabled_by": dest.disabled_by,
            "disabled_reason": dest.disabled_reason,
            "filled_by": dest.filled_by,
            "last_changed_by": dest.last_changed_by,
            "last_changed_at": dest.last_changed_at,
        }
        if dest.options.get("bad_last_changed_by"):
            view["last_changed_by"] = "system"
        if dest.options.get("missing_pending"):
            del view["pending"]
        if dest.options.get("missing_last_changed_at"):
            del view["last_changed_at"]
        if not dest.pending:
            view["secrets"] = {"webhook_url": MASKED_WEBHOOK_URL}
        return view

    def handle_list(self) -> tuple[int, dict[str, Any]]:
        self._maybe_hold("list")
        with self._lock:
            dests = list(self._destinations.values())
            if any(dest.scenario == "redirect" for dest in dests):
                return 302, {}
            if any(dest.scenario == "hub_down" for dest in dests):
                return 503, {"error": "hub down"}
            if any(dest.scenario == "list_400" for dest in dests):
                return 400, {"error": "bad list request"}
            for dest in dests:
                if dest.fail_next_list:
                    dest.fail_next_list = False
                    return 503, {"error": "list failed"}
            for dest in dests:
                if dest.fail_lists_remaining > 0:
                    dest.fail_lists_remaining -= 1
                    return 503, {"error": "list failed"}
            for dest in dests:
                if dest.flip_lists_remaining is not None:
                    if dest.flip_lists_remaining <= 0:
                        self._flip_dead(dest)
                    else:
                        dest.flip_lists_remaining -= 1
            return 200, {"destinations": [self._view(dest) for dest in dests]}

    def _flip_dead(self, dest: _Destination) -> None:
        """What the hub worker does after a dead delivery: system-disable."""
        dest.flip_lists_remaining = None
        dest.state, dest.enabled = "disabled", False
        dest.disabled_by = "system"
        dest.disabled_reason = "delivery dead"

    def handle_patch(self, name: str, body: Any) -> tuple[int, dict[str, Any]]:
        self._maybe_hold("patch")
        with self._lock:
            dest = self._destinations.get(name)
            if dest is None:
                return 404, {"error": "destination not found"}
            if dest.scenario == "redirect":
                return 302, {}
            if dest.scenario == "hub_down":
                return 503, {"error": "hub down"}
            if dest.scenario in _PATCH_ERRORS:
                status, payload = _PATCH_ERRORS[dest.scenario]
                if dest.scenario == "patch_403_operator_disabled":
                    self._disable(dest, "operator")
                    dest.last_changed_at = self._next_timestamp()
                    dest.fail_next_list = bool(dest.options.get("fail_next_list"))
                return status, payload
            if dest.state == "disabled" and dest.disabled_by not in ("app", "system"):
                return 403, {
                    "error": "operator disabled",
                    "code": "operator_disabled",
                }
            dest.state, dest.pending, dest.enabled = "active", False, True
            dest.disabled_by = dest.disabled_reason = None
            dest.filled_by = dest.last_changed_by = "app"
            dest.last_changed_at = self._next_timestamp()
            return 200, {"destination": self._view(dest)}

    def handle_send(self, body: Any) -> tuple[int, dict[str, Any]]:
        self._maybe_hold("send")
        name = ""
        if isinstance(body, dict) and isinstance(body.get("to"), dict):
            name = str(body["to"].get("destination", ""))
        with self._lock:
            dest = self._destinations.get(name)
            if dest is None:
                return 404, {"error": "destination not found"}
            if dest.scenario == "redirect":
                return 302, {}
            if dest.scenario == "hub_down":
                return 503, {"error": "hub down"}
            if dest.state == "disabled":
                return 409, {"error": "destination disabled"}
            if dest.pending:
                return 409, {
                    "error": "destination pending",
                    "code": "destination_pending",
                }
            if dest.scenario in _SEND_ERRORS:
                status, payload = _SEND_ERRORS[dest.scenario]
                if dest.scenario == "send_403_operator_disabled":
                    self._disable(dest, "operator")
                    dest.last_changed_at = self._next_timestamp()
            else:
                status = 202
                payload = {
                    "message": {
                        "id": "msg-1",
                        "deliveries": _DELIVERIES.get(dest.scenario, []),
                    },
                    "duplicate": False,
                    "replaced": False,
                }
                if dest.scenario == "test_dead":
                    dest.flip_lists_remaining = int(
                        dest.options.get("flip_delay_lists", 0)
                    )
                    if dest.flip_lists_remaining == 0:
                        self._flip_dead(dest)
            dest.fail_lists_remaining = int(
                dest.options.get("fail_lists_after_send", 0)
            )
            return status, payload


KEY_FILES = {
    "delivery_key": "test-delivery-key-secret",
    "access_client_id": "test-access-id-value",
    "access_client_secret": "test-access-secret-value",
}


class HubEnv:
    """A started stub plus a temp key dir; ``apply`` points an app at them."""

    def __init__(self, key_dir: Path) -> None:
        self.stub = HubStub()
        self.key_dir = key_dir
        self.write_keys()
        self.stub.start()

    def write_keys(self, **overrides: str) -> None:
        for file_name, value in {**KEY_FILES, **overrides}.items():
            (self.key_dir / file_name).write_text(value + "\n", encoding="utf-8")

    def apply(self, app: Flask) -> dict[str, Any]:
        """Configure ``app``; returns the previous values for ``restore``."""
        updates = {
            "NOTIFS_BASE_URL": self.stub.base_url,
            "NOTIFS_KEY_DIR": str(self.key_dir),
            "NOTIFS_ALLOW_HTTP_BASE_URL": True,
            "NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS": None,
        }
        previous = {key: app.config.get(key) for key in updates}
        app.config.update(updates)
        return previous

    @staticmethod
    def restore(app: Flask, previous: dict[str, Any]) -> None:
        app.config.update(previous)

    def stop(self) -> None:
        self.stub.stop()


def _rfc3339(epoch_seconds: int) -> str:
    return datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


class _Handler(BaseHTTPRequestHandler):
    server_version = "HubStub/1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    @property
    def stub(self) -> HubStub:
        return self.server.stub  # type: ignore[attr-defined]

    def _read_body(self) -> Any:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8", errors="replace")

    def _authorized(self) -> bool:
        needed = ("Authorization", "CF-Access-Client-Id", "CF-Access-Client-Secret")
        if not all(self.headers.get(header) for header in needed):
            return False
        return self.headers.get("User-Agent") == "urls4irl-notifs-hub/1"

    def _reply(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "https://example.cloudflareaccess.com/login")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _drop_connection(self) -> None:
        self.close_connection = True
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def _dispatch(self, method: str) -> None:
        parsed = urlparse(self.path)
        body = self._read_body()
        self.stub._record(
            RecordedRequest(method, self.path, body, dict(self.headers.items()))
        )
        if not self._authorized():
            self._reply(401, {"error": "unauthorized"})
            return
        if any(
            dest.scenario == "hub_down" and dest.options.get("close")
            for dest in self.stub._destinations.values()
        ):
            self._drop_connection()
            return
        prefix = f"/v1/apps/{APP_ID}/destinations"
        if method == "GET" and parsed.path == prefix:
            status, payload = self.stub.handle_list()
        elif method == "PATCH" and parsed.path.startswith(prefix + "/"):
            status, payload = self.stub.handle_patch(
                parsed.path[len(prefix) + 1 :], body
            )
        elif method == "POST" and parsed.path == "/v1/messages":
            parse_qs(parsed.query)
            status, payload = self.stub.handle_send(body)
        else:
            status, payload = 404, {"error": "not found"}
        self._reply(status, payload)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")
