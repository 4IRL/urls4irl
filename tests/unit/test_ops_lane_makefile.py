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


def test_makefile_has_the_ops_tally_target_and_phony_entry():
    """
    GIVEN the repo Makefile
    WHEN it is scanned for the weekly-tally manual-run target
    THEN an `ops-tally:` target exists, runs the tally script, and is in .PHONY.
    """
    lines = MAKEFILE.read_text().splitlines()
    target_index = next(
        (index for index, line in enumerate(lines) if line.startswith("ops-tally:")),
        None,
    )
    assert target_index is not None
    assert "/app/notifs_ops_tally.py" in lines[target_index + 1]
    phony_lines = [line for line in lines if line.startswith(".PHONY:")]
    assert any("ops-tally" in line.split() for line in phony_lines)


@pytest.mark.parametrize("token", FORBIDDEN_TOKENS)
def test_makefile_has_no_direct_sender_token(token: str):
    """
    GIVEN the repo Makefile
    WHEN it is scanned for a direct Discord sender token
    THEN the token does not appear.
    """
    assert token not in MAKEFILE.read_text()
