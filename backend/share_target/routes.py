import time

from flask import Blueprint, Response, redirect, request, session, url_for
from flask_login import current_user

from backend import limiter
from backend.extensions.metrics.writer import record_event
from backend.metrics.events import EventName
from backend.share_target.constants import (
    SHARE_TARGET_KIND_LINK,
    SHARE_TARGET_KIND_NO_LINK,
    SHARE_TARGET_RATE_LIMIT,
    SHARE_TARGET_SESSION_KEY,
)
from backend.share_target.payload import ShareExtraction, extract_share_payload
from backend.utils.all_routes import ROUTES
from backend.utils.strings.config_strs import CONFIG_ENVS

share_target = Blueprint("share_target", __name__)


def _build_stash(extraction: ShareExtraction) -> dict[str, str | int]:
    """The JSON-safe session record for one share (never holds more than the link)."""
    received_at = int(time.time())
    if extraction.outcome == "valid_url" and extraction.url is not None:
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
            "auth_state": "signed_in" if signed_in else "signed_out",
        },
    )

    target = (
        url_for(ROUTES.UTUBS.HOME) if signed_in else url_for(ROUTES.SPLASH.SPLASH_PAGE)
    )
    response = redirect(target)
    response.headers["Cache-Control"] = "no-store"
    response.headers[CONFIG_ENVS.REFERRER_POLICY] = CONFIG_ENVS.NO_REFERRER_POLICY_VALUE
    return response
