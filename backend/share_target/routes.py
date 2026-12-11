import time
from typing import Any
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    Response,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user

from backend import limiter
from backend.extensions.metrics.writer import record_event
from backend.metrics.events import EventName
from backend.share_target.constants import (
    SHARE_TARGET_AUTH_STATE_SIGNED_IN,
    SHARE_TARGET_AUTH_STATE_SIGNED_OUT,
    SHARE_TARGET_KIND_LINK,
    SHARE_TARGET_KIND_NO_LINK,
    SHARE_TARGET_OUTCOME_VALID_URL,
    SHARE_TARGET_RATE_LIMIT,
    SHARE_TARGET_SESSION_KEY,
)
from backend.share_target.payload import ShareExtraction, extract_share_payload
from backend.share_target.services import (
    PendingShare,
    build_share_utub_summaries,
    clear_pending_share,
    peek_pending_share,
)
from backend.utils.all_routes import ROUTES
from backend.utils.constants import URL_CONSTANTS, provide_config_for_constants
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.email_validation_strs import EMAILS
from backend.utils.strings.model_strs import MODELS

share_target = Blueprint("share_target", __name__)


@share_target.context_processor
def provide_constants() -> dict:
    return provide_config_for_constants()


def _splash_with_share_next() -> str:
    """Splash URL carrying the share-add next (built here, never from the request)."""
    return url_for(
        ROUTES.SPLASH.SPLASH_PAGE, next=url_for(ROUTES.SHARE_TARGET.SHARE_ADD)
    )


def _title_prefill(pending: PendingShare) -> str:
    """Shared title (else the link's hostname), cut to the URL title max length."""
    title = pending.title.strip() or urlsplit(pending.url).hostname or ""
    return title[: URL_CONSTANTS.MAX_URL_TITLE_LENGTH]


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers[CONFIG_ENVS.REFERRER_POLICY] = CONFIG_ENVS.NO_REFERRER_POLICY_VALUE
    return response


def _build_stash(extraction: ShareExtraction) -> dict[str, str | int]:
    """The JSON-safe session record for one share (never holds more than the link)."""
    received_at = int(time.time())
    if (
        extraction.outcome == SHARE_TARGET_OUTCOME_VALID_URL
        and extraction.url is not None
    ):
        return {
            "kind": SHARE_TARGET_KIND_LINK,
            "url": extraction.url,
            "title": extraction.title,
            "received_at": received_at,
        }
    return {"kind": SHARE_TARGET_KIND_NO_LINK, "received_at": received_at}


@share_target.route("/share", methods=["GET"])
@limiter.limit(SHARE_TARGET_RATE_LIMIT)
def share() -> Response:
    """Android share-sheet landing: stash the shared link in the session and redirect.

    Never writes UTub data and never 404s on any param combination. The link rides in
    the server session (not the redirect URL) because ``/home`` rejects unknown query
    params. Metrics record only the closed ``outcome`` and ``auth_state`` values.
    """
    extraction = extract_share_payload(
        url_param=request.args.get("url"),
        text_param=request.args.get("text"),
        title_param=request.args.get("title"),
    )
    session[SHARE_TARGET_SESSION_KEY] = _build_stash(extraction)

    signed_in = bool(current_user.is_authenticated)
    record_event(
        EventName.SHARE_TARGET_RECEIVED,
        dimensions={
            "outcome": extraction.outcome,
            "auth_state": (
                SHARE_TARGET_AUTH_STATE_SIGNED_IN
                if signed_in
                else SHARE_TARGET_AUTH_STATE_SIGNED_OUT
            ),
        },
    )

    target = (
        url_for(ROUTES.SHARE_TARGET.SHARE_ADD)
        if signed_in
        else _splash_with_share_next()
    )
    return _no_store(redirect(target))


@share_target.route("/share/add", methods=["GET"])
@limiter.limit(SHARE_TARGET_RATE_LIMIT)
def share_add() -> Response:
    """Render the share screen by peeking the stash (never consumes, writes or emits)."""
    if not current_user.is_authenticated:
        return _no_store(redirect(_splash_with_share_next()))

    is_email_validated = session.get(EMAILS.EMAIL_VALIDATED_SESS_KEY)
    if is_email_validated is None:
        session[EMAILS.EMAIL_VALIDATED_SESS_KEY] = current_user.email_validated
        is_email_validated = session[EMAILS.EMAIL_VALIDATED_SESS_KEY]
    if not is_email_validated:
        return _no_store(redirect(url_for(ROUTES.SPLASH.SPLASH_PAGE)))

    pending = peek_pending_share()
    link_pending = pending is not None and pending.kind == SHARE_TARGET_KIND_LINK
    context: dict[str, Any] = {
        "is_share_page": True,
        "share_state": (
            SHARE_TARGET_KIND_LINK if link_pending else SHARE_TARGET_KIND_NO_LINK
        ),
        "signed_out_login_url": _splash_with_share_next(),
        "share_utubs": [],
        "share_all_locked": False,
        "share_link_url": "",
        "share_title_prefill": "",
    }
    if pending is not None and link_pending:
        utubs = build_share_utub_summaries()
        context["share_utubs"] = utubs
        context["share_all_locked"] = bool(utubs) and all(
            utub[MODELS.IS_LOCKED] for utub in utubs
        )
        context["share_link_url"] = pending.url
        context["share_title_prefill"] = _title_prefill(pending)
    return _no_store(make_response(render_template("pages/share.html", **context)))


@share_target.route("/share/done", methods=["POST"])
@limiter.limit(SHARE_TARGET_RATE_LIMIT)
def clear_share() -> Response:
    """Idempotently drop the caller's own pending share (204 with or without one)."""
    clear_pending_share()
    return _no_store(Response(status=204))
