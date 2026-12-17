"""Per-process cache for the admin nav's "Webhooks" badge count.

The badge shows how many hub destinations still have no webhook URL. Every admin
page renders the nav, so the count is cached per worker process: a success for
60 seconds and a failed or unreadable lookup (stored as the ``None`` unknown
marker) for 15 seconds, so a hub outage costs at most one short-timeout call per
15 seconds per process. Another worker's badge can be up to 60 seconds stale
after a save.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Final, Sequence

from backend.schemas.webhooks import WebhookDestinationView

SUCCESS_TTL_SECONDS: Final[float] = 60.0
UNKNOWN_TTL_SECONDS: Final[float] = 15.0


@dataclass(frozen=True)
class CachedCount:
    """A live cache entry. ``count`` is ``None`` for the unknown marker."""

    count: int | None


_lock = threading.Lock()
_entry: CachedCount | None = None
_expires_at: float = 0.0


def _now() -> float:
    return time.monotonic()


def count_not_set_up(views: Sequence[WebhookDestinationView | None]) -> int | None:
    """Number of destinations with no URL, or ``None`` (unknown).

    ``None`` entries stand for a destination missing from the hub's list. The
    result is unknown when any destination is missing or any view is unknown,
    so a half-read page never claims a count it cannot back.
    """
    if not views:
        return None
    count = 0
    for view in views:
        if view is None or view.display_state == "unknown":
            return None
        if view.pending:
            count += 1
    return count


def get_count() -> CachedCount | None:
    """The live cache entry, or ``None`` when absent or expired."""
    with _lock:
        if _entry is None or _now() >= _expires_at:
            return None
        return _entry


def store(count_or_unknown: int | None) -> None:
    """Cache a count (60 s) or the ``None`` unknown marker (15 s)."""
    global _entry, _expires_at
    ttl = UNKNOWN_TTL_SECONDS if count_or_unknown is None else SUCCESS_TTL_SECONDS
    with _lock:
        _entry = CachedCount(count=count_or_unknown)
        _expires_at = _now() + ttl


def invalidate() -> None:
    """Drop the entry so the next admin page re-reads the hub."""
    global _entry, _expires_at
    with _lock:
        _entry = None
        _expires_at = 0.0
