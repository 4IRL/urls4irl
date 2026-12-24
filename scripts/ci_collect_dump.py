"""pytest plugin that dumps every collected test's marker names as JSON.

Loaded with `-p scripts.ci_collect_dump`; writes `{nodeid: sorted marker names}`
to the path in `U4I_CI_COLLECT_DUMP`. Marker names come from `item.iter_markers()`,
the same expression the `tests/conftest.py` UI selector uses. The parity test and
`ci_ui_legs --check` both call `collect_item_markers`.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

DUMP_ENV_VAR = "U4I_CI_COLLECT_DUMP"
_SCRUBBED_ENV_VARS = ("GITHUB_TEST_MARKER", "GITHUB_TEST_SHARD")


def pytest_collection_finish(session: pytest.Session) -> None:
    dump_path = os.environ.get(DUMP_ENV_VAR)
    if not dump_path:
        return
    dump = {
        item.nodeid: sorted({marker.name for marker in item.iter_markers()})
        for item in session.items
    }
    Path(dump_path).write_text(json.dumps(dump))


def collect_item_markers(
    repo_root: Path, target: str = "tests/functional"
) -> dict[str, list[str]]:
    """Run one collect-only pytest over `target` and return `{nodeid: marker names}`.

    The child env drops `GITHUB_TEST_MARKER`/`GITHUB_TEST_SHARD` so the conftest
    selector cannot deselect anything. A non-zero exit or unreadable dump raises.
    """
    env = {
        key: value for key, value in os.environ.items() if key not in _SCRUBBED_ENV_VARS
    }
    with tempfile.TemporaryDirectory(prefix="u4i-collect-dump-") as scratch:
        dump_path = Path(scratch) / "dump.json"
        env[DUMP_ENV_VAR] = str(dump_path)
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-o",
                "addopts=",
                "--collect-only",
                "-q",
                "-p",
                "no:cacheprovider",
                "-p",
                "scripts.ci_collect_dump",
                target,
            ],
            cwd=repo_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"collect-only exited {completed.returncode}:\n"
                f"{completed.stdout[-2000:]}\n{completed.stderr}"
            )
        try:
            return json.loads(dump_path.read_text())
        except (OSError, ValueError) as error:
            raise RuntimeError(
                f"collect dump unreadable ({error}):\n{completed.stderr}"
            ) from error
