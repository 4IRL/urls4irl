from urllib.parse import parse_qs, urlencode, urlparse

from flask import request, url_for
from flask_login import current_user, login_user
from werkzeug.security import check_password_hash, generate_password_hash

from backend.api_common.responses import APIResponse, FlaskResponse
from backend.app_logger import safe_add_log, warning_log
from backend.extensions.metrics.writer import record_event
from backend.invite_links.next_target import (
    invite_next_redirect_path,
    parse_invite_next,
)
from backend.metrics.events import EventName
from backend.models.users import Users
from backend.models.utub_members import Utub_Members
from backend.schemas.errors import (
    LoginEmailNotValidatedErrorResponse,
    build_message_error_response,
)
from backend.schemas.users import LoginRedirectResponseSchema
from backend.share_target.next_target import is_share_add_next, share_add_path
from backend.splash.constants import (
    LOGIN_FAILURE_REASON_BAD_PASSWORD,
    LOGIN_FAILURE_REASON_EMAIL_UNVERIFIED,
    LOGIN_FAILURE_REASON_OAUTH_ONLY,
    LOGIN_FAILURE_REASON_SUSPENDED,
    LOGIN_FAILURE_REASON_UNKNOWN_USER,
    LoginErrorCodes,
)
from backend.utils.all_routes import ROUTES
from backend.utils.strings.json_strs import STD_JSON_RESPONSE as STD_JSON
from backend.utils.strings.user_strs import USER_FAILURE
from backend.utils.strings.utub_strs import UTUB_ID_QUERY_PARAM

DUMMY_HASH = generate_password_hash("__dummy__")


def login_user_to_u4i(username: str, password: str) -> FlaskResponse:
    user: Users | None = Users.query.filter(Users.username == username).first()

    if not user:
        warning_log("User not found on login")
        record_event(
            EventName.LOGIN_FAILURE,
            dimensions={"reason": LOGIN_FAILURE_REASON_UNKNOWN_USER},
        )
        # Spend the same bcrypt time a real password check costs so the no-user
        # path is indistinguishable from a wrong-password attempt by wall-clock
        # latency as well as by bytes. The result is intentionally discarded —
        # only the elapsed time matters.
        check_password_hash(DUMMY_HASH, password)
        return build_message_error_response(
            message=USER_FAILURE.INVALID_CREDENTIALS,
            error_code=LoginErrorCodes.INVALID_FORM_INPUT,
            status_code=400,
        )

    if user.password is None:
        warning_log("OAuth-only user attempted password login")
        record_event(
            EventName.LOGIN_FAILURE,
            dimensions={"reason": LOGIN_FAILURE_REASON_OAUTH_ONLY},
        )
        # Return a response byte-identical to a genuine wrong-password attempt so
        # an attacker cannot fingerprint password-less (OAuth-only) accounts.
        # Only the internal metrics reason distinguishes this case. Spend the
        # same bcrypt time the wrong-password branch does so the two branches are
        # indistinguishable by wall-clock latency as well as bytes. The result is
        # intentionally discarded — only the elapsed time matters.
        check_password_hash(DUMMY_HASH, password)
        return build_message_error_response(
            message=USER_FAILURE.INVALID_CREDENTIALS,
            error_code=LoginErrorCodes.INVALID_FORM_INPUT,
            status_code=400,
        )

    if not user.is_password_correct(password):
        warning_log("User entered wrong password on login")
        record_event(
            EventName.LOGIN_FAILURE,
            dimensions={"reason": LOGIN_FAILURE_REASON_BAD_PASSWORD},
        )
        return build_message_error_response(
            message=USER_FAILURE.INVALID_CREDENTIALS,
            error_code=LoginErrorCodes.INVALID_FORM_INPUT,
            status_code=400,
        )

    if user.is_suspended:
        # Blocked BEFORE login_user(): a suspended user never reaches an
        # authenticated session. Only a correct password reaches this branch,
        # so suspension status is never leaked to a guessing attacker.
        warning_log(f"Suspended User={user.id} attempted login")
        record_event(
            EventName.LOGIN_FAILURE,
            dimensions={"reason": LOGIN_FAILURE_REASON_SUSPENDED},
        )
        return build_message_error_response(
            message=USER_FAILURE.ACCOUNT_SUSPENDED,
            error_code=LoginErrorCodes.ACCOUNT_SUSPENDED,
            status_code=403,
        )

    if not user.email_validated:
        # No session for an unconfirmed account: the resend token is the only
        # credential the browser receives.
        warning_log(f"User={user.id} not email validated")
        record_event(
            EventName.LOGIN_FAILURE,
            dimensions={"reason": LOGIN_FAILURE_REASON_EMAIL_UNVERIFIED},
        )
        return LoginEmailNotValidatedErrorResponse(
            status=STD_JSON.FAILURE,
            message=USER_FAILURE.ACCOUNT_CREATED_EMAIL_NOT_VALIDATED,
            error_code=LoginErrorCodes.ACCOUNT_NOT_EMAIL_VALIDATED,
            resend_token=user.get_resend_validation_token(),
        ).to_response(401)

    login_user(user)  # Can add Remember Me functionality here
    safe_add_log(f"Logging User.id={user.id} in")

    # next query param takes user to the page they wanted to originally before being logged in
    # A repeated `next` is ambiguous (to_dict() would collapse it), so fail closed.
    next_page = (
        verify_and_provide_next_page(request.args.to_dict())
        if len(request.args.getlist("next")) <= 1
        else ""
    )
    redirect_url = next_page if next_page else url_for(ROUTES.UTUBS.HOME)

    record_event(EventName.LOGIN_SUCCESS, dimensions={"method": "password"})

    return APIResponse(
        status_code=200,
        data=LoginRedirectResponseSchema(redirect_url=redirect_url),
    ).to_response()


def verify_and_provide_next_page(request_args: dict[str, str]) -> str:
    """Validate the post-login `next` and return a safe redirect path.

    Accepted shapes (the args must be exactly one `next` param):
    - `/invite/<token>` or `/invite/<token>/register`: returns the bare
      `/invite/<token>`; no lookup is done, so liveness is never revealed.
    - exactly `/share/add` (the share screen; stateless, returned rebuilt).
    - `/home?UTubID=<id>` for a UTub the current user belongs to.

    Anything else fails closed and returns `""`.
    """
    url = ""
    if _has_invalid_next_query_param(request_args):
        return url

    invite_target = parse_invite_next(request_args["next"])
    if invite_target is not None:
        safe_add_log("Routing user to invite page")
        return invite_next_redirect_path(invite_target)

    # Stateless exact match: no stash or membership lookup, never echoes the input.
    if is_share_add_next(request_args["next"]):
        safe_add_log("Routing user to the share screen")
        return share_add_path()

    rel_url = urlparse(request_args.get("next"))
    if rel_url.path != url_for(ROUTES.UTUBS.HOME):
        return url

    query_params = parse_qs(str(rel_url.query))
    if len(query_params) != 1 or UTUB_ID_QUERY_PARAM not in query_params:
        return url

    utub_id_vals = query_params.get(UTUB_ID_QUERY_PARAM, None)
    if not utub_id_vals or len(utub_id_vals) != 1:
        return url

    utub_id = utub_id_vals[0]

    if not utub_id.isdigit() or int(utub_id) <= 0:
        return url

    membership: Utub_Members | None = Utub_Members.query.get(
        (int(utub_id), current_user.id)
    )
    if membership is None or membership.to_utub.is_trashed:
        return url

    url = (
        f"{url_for(ROUTES.UTUBS.HOME)}?{urlencode({UTUB_ID_QUERY_PARAM: int(utub_id)})}"
    )
    safe_add_log(f"Routing user to UTub.id={utub_id}")
    return url


def _has_invalid_next_query_param(request_args: dict[str, str]) -> bool:
    return (
        len(request_args) != 1
        or "next" not in request_args
        or not isinstance(request_args.get("next"), str)
    )
