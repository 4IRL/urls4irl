"""The single login ``next`` target the share screen owns (``/share/add``).

Stateless and fail closed: only the exact path built from ``url_for`` matches; no
query, fragment, trailing slash or stash lookup is involved, and input is never echoed.
"""

from __future__ import annotations

from flask import url_for

from backend.utils.all_routes import ROUTES


def share_add_path() -> str:
    """The bare ``/share/add`` path rebuilt from the route, never from input."""
    return url_for(ROUTES.SHARE_TARGET.SHARE_ADD)


def is_share_add_next(value: object) -> bool:
    """True only when ``value`` is exactly the ``/share/add`` path."""
    return isinstance(value, str) and value == share_add_path()
