# TEMPORARY CI evidence for plan urls4irl/faster-ci (Step 1). Throwaway: this
# file will be removed. It fails only on the GitHub Actions invite_links_ui leg
# and passes everywhere else (local runs, the bot push gate).
import os

import pytest

pytestmark = pytest.mark.invite_links_ui


def test_throwaway_gate_red_ui() -> None:
    if (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("GITHUB_TEST_MARKER") == "invite_links_ui"
    ):
        pytest.fail("throwaway faster-ci evidence: intentional red on invite_links_ui")
