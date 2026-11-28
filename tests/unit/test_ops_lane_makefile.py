"""Pin that the Makefile keeps no direct Discord sender (host-static).

The Makefile is not copied into the `web` image, so this file skips there and
runs host-side via `make test-host-static` (and in CI's unit job).
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
MAKEFILE: Path = REPO_ROOT / "Makefile"

FORBIDDEN_TOKENS: tuple[str, ...] = (
    "restricted_curl",
    "restricted-curl",
    "discord.com/api/webhooks",
    "notify-test",
    "NOTIFY_TEST_DEFAULT_MSG",
)

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(
        not MAKEFILE.is_file(),
        reason="the Makefile is absent inside the web container",
    ),
]


@pytest.mark.parametrize("token", FORBIDDEN_TOKENS)
def test_makefile_has_no_direct_sender_token(token: str):
    """
    GIVEN the repo Makefile
    WHEN it is scanned for a direct Discord sender token
    THEN the token does not appear.
    """
    assert token not in MAKEFILE.read_text()
