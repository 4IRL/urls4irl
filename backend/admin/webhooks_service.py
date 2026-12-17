"""Service layer for the admin webhooks screen.

Turns the hub's raw destination records into one derived view (the single place
the state table lives), and implements the state, replace and test flows with the
error mapping from the plan. The webhook URL is never stored, echoed, audited or
logged here, and no hub error text or code ever reaches a response body: every
message is a curated ``ADMIN_ACTION_STRINGS`` constant.
"""

from __future__ import annotations

from typing import Any, Final, Literal, cast, get_args
from urllib.parse import urlsplit

from sqlalchemy.exc import SQLAlchemyError

from backend import db
from backend.admin import notifs_hub_client as hub_client
from backend.admin import webhooks_badge_cache as badge_cache
from backend.admin.constants import AdminActionErrorCodes
from backend.admin.notifs_hub_client import HubResult
from backend.api_common.responses import FlaskResponse
from backend.app_logger import error_log, warning_log
from backend.extensions import audit
from backend.schemas.errors import build_message_error_response
from backend.schemas.webhooks import (
    WebhookConflictResponse,
    WebhookDestinationView,
    WebhookStateResponse,
    WebhookTestResponse,
)
from backend.utils.strings.admin_portal_strs import (
    ADMIN_ACTION_STRINGS,
    ADMIN_AUDIT_ACTIONS,
)
from backend.utils.strings.json_strs import STD_JSON_RESPONSE as STD_JSON

# Addressable destinations, in render order. ``urls4irl_ops`` is operator-only
# and deliberately absent.
DESTINATION_LABELS: Final[dict[str, str]] = {
    "urls4irl_contact": "Contact form",
    "urls4irl_activity": "Activity",
}

ALLOWED_WEBHOOK_HOSTS: Final[frozenset[str]] = frozenset(
    {"discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com"}
)
_DEFAULT_HTTPS_PORT: Final[int] = 443
NAV_BADGE_TIMEOUT_SECONDS: Final[float] = 2.0

_VALID_LAST_CHANGED_BY: Final[frozenset[str]] = frozenset({"app", "operator"})
_KNOWN_DISABLED_BY: Final[frozenset[str]] = frozenset({"app", "system", "operator"})
_UNLOCKED_DISABLED_BY: Final[frozenset[str]] = frozenset({"app", "system"})
_QUEUED_DELIVERY_STATES: Final[frozenset[str]] = frozenset(
    {"pending", "parked", "scheduled"}
)

TestOutcome = Literal["delivered", "queued", "dead", "none"]
# Every TestOutcome member is a non-failure outcome (failures carry other
# outcome strings from _test), derived so a new member cannot drift.
_TEST_NON_FAILURE_OUTCOMES: Final[frozenset[str]] = frozenset(get_args(TestOutcome))


# ---------------------------------------------------------------------------
# State derivation
# ---------------------------------------------------------------------------


def derive_webhook_view(hub_view: dict[str, Any]) -> WebhookDestinationView:
    """Derive the card view from a hub DestinationView; never reads ``secrets``."""
    raw_name = hub_view.get("name")
    name = raw_name if isinstance(raw_name, str) else ""
    label = DESTINATION_LABELS.get(name, name)

    state = hub_view.get("state")
    pending = hub_view.get("pending")
    last_changed_by = hub_view.get("last_changed_by")
    last_changed_at = hub_view.get("last_changed_at")
    valid_by = (
        last_changed_by
        if isinstance(last_changed_by, str)
        and last_changed_by in _VALID_LAST_CHANGED_BY
        else None
    )
    valid_at = (
        last_changed_at
        if isinstance(last_changed_at, str) and last_changed_at
        else None
    )
    raw_reason = hub_view.get("disabled_reason")
    disabled_reason = raw_reason if isinstance(raw_reason, str) else None

    required_ok = (
        isinstance(state, str)
        and isinstance(pending, bool)
        and valid_by is not None
        and valid_at is not None
    )
    if not required_ok:
        return WebhookDestinationView(
            name=name,
            label=label,
            display_state="unknown",
            pending=pending if isinstance(pending, bool) else False,
            disabled_by=None,
            disabled_reason=disabled_reason,
            locked=True,
            can_replace=False,
            can_test=False,
            last_changed_by=cast(Any, valid_by),
            last_changed_at=valid_at,
        )

    assert isinstance(pending, bool)
    common: dict[str, Any] = {
        "name": name,
        "label": label,
        "pending": pending,
        "disabled_reason": disabled_reason,
        "last_changed_by": valid_by,
        "last_changed_at": valid_at,
    }

    if state == "disabled":
        raw_by = hub_view.get("disabled_by")
        disabled_by = (
            raw_by
            if isinstance(raw_by, str) and raw_by in _KNOWN_DISABLED_BY
            else "unknown"
        )
        locked = disabled_by not in _UNLOCKED_DISABLED_BY
        return WebhookDestinationView(
            display_state="disabled",
            disabled_by=cast(Any, disabled_by),
            locked=locked,
            can_replace=not locked,
            can_test=False,
            **common,
        )
    if pending:
        return WebhookDestinationView(
            display_state="not_set_up",
            disabled_by=None,
            locked=False,
            can_replace=True,
            can_test=False,
            **common,
        )
    if state == "active":
        return WebhookDestinationView(
            display_state="active",
            disabled_by=None,
            locked=False,
            can_replace=True,
            can_test=True,
            **common,
        )
    return WebhookDestinationView(
        display_state="unknown",
        disabled_by=None,
        locked=True,
        can_replace=False,
        can_test=False,
        **common,
    )


def check_webhook_url(url: str) -> bool:
    """True only for https URLs on an exact allowed Discord host."""
    if any(ord(char) <= 32 or ord(char) == 127 for char in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme.lower() != "https":
        return False
    if "@" in parts.netloc or parts.username is not None:
        return False
    if port not in (None, _DEFAULT_HTTPS_PORT):
        return False
    host = parts.hostname
    return host is not None and host.lower() in ALLOWED_WEBHOOK_HOSTS


# ---------------------------------------------------------------------------
# Hub result handling
# ---------------------------------------------------------------------------


def _error_response(
    code: AdminActionErrorCodes, status_code: int, message: str
) -> FlaskResponse:
    return build_message_error_response(
        message=message, error_code=code, status_code=status_code
    )


def _map_hub_failure(
    result: HubResult, op: Literal["list", "fill", "send"]
) -> tuple[AdminActionErrorCodes, int, str]:
    """Map a non-ok hub result to (error code, HTTP status, curated message).

    Only ``fill`` maps 400s and only ``send`` maps 409s; a list failure is
    503 (unreachable or 5xx) or 502.
    """
    codes = AdminActionErrorCodes
    strings = ADMIN_ACTION_STRINGS
    if result.outcome != "http_error":
        return codes.WEBHOOK_HUB_UNAVAILABLE, 503, strings.WEBHOOK_HUB_UNAVAILABLE
    status = result.status or 0
    if status >= 500 or 300 <= status < 400:
        return codes.WEBHOOK_HUB_UNAVAILABLE, 503, strings.WEBHOOK_HUB_UNAVAILABLE
    if op == "list":
        return codes.WEBHOOK_HUB_ERROR, 502, strings.WEBHOOK_HUB_ERROR
    if status == 403 and result.code == "operator_disabled":
        return codes.WEBHOOK_OPERATOR_LOCKED, 403, strings.WEBHOOK_OPERATOR_LOCKED
    if op == "send" and status == 409 and result.code == "destination_pending":
        return codes.WEBHOOK_NOT_SET_UP, 409, strings.WEBHOOK_NOT_SET_UP
    if op == "send" and status == 409 and result.code is None:
        return codes.WEBHOOK_DISABLED, 409, strings.WEBHOOK_DISABLED
    if op == "fill" and status == 400 and result.error_kind == "invalid_url":
        return codes.WEBHOOK_INVALID_URL, 400, strings.WEBHOOK_INVALID_URL
    if op == "fill" and status == 400 and result.error_kind == "ssrf":
        return codes.WEBHOOK_INVALID_URL, 400, strings.WEBHOOK_INVALID_URL_SSRF
    return codes.WEBHOOK_HUB_ERROR, 502, strings.WEBHOOK_HUB_ERROR


def _hub_error_response(
    result: HubResult, op: Literal["list", "fill", "send"]
) -> tuple[FlaskResponse, str]:
    code, status_code, message = _map_hub_failure(result, op)
    return _error_response(code, status_code, message), code.name


def _hub_fault() -> tuple[FlaskResponse, str]:
    code = AdminActionErrorCodes.WEBHOOK_HUB_ERROR
    return (
        _error_response(code, 502, ADMIN_ACTION_STRINGS.WEBHOOK_HUB_ERROR),
        code.name,
    )


def _find_hub_view(result: HubResult, destination: str) -> dict[str, Any] | None:
    """The named destination's raw hub record from an ok list result."""
    body = result.body or {}
    destinations = body.get("destinations")
    if not isinstance(destinations, list):
        return None
    for entry in destinations:
        if isinstance(entry, dict) and entry.get("name") == destination:
            return entry
    return None


def _fetch_view(
    destination: str, *, timeout_seconds: float = hub_client.LIST_TIMEOUT_SECONDS
) -> tuple[WebhookDestinationView | None, tuple[FlaskResponse, str] | None]:
    """List the hub and derive ``destination``'s view, or a mapped error."""
    result = hub_client.list_app_destinations(timeout_seconds=timeout_seconds)
    if result.outcome != "ok":
        return None, _hub_error_response(result, "list")
    hub_view = _find_hub_view(result, destination)
    if hub_view is None:
        return None, _hub_fault()
    return derive_webhook_view(hub_view), None


def load_destination_views(
    *, timeout_seconds: float = hub_client.LIST_TIMEOUT_SECONDS
) -> list[WebhookDestinationView | None] | None:
    """One hub list call, as a view per addressable destination.

    Entries follow ``DESTINATION_LABELS`` order, with ``None`` for a destination
    the hub did not list. The whole result is ``None`` when the hub could not
    be read (any non-ok outcome, or a body without a destinations list).
    """
    result = hub_client.list_app_destinations(timeout_seconds=timeout_seconds)
    if result.outcome != "ok":
        return None
    destinations = (result.body or {}).get("destinations")
    if not isinstance(destinations, list):
        return None
    entries_by_name: dict[Any, dict[str, Any]] = {
        entry.get("name"): entry for entry in destinations if isinstance(entry, dict)
    }
    views: list[WebhookDestinationView | None] = []
    for name in DESTINATION_LABELS:
        hub_view = entries_by_name.get(name)
        views.append(None if hub_view is None else derive_webhook_view(hub_view))
    return views


def placeholder_view(name: str) -> WebhookDestinationView:
    """An ``unknown`` card view for a destination that could not be read."""
    return derive_webhook_view({"name": name})


def lookup_nav_badge_count() -> int | None:
    """The nav badge count from the cache, else a short-timeout hub lookup.

    Never raises: any failure is cached as unknown and gives no badge.
    """
    cached = badge_cache.get_count()
    if cached is not None:
        return cached.count
    try:
        views = load_destination_views(timeout_seconds=NAV_BADGE_TIMEOUT_SECONDS)
        count = None if views is None else badge_cache.count_not_set_up(views)
    except Exception as error:  # noqa: BLE001 - the nav must never break a page
        warning_log(f"admin webhooks: badge lookup failed ({type(error).__name__})")
        count = None
    badge_cache.store(count)
    return count


def _conflict_response(
    code: AdminActionErrorCodes,
    status_code: int,
    message: str,
    view: WebhookDestinationView | None,
) -> FlaskResponse:
    return WebhookConflictResponse(
        status=STD_JSON.FAILURE,
        message=message,
        error_code=int(code),
        destination=view,
    ).to_response(status_code)


def _record_audit(
    *, actor_id: int, action: str, destination: str, outcome: str
) -> None:
    """Audit row with only the destination and outcome; never the URL.

    Runs after the hub call, so a database failure is logged (never the URL) and
    swallowed: the admin still sees the hub result rather than a misleading 500.
    """
    try:
        audit.record(
            actor_id=actor_id,
            action=action,
            metadata={"destination": destination, "outcome": outcome},
        )
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        error_log(
            f"admin webhooks: audit write failed action={action} "
            f"destination={destination} outcome={outcome}"
        )


# ---------------------------------------------------------------------------
# Flows
# ---------------------------------------------------------------------------


def get_webhook_state(*, destination: str) -> FlaskResponse:
    """Return the current derived view of one destination."""
    view, failure = _fetch_view(destination)
    if failure is not None:
        return failure[0]
    assert view is not None
    return WebhookStateResponse(status=STD_JSON.SUCCESS, destination=view).to_response()


def _replace(
    *,
    destination: str,
    webhook_url: str,
    expected_last_changed_at: str,
    overwrite: bool,
) -> tuple[FlaskResponse, str]:
    codes = AdminActionErrorCodes
    strings = ADMIN_ACTION_STRINGS
    if not check_webhook_url(webhook_url):
        return (
            _error_response(
                codes.WEBHOOK_INVALID_URL, 400, strings.WEBHOOK_INVALID_URL
            ),
            codes.WEBHOOK_INVALID_URL.name,
        )

    view, failure = _fetch_view(destination)
    if failure is not None:
        return failure
    assert view is not None
    if view.display_state == "unknown":
        return _hub_fault()
    if not view.can_replace:
        return (
            _conflict_response(
                codes.WEBHOOK_OPERATOR_LOCKED,
                403,
                strings.WEBHOOK_OPERATOR_LOCKED,
                view,
            ),
            codes.WEBHOOK_OPERATOR_LOCKED.name,
        )
    if not overwrite and view.last_changed_at != expected_last_changed_at:
        return (
            _conflict_response(
                codes.WEBHOOK_CHANGED_SINCE_LOAD,
                409,
                strings.WEBHOOK_CHANGED_SINCE_LOAD,
                view,
            ),
            codes.WEBHOOK_CHANGED_SINCE_LOAD.name,
        )

    result = hub_client.fill_destination(destination, webhook_url)
    if result.outcome == "ok":
        patched = (result.body or {}).get("destination")
        if not isinstance(patched, dict):
            return _hub_fault()
        badge_cache.invalidate()
        patched_view = derive_webhook_view(patched)
        if patched_view.display_state == "unknown":
            # The write happened but the hub's reply was malformed: re-list for
            # the real state, keeping the unknown view if that also fails.
            relisted, _ = _fetch_view(destination)
            if relisted is not None:
                patched_view = relisted
        return (
            WebhookStateResponse(
                status=STD_JSON.SUCCESS,
                destination=patched_view,
                message=strings.WEBHOOK_REPLACE_SUCCESS,
            ).to_response(),
            "ok",
        )
    code, status_code, message = _map_hub_failure(result, "fill")
    if code == codes.WEBHOOK_OPERATOR_LOCKED:
        # Fail-soft: one re-list for the fresh view; without it the frontend
        # GETs the state itself.
        fresh, _ = _fetch_view(destination)
        return (
            _conflict_response(code, status_code, message, fresh),
            code.name,
        )
    return _error_response(code, status_code, message), code.name


def replace_webhook(
    *,
    actor_id: int,
    destination: str,
    webhook_url: str,
    expected_last_changed_at: str,
    overwrite: bool,
) -> FlaskResponse:
    """Replace a destination's webhook URL (lock check, then stale check)."""
    response, outcome = _replace(
        destination=destination,
        webhook_url=webhook_url,
        expected_last_changed_at=expected_last_changed_at,
        overwrite=overwrite,
    )
    if outcome != "ok":
        warning_log(
            f"admin webhooks: op=replace destination={destination} outcome={outcome}"
        )
    _record_audit(
        actor_id=actor_id,
        action=ADMIN_AUDIT_ACTIONS.WEBHOOKS_REPLACE,
        destination=destination,
        outcome=outcome,
    )
    return response


def _classify_delivery(body: dict[str, Any] | None) -> tuple[TestOutcome, int | None]:
    message = (body or {}).get("message")
    deliveries = message.get("deliveries") if isinstance(message, dict) else None
    if not isinstance(deliveries, list) or not deliveries:
        return "none", None
    first = deliveries[0]
    if not isinstance(first, dict):
        return "none", None
    state = first.get("state")
    raw_status = first.get("last_status_code")
    http_status = (
        raw_status
        if isinstance(raw_status, int) and not isinstance(raw_status, bool)
        else None
    )
    if state == "delivered":
        return "delivered", http_status
    if isinstance(state, str) and state in _QUEUED_DELIVERY_STATES:
        return "queued", None
    if state == "dead":
        return "dead", http_status
    return "none", None


def _test_message(outcome: TestOutcome, http_status: int | None) -> str:
    strings = ADMIN_ACTION_STRINGS
    if outcome == "delivered":
        if http_status is None:
            return strings.WEBHOOK_TEST_DELIVERED_NO_STATUS
        return strings.WEBHOOK_TEST_DELIVERED.format(status=http_status)
    if outcome == "queued":
        return strings.WEBHOOK_TEST_QUEUED
    if outcome == "dead":
        if http_status is None:
            return strings.WEBHOOK_TEST_DEAD_NO_STATUS
        return strings.WEBHOOK_TEST_DEAD.format(status=http_status)
    return strings.WEBHOOK_TEST_NONE


def _test(*, destination: str) -> tuple[FlaskResponse, str]:
    codes = AdminActionErrorCodes
    strings = ADMIN_ACTION_STRINGS
    view, failure = _fetch_view(destination)
    if failure is not None:
        return failure
    assert view is not None
    if view.display_state == "unknown":
        return _hub_fault()
    if view.locked:
        return (
            _error_response(
                codes.WEBHOOK_OPERATOR_LOCKED, 403, strings.WEBHOOK_OPERATOR_LOCKED
            ),
            codes.WEBHOOK_OPERATOR_LOCKED.name,
        )
    if view.display_state == "disabled":
        return (
            _error_response(codes.WEBHOOK_DISABLED, 409, strings.WEBHOOK_DISABLED),
            codes.WEBHOOK_DISABLED.name,
        )
    if view.display_state == "not_set_up":
        return (
            _error_response(codes.WEBHOOK_NOT_SET_UP, 409, strings.WEBHOOK_NOT_SET_UP),
            codes.WEBHOOK_NOT_SET_UP.name,
        )
    if not view.can_test:
        return _hub_fault()

    result = hub_client.send_test(destination)
    if result.outcome != "ok":
        return _hub_error_response(result, "send")
    outcome, http_status = _classify_delivery(result.body)
    return (
        WebhookTestResponse(
            status=STD_JSON.SUCCESS,
            outcome=outcome,
            http_status=http_status,
            message=_test_message(outcome, http_status),
        ).to_response(),
        outcome,
    )


def send_webhook_test(*, actor_id: int, destination: str) -> FlaskResponse:
    """Send a test message through a destination (active, unlocked only)."""
    response, outcome = _test(destination=destination)
    if outcome not in _TEST_NON_FAILURE_OUTCOMES:
        warning_log(
            f"admin webhooks: op=test destination={destination} outcome={outcome}"
        )
    _record_audit(
        actor_id=actor_id,
        action=ADMIN_AUDIT_ACTIONS.WEBHOOKS_TEST,
        destination=destination,
        outcome=outcome,
    )
    return response
