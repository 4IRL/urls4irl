"""Admin webhooks JSON routes: read state, replace a URL, send a test message.

Defines routes on the existing ``admin`` blueprint. Registered by importing this
module inside ``create_app()`` before the blueprint is registered. Every route
goes through the app's own hub delivery key; the webhook URL is never returned,
stored or logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from flask import g, render_template
from flask_login import current_user
from pydantic import BaseModel

from backend import db
from backend.admin import webhooks_badge_cache as badge_cache
from backend.admin.constants import AdminActionErrorCodes
from backend.admin.routes import admin
from backend.admin.webhooks_service import (
    DESTINATION_LABELS,
    get_webhook_state,
    load_destination_views,
    placeholder_view,
    replace_webhook,
    send_webhook_test,
)
from backend.api_common.auth_decorators import admin_login_required, admin_required
from backend.api_common.parse_request import api_route, parse_query_args
from backend.api_common.responses import FlaskResponse
from backend.app_logger import warning_log
from backend.extensions import audit
from backend.schemas.errors import ErrorResponse
from backend.schemas.requests.webhooks import (
    WebhookReplaceRequest,
    WebhookStateQuery,
    WebhookTestRequest,
)
from backend.schemas.webhooks import (
    WebhookConflictResponse,
    WebhookDestinationView,
    WebhookStateResponse,
    WebhookTestResponse,
)
from backend.utils.strings.admin_portal_strs import ADMIN_AUDIT_ACTIONS
from backend.utils.strings.openapi_strs import OPEN_API

_GENERIC_INVALID_REQUEST: str = "That request was not valid"
_DISPLAY_TIME_FORMAT: str = "%Y-%m-%d %H:%M:%S UTC"


@dataclass(frozen=True)
class WebhookCardContext:
    """One destination card: its derived view plus the formatted change time."""

    view: WebhookDestinationView
    last_changed_display: str | None


def _format_change_time(raw: str | None) -> str | None:
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime(_DISPLAY_TIME_FORMAT)


def _build_card(view: WebhookDestinationView) -> WebhookCardContext:
    display = (
        _format_change_time(view.last_changed_at)
        if view.last_changed_by is not None
        else None
    )
    return WebhookCardContext(view=view, last_changed_display=display)


_STATE_STATUS_CODES = {
    200: WebhookStateResponse,
    400: ErrorResponse,
    401: ErrorResponse,
    404: ErrorResponse,
    502: ErrorResponse,
    503: ErrorResponse,
}

_REPLACE_STATUS_CODES = {
    200: WebhookStateResponse,
    400: ErrorResponse,
    401: ErrorResponse,
    403: WebhookConflictResponse,
    404: ErrorResponse,
    409: WebhookConflictResponse,
    502: ErrorResponse,
    503: ErrorResponse,
}

_TEST_STATUS_CODES = {
    200: WebhookTestResponse,
    400: ErrorResponse,
    401: ErrorResponse,
    403: ErrorResponse,
    404: ErrorResponse,
    409: ErrorResponse,
    502: ErrorResponse,
    503: ErrorResponse,
}


@admin.route("/admin/webhooks", methods=["GET"])
@admin_login_required
def admin_webhooks() -> FlaskResponse:
    """Server-rendered webhooks page: one card per hub-held destination.

    One hub list call feeds the cards, the nav badge count (via ``g``) and the
    badge cache. A hub that cannot be read renders every card as ``unknown``
    with a page-level banner (HTTP 200), never a guessed state.
    """
    try:
        views = load_destination_views()
    except Exception as error:
        # Fail closed: any unexpected failure is a hub failure (type name only)
        warning_log(f"admin webhooks: page hub read failed ({type(error).__name__})")
        views = None
    count = None if views is None else badge_cache.count_not_set_up(views)
    hub_readable = views is not None and all(view is not None for view in views)
    badge_cache.store(count)
    g.admin_webhooks_badge_count = count

    resolved = views if views is not None else [None] * len(DESTINATION_LABELS)
    cards = [
        _build_card(view if view is not None else placeholder_view(name))
        for name, view in zip(DESTINATION_LABELS, resolved)
    ]
    outcome = (
        "ok" if hub_readable else AdminActionErrorCodes.WEBHOOK_HUB_UNAVAILABLE.name
    )
    audit.record(
        actor_id=current_user.id,
        action=ADMIN_AUDIT_ACTIONS.WEBHOOKS_VIEW,
        metadata={"destination": "all", "outcome": outcome},
    )
    db.session.commit()
    return render_template(
        "admin_portal/webhooks/index.html",
        is_admin_portal=True,
        cards=cards,
        hub_readable=hub_readable,
    )


@admin.route("/admin/webhooks/state", methods=["GET"])
@admin_required
@api_route(
    ajax_required=True,
    query_schema=WebhookStateQuery,
    response_schema=WebhookStateResponse,
    error_code=AdminActionErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.ADMIN],
    description=(
        "Read the derived state of one hub-held webhook destination "
        "(contact or activity). Never returns the webhook URL in any form."
    ),
    status_codes=_STATE_STATUS_CODES,
)
def admin_webhook_state() -> FlaskResponse:
    """Return one destination's derived card view."""
    parsed = parse_query_args(
        WebhookStateQuery,
        message=_GENERIC_INVALID_REQUEST,
        error_code=AdminActionErrorCodes.INVALID_FORM_INPUT,
    )
    if not isinstance(parsed, BaseModel):
        return parsed
    assert isinstance(parsed, WebhookStateQuery)
    return get_webhook_state(destination=parsed.destination)


@admin.route("/admin/webhooks/replace", methods=["POST"])
@admin_required
@api_route(
    ajax_required=True,
    request_schema=WebhookReplaceRequest,
    response_schema=WebhookStateResponse,
    error_message=_GENERIC_INVALID_REQUEST,
    error_code=AdminActionErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.ADMIN],
    description=(
        "Write a Discord webhook URL into the hub for a destination and enable "
        "it. Refused with 403 when an operator disabled it and 409 when it "
        "changed since the page loaded (unless overwrite is set)."
    ),
    status_codes=_REPLACE_STATUS_CODES,
)
def admin_webhook_replace(
    webhook_replace_request: WebhookReplaceRequest,
) -> FlaskResponse:
    """Replace a destination's webhook URL."""
    return replace_webhook(
        actor_id=current_user.id,
        destination=webhook_replace_request.destination,
        webhook_url=webhook_replace_request.webhook_url,
        expected_last_changed_at=webhook_replace_request.expected_last_changed_at,
        overwrite=webhook_replace_request.overwrite,
    )


@admin.route("/admin/webhooks/test", methods=["POST"])
@admin_required
@api_route(
    ajax_required=True,
    request_schema=WebhookTestRequest,
    response_schema=WebhookTestResponse,
    error_message=_GENERIC_INVALID_REQUEST,
    error_code=AdminActionErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.ADMIN],
    description=(
        "Send a test message through an active destination and report whether "
        "it was delivered, queued, dead or not reported."
    ),
    status_codes=_TEST_STATUS_CODES,
)
def admin_webhook_test(webhook_test_request: WebhookTestRequest) -> FlaskResponse:
    """Send a test message to a destination."""
    return send_webhook_test(
        actor_id=current_user.id,
        destination=webhook_test_request.destination,
    )
