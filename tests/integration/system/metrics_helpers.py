from __future__ import annotations

import json
from typing import Any

import psycopg2
from flask import Flask
from redis import Redis

from backend.extensions.metrics.dimensions import canonicalize_dimensions
from backend.metrics.events import DEVICE_TYPE_DIM_KEY, DeviceType, EventName
from backend.utils.strings.metrics_strs import METRICS_REDIS

IPHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.0 Mobile/15E148 Safari/604.1"
)
WINDOWS_CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

REJECTION_REASON_DIM_KEY = "reason"
STRIPPED_DIM_KEY = "stripped"


DOMAIN_EVENTS_TESTED_ELSEWHERE: frozenset[EventName] = frozenset(
    {
        EventName.ACCOUNT_DELETED,
        EventName.ACCOUNT_SESSIONS_REVOKED,
        EventName.CROSS_UTUB_SEARCH_PERFORMED,
        EventName.DATA_EXPORTED,
        EventName.MEMBER_ADD_CANDIDATES_LOADED,
        EventName.MEMBER_ROLE_CHANGED,
        EventName.OWNERSHIP_TRANSFERRED,
        EventName.URL_ACCESSED,
        EventName.URL_ADDED_TO_UTUB,
        EventName.URL_REMOVED_FROM_UTUB,
        # Covered by tests/integration/short_links/test_mint_short_link_route.py,
        # test_revoke_short_link_route.py and test_resolve_short_link_route.py
        # (counter 0 -> 1).
        EventName.SHORT_LINK_MINTED,
        EventName.SHORT_LINK_RESOLVED,
        EventName.SHORT_LINK_REVOKED,
        # Covered by tests/integration/invite_links/test_create_invite_link_route.py
        # (counter 0 -> 1).
        EventName.INVITE_LINK_CREATED,
        EventName.INVITE_LINK_REVOKED,
        # Covered by tests/integration/invite_links/test_invite_page_metrics.py
        # (counter 0 -> 1).
        EventName.INVITE_LINK_VIEWED,
        # Covered by tests/integration/invite_links/test_invite_page_metrics.py
        # (counter 0 -> 1, state-3 render only).
        EventName.INVITE_LINK_PREVIEW_VIEWED,
        # Covered by tests/integration/utuburls/test_share_target_route.py
        # (one event per /share request, exact dims per outcome x auth_state).
        EventName.SHARE_TARGET_RECEIVED,
        # Covered by tests/integration/utuburls/test_share_target_saved_metric.py.
        EventName.SHARE_TARGET_SAVED,
        # Covered by tests/integration/trash/test_purge_route.py (counter 0 -> 1).
        EventName.URL_PURGED_FROM_TRASH,
        # Covered by test_restore_url_route.py and test_restore_url_to_destination_route.py.
        EventName.URL_RESTORED_FROM_TRASH,
        EventName.URL_STRING_UPDATED,
        EventName.URL_TRACKING_PARAMS_STRIPPED,
        # Covered by tests/integration/trash/test_purge_route.py (counter 0 -> 1).
        EventName.UTUB_PURGED_FROM_TRASH,
        # Covered by tests/integration/trash/test_restore_utub_route.py (counter 0 -> 1).
        EventName.UTUB_RESTORED_FROM_TRASH,
        EventName.UTUB_TAG_CREATED,
        EventName.TAGS_APPLIED_BATCH,
        EventName.TAGS_APPLIED_MULTI_URL,
        EventName.URLS_COPIED_TO_UTUB,
        EventName.URLS_DELETED_FROM_UTUB,
        # Covered by tests/integration/trash/test_empty_trash_route.py (counter 0 -> 1).
        EventName.URLS_EMPTIED_FROM_TRASH,
        EventName.UTUBS_EMPTIED_FROM_TRASH,
        EventName.REGISTER_SUCCESS,
        EventName.REGISTER_REJECTED,
        EventName.LOGIN_SUCCESS,
        EventName.LOGIN_FAILURE,
        EventName.EMAIL_VERIFIED,
        EventName.PASSWORD_RESET_REQUESTED,
        EventName.PASSWORD_RESET_COMPLETED,
        EventName.URL_CREATE_REJECTED,
        EventName.OAUTH_IDENTITY_LINKED,
        EventName.OAUTH_IDENTITY_UNLINKED,
    }
)
"""DOMAIN events whose pipeline coverage lives in dedicated per-route emit tests.

URL_ACCESSED and the URL_*/UTUB_TAG_CREATED events fire from URL/tag service
flows that the shared system-level seed does not exercise; the auth lifecycle
events (REGISTER_SUCCESS, LOGIN_SUCCESS, LOGIN_FAILURE, EMAIL_VERIFIED,
PASSWORD_RESET_*) fire from unauthenticated splash routes that the
authenticated test fixture cannot reach. The rejection events
(REGISTER_REJECTED, URL_CREATE_REJECTED) fire only on the register / URL-create
failure branches, which the shared authenticated success-path seed never
drives — each has its own per-cause emit test under
tests/integration/splash/ and tests/integration/utuburls/.
CROSS_UTUB_SEARCH_PERFORMED fires only from the /search service flow, which the
shared seed does not exercise; its per-dimension emit test lives under
tests/integration/search/. URL_TRACKING_PARAMS_STRIPPED fires only from the URL
create/update service flows, not the shared seed; its per-dimension emit tests
live under tests/integration/utuburls/. TAGS_APPLIED_BATCH fires only from the batch
tag-apply service flow, which the shared seed does not exercise; its per-batch
emit test lives under tests/integration/utubtags/. TAGS_APPLIED_MULTI_URL fires
only from the multi-URL bulk tag-apply service flow, which the shared seed does
not exercise; its per-request emit test lives under
tests/integration/utubtags/test_apply_tags_to_urls_route.py. URLS_COPIED_TO_UTUB
fires only from the bulk URL-copy service flow (copying selected URLs from one
UTub into another), which the shared success-path seed does not drive; its
per-flow emit tests live under
tests/integration/utuburls/test_copy_urls_to_multi_utub_service.py.
URLS_DELETED_FROM_UTUB fires only from the bulk URL-delete service flow
(deleting selected URLs from the active UTub), which the shared success-path
seed does not drive; its per-flow emit test lives under
tests/integration/utuburls/test_bulk_delete_urls_route.py (added in Step 4).
OAUTH_IDENTITY_LINKED and
OAUTH_IDENTITY_UNLINKED fire only from the authenticated OAuth link/unlink
service flows (settings-initiated link requiring a password re-auth or an OAuth
provider round-trip, and the collision confirm-link path), which the shared
success-path seed cannot drive; their per-flow emit tests live under
tests/integration/account_and_settings/test_oauth_linking.py and
tests/integration/splash/test_oauth_confirm_link.py. ACCOUNT_DELETED fires only
from the authenticated self-service account-removal Settings flow (a
current-password re-auth, then a GDPR erasure), which the shared success-path
seed does not drive; its per-flow emit test lives under
tests/integration/account_and_settings/test_account_delete.py.
ACCOUNT_SESSIONS_REVOKED fires only from the authenticated self-service
"log out everywhere" Settings flow (a session revocation that bumps
sessions_invalidated_at and revokes refresh tokens), which the shared
success-path seed does not drive; its per-flow emit test lives under
tests/integration/account_and_settings/test_logout_everywhere.py. DATA_EXPORTED
fires only from the authenticated self-service data-export Settings flow (a
non-mutating read that serializes every UTub the user belongs to to a
downloadable JSON file), which the shared success-path seed does not drive; its
per-flow emit test lives under
tests/integration/account_and_settings/test_data_export.py.
MEMBER_ADD_CANDIDATES_LOADED fires only from the co-member candidate-search
endpoint, which the shared success-path seed does not call; its per-route emit
tests live under
tests/integration/utubmembers/test_co_member_candidates_metrics.py and
tests/functional/members_ui/test_members_metrics_ui.py.
MEMBER_ROLE_CHANGED fires only from the owner-only grant/revoke co-owner
endpoint, which the shared success-path seed does not call; its per-route emit
tests (grant, revoke, and no-op-no-emit) live under
tests/integration/utubmembers/test_modify_member_role_route.py.
OWNERSHIP_TRANSFERRED fires only from the owner-only ownership-transfer endpoint
(reassigning utub_creator to a chosen member, promoting them to CREATOR and
demoting the outgoing owner to CO_CREATOR), which the shared success-path seed
does not call; its per-route emit test lives under
tests/integration/utubmembers/test_transfer_ownership_route.py (added in Step 3).
Each excluded
event has its own per-route emit test under tests/integration/<feature>/ and
flushes through the same pipeline, so the end-to-end invariant is still covered.
"""


def find_counter_keys(metrics_redis: Redis, event: EventName) -> list[bytes]:
    pattern = f"{METRICS_REDIS.COUNTER_KEY_PREFIX}*:{event.value}:*"
    return list(metrics_redis.scan_iter(match=pattern))


def build_pg_conn(app: Flask) -> Any:
    return psycopg2.connect(app.config["SQLALCHEMY_DATABASE_URI"])


def truncate_metrics_tables(pg_conn: Any) -> None:
    with pg_conn.cursor() as cursor:
        cursor.execute('TRUNCATE TABLE "AnonymousMetrics" RESTART IDENTITY CASCADE')
    pg_conn.commit()


def truncate_gauges_tables(pg_conn: Any) -> None:
    with pg_conn.cursor() as cursor:
        cursor.execute('TRUNCATE TABLE "AnonymousGauges" RESTART IDENTITY CASCADE')
    pg_conn.commit()


def count_counter_keys(metrics_redis: Redis, event: EventName) -> int:
    return len(find_counter_keys(metrics_redis, event))


def sum_counter_values(metrics_redis: Redis, event: EventName) -> int:
    """Sum the integer values of every counter key for `event`.

    Counter keys are stored via Redis ``INCR``, so multiple emits that share
    identical dimensions collapse into a single key whose value carries the
    increment count. Use this (not ``count_counter_keys``) when asserting the
    total number of times an event fired regardless of dimension cardinality.
    """
    total = 0
    for counter_key in find_counter_keys(metrics_redis, event):
        raw_value = metrics_redis.get(counter_key)
        if raw_value is not None:
            total += int(raw_value)
    return total


def parse_dims(counter_key: bytes) -> dict:
    """Extract the trailing canonical-dims JSON segment from a counter key.

    Key shape: `metrics:counter:<bucket>:<event_name>:<canonical_dims_json>`
    The JSON segment is everything after the 4th colon — split with
    `maxsplit=4` so a `:` inside the JSON does not corrupt the parse.
    """
    decoded = counter_key.decode("utf-8")
    parts = decoded.split(":", 4)
    return json.loads(parts[4])


def build_counter_key(bucket_epoch: int, event_value: str, dims: dict) -> str:
    canonical = json.dumps(dims, sort_keys=True, separators=(",", ":"))
    return f"{METRICS_REDIS.COUNTER_KEY_PREFIX}{bucket_epoch}:{event_value}:{canonical}"


def truncate_latency_tables(pg_conn: Any) -> None:
    with pg_conn.cursor() as cursor:
        cursor.execute(
            'TRUNCATE TABLE "AnonymousLatencySamples" RESTART IDENTITY CASCADE'
        )
    pg_conn.commit()


def truncate_latency_rollup_tables(pg_conn: Any) -> None:
    with pg_conn.cursor() as cursor:
        cursor.execute(
            'TRUNCATE TABLE "AnonymousLatencyDailyRollups" RESTART IDENTITY CASCADE'
        )
    pg_conn.commit()


def find_latency_keys(metrics_redis: Redis, metric_value: str) -> list[bytes]:
    pattern = f"{METRICS_REDIS.LATENCY_KEY_PREFIX}*:{metric_value}:*"
    return list(metrics_redis.scan_iter(match=pattern))


def build_latency_key(
    bucket_epoch: int,
    metric_value: str,
    endpoint: str,
    method: str,
    device_type: DeviceType,
) -> str:
    """Build a 7-segment latency Redis key.

    Format: ``metrics:latency:<bucket_epoch>:<metric_value>:<endpoint>:<method>:<canonical_device_dims_json>``
    where ``canonical_device_dims_json`` holds only ``device_type`` (endpoint and
    method are separate key segments, not embedded in the JSON dims).
    """
    canonical_device_dims = canonicalize_dimensions({DEVICE_TYPE_DIM_KEY: device_type})
    return (
        f"{METRICS_REDIS.LATENCY_KEY_PREFIX}{bucket_epoch}:{metric_value}:"
        f"{endpoint}:{method}:{canonical_device_dims}"
    )
