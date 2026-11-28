"""Wiring test: the ops-alert delivery tally is shipped and scheduled weekly.

Reads the workflow Dockerfile and crontab as text so a missing or commented-out
COPY / chmod / cron line fails the build instead of silently never running.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
_DOCKERFILE: Path = _PROJECT_ROOT / "docker" / "Dockerfile.Workflow"
_CRONTAB: Path = _PROJECT_ROOT / "docker" / "crontab.workflow"
_SCRIPT_NAME: str = "notifs_ops_tally.py"


def _active_lines(path: Path) -> list[str]:
    return [
        stripped
        for stripped in (line.strip() for line in path.read_text().splitlines())
        if stripped and not stripped.startswith("#")
    ]


def test_dockerfile_copies_the_tally_script():
    """
    GIVEN docker/Dockerfile.Workflow
    WHEN its active lines are scanned
    THEN a COPY of notifs_ops_tally.py into /app exists.
    """
    assert any(
        line.startswith("COPY")
        and f"scripts/{_SCRIPT_NAME}" in line
        and f"/app/{_SCRIPT_NAME}" in line
        for line in _active_lines(_DOCKERFILE)
    )


def test_dockerfile_marks_the_tally_script_executable():
    """
    GIVEN docker/Dockerfile.Workflow
    WHEN its active lines are scanned
    THEN a chmod +x of /app/notifs_ops_tally.py exists.
    """
    assert any(
        f"chmod +x /app/{_SCRIPT_NAME}" in line for line in _active_lines(_DOCKERFILE)
    )


def test_crontab_runs_the_tally_weekly_on_sunday_at_0630():
    """
    GIVEN docker/crontab.workflow
    WHEN its non-comment lines are scanned
    THEN a schedule line `30 6 * * 0` runs /app/notifs_ops_tally.py with the
    env dump sourced and its output appended to the tally log.
    """
    matching = [
        line
        for line in _active_lines(_CRONTAB)
        if f"/app/{_SCRIPT_NAME}" in line and line.startswith("30 6 * * 0 ")
    ]
    assert len(matching) == 1
    assert ". /app/container_environment" in matching[0]
    assert ">> /app/workflow_logs/notifs-ops-tally.log 2>&1" in matching[0]


def test_dockerfile_still_ships_the_client_the_tally_imports():
    """
    GIVEN the tally imports scripts.notifs_hub at runtime
    WHEN docker/Dockerfile.Workflow is scanned
    THEN notifs_hub.py is copied to /app/scripts/ (next to /app/notifs_ops_tally.py).
    """
    assert any(
        line.startswith("COPY") and "/app/scripts/notifs_hub.py" in line
        for line in _active_lines(_DOCKERFILE)
    )
