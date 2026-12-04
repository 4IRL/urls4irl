from flask import (
    Blueprint,
    abort,
    redirect,
    request,
    url_for,
)
from flask_login import current_user
from werkzeug.wrappers import Response as WerkzeugResponse

from backend.api_common.auth_decorators import (
    email_validation_required,
    utub_manager_required,
    utub_membership_required,
    utub_owner_required,
)
from backend.api_common.parse_request import api_route
from backend.api_common.responses import FlaskResponse
from backend.models.utubs import Utubs
from backend.schemas.errors import ErrorResponse
from backend.schemas.requests.trash import EmptyTrashRequest
from backend.schemas.requests.utubs import (
    CreateUTubRequest,
    UpdateMemberSettingsRequest,
    UpdateUTubDescriptionRequest,
    UpdateUTubNameRequest,
    UpdateUTubPinRequest,
    UpdateUTubSettingsRequest,
)
from backend.schemas.trash import (
    TrashEmptiedResponseSchema,
    TrashListResponseSchema,
    UtubPurgedResponseSchema,
    UtubRestoredResponseSchema,
)
from backend.schemas.users import UtubSummaryListSchema
from backend.schemas.utubs import (
    MemberSettingsUpdatedResponseSchema,
    UtubCreatedResponseSchema,
    UtubDeletedResponseSchema,
    UtubDescUpdatedResponseSchema,
    UtubDetailSchema,
    UtubNameUpdatedResponseSchema,
    UtubPinUpdatedResponseSchema,
    UtubSettingsUpdatedResponseSchema,
)
from backend.splash.services.change_email import (
    EMAIL_CHANGE_STATUS_QUERY_PARAM,
    build_email_change_banner,
)
from backend.users.services.preferences_service import (
    build_display_preferences_context,
)
from backend.utils.all_routes import ROUTES
from backend.utils.constants import provide_config_for_constants
from backend.utils.strings.openapi_strs import OPEN_API
from backend.utils.strings.trash_strs import TRASH_FAILURE
from backend.utils.strings.utub_strs import UTUB_FAILURE, UTUB_ID_QUERY_PARAM
from backend.utubs.constants import UTubErrorCodes
from backend.utubs.services.create_utubs import create_new_utub
from backend.utubs.services.delete_utubs import delete_utub_for_user
from backend.utubs.services.empty_trash import empty_trash_for_user
from backend.utubs.services.home_page import (
    render_home_page,
    validate_home_query_params,
    validate_user_is_member_of_utub_on_home_page_with_query_param,
)
from backend.utubs.services.read_trash import get_trash_for_user
from backend.utubs.services.read_utubs import (
    get_all_utubs_of_user,
    get_single_utub_for_user,
    refresh_single_utub_for_user,
)
from backend.utubs.services.trash_utubs import (
    purge_trashed_utub,
    restore_trashed_utub,
)
from backend.utubs.services.update_member_settings import (
    update_member_settings_if_changed,
)
from backend.utubs.services.update_utub_pin import update_utub_pin_if_changed
from backend.utubs.services.update_utub_settings import update_utub_settings_if_changed
from backend.utubs.services.update_utubs import (
    update_utub_desc_if_new,
    update_utub_name_if_new,
)

utubs = Blueprint("utubs", __name__)


@utubs.context_processor
def provide_constants():
    return provide_config_for_constants()


@utubs.route("/home", methods=["GET"])
@email_validation_required
def home() -> str | WerkzeugResponse:
    """
    Home page for logged in user. Loads and displays all UTubs, and contained URLs.
    If the query param UTubID is included, the user may be trying to directly access
    a single UTub.

    If the user is not a member of this UTub, or this UTub does not exist, we reroute
    them to their home page, instead of denying them access.

    Selection and loading of the selected UTub via query param is handled on the client.

    URL_VALIDATION
    Args:
        /home : With no args, this returns all UTubIDs for the given user
        /home?UTubID=1 : Returns same as `/home` - UTub selection is handled on the client

    Returns:
        - All UTubIDs and names
    """
    # DD-9: this view is @email_validation_required-gated, so the viewer is
    # always authenticated + validated here — the login-clause-free success copy
    # is always correct (authenticated=True). Absent/unrecognized code → None.
    email_change_banner = build_email_change_banner(
        request.args.get(EMAIL_CHANGE_STATUS_QUERY_PARAM, ""), authenticated=True
    )
    preferences_context = build_display_preferences_context()

    if not request.args:
        return render_home_page(
            email_change_banner=email_change_banner,
            preferences_context=preferences_context,
            consume_share=True,
        )

    if not validate_home_query_params():
        abort(404)

    utub_id = request.args.get(UTUB_ID_QUERY_PARAM)

    if utub_id is None:
        # Panel-only request (no UTubID) — e.g. a stale/hand-edited or
        # graceful-degradation mobile URL such as `/home?panel=urls`. Render the
        # home page; the client resolves the no-UTub state per the mobile
        # panel-persistence feature rather than the server erroring.
        return render_home_page(
            email_change_banner=email_change_banner,
            preferences_context=preferences_context,
        )

    valid_member = validate_user_is_member_of_utub_on_home_page_with_query_param(
        utub_id
    )

    if not valid_member:
        return redirect(url_for(ROUTES.UTUBS.HOME))

    return render_home_page(
        email_change_banner=email_change_banner,
        preferences_context=preferences_context,
    )


@utubs.route("/utubs", methods=["POST"])
@email_validation_required
@api_route(
    request_schema=CreateUTubRequest,
    response_schema=UtubCreatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MAKE_UTUB,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Create a new UTub",
    status_codes={200: UtubCreatedResponseSchema, 400: ErrorResponse},
)
def create_utub(create_utub_request: CreateUTubRequest) -> FlaskResponse:
    return create_new_utub(
        create_utub_request.utubName, create_utub_request.utubDescription
    )


@utubs.route("/utubs/<int:utub_id>", methods=["GET"])
@utub_membership_required
@api_route(
    response_schema=UtubDetailSchema,
    tags=[OPEN_API.UTUBS],
    description="Retrieve data for a single UTub",
    status_codes={200: UtubDetailSchema, 404: ErrorResponse},
)
def get_single_utub(utub_id: int, current_utub: Utubs) -> FlaskResponse:
    """
    Retrieves data for a single UTub, and returns it in a serialized format
    """
    return get_single_utub_for_user(current_utub)


@utubs.route("/utubs/<int:utub_id>/refresh", methods=["GET"])
@utub_membership_required
@api_route(
    response_schema=UtubDetailSchema,
    tags=[OPEN_API.UTUBS],
    description="Refresh data for a single UTub without recording an open",
    status_codes={200: UtubDetailSchema, 404: ErrorResponse},
)
def refresh_single_utub(utub_id: int, current_utub: Utubs) -> FlaskResponse:
    """
    Returns the same payload as `get_single_utub` without recording an open
    """
    return refresh_single_utub_for_user(current_utub)


@utubs.route("/utubs", methods=["GET"])
@email_validation_required
@api_route(
    response_schema=UtubSummaryListSchema,
    tags=[OPEN_API.UTUBS],
    description="Retrieve a summary of all UTubs for the current user",
    status_codes={200: UtubSummaryListSchema},
)
def get_utubs() -> FlaskResponse:
    """
    User wants a summary of their UTubs in JSON format.
    """
    return get_all_utubs_of_user()


@utubs.route("/utubs/trash", methods=["GET"])
@email_validation_required
@api_route(
    response_schema=TrashListResponseSchema,
    tags=[OPEN_API.UTUBS],
    description="List the trashed URLs and UTubs the current user can restore or delete",
    status_codes={200: TrashListResponseSchema},
)
def get_trash() -> FlaskResponse:
    """
    User wants the contents of their Trash: URLs they may act on and UTubs they created.
    """
    return get_trash_for_user(current_user_id=current_user.id)


@utubs.route("/utubs/trash/empty", methods=["POST"])
@email_validation_required
@api_route(
    request_schema=EmptyTrashRequest,
    response_schema=TrashEmptiedResponseSchema,
    error_message=TRASH_FAILURE.UNABLE_TO_EMPTY_TRASH,
    error_code=UTubErrorCodes.UNABLE_TO_EMPTY_TRASH_ERROR,
    tags=[OPEN_API.UTUBS],
    description=(
        "Permanently delete everything in one Trash tab that was listed by listedAt "
        "(items in locked UTubs are skipped and counted)"
    ),
    status_codes={200: TrashEmptiedResponseSchema, 400: ErrorResponse},
)
def empty_trash(empty_trash_request: EmptyTrashRequest) -> FlaskResponse:
    """
    User empties one Trash tab. Only items that entered Trash by the list's listedAt are deleted.
    """
    return empty_trash_for_user(
        scope=empty_trash_request.scope,
        listed_at=empty_trash_request.listedAt,
        current_user_id=current_user.id,
    )


@utubs.route("/utubs/<int:utub_id>/restore", methods=["POST"])
@email_validation_required
@api_route(
    response_schema=UtubRestoredResponseSchema,
    tags=[OPEN_API.UTUBS],
    description="Restore a trashed UTub (creator only; refused while the UTub is locked)",
    status_codes={
        200: UtubRestoredResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def restore_utub(utub_id: int) -> FlaskResponse:
    """
    The creator of a trashed UTub restores it to their live UTubs.
    """
    return restore_trashed_utub(utub_id=utub_id, current_user_id=current_user.id)


@utubs.route("/utubs/<int:utub_id>/purge", methods=["DELETE"])
@email_validation_required
@api_route(
    response_schema=UtubPurgedResponseSchema,
    tags=[OPEN_API.UTUBS],
    description="Permanently delete a trashed UTub (creator only; refused while the UTub is locked)",
    status_codes={
        200: UtubPurgedResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def purge_utub(utub_id: int) -> FlaskResponse:
    """
    The creator of a trashed UTub deletes it forever, along with its members, tags and URLs.
    """
    return purge_trashed_utub(utub_id=utub_id, current_user_id=current_user.id)


@utubs.route("/utubs/<int:utub_id>/name", methods=["PATCH"])
@utub_manager_required
@api_route(
    request_schema=UpdateUTubNameRequest,
    response_schema=UtubNameUpdatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MODIFY_UTUB_NAME,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Update a UTub name",
    status_codes={
        200: UtubNameUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def update_utub_name(
    utub_id: int, current_utub: Utubs, update_utub_name_request: UpdateUTubNameRequest
) -> FlaskResponse:
    """
    Creator wants to update their UTub name.
    Name limit is 30 characters.

    Args:
        utub_id (int): The ID of the UTub that will have its name updated
    """
    return update_utub_name_if_new(current_utub, update_utub_name_request.utubName)


@utubs.route("/utubs/<int:utub_id>/description", methods=["PATCH"])
@utub_manager_required
@api_route(
    request_schema=UpdateUTubDescriptionRequest,
    response_schema=UtubDescUpdatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MODIFY_UTUB_DESC,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Update a UTub description",
    status_codes={
        200: UtubDescUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def update_utub_desc(
    utub_id: int,
    current_utub: Utubs,
    update_utub_description_request: UpdateUTubDescriptionRequest,
) -> FlaskResponse:
    """
    Creator wants to update their UTub description.
    Description limit is 500 characters.

    Args:
        utub_id (int): The ID of the UTub that will have its description updated
    """
    return update_utub_desc_if_new(
        current_utub, update_utub_description_request.utubDescription
    )


@utubs.route("/utubs/<int:utub_id>/settings", methods=["PATCH"])
@utub_manager_required
@api_route(
    request_schema=UpdateUTubSettingsRequest,
    response_schema=UtubSettingsUpdatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MODIFY_UTUB_SETTINGS,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Partially update a UTub's per-panel settings. The members keys are owner-only. Tightening who can create invite links revokes a live link whose creator is no longer allowed, and turning off co-owner previews ends a preview that is on; the response carries two always-present booleans, inviteLinkRevoked and invitePreviewEnded. Metrics: API_HIT, plus INVITE_LINK_REVOKED (reason setting_change) when a link is revoked.",
    status_codes={
        200: UtubSettingsUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def update_utub_settings(
    utub_id: int,
    current_utub: Utubs,
    update_utub_settings_request: UpdateUTubSettingsRequest,
) -> FlaskResponse:
    """
    Creator or co-owner wants to update the per-panel settings of their UTub.
    Only the sections present in the request are merged. A patch touching the
    owner-only members keys requires the UTub owner.

    Args:
        utub_id (int): The ID of the UTub that will have its settings updated
    """
    patch = {
        section: getattr(update_utub_settings_request, section)
        for section in update_utub_settings_request.model_fields_set
    }
    return update_utub_settings_if_changed(current_utub, patch)


@utubs.route("/utubs/<int:utub_id>/member-settings", methods=["PATCH"])
@utub_membership_required
@api_route(
    request_schema=UpdateMemberSettingsRequest,
    response_schema=MemberSettingsUpdatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MODIFY_UTUB_SETTINGS,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Partially update the caller's own per-UTub view settings. Not gated by the UTub lock or the caller's role. Metrics: API_HIT only (no DOMAIN event).",
    status_codes={
        200: MemberSettingsUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def update_member_settings(
    utub_id: int,
    current_utub: Utubs,
    update_member_settings_request: UpdateMemberSettingsRequest,
) -> FlaskResponse:
    """
    Any member of the UTub wants to update their own private view settings.
    Only the sections present in the request are merged, and only the caller's
    own membership row is ever written.

    Args:
        utub_id (int): The ID of the UTub whose member settings are updated
    """
    patch = {
        section: getattr(update_member_settings_request, section)
        for section in update_member_settings_request.model_fields_set
    }
    return update_member_settings_if_changed(current_utub, patch)


@utubs.route("/utubs/<int:utub_id>/pin", methods=["PATCH"])
@utub_membership_required
@api_route(
    request_schema=UpdateUTubPinRequest,
    response_schema=UtubPinUpdatedResponseSchema,
    error_message=UTUB_FAILURE.UNABLE_TO_MODIFY_UTUB_SETTINGS,
    error_code=UTubErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.UTUBS],
    description="Pin or unpin a UTub for the caller (idempotent). At most 5 live pins per user; a sixth returns 409. Not gated by the UTub lock. Metrics: API_HIT only (no DOMAIN event).",
    status_codes={
        200: UtubPinUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def update_utub_pin(
    utub_id: int,
    current_utub: Utubs,
    update_utub_pin_request: UpdateUTubPinRequest,
) -> FlaskResponse:
    """
    Any member of the UTub pins or unpins it for themselves. Only the caller's
    own membership row is written, and the cap is enforced server-side.

    Args:
        utub_id (int): The ID of the UTub to pin or unpin
    """
    return update_utub_pin_if_changed(current_utub, update_utub_pin_request.pinned)


@utubs.route("/utubs/<int:utub_id>", methods=["DELETE"])
@utub_owner_required
@api_route(
    response_schema=UtubDeletedResponseSchema,
    tags=[OPEN_API.UTUBS],
    description="Delete a UTub",
    status_codes={
        200: UtubDeletedResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def delete_utub(utub_id: int, current_utub: Utubs) -> FlaskResponse:
    """
    Creator wants to delete their UTub. The UTub moves to trash, and all associations between this
    UTub and its contained URLs, tags, and users are retained for restore.

    Args:
        utub_id (int): The ID of the UTub to be deleted
    """
    return delete_utub_for_user(current_utub)
