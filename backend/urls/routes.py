from flask import Blueprint, request
from flask_login import current_user

from backend import limiter
from backend.api_common.auth_decorators import (
    email_validation_required,
    url_adder_or_manager_required,
    utub_membership_required,
    utub_membership_with_valid_url_in_utub_required,
)
from backend.api_common.parse_request import api_route
from backend.api_common.responses import FlaskResponse
from backend.app_logger import warning_log
from backend.extensions.metrics.writer import record_event
from backend.metrics.events import EventName
from backend.models.utub_urls import Utub_Urls
from backend.models.utubs import Utubs
from backend.schemas.errors import ErrorResponse
from backend.schemas.requests.trash import RestoreUrlRequest, RestoreUrlsRequest
from backend.schemas.requests.urls import (
    CopyUrlsRequest,
    CreateURLRequest,
    DeleteUrlsRequest,
    UpdateURLStringRequest,
    UpdateURLTitleRequest,
)
from backend.schemas.short_links import (
    ShortLinkResponseSchema,
    ShortLinkRevokedResponseSchema,
)
from backend.schemas.trash import (
    UrlPurgedResponseSchema,
    UrlRestoredResponseSchema,
    UrlsRestoredResponseSchema,
)
from backend.schemas.urls import (
    CopyUrlsResponseSchema,
    DeleteUrlsResponseSchema,
    UrlCreatedResponseSchema,
    UrlDeletedResponseSchema,
    UrlReadResponseSchema,
    UrlTitleUpdatedResponseSchema,
    UrlUpdatedResponseSchema,
)
from backend.share_target.constants import (
    SHARE_TARGET_SHARE_CLIENT_HEADER,
    SHARE_TARGET_SHARE_CLIENT_VALUE,
)
from backend.share_target.services import clear_pending_share, peek_pending_share
from backend.short_links.constants import SHORT_LINK_MINT_RATE_LIMIT
from backend.short_links.rate_limit import short_link_mint_rate_key
from backend.short_links.services.mint_short_link import mint_short_link_for_utub_url
from backend.short_links.services.revoke_short_link import (
    revoke_short_link_for_utub_url,
)
from backend.urls.constants import URLErrorCodes
from backend.urls.services.copy_urls import copy_urls_into_utubs
from backend.urls.services.create_urls import create_url_in_utub
from backend.urls.services.delete_urls import delete_url_in_utub, delete_urls_in_utub
from backend.urls.services.read_urls import get_url_in_utub
from backend.urls.services.trash_urls import (
    purge_trashed_url,
    restore_trashed_url,
    restore_trashed_urls_in_place,
)
from backend.urls.services.update_url_titles import update_url_title_if_new
from backend.urls.services.update_urls import update_url_in_utub
from backend.utils.strings.json_strs import STD_JSON_RESPONSE
from backend.utils.strings.model_strs import MODELS
from backend.utils.strings.openapi_strs import OPEN_API
from backend.utils.strings.trash_strs import TRASH_FAILURE
from backend.utils.strings.url_strs import URL_FAILURE

urls = Blueprint("urls", __name__)

# Standard response for JSON messages
STD_JSON = STD_JSON_RESPONSE


@urls.route("/utubs/<int:utub_id>/urls", methods=["POST"])
@utub_membership_required
@api_route(
    request_schema=CreateURLRequest,
    response_schema=UrlCreatedResponseSchema,
    error_message=URL_FAILURE.UNABLE_TO_ADD_URL_FORM,
    error_code=URLErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.URLS],
    description="Add a URL to a UTub",
    status_codes={
        200: UrlCreatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def create_url(
    utub_id: int, current_utub: Utubs, create_url_request: CreateURLRequest
) -> FlaskResponse:
    """
    User wants to add URL to UTub. On success, adds the URL to the UTub.

    Args:
        utub_id (int): The Utubs to add this URL to
    """
    response = create_url_in_utub(
        url_string=create_url_request.urlString,
        url_title=create_url_request.urlTitle,
        current_utub=current_utub,
        tag_strings=create_url_request.tagStrings,
    )
    if response[1] == 200:
        _record_and_clear_share_stash_after_save(
            url_string=create_url_request.urlString, response=response
        )
    return response


def _record_share_saved_event(response: FlaskResponse) -> None:
    """Emit ``share_target_saved`` from the 200 body's ``revivedFromTrash`` (never raises)."""
    try:
        body = response[0].get_json(silent=True) or {}
        revived = "true" if body.get(MODELS.REVIVED_FROM_TRASH) is True else "false"
        record_event(EventName.SHARE_TARGET_SAVED, dimensions={"revived": revived})
    except Exception as error:
        warning_log(f"Share saved metric failed: {error!r}")


def _record_and_clear_share_stash_after_save(
    *, url_string: str, response: FlaskResponse
) -> None:
    """After a share-page save of the stashed URL, emit the metric then clear the stash (never raises)."""
    try:
        if (
            request.headers.get(SHARE_TARGET_SHARE_CLIENT_HEADER)
            != SHARE_TARGET_SHARE_CLIENT_VALUE
        ):
            return
        pending = peek_pending_share()
        if pending is not None and pending.url == url_string:
            _record_share_saved_event(response)
            clear_pending_share()
    except Exception as error:
        warning_log(f"Share stash clear after save failed: {error!r}")


@urls.route("/utubs/urls/copy", methods=["POST"])
@email_validation_required
@api_route(
    request_schema=CopyUrlsRequest,
    response_schema=CopyUrlsResponseSchema,
    error_message=URL_FAILURE.UNABLE_TO_COPY_URLS,
    error_code=URLErrorCodes.UNABLE_TO_COPY_URLS_ERROR,
    tags=[OPEN_API.URLS],
    description="Copy selected URLs from a source UTub into one or more destination UTubs",
    status_codes={
        200: CopyUrlsResponseSchema,
        400: ErrorResponse,
        404: ErrorResponse,
    },
)
def copy_urls_to_utubs(copy_urls_request: CopyUrlsRequest) -> FlaskResponse:
    """
    User wants to copy one or more selected URLs from a SOURCE UTub into one or
    more DESTINATION UTubs in a single request. The endpoint carries no path
    param — the source UTub id, the destination UTub ids, and the selected
    UTub-URL ids all travel in the body (`sourceUtubId`, `destUtubIds`,
    `utubUrlIds`). URLs already present in a given destination are skipped and
    reported per-destination; a destination locked at write time is skipped and
    reported (`status="locked"`) rather than failing the whole request; tags are
    never carried across the copy.

    All source AND destination membership + lock + same-UTub validation is
    performed inside the service (`@email_validation_required` only proves a
    logged-in, email-validated user).

    Args:
        copy_urls_request (CopyUrlsRequest): Validated request schema
    """
    return copy_urls_into_utubs(
        source_utub_id=copy_urls_request.sourceUtubId,
        dest_utub_ids=copy_urls_request.destUtubIds,
        utub_url_ids=copy_urls_request.utubUrlIds,
        current_user_id=current_user.id,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>", methods=["GET"])
@utub_membership_with_valid_url_in_utub_required
@api_route(
    response_schema=UrlReadResponseSchema,
    tags=[OPEN_API.URLS],
    description="Retrieve a URL from a UTub",
    status_codes={200: UrlReadResponseSchema, 404: ErrorResponse},
)
def get_url(
    utub_id: int, utub_url_id: int, current_utub: Utubs, current_utub_url: Utub_Urls
) -> FlaskResponse:
    """
    Allows a user to read a URL in a UTub. Only users who are a member of the
    UTub can GET this URL.

    Args:
        utub_id (int): The UTub ID containing the relevant URL
        utub_url_id (int): The URL ID to be modified
    """

    return get_url_in_utub(
        utub_id=utub_id,
        utub_url_id=utub_url_id,
        current_utub_url=current_utub_url,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>", methods=["PATCH"])
@url_adder_or_manager_required(message=URL_FAILURE.UNABLE_TO_MODIFY_URL)
@api_route(
    request_schema=UpdateURLStringRequest,
    response_schema=UrlUpdatedResponseSchema,
    error_message=URL_FAILURE.UNABLE_TO_MODIFY_URL_FORM,
    error_code=URLErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.URLS],
    description=(
        "Update a URL string in a UTub. When the new link matches a URL trashed in "
        "this UTub, that trashed row is revived and the edited row is trashed: the "
        "response then has revivedFromTrash true and replacedUtubUrlID set to the "
        "edited card's id. Clients must swap that card id for the returned "
        "url.utubUrlID whenever replacedUtubUrlID is non-null."
    ),
    status_codes={
        200: UrlUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def update_url(
    utub_id: int,
    utub_url_id: int,
    current_utub: Utubs,
    current_utub_url: Utub_Urls,
    update_url_string_request: UpdateURLStringRequest,
) -> FlaskResponse:
    """
    Allows a user to update a URL without updating the title.
    Only the user who added the URL, or who created the UTub containing
    the URL, can modify the URL.

    Args:
        utub_id (int): The UTub ID containing the relevant URL
        utub_url_id (int): The URL ID to be modified
        current_utub: (Utubs): The UTub for this URL
        current_utub_url: (Utub_Urls): The UTub_Urls to update
    """
    return update_url_in_utub(
        url_string=update_url_string_request.urlString,
        current_utub=current_utub,
        current_utub_url=current_utub_url,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>/title", methods=["PATCH"])
@url_adder_or_manager_required(message=URL_FAILURE.UNABLE_TO_MODIFY_URL)
@api_route(
    request_schema=UpdateURLTitleRequest,
    response_schema=UrlTitleUpdatedResponseSchema,
    error_message=URL_FAILURE.UNABLE_TO_MODIFY_URL_FORM,
    error_code=URLErrorCodes.INVALID_FORM_INPUT,
    tags=[OPEN_API.URLS],
    description="Update a URL title in a UTub",
    status_codes={
        200: UrlTitleUpdatedResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def update_url_title(
    utub_id: int,
    utub_url_id: int,
    current_utub: Utubs,
    current_utub_url: Utub_Urls,
    update_url_title_request: UpdateURLTitleRequest,
) -> FlaskResponse:
    """
    Allows a user to update a URL title without updating the url.
    Only the user who added the URL, or who created the UTub containing
    the URL, can modify the title.

    Args:
        utub_id (int): The UTub ID containing the relevant URL
        utub_url_id (int): The URL ID to be modified
        current_utub: (Utubs): The UTub for this URL
        current_utub_url: (Utub_Urls): The UTub_Urls to update
    """
    return update_url_title_if_new(
        new_url_title=update_url_title_request.urlTitle,
        current_utub=current_utub,
        current_utub_url=current_utub_url,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>", methods=["DELETE"])
@url_adder_or_manager_required(message=URL_FAILURE.UNABLE_TO_DELETE_URL)
@api_route(
    response_schema=UrlDeletedResponseSchema,
    tags=[OPEN_API.URLS],
    description="Delete a URL from a UTub",
    status_codes={
        200: UrlDeletedResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def delete_url(
    utub_id: int, utub_url_id: int, current_utub: Utubs, current_utub_url: Utub_Urls
) -> FlaskResponse:
    """
    User wants to remove a URL from a UTub. Only available to owner of that utub,
    or whoever added the URL into that Utubs.

    Args:
        utub_id (int): The ID of the UTub that contains the URL to be removed
        utub_url_id (int): The ID of the UtubUrl to be removed
    """
    return delete_url_in_utub(
        current_utub=current_utub, current_utub_url=current_utub_url
    )


@urls.route("/utubs/<int:utub_id>/urls/delete", methods=["POST"])
@utub_membership_required
@api_route(
    request_schema=DeleteUrlsRequest,
    response_schema=DeleteUrlsResponseSchema,
    error_message=URL_FAILURE.UNABLE_TO_DELETE_URLS,
    error_code=URLErrorCodes.UNABLE_TO_DELETE_URLS_ERROR,
    tags=[OPEN_API.URLS],
    description="Bulk-delete selected URLs from a UTub",
    status_codes={
        200: DeleteUrlsResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def delete_urls_from_utub(
    utub_id: int, current_utub: Utubs, delete_urls_request: DeleteUrlsRequest
) -> FlaskResponse:
    """
    User wants to bulk-delete selected URLs from a single (active) UTub in one
    request. Membership is proved by ``@utub_membership_required``; the per-URL
    delete permission is re-checked inside the service against the *manager*
    predicate — the adder of a URL, or a manager (literal owner OR co-owner
    ``CO_CREATOR``) — matching each URL's ``canDelete`` and the single-URL delete
    guard. URLs the user may not delete are skipped and reported; unknown or
    cross-UTub ids reject the whole request as a 400; a locked UTub is a
    whole-request 403.

    Args:
        utub_id (int): The UTub to delete the selected URLs from
        current_utub (Utubs): The UTub for this request (membership already proved)
        delete_urls_request (DeleteUrlsRequest): Validated request schema
    """
    return delete_urls_in_utub(
        utub_url_ids=delete_urls_request.utubUrlIds,
        utub=current_utub,
        current_user_id=current_user.id,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>/restore", methods=["POST"])
@email_validation_required
@api_route(
    request_schema=RestoreUrlRequest,
    response_schema=UrlRestoredResponseSchema,
    error_message=TRASH_FAILURE.UNABLE_TO_RESTORE_URL,
    error_code=URLErrorCodes.UNABLE_TO_RESTORE_URL_ERROR,
    tags=[OPEN_API.URLS],
    description="Restore a trashed URL in place, or into a destination UTub",
    status_codes={
        200: UrlRestoredResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
        404: ErrorResponse,
        409: ErrorResponse,
    },
)
def restore_url(
    utub_id: int, utub_url_id: int, restore_url_request: RestoreUrlRequest
) -> FlaskResponse:
    """
    User wants to restore a URL from their Trash. Actionability (adder or manager,
    still a member) is resolved inside the service so a URL the user cannot act on is
    indistinguishable from one that is not in Trash.

    Args:
        utub_id (int): The origin UTub of the trashed URL
        utub_url_id (int): The ID of the trashed UtubUrl to restore
        restore_url_request (RestoreUrlRequest): Validated request schema
    """
    return restore_trashed_url(
        utub_id=utub_id,
        utub_url_id=utub_url_id,
        dest_utub_id=restore_url_request.destUtubId,
        current_user_id=current_user.id,
    )


@urls.route("/utubs/<int:utub_id>/urls/restore", methods=["POST"])
@email_validation_required
@api_route(
    request_schema=RestoreUrlsRequest,
    response_schema=UrlsRestoredResponseSchema,
    error_message=TRASH_FAILURE.UNABLE_TO_RESTORE_URLS,
    error_code=URLErrorCodes.UNABLE_TO_RESTORE_URLS_ERROR,
    tags=[OPEN_API.URLS],
    description="Restore many trashed URLs of one UTub in place",
    status_codes={
        200: UrlsRestoredResponseSchema,
        400: ErrorResponse,
        403: ErrorResponse,
    },
)
def restore_urls(
    utub_id: int, restore_urls_request: RestoreUrlsRequest
) -> FlaskResponse:
    """
    User wants to restore many URLs from their Trash in place. Actionability (adder or
    manager, still a member) is masked per row like the single restore: an id the user
    cannot act on is skipped as not_in_trash, indistinguishable from one that is not in
    Trash, so the response is 200 even when every id is skipped.

    Args:
        utub_id (int): The origin UTub of the trashed URLs
        restore_urls_request (RestoreUrlsRequest): Validated request schema
    """
    return restore_trashed_urls_in_place(
        utub_id=utub_id,
        utub_url_ids=restore_urls_request.utubUrlIds,
        current_user_id=current_user.id,
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>/short-link", methods=["POST"])
@utub_membership_with_valid_url_in_utub_required
@api_route(
    response_schema=ShortLinkResponseSchema,
    tags=[OPEN_API.URLS],
    description=(
        "Get the share short link for a UTub URL, making one when none is active. "
        "An active link is reused unchanged (created false); links expire 7 days "
        "after they are made."
    ),
    status_codes={
        200: ShortLinkResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
        429: ErrorResponse,
        500: ErrorResponse,
    },
)
@limiter.limit(SHORT_LINK_MINT_RATE_LIMIT, key_func=short_link_mint_rate_key)
def mint_short_link(
    utub_id: int, utub_url_id: int, current_utub: Utubs, current_utub_url: Utub_Urls
) -> FlaskResponse:
    """
    Any UTub member wants a share short link for a URL. Returns the active link, or
    makes one (replacing an expired link). Refused while the UTub is admin-locked.

    Args:
        utub_id (int): The UTub containing the URL
        utub_url_id (int): The UtubUrl to get a short link for
        current_utub (Utubs): The UTub for this request (membership already proved)
        current_utub_url (Utub_Urls): The live URL (route guard)
    """
    return mint_short_link_for_utub_url(
        current_utub=current_utub, current_utub_url=current_utub_url
    )


@urls.route(
    "/utubs/<int:utub_id>/urls/<int:utub_url_id>/short-link", methods=["DELETE"]
)
@utub_membership_with_valid_url_in_utub_required
@api_route(
    response_schema=ShortLinkRevokedResponseSchema,
    tags=[OPEN_API.URLS],
    description=(
        "Revoke a UTub URL's share short link (owner, co-owner, the URL's adder or "
        "the member who made the link). Allowed while the UTub is locked."
    ),
    status_codes={
        200: ShortLinkRevokedResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def revoke_short_link(
    utub_id: int, utub_url_id: int, current_utub: Utubs, current_utub_url: Utub_Urls
) -> FlaskResponse:
    """
    User wants to revoke a URL's share short link. The permission check (managers,
    the URL's adder, or the minter) lives in the service because the route guard does
    not know the minter.

    Args:
        utub_id (int): The UTub containing the URL
        utub_url_id (int): The UtubUrl whose short link is revoked
        current_utub (Utubs): The UTub for this request (membership already proved)
        current_utub_url (Utub_Urls): The live URL (route guard)
    """
    return revoke_short_link_for_utub_url(
        current_utub=current_utub, current_utub_url=current_utub_url
    )


@urls.route("/utubs/<int:utub_id>/urls/<int:utub_url_id>/purge", methods=["DELETE"])
@email_validation_required
@api_route(
    response_schema=UrlPurgedResponseSchema,
    tags=[OPEN_API.URLS],
    description="Permanently delete a trashed URL (refused while its UTub is locked)",
    status_codes={
        200: UrlPurgedResponseSchema,
        403: ErrorResponse,
        404: ErrorResponse,
    },
)
def purge_url(utub_id: int, utub_url_id: int) -> FlaskResponse:
    """
    User wants to delete a URL from their Trash forever. Actionability (adder or
    manager, still a member) is resolved inside the service so a URL the user cannot
    act on is indistinguishable from one that is not in Trash.

    Args:
        utub_id (int): The origin UTub of the trashed URL
        utub_url_id (int): The ID of the trashed UtubUrl to delete permanently
    """
    return purge_trashed_url(
        utub_id=utub_id,
        utub_url_id=utub_url_id,
        current_user_id=current_user.id,
    )
