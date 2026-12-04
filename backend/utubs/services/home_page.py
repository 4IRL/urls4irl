from typing import Any

from flask import abort, current_app, render_template, request
from flask_login import current_user
from sqlalchemy.exc import DataError

from backend.app_logger import warning_log
from backend.models.utub_members import Utub_Members
from backend.models.utubs import Utubs
from backend.schemas.users import UtubSummaryListSchema
from backend.share_target.services import pop_pending_share
from backend.splash.services.change_email import EMAIL_CHANGE_STATUS_QUERY_PARAM
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.model_strs import MODELS
from backend.utils.strings.trash_strs import VIEW_QUERY_PARAM
from backend.utils.strings.utub_strs import (
    MOBILE_PANEL_QUERY_PARAM,
    UTUB_ID_QUERY_PARAM,
)
from backend.utubs.services.trash_predicates import (
    count_trash_rows_for_user,
    load_summary_memberships_and_counts,
)

# The only query params the /home route recognizes: the UTub to preselect, the
# mobile panel to restore (mobile back/forward panel feature), and the
# change-email confirm-outcome code forwarded here by splash_page() for an
# already-logged-in browser (DD-9). Any other param — or a repeated recognized
# one — is rejected as malformed. Without EMAIL_CHANGE_STATUS_QUERY_PARAM here,
# validate_home_query_params() would abort(404) the very redirect meant to carry
# the banner.
RECOGNIZED_HOME_QUERY_PARAMS = frozenset(
    {
        UTUB_ID_QUERY_PARAM,
        MOBILE_PANEL_QUERY_PARAM,
        EMAIL_CHANGE_STATUS_QUERY_PARAM,
        VIEW_QUERY_PARAM,
    }
)


def render_home_page(
    email_change_banner: dict[str, str] | None = None,
    preferences_context: dict[str, Any] | None = None,
    consume_share: bool = False,
) -> str:
    """Render /home. Only the bare /home passes ``consume_share=True`` (fail closed)."""
    pending_share = pop_pending_share() if consume_share else None
    share_payload = (
        {"url": pending_share.url, "title": pending_share.title}
        if pending_share is not None and pending_share.kind == "link"
        else None
    )
    share_notice = pending_share is not None and pending_share.kind == "no_link"

    rows = load_summary_memberships_and_counts(current_user.id)
    summary = UtubSummaryListSchema.from_user(
        memberships=rows.memberships,
        counts=rows.counts,
        preferences=rows.preferences,
        trash_count=count_trash_rows_for_user(user_id=current_user.id),
    ).model_dump(by_alias=True)

    return render_template(
        "pages/home.html",
        utubs_for_this_user=summary[MODELS.UTUBS],
        trash_count=summary[MODELS.TRASH_COUNT],
        is_prod_or_testing=current_app.config.get(CONFIG_ENVS.TESTING_OR_PROD, True),
        email_change_banner=email_change_banner,
        preferences_context=preferences_context,
        share_payload=share_payload,
        share_notice=share_notice,
    )


def validate_home_query_params() -> bool:
    """
    Validates the /home query params. Only ``UTubID`` and the mobile panel
    param are recognized, each allowed at most once. A repeated recognized
    param or any unrecognized param is rejected.

    Returns:
        (bool): True if every present query param is a recognized, non-repeated
            key; False otherwise.
    """
    query_param_keys = [key for key, _ in request.args.items(multi=True)]

    if len(query_param_keys) != len(set(query_param_keys)):
        warning_log(f"User={current_user.id} | Too many query parameters")
        return False

    unrecognized_keys = [
        key for key in query_param_keys if key not in RECOGNIZED_HOME_QUERY_PARAMS
    ]
    if unrecognized_keys:
        warning_log(
            f"User={current_user.id} | "
            f"Unrecognized query parameter(s): {unrecognized_keys}"
        )
        return False

    return True


def validate_user_is_member_of_utub_on_home_page_with_query_param(utub_id: str) -> bool:
    """
    Given a string query param representing a UTub ID, verify the current user
    in this request is a member of that UTub. A nonexistent UTub 404s.

    Args:
        utub_id (str): The ID of the UTub to verify membership for the current user

    Returns:
        (bool): True if current user is member of the live UTub with ID of the given
            query param; False (redirect home) if that UTub is trashed or the user is
            not a member
    """
    try:
        utub: Utubs = Utubs.query.get_or_404(int(utub_id))

        if utub.is_trashed:
            warning_log(f"User={current_user.id} requested trashed UTub.id={utub_id}")
            return False

        if Utub_Members.query.get((int(utub_id), current_user.id)) is None:
            warning_log(f"User={current_user.id} not a member of UTub.id={utub_id}")
            return False

        return True

    except ValueError, DataError:
        # Handle invalid UTubID passed as query parameter
        warning_log(f"Invalid UTub.id={utub_id} for User={current_user.id}")
        abort(404)
