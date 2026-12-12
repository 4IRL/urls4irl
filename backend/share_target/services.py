"""Session-stash helpers for the share target (consume once, clear on logout)."""

import time
from dataclasses import dataclass
from typing import Any

from flask import session
from flask_login import current_user

from backend.schemas.users import UtubSummaryListSchema
from backend.share_target.constants import (
    SHARE_TARGET_KIND_LINK,
    SHARE_TARGET_KIND_NO_LINK,
    SHARE_TARGET_OUTCOME_VALID_URL,
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
    ShareKind,
)
from backend.share_target.payload import extract_share_payload
from backend.utils.strings.model_strs import MODELS
from backend.utubs.services.trash_predicates import (
    load_summary_memberships_and_counts,
)


@dataclass(frozen=True)
class PendingShare:
    kind: ShareKind
    url: str
    title: str


def clear_pending_share() -> None:
    """Drop any pending share from the session (a no-op when absent)."""
    session.pop(SHARE_TARGET_SESSION_KEY, None)


def _parse_stash(stash: Any) -> PendingShare | None:
    """Validate a raw stash; any missing, expired or malformed shape yields None."""
    if not isinstance(stash, dict):
        return None

    received_at = stash.get("received_at")
    if isinstance(received_at, bool) or not isinstance(received_at, int):
        return None
    age = int(time.time()) - received_at
    if age > SHARE_TARGET_STASH_MAX_AGE_SECONDS:
        return None

    kind = stash.get("kind")
    if kind == SHARE_TARGET_KIND_NO_LINK:
        return PendingShare(kind=SHARE_TARGET_KIND_NO_LINK, url="", title="")

    if kind != SHARE_TARGET_KIND_LINK:
        return None

    url = stash.get("url")
    title = stash.get("title")
    if not isinstance(url, str) or not isinstance(title, str):
        return None

    revalidated = extract_share_payload(
        url_param=url, text_param=None, title_param=None
    )
    if revalidated.outcome != SHARE_TARGET_OUTCOME_VALID_URL or revalidated.url != url:
        return None

    return PendingShare(kind=SHARE_TARGET_KIND_LINK, url=url, title=title)


def build_share_utub_summaries() -> list[dict[str, Any]]:
    """The caller's UTub summaries (``UtubSummaryListSchema`` aliases), pinned first.

    The stable sort keeps the server's saved ordering within the pinned and unpinned
    groups. The trash count is unused here, so it is not queried.
    """
    rows = load_summary_memberships_and_counts(current_user.id)
    summary = UtubSummaryListSchema.from_user(
        memberships=rows.memberships,
        counts=rows.counts,
        preferences=rows.preferences,
        trash_count=0,
    ).model_dump(by_alias=True)
    return sorted(summary[MODELS.UTUBS], key=lambda utub: not utub[MODELS.IS_PINNED])


def peek_pending_share() -> PendingShare | None:
    """Return the pending share if still usable, without consuming or writing it."""
    return _parse_stash(session.get(SHARE_TARGET_SESSION_KEY))
