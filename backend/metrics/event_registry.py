"""Code-side single source of truth for anonymous-metrics event metadata.

`EVENT_REGISTRY` holds one `EventRegistryEntry` per `EventName` member,
documenting:

- `description` — human-readable summary used by the metrics dashboard and
  any TSV / docstring output. Mirrored by `EVENT_DESCRIPTIONS` in
  `backend/metrics/events.py` as a derived projection.
- `category` — one of `EventCategory.API` / `.DOMAIN` / `.UI`. Mirrored by
  `EVENT_CATEGORY` in `backend/metrics/events.py` as a derived projection.
- `dimensions` — closed-set value lists keyed by dimension field name. Empty
  dict for events with no enumerated dimensions. The metrics audit cross-
  checks this against the Pydantic `Literal[...]` args in
  `DIMENSION_MODELS[event].model_fields[field]` to surface drift.
- `bucket_seconds` — counter bucket width for privacy-sensitive events.
  `None` means the writer's configured default (hourly); the only other
  allowed value is `DAILY_BUCKET_SECONDS`, which the query layer reads as
  complete UTC days. `DAILY_BUCKET_EVENTS` is derived from it.

Adding a new event: append a `EventName` member, then add an entry here with
the same key. The unit test `tests/unit/test_event_coverage.py` asserts
`EVENT_REGISTRY.keys() == set(EventName)`, so a missing entry fails CI.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.invite_links.constants import (
    INVITE_LINK_METRIC_HAS_USE_LIMIT_VALUES,
    INVITE_LINK_METRIC_PREVIEW_LIST_STATES,
    INVITE_LINK_METRIC_REVOKE_REASONS,
    INVITE_LINK_METRIC_VIEW_OUTCOME_VALUES,
    INVITE_LINK_METRIC_VIEWER_STATE_VALUES,
)
from backend.members.constants import (
    MEMBER_ADD_HAS_RESULTS_VALUES,
    MEMBER_ADD_SOURCE_VALUES,
    MEMBER_ROLE_CHANGE_VALUES,
)
from backend.metrics.events import EventCategory, EventName
from backend.metrics.tag_batch import (
    BULK_TAG_URL_BUCKETS,
    TAGS_BATCH_SIZE_BUCKETS,
    URL_TAG_COUNT_BUCKETS,
)
from backend.metrics.utub_buckets import UTUB_AGE_BUCKETS, UTUB_SIZE_BUCKETS
from backend.search.constants import SEARCH_FIELD_ORDER_VALUES
from backend.share_target.constants import (
    SHARE_TARGET_METRIC_AUTH_STATE_VALUES,
    SHARE_TARGET_METRIC_OUTCOME_VALUES,
    SHARE_TARGET_SAVED_REVIVED_VALUES,
)
from backend.urls.constants import URL_RESTORE_TARGETS

DAILY_BUCKET_SECONDS: int = 86_400


@dataclass(frozen=True)
class EventRegistryEntry:
    """One row of the anonymous-metrics event registry."""

    description: str
    category: EventCategory
    dimensions: dict[str, tuple[str, ...]] = field(default_factory=dict)
    bucket_seconds: int | None = None


EVENT_REGISTRY: dict[EventName, EventRegistryEntry] = {
    # -----------------------------------------------------------------------
    # API — auto-instrumented via middleware
    # -----------------------------------------------------------------------
    EventName.API_HIT: EventRegistryEntry(
        description="Every HTTP request (excl. static, health, /metrics)",
        category=EventCategory.API,
        dimensions={},
    ),
    EventName.API_METRICS_INGEST_BATCH: EventRegistryEntry(
        description=(
            "Counter on every accepted POST /api/metrics batch, tagged with "
            "batch_size_bucket × transport × device_type for pipeline-health "
            "telemetry."
        ),
        category=EventCategory.API,
        dimensions={
            "batch_size_bucket": ("1", "2-5", "6-25", "26-100"),
            "transport": ("fetch", "beacon"),
        },
    ),
    # -----------------------------------------------------------------------
    # Domain — explicit record_event() calls in service layer
    # -----------------------------------------------------------------------
    EventName.ACCOUNT_DELETED: EventRegistryEntry(
        description=(
            "Account irreversibly self-deleted via Settings (GDPR erasure — "
            "Users row tombstoned, PII child rows dropped, acting session "
            "logged out)"
        ),
        category=EventCategory.DOMAIN,
    ),
    EventName.ACCOUNT_SESSIONS_REVOKED: EventRegistryEntry(
        description=(
            'Account "logged out everywhere" via Settings (non-destructive '
            "session revocation — sessions_invalidated_at bumped, refresh "
            "tokens revoked, acting session logged out too)"
        ),
        category=EventCategory.DOMAIN,
    ),
    EventName.CROSS_UTUB_SEARCH_PERFORMED: EventRegistryEntry(
        description="Cross-UTub search executed across the user's member UTubs",
        category=EventCategory.DOMAIN,
        dimensions={
            "has_results": ("true", "false"),
            "field_order": SEARCH_FIELD_ORDER_VALUES,
        },
    ),
    EventName.DATA_EXPORTED: EventRegistryEntry(
        description=(
            "User data exported via the Privacy & Data settings tab "
            "(non-mutating read — every UTub the user belongs to serialized "
            "to a downloadable JSON file)"
        ),
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUB_CREATED: EventRegistryEntry(
        description="New UTub created",
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUB_DELETED: EventRegistryEntry(
        description="UTub deleted by owner",
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUB_OPENED: EventRegistryEntry(
        description="UTub explicitly opened/selected",
        category=EventCategory.DOMAIN,
        dimensions={
            "url_count_bucket": UTUB_SIZE_BUCKETS,
            "age_bucket": UTUB_AGE_BUCKETS,
        },
        bucket_seconds=DAILY_BUCKET_SECONDS,
    ),
    EventName.UTUB_PURGED_FROM_TRASH: EventRegistryEntry(
        description="A trashed UTub permanently deleted by its creator",
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUB_RESTORED_FROM_TRASH: EventRegistryEntry(
        description="A trashed UTub restored by its creator",
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUBS_EMPTIED_FROM_TRASH: EventRegistryEntry(
        description="The Trash UTubs tab emptied in one bulk action",
        category=EventCategory.DOMAIN,
        dimensions={
            "purged_count_bucket": BULK_TAG_URL_BUCKETS,
            "skipped_count_bucket": BULK_TAG_URL_BUCKETS,
        },
    ),
    EventName.URL_ACCESSED: EventRegistryEntry(
        description="URL click-through (distinct from list)",
        category=EventCategory.DOMAIN,
    ),
    EventName.INVITE_LINK_CREATED: EventRegistryEntry(
        description="UTub invite link created by a manager (create or replace)",
        category=EventCategory.DOMAIN,
        dimensions={"has_use_limit": INVITE_LINK_METRIC_HAS_USE_LIMIT_VALUES},
    ),
    EventName.INVITE_LINK_REVOKED: EventRegistryEntry(
        description="UTub invite link revoked (manually, replaced, a dead link cleared on create, or its creator removed, left or demoted)",
        category=EventCategory.DOMAIN,
        dimensions={"reason": INVITE_LINK_METRIC_REVOKE_REASONS},
    ),
    EventName.INVITE_LINK_PREVIEW_VIEWED: EventRegistryEntry(
        description="Read-only invite preview (state 3) rendered to a logged-out visitor, by list state",
        category=EventCategory.DOMAIN,
        dimensions={"list_state": INVITE_LINK_METRIC_PREVIEW_LIST_STATES},
    ),
    EventName.INVITE_LINK_VIEWED: EventRegistryEntry(
        description="Public invite page opened (GET), by viewer state and whether the link itself is live",
        category=EventCategory.DOMAIN,
        dimensions={
            "viewer_state": INVITE_LINK_METRIC_VIEWER_STATE_VALUES,
            "outcome": INVITE_LINK_METRIC_VIEW_OUTCOME_VALUES,
        },
    ),
    EventName.SHARE_TARGET_RECEIVED: EventRegistryEntry(
        description="Share-sheet payload received at /share, by outcome and auth state (never the link)",
        category=EventCategory.DOMAIN,
        dimensions={
            "outcome": SHARE_TARGET_METRIC_OUTCOME_VALUES,
            "auth_state": SHARE_TARGET_METRIC_AUTH_STATE_VALUES,
        },
        bucket_seconds=None,
    ),
    EventName.SHARE_TARGET_SAVED: EventRegistryEntry(
        description="Link saved from the share page, by whether it revived a trashed URL (never the link)",
        category=EventCategory.DOMAIN,
        dimensions={"revived": SHARE_TARGET_SAVED_REVIVED_VALUES},
        bucket_seconds=None,
    ),
    EventName.SHORT_LINK_MINTED: EventRegistryEntry(
        description="Share short link created for a UTub URL (not a reuse of an active link)",
        category=EventCategory.DOMAIN,
    ),
    EventName.SHORT_LINK_RESOLVED: EventRegistryEntry(
        description="Share short link opened and its confirmation page shown (live link only)",
        category=EventCategory.DOMAIN,
    ),
    EventName.SHORT_LINK_REVOKED: EventRegistryEntry(
        description="Share short link revoked by a UTub member",
        category=EventCategory.DOMAIN,
    ),
    EventName.TAG_APPLIED: EventRegistryEntry(
        description="Tag added to a URL",
        category=EventCategory.DOMAIN,
        dimensions={"utub_size_bucket": UTUB_SIZE_BUCKETS},
        bucket_seconds=DAILY_BUCKET_SECONDS,
    ),
    EventName.TAGS_APPLIED_BATCH: EventRegistryEntry(
        description="Multiple tags applied to a URL in one batch",
        category=EventCategory.DOMAIN,
        dimensions={"batch_size_bucket": TAGS_BATCH_SIZE_BUCKETS},
    ),
    EventName.TAGS_APPLIED_MULTI_URL: EventRegistryEntry(
        description="Tags applied to multiple URLs in one bulk action",
        category=EventCategory.DOMAIN,
        dimensions={
            "url_count_bucket": BULK_TAG_URL_BUCKETS,
            "skipped_count_bucket": BULK_TAG_URL_BUCKETS,
        },
    ),
    EventName.TAG_REMOVED: EventRegistryEntry(
        description="Tag removed from a URL",
        category=EventCategory.DOMAIN,
    ),
    EventName.TAG_DELETED: EventRegistryEntry(
        description="Tag deleted from a UTub (UTub-level destructive)",
        category=EventCategory.DOMAIN,
    ),
    EventName.MEMBER_ADDED: EventRegistryEntry(
        description="Member invited to a UTub",
        category=EventCategory.DOMAIN,
        dimensions={"source": MEMBER_ADD_SOURCE_VALUES},
    ),
    EventName.MEMBER_ADD_CANDIDATES_LOADED: EventRegistryEntry(
        description=(
            "Co-member add candidates loaded for the target UTub's add-member UI"
        ),
        category=EventCategory.DOMAIN,
        dimensions={"has_results": MEMBER_ADD_HAS_RESULTS_VALUES},
    ),
    EventName.MEMBER_REMOVED: EventRegistryEntry(
        description="Member removed from a UTub",
        category=EventCategory.DOMAIN,
    ),
    EventName.MEMBER_ROLE_CHANGED: EventRegistryEntry(
        description="A member's role was changed by the UTub owner",
        category=EventCategory.DOMAIN,
        dimensions={"new_role": MEMBER_ROLE_CHANGE_VALUES},
    ),
    EventName.OWNERSHIP_TRANSFERRED: EventRegistryEntry(
        description="UTub ownership transferred to a member by the outgoing owner",
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_TITLE_UPDATED: EventRegistryEntry(
        description="URL title edited",
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_PURGED_FROM_TRASH: EventRegistryEntry(
        description="A trashed URL permanently deleted",
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_RESTORED_FROM_TRASH: EventRegistryEntry(
        description="A trashed URL restored, in place or into a destination UTub",
        category=EventCategory.DOMAIN,
        dimensions={"restore_target": URL_RESTORE_TARGETS},
    ),
    EventName.UTUB_TITLE_UPDATED: EventRegistryEntry(
        description="UTub name changed",
        category=EventCategory.DOMAIN,
    ),
    EventName.UTUB_DESC_UPDATED: EventRegistryEntry(
        description="UTub description changed",
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_ADDED_TO_UTUB: EventRegistryEntry(
        description="URL associated with a UTub (new or existing URL row)",
        category=EventCategory.DOMAIN,
        dimensions={"tag_count_bucket": URL_TAG_COUNT_BUCKETS},
    ),
    EventName.URL_CREATE_REJECTED: EventRegistryEntry(
        description=(
            "URL-create attempt rejected on a service-level failure branch, "
            "tagged with closed-set rejection reason"
        ),
        category=EventCategory.DOMAIN,
        dimensions={
            "reason": (
                "credentials_url",
                "invalid_url",
                "unexpected_error",
                "url_already_in_utub",
            ),
        },
    ),
    EventName.URL_REMOVED_FROM_UTUB: EventRegistryEntry(
        description="URL disassociated from a UTub",
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_STRING_UPDATED: EventRegistryEntry(
        description=("URL string changed on a UTub URL (distinct from title update)"),
        category=EventCategory.DOMAIN,
    ),
    EventName.URL_TRACKING_PARAMS_STRIPPED: EventRegistryEntry(
        description=(
            "URL saved; tagged with whether tracking query params were stripped"
        ),
        category=EventCategory.DOMAIN,
        dimensions={"stripped": ("true", "false")},
    ),
    EventName.URLS_COPIED_TO_UTUB: EventRegistryEntry(
        description="URLs copied from a source UTub into another UTub in one bulk action",
        category=EventCategory.DOMAIN,
        dimensions={
            "url_count_bucket": BULK_TAG_URL_BUCKETS,
            "skipped_count_bucket": BULK_TAG_URL_BUCKETS,
            "destination_count_bucket": BULK_TAG_URL_BUCKETS,
        },
    ),
    EventName.URLS_DELETED_FROM_UTUB: EventRegistryEntry(
        description="Selected URLs deleted from the active UTub in one bulk action",
        category=EventCategory.DOMAIN,
        dimensions={
            "url_count_bucket": BULK_TAG_URL_BUCKETS,
            "skipped_count_bucket": BULK_TAG_URL_BUCKETS,
        },
    ),
    EventName.URLS_EMPTIED_FROM_TRASH: EventRegistryEntry(
        description="The Trash URLs tab emptied in one bulk action",
        category=EventCategory.DOMAIN,
        dimensions={
            "purged_count_bucket": BULK_TAG_URL_BUCKETS,
            "skipped_count_bucket": BULK_TAG_URL_BUCKETS,
        },
    ),
    EventName.UTUB_TAG_CREATED: EventRegistryEntry(
        description=("New tag vocabulary added to a UTub (distinct from TAG_APPLIED)"),
        category=EventCategory.DOMAIN,
    ),
    EventName.REGISTER_REJECTED: EventRegistryEntry(
        description=(
            "Registration attempt rejected on a service-level guard, tagged "
            "with closed-set rejection reason"
        ),
        category=EventCategory.DOMAIN,
        dimensions={
            "reason": ("email_taken", "username_taken", "unvalidated_email"),
        },
    ),
    EventName.REGISTER_SUCCESS: EventRegistryEntry(
        description="New user account successfully registered",
        category=EventCategory.DOMAIN,
    ),
    EventName.LOGIN_SUCCESS: EventRegistryEntry(
        description=(
            "Login succeeded on the fully-validated path (email_validated guard passed)"
        ),
        category=EventCategory.DOMAIN,
        dimensions={"method": ("password", "google", "github")},
    ),
    EventName.OAUTH_IDENTITY_LINKED: EventRegistryEntry(
        description=(
            "OAuth provider identity linked to an existing account "
            "(settings link flow or collision confirm-link flow)"
        ),
        category=EventCategory.DOMAIN,
        dimensions={"provider": ("google", "github")},
    ),
    EventName.OAUTH_IDENTITY_UNLINKED: EventRegistryEntry(
        description=(
            "OAuth provider identity disconnected from an account via the settings page"
        ),
        category=EventCategory.DOMAIN,
        dimensions={"provider": ("google", "github")},
    ),
    EventName.LOGIN_FAILURE: EventRegistryEntry(
        description=("Login attempt rejected, tagged with closed-set failure reason"),
        category=EventCategory.DOMAIN,
        dimensions={
            "reason": (
                "unknown_user",
                "bad_password",
                "email_unverified",
                "oauth_only",
                "oauth_email_collision",
                "oauth_consent_declined",
                "oauth_generic_failure",
                "oauth_unverified_email",
                "suspended",
            ),
        },
    ),
    EventName.EMAIL_VERIFIED: EventRegistryEntry(
        description=(
            "User email validated via the post-registration confirmation link"
        ),
        category=EventCategory.DOMAIN,
    ),
    EventName.PASSWORD_RESET_REQUESTED: EventRegistryEntry(
        description=(
            "Forgot-password email delivery attempted within the rate-limit window"
        ),
        category=EventCategory.DOMAIN,
    ),
    EventName.PASSWORD_RESET_COMPLETED: EventRegistryEntry(
        description="Password successfully reset via the reset-token flow",
        category=EventCategory.DOMAIN,
    ),
    # -----------------------------------------------------------------------
    # UI — browser-side emit() shipped to POST /api/metrics
    # (every UI event also carries the auto-injected `device_type` dimension,
    # tracked on the Pydantic dim models, not duplicated here)
    # -----------------------------------------------------------------------
    EventName.UI_UTUB_SELECT: EventRegistryEntry(
        description="UTub selected in sidebar",
        category=EventCategory.UI,
        dimensions={"search_active": ("true", "false")},
    ),
    EventName.UI_UTUB_CREATE_OPEN: EventRegistryEntry(
        description='"Create UTub" form opened',
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_DELETE_OPEN: EventRegistryEntry(
        description="UTub delete-confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_DELETE_CONFIRM: EventRegistryEntry(
        description="UTub delete confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_DELETE_CANCEL: EventRegistryEntry(
        description="UTub delete-confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_TRANSFER_OWNER_SHOWN: EventRegistryEntry(
        description="UTub ownership-transfer confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_TRANSFER_OWNER_CONFIRMED: EventRegistryEntry(
        description="UTub ownership transfer confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_TRANSFER_OWNER_CANCEL: EventRegistryEntry(
        description="UTub ownership-transfer confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_NAME_EDIT_OPEN: EventRegistryEntry(
        description="UTub name edit form opened",
        category=EventCategory.UI,
        dimensions={"trigger": ("pencil_icon", "keyboard")},
    ),
    EventName.UI_UTUB_DESC_EDIT_OPEN: EventRegistryEntry(
        description="UTub description edit form opened",
        category=EventCategory.UI,
        dimensions={"trigger": ("pencil_icon", "keyboard", "create_button")},
    ),
    EventName.UI_URL_ACCESS: EventRegistryEntry(
        description="URL accessed via UI",
        category=EventCategory.UI,
        dimensions={
            "trigger": ("corner_button", "url_text", "main_button"),
            "search_active": ("true", "false"),
        },
    ),
    EventName.UI_URL_CARD_CLICK: EventRegistryEntry(
        description="URL card clicked/expanded",
        category=EventCategory.UI,
        dimensions={"search_active": ("true", "false")},
    ),
    EventName.UI_URL_CREATE_OPEN: EventRegistryEntry(
        description='"Add URL" form opened',
        category=EventCategory.UI,
    ),
    EventName.UI_URL_TITLE_EDIT_OPEN: EventRegistryEntry(
        description="URL title edit form opened",
        category=EventCategory.UI,
    ),
    EventName.UI_URL_STRING_EDIT_OPEN: EventRegistryEntry(
        description="URL string edit form opened",
        category=EventCategory.UI,
    ),
    EventName.UI_URL_COPY: EventRegistryEntry(
        description="URL copied to clipboard",
        category=EventCategory.UI,
        dimensions={"result": ("success", "failure")},
    ),
    EventName.UI_SHORT_LINK_COPY: EventRegistryEntry(
        description="Short link copy attempted from the URL card",
        category=EventCategory.UI,
        dimensions={"result": ("success", "fallback", "failure")},
    ),
    EventName.UI_URL_ACCESS_WARNING: EventRegistryEntry(
        description="Non-HTTP URL warning modal shown",
        category=EventCategory.UI,
    ),
    EventName.UI_URL_ACCESS_WARNING_DISMISS: EventRegistryEntry(
        description="Non-HTTP URL warning dismissed (no access)",
        category=EventCategory.UI,
    ),
    EventName.UI_URL_PARAMS_TRIMMED: EventRegistryEntry(
        description="URL query-parameter trim control used (toggle, drop/keep all, undo)",
        category=EventCategory.UI,
        dimensions={
            "form": ("url_create", "url_string_edit"),
            "action": ("toggle", "drop_all", "keep_all", "undo"),
        },
    ),
    EventName.UI_URL_EDIT_UNDONE: EventRegistryEntry(
        description="Undo used on the banner after saving a URL-string edit",
        category=EventCategory.UI,
    ),
    EventName.UI_URL_DELETE_UNDONE: EventRegistryEntry(
        description="URL delete undone from the undo toast",
        category=EventCategory.UI,
    ),
    EventName.UI_UTUB_SEARCH_OPEN: EventRegistryEntry(
        description="UTub search box opened",
        category=EventCategory.UI,
        dimensions={"target": ("utubs",)},
    ),
    EventName.UI_UTUB_SEARCH_CLOSE: EventRegistryEntry(
        description="UTub search box closed",
        category=EventCategory.UI,
        dimensions={"target": ("utubs",)},
    ),
    EventName.UI_URL_SEARCH_OPEN: EventRegistryEntry(
        description="URL search box opened",
        category=EventCategory.UI,
        dimensions={"target": ("urls",)},
    ),
    EventName.UI_URL_SEARCH_CLOSE: EventRegistryEntry(
        description="URL search box closed",
        category=EventCategory.UI,
        dimensions={"target": ("urls",)},
    ),
    EventName.UI_CROSS_UTUB_SEARCH_OPEN: EventRegistryEntry(
        description="Cross-UTub search mode opened",
        category=EventCategory.UI,
        dimensions={"target": ("cross_utub",)},
    ),
    EventName.UI_CROSS_UTUB_SEARCH_CLOSE: EventRegistryEntry(
        description="Cross-UTub search mode closed",
        category=EventCategory.UI,
        dimensions={
            "target": ("cross_utub",),
            "trigger": (
                "trigger_icon",
                "back_arrow",
                "escape_key",
                "return_home",
                "deck_switch",
                "result_nav",
                "history_nav",
            ),
        },
    ),
    EventName.UI_CROSS_UTUB_SEARCH_REFRESH: EventRegistryEntry(
        description="Cross-UTub search results refreshed",
        category=EventCategory.UI,
        dimensions={"target": ("cross_utub",)},
    ),
    EventName.UI_CROSS_UTUB_SEARCH_RESULT_ACCESS: EventRegistryEntry(
        description="URL opened from cross-UTub search results",
        category=EventCategory.UI,
        dimensions={
            "target": ("cross_utub",),
            "trigger": ("url_text", "corner_button"),
        },
    ),
    EventName.UI_TAG_SEARCH_OPEN: EventRegistryEntry(
        description="Tag search box opened",
        category=EventCategory.UI,
        dimensions={"target": ("tags",)},
    ),
    EventName.UI_TAG_SEARCH_CLOSE: EventRegistryEntry(
        description="Tag search box closed",
        category=EventCategory.UI,
        dimensions={"target": ("tags",)},
    ),
    EventName.UI_MEMBER_SEARCH_OPEN: EventRegistryEntry(
        description="Member search box opened",
        category=EventCategory.UI,
        dimensions={"target": ("members",)},
    ),
    EventName.UI_MEMBER_SEARCH_CLOSE: EventRegistryEntry(
        description="Member search box closed",
        category=EventCategory.UI,
        dimensions={"target": ("members",)},
    ),
    EventName.UI_TAG_APPLY: EventRegistryEntry(
        description="Tag applied from the Add Tag combobox",
        category=EventCategory.UI,
    ),
    EventName.UI_TAG_APPLY_DRAG: EventRegistryEntry(
        description="Tag applied by drag-drop",
        category=EventCategory.UI,
    ),
    EventName.UI_TAG_REMOVE: EventRegistryEntry(
        description="Tag removed from URL",
        category=EventCategory.UI,
    ),
    EventName.UI_TAG_CREATE_OPEN: EventRegistryEntry(
        description='"Create tag" input opened',
        category=EventCategory.UI,
        dimensions={"scope": ("utub", "url")},
    ),
    EventName.UI_TAG_DELETE_OPEN: EventRegistryEntry(
        description="Tag delete-confirm modal opened",
        category=EventCategory.UI,
        dimensions={"scope": ("utub", "url")},
    ),
    EventName.UI_TAG_DELETE_CONFIRM: EventRegistryEntry(
        description="Tag delete confirmed",
        category=EventCategory.UI,
        dimensions={"scope": ("utub", "url")},
    ),
    EventName.UI_TAG_DELETE_CANCEL: EventRegistryEntry(
        description="Tag delete-confirm modal dismissed",
        category=EventCategory.UI,
        dimensions={"scope": ("utub", "url")},
    ),
    EventName.UI_TAG_FILTER_TOGGLE: EventRegistryEntry(
        description="Tag filter toggled on/off",
        category=EventCategory.UI,
    ),
    EventName.UI_TAG_SHEET_TOGGLE: EventRegistryEntry(
        description="Mobile tag-filter bottom sheet opened/closed",
        category=EventCategory.UI,
        dimensions={
            "action": ("open", "close"),
            "trigger": ("tap", "history_nav"),
        },
    ),
    EventName.UI_MEMBER_INVITE_OPEN: EventRegistryEntry(
        description="Member invite form opened",
        category=EventCategory.UI,
    ),
    EventName.UI_INVITE_PANEL_OPEN: EventRegistryEntry(
        description="Invite link panel opened from the Members deck",
        category=EventCategory.UI,
    ),
    EventName.UI_INVITE_LINK_COPY: EventRegistryEntry(
        description="Invite link copy attempted from the invite link panel",
        category=EventCategory.UI,
        dimensions={"result": ("success", "fallback", "failure")},
    ),
    EventName.UI_MEMBER_REMOVE_OPEN: EventRegistryEntry(
        description="Member-remove confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_REMOVE_CONFIRM: EventRegistryEntry(
        description="Member removal confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_REMOVE_CANCEL: EventRegistryEntry(
        description="Member-remove confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_LEAVE_OPEN: EventRegistryEntry(
        description="Self-leave confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_LEAVE_CONFIRM: EventRegistryEntry(
        description="Self-removal from UTub confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_LEAVE_CANCEL: EventRegistryEntry(
        description="Self-leave confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_ROLE_CHANGE_SHOWN: EventRegistryEntry(
        description="Grant/revoke co-owner confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_MEMBER_ROLE_CHANGE_CONFIRMED: EventRegistryEntry(
        description="Grant/revoke co-owner change confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_FORM_SUBMIT: EventRegistryEntry(
        description="Form submitted",
        category=EventCategory.UI,
        dimensions={
            "trigger": ("enter_key", "button_click"),
            "form": (
                "url_create",
                "url_title_edit",
                "url_string_edit",
                "utub_create",
                "utub_name_edit",
                "utub_desc_edit",
                "tag_create",
                "member_invite",
                "bulk_copy",
                "transfer_owner",
            ),
        },
    ),
    EventName.UI_FORM_CANCEL: EventRegistryEntry(
        description="Form cancelled/dismissed",
        category=EventCategory.UI,
        dimensions={
            "trigger": ("escape_key", "cancel_button", "outside_click", "navigation"),
            "form": (
                "url_create",
                "url_title_edit",
                "url_string_edit",
                "utub_create",
                "utub_name_edit",
                "utub_desc_edit",
                "tag_create",
                "member_invite",
                "bulk_copy",
                "transfer_owner",
            ),
        },
    ),
    EventName.UI_VALIDATION_ERROR: EventRegistryEntry(
        description="Client-side validation error shown",
        category=EventCategory.UI,
        dimensions={
            "form": (
                "url_create",
                "url_title_edit",
                "url_string_edit",
                "utub_create",
                "utub_name_edit",
                "utub_desc_edit",
                "tag_create",
                "member_invite",
                "login",
                "register",
                "forgot_password",
                "reset_password",
                "email_validation",
            ),
        },
    ),
    EventName.UI_DECK_COLLAPSE: EventRegistryEntry(
        description="Deck collapsed",
        category=EventCategory.UI,
        dimensions={"deck": ("members", "tags", "utubs")},
    ),
    EventName.UI_DECK_EXPAND: EventRegistryEntry(
        description="Deck expanded",
        category=EventCategory.UI,
        dimensions={"deck": ("members", "tags", "utubs")},
    ),
    EventName.UI_LHS_COLLAPSE: EventRegistryEntry(
        description="Left panel collapsed",
        category=EventCategory.UI,
        dimensions={"source": ("seam", "url_header")},
    ),
    EventName.UI_LHS_EXPAND: EventRegistryEntry(
        description="Left panel expanded",
        category=EventCategory.UI,
        dimensions={"source": ("seam", "url_header")},
    ),
    EventName.UI_NAVBAR_DROPDOWN_OPEN: EventRegistryEntry(
        description="Navbar dropdown menu opened",
        category=EventCategory.UI,
    ),
    EventName.UI_NAVBAR_DROPDOWN_CLOSE: EventRegistryEntry(
        description="Navbar dropdown menu closed",
        category=EventCategory.UI,
    ),
    EventName.UI_MOBILE_NAV: EventRegistryEntry(
        description="Mobile navbar section switch",
        category=EventCategory.UI,
        dimensions={
            "target": ("utubs", "urls", "members", "tags"),
            "trigger": ("tap", "history_nav"),
        },
    ),
    EventName.UI_LOGIN_SUBMIT: EventRegistryEntry(
        description="Login form submitted",
        category=EventCategory.UI,
    ),
    EventName.UI_REGISTER_SUBMIT: EventRegistryEntry(
        description="Registration form submitted",
        category=EventCategory.UI,
    ),
    EventName.UI_FORGOT_PASSWORD_SUBMIT: EventRegistryEntry(
        description="Forgot password form submitted",
        category=EventCategory.UI,
    ),
    EventName.UI_AUTH_CANCEL: EventRegistryEntry(
        description=(
            "Auth form (login/register) abandoned via page navigation before "
            "submit; tagged with which form was open and the cancel trigger"
        ),
        category=EventCategory.UI,
        dimensions={
            "form": ("login", "register"),
            "trigger": ("navigation",),
        },
    ),
    EventName.UI_AUTH_FORM_SWITCH: EventRegistryEntry(
        description="Auth form switched",
        category=EventCategory.UI,
        dimensions={"target": ("login", "register", "forgot_password")},
    ),
    EventName.UI_AUTH_MODAL_OPEN: EventRegistryEntry(
        description=(
            "Auth modal opened from initial CTA (navbar/header link) — not a "
            "form-to-form switch"
        ),
        category=EventCategory.UI,
        dimensions={"form": ("login", "register")},
    ),
    EventName.UI_RESET_PASSWORD_SUBMIT: EventRegistryEntry(
        description="Reset-password form submitted",
        category=EventCategory.UI,
    ),
    EventName.UI_EMAIL_VALIDATION_SUBMIT: EventRegistryEntry(
        description=(
            "Email-validation request submitted (manual click or post-register "
            "auto-send)"
        ),
        category=EventCategory.UI,
        dimensions={"trigger": ("manual_click", "auto_after_register")},
    ),
    EventName.UI_CONTACT_SUBMIT: EventRegistryEntry(
        description="Contact form submitted",
        category=EventCategory.UI,
    ),
    EventName.UI_ERROR_PAGE_REFRESH: EventRegistryEntry(
        description="User clicked refresh on the error page",
        category=EventCategory.UI,
    ),
    EventName.UI_RATE_LIMIT_HIT: EventRegistryEntry(
        description="429 rate limit response shown to user",
        category=EventCategory.UI,
    ),
    # UI — Account (settings account tab)
    EventName.UI_ACCOUNT_LOGOUT_EVERYWHERE_OPEN: EventRegistryEntry(
        description="Log-out-everywhere confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_ACCOUNT_LOGOUT_EVERYWHERE_CONFIRM: EventRegistryEntry(
        description="Log-out-everywhere confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_ACCOUNT_LOGOUT_EVERYWHERE_CANCEL: EventRegistryEntry(
        description="Log-out-everywhere confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_ACCOUNT_DELETE_OPEN: EventRegistryEntry(
        description="Account delete-confirm modal opened",
        category=EventCategory.UI,
    ),
    EventName.UI_ACCOUNT_DELETE_CONFIRM: EventRegistryEntry(
        description="Account delete confirmed",
        category=EventCategory.UI,
    ),
    EventName.UI_ACCOUNT_DELETE_CANCEL: EventRegistryEntry(
        description="Account delete-confirm modal dismissed",
        category=EventCategory.UI,
    ),
    EventName.UI_DATA_EXPORT_TRIGGERED: EventRegistryEntry(
        description="Data export triggered from the Privacy & Data panel",
        category=EventCategory.UI,
    ),
    # UI — Onboarding
    EventName.UI_ONBOARDING_TIP_SHOWN: EventRegistryEntry(
        description="Onboarding nudge tooltip auto-shown to a first-time user",
        category=EventCategory.UI,
        dimensions={"tip_id": ("createUtub", "addUrl", "addMember", "addTag")},
    ),
    EventName.UI_ONBOARDING_TIP_DISMISSED: EventRegistryEntry(
        description=(
            "Onboarding nudge tooltip dismissed by a user-driven action (act, "
            "tap-away, or Escape — the `markSeen: true` paths; environment "
            "teardown does not mark seen and intentionally does NOT emit this "
            "event, keeping it a pure user-outcome signal)"
        ),
        category=EventCategory.UI,
        dimensions={"tip_id": ("createUtub", "addUrl", "addMember", "addTag")},
    ),
}


# Derived projections — kept here (alongside the source dict) to avoid a
# circular import via `backend.metrics.events`. `events.py` re-exports both
# names so existing callers keep working unchanged.
EVENT_DESCRIPTIONS: dict[EventName, str] = {
    event_name: entry.description for event_name, entry in EVENT_REGISTRY.items()
}
EVENT_CATEGORY: dict[EventName, EventCategory] = {
    event_name: entry.category for event_name, entry in EVENT_REGISTRY.items()
}
DAILY_BUCKET_EVENTS: frozenset[EventName] = frozenset(
    event_name
    for event_name, entry in EVENT_REGISTRY.items()
    if entry.bucket_seconds == DAILY_BUCKET_SECONDS
)


__all__ = [
    "DAILY_BUCKET_EVENTS",
    "DAILY_BUCKET_SECONDS",
    "EVENT_CATEGORY",
    "EVENT_DESCRIPTIONS",
    "EVENT_REGISTRY",
    "EventRegistryEntry",
]
