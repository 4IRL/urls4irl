"""Unit tests for the pure share-payload extractor."""

import pytest

from backend.share_target.constants import SHARE_TARGET_MAX_PARAM_LENGTH
from backend.share_target.payload import ShareExtraction, extract_share_payload
from backend.utils.constants import URL_CONSTANTS

pytestmark = pytest.mark.unit

LINK = "https://example.com/article"


def _extract(
    *, url: str | None = None, text: str | None = None, title: str | None = None
) -> ShareExtraction:
    return extract_share_payload(url_param=url, text_param=text, title_param=title)


def _url_of_length(length: int) -> str:
    prefix = "https://example.com/"
    return prefix + "a" * (length - len(prefix))


def test_url_param_wins_over_text() -> None:
    result = _extract(url=LINK, text="look https://other.example/x")
    assert result.outcome == "valid_url"
    assert result.url == LINK


def test_url_param_is_stripped() -> None:
    assert _extract(url=f"  {LINK}\n").url == LINK


def test_link_inside_text_has_trailing_punctuation_stripped() -> None:
    result = _extract(text=f"Check this out ({LINK}).")
    assert result.outcome == "valid_url"
    assert result.url == LINK


@pytest.mark.parametrize("trailing", [".", ",", ";", ":", "!", "?", ")", "]", "}", "'"])
def test_each_trailing_punctuation_is_stripped(trailing: str) -> None:
    assert _extract(text=f"see {LINK}{trailing}").url == LINK


def test_first_valid_link_in_text_wins() -> None:
    result = _extract(
        text="https:///bad then https://a.example/1 and https://b.example"
    )
    assert result.url == "https://a.example/1"


def test_invalid_url_param_falls_back_to_a_valid_link_in_text() -> None:
    result = _extract(url="javascript:alert(1)", text=LINK)
    assert result.outcome == "valid_url"
    assert result.url == LINK


@pytest.mark.parametrize(
    "bad",
    [
        "javascript:alert(1)",
        "data:text/html,<b>x</b>",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "example.com/path",
        "www.example.com",
        "https:///path-only",
        "http://",
        "https://[::1",
        "https://user:pw@example.com/",
        "https://example.com/a b",
        "https://example.com/a\tb",
        "https://example.com/\x00",
    ],
)
def test_non_http_or_hostless_url_param_is_invalid(bad: str) -> None:
    result = _extract(url=bad)
    assert result.outcome == "invalid_url"
    assert result.url is None
    assert result.title == ""


def test_hostless_http_token_in_text_is_invalid() -> None:
    assert _extract(text="see https:/// now").outcome == "invalid_url"


def test_text_without_a_link_is_no_url() -> None:
    assert _extract(text="just some words, no link").outcome == "no_url"


def test_scheme_less_text_is_no_url() -> None:
    assert _extract(text="visit example.com today").outcome == "no_url"


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_empty_or_missing_params_are_no_url(empty: str | None) -> None:
    result = _extract(url=empty, text=empty, title=empty)
    assert result == ShareExtraction(outcome="no_url", url=None, title="")


def test_url_at_the_length_limit_is_valid() -> None:
    url = _url_of_length(URL_CONSTANTS.MAX_URL_LENGTH)
    assert len(url) == 8000
    assert _extract(url=url).url == url


def test_url_over_the_length_limit_is_invalid() -> None:
    url = _url_of_length(URL_CONSTANTS.MAX_URL_LENGTH + 1)
    assert _extract(url=url).outcome == "invalid_url"


def test_oversize_text_param_is_invalid() -> None:
    text = "x" * (SHARE_TARGET_MAX_PARAM_LENGTH + 1) + f" {LINK}"
    assert _extract(text=text).outcome == "invalid_url"


def test_oversize_title_param_is_invalid() -> None:
    title = "t" * (SHARE_TARGET_MAX_PARAM_LENGTH + 1)
    assert _extract(url=LINK, title=title).outcome == "invalid_url"


def test_param_at_the_param_limit_is_accepted() -> None:
    title = "t" * SHARE_TARGET_MAX_PARAM_LENGTH
    result = _extract(url=LINK, title=title)
    assert result.outcome == "valid_url"
    assert len(result.title) == URL_CONSTANTS.MAX_URL_TITLE_LENGTH


def test_title_whitespace_is_collapsed_and_trimmed() -> None:
    result = _extract(url=LINK, title="  A \n  great\t\tpage  ")
    assert result.title == "A great page"


def test_title_is_truncated_to_the_limit() -> None:
    result = _extract(url=LINK, title="x" * 250)
    assert result.title == "x" * URL_CONSTANTS.MAX_URL_TITLE_LENGTH


def test_title_equal_to_the_url_is_dropped() -> None:
    assert _extract(url=LINK, title=LINK).title == ""
    assert _extract(url=LINK, title=f"  {LINK}  ").title == ""


def test_title_equal_to_the_link_extracted_from_text_is_dropped() -> None:
    assert _extract(text=f"{LINK}.", title=LINK).title == ""


def test_title_is_empty_when_absent() -> None:
    assert _extract(url=LINK).title == ""


def test_title_is_empty_when_there_is_no_valid_url() -> None:
    assert _extract(text="no link", title="A title").title == ""
