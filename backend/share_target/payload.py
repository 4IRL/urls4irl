"""Pure extraction of a shareable link from an OS share-sheet payload.

A leaf module: it imports only the stdlib and constants, never the database,
``current_user`` or the session. It fails closed: any input it cannot prove to be an
http(s) link with a host within the length limit yields ``no_url`` or ``invalid_url``,
never a URL.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from backend.share_target.constants import (
    SHARE_TARGET_MAX_PARAM_LENGTH,
    SHARE_TARGET_OUTCOME_INVALID_URL,
    SHARE_TARGET_OUTCOME_NO_URL,
    SHARE_TARGET_OUTCOME_VALID_URL,
    ShareOutcome,
)
from backend.utils.constants import URL_CONSTANTS

_ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})
_LINK_TOKEN_PATTERN: re.Pattern[str] = re.compile(r"^https?://", re.IGNORECASE)
_LEADING_PUNCTUATION: str = "([{'\""
_TRAILING_PUNCTUATION: str = ".,;:!?)]}'\""
_WHITESPACE_PATTERN: re.Pattern[str] = re.compile(r"\s+")


@dataclass(frozen=True)
class ShareExtraction:
    outcome: ShareOutcome
    url: str | None
    title: str


def _is_acceptable_url(candidate: str) -> bool:
    """True only for an absolute http(s) URL with a host and an allowed length."""
    if not candidate or len(candidate) > URL_CONSTANTS.MAX_URL_LENGTH:
        return False
    if any(ord(char) <= 0x20 or ord(char) == 0x7F for char in candidate):
        return False
    try:
        parts = urlsplit(candidate)
        host = parts.hostname
        has_userinfo = parts.username is not None or parts.password is not None
    except ValueError:
        return False
    return parts.scheme.lower() in _ALLOWED_SCHEMES and bool(host) and not has_userinfo


def _clean_title(*, title_param: str | None, url: str | None) -> str:
    """Collapse whitespace, truncate, and drop a title that merely repeats the URL."""
    if not title_param or url is None:
        return ""
    title = _WHITESPACE_PATTERN.sub(" ", title_param).strip()
    if title == url:
        return ""
    title = title[: URL_CONSTANTS.MAX_URL_TITLE_LENGTH].strip()
    return "" if title == url else title


def extract_share_payload(
    *,
    url_param: str | None,
    text_param: str | None,
    title_param: str | None,
) -> ShareExtraction:
    """Pull the first valid web link out of a share payload.

    Args:
        url_param (str | None): The ``url`` query param (may hold a link).
        text_param (str | None): The ``text`` query param (may embed a link).
        title_param (str | None): The ``title`` query param (prefills the URL title).
    """
    params = (url_param, text_param, title_param)
    if any(
        param is not None and len(param) > SHARE_TARGET_MAX_PARAM_LENGTH
        for param in params
    ):
        return ShareExtraction(
            outcome=SHARE_TARGET_OUTCOME_INVALID_URL, url=None, title=""
        )

    saw_failed_candidate = False

    stripped_url = (url_param or "").strip()
    if stripped_url:
        if _is_acceptable_url(stripped_url):
            return ShareExtraction(
                outcome=SHARE_TARGET_OUTCOME_VALID_URL,
                url=stripped_url,
                title=_clean_title(title_param=title_param, url=stripped_url),
            )
        saw_failed_candidate = True

    for raw_token in (text_param or "").split():
        token = raw_token.lstrip(_LEADING_PUNCTUATION)
        if _LINK_TOKEN_PATTERN.match(token) is None:
            continue
        candidate = token.rstrip(_TRAILING_PUNCTUATION)
        if _is_acceptable_url(candidate):
            return ShareExtraction(
                outcome=SHARE_TARGET_OUTCOME_VALID_URL,
                url=candidate,
                title=_clean_title(title_param=title_param, url=candidate),
            )
        saw_failed_candidate = True

    return ShareExtraction(
        outcome=(
            SHARE_TARGET_OUTCOME_INVALID_URL
            if saw_failed_candidate
            else SHARE_TARGET_OUTCOME_NO_URL
        ),
        url=None,
        title="",
    )
