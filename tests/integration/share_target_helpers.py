"""Shared helpers for asserting the /home share handoff in integration tests."""

from __future__ import annotations

import json
import re
from typing import Any

_SHARE_DATA_PATTERN = re.compile(
    r'<script id="share-data" type="application/json">(.*?)</script>', re.DOTALL
)


def parse_share_data(page: str) -> dict[str, Any] | None:
    """The decoded ``#share-data`` JSON block of a rendered /home page.

    Fails the test when the block is missing: /home must always emit it.
    """
    match = _SHARE_DATA_PATTERN.search(page)
    assert match is not None, "/home did not render #share-data"
    decoded = json.loads(match.group(1))
    assert decoded is None or isinstance(decoded, dict)
    return decoded


def has_share_banner(page: str) -> bool:
    return 'id="ShareTargetBanner"' in page


def has_share_notice(page: str) -> bool:
    return 'id="ShareNoLinkNotice"' in page
