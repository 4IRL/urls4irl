"""Session-stash helpers for the share target (consume once, clear on logout)."""

import time
from dataclasses import dataclass
from typing import Any, Literal

from flask import session

from backend.share_target.constants import (
    SHARE_TARGET_KIND_LINK,
    SHARE_TARGET_KIND_NO_LINK,
    SHARE_TARGET_SESSION_KEY,
    SHARE_TARGET_STASH_MAX_AGE_SECONDS,
)
from backend.share_target.payload import extract_share_payload


@dataclass(frozen=True)
class PendingShare:
    kind: Literal["link", "no_link"]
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
        return PendingShare(kind="no_link", url="", title="")

    if kind != SHARE_TARGET_KIND_LINK:
        return None

    url = stash.get("url")
    title = stash.get("title")
    if not isinstance(url, str) or not isinstance(title, str):
        return None

    revalidated = extract_share_payload(
        url_param=url, text_param=None, title_param=None
    )
    if revalidated.outcome != "valid_url" or revalidated.url != url:
        return None

    return PendingShare(kind="link", url=url, title=title)


def peek_pending_share() -> PendingShare | None:
    """Return the pending share if still usable, without consuming or writing it."""
    return _parse_stash(session.get(SHARE_TARGET_SESSION_KEY))


def pop_pending_share() -> PendingShare | None:
    """Pop the pending share unconditionally and return it if it is still usable."""
    return _parse_stash(session.pop(SHARE_TARGET_SESSION_KEY, None))
