"""Parity between the markers declared in `pytest.ini` and the CI integration matrix.

A marker declared in `pytest.ini` without a `Tests-Integration` matrix row in
`.github/workflows/test.yml` is silently never run in CI. This test fails the moment
that happens, instead of waiting for a real CI run to notice.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.affected_markers import (
    PYTEST_INI,
    REPO_ROOT,
    UI_SUFFIX,
    _applied_marks,
    read_declared_markers,
)
from scripts.ci_collect_dump import collect_item_markers
from scripts.ci_module_weights import WEIGHTS_PATH
from scripts.ci_ui_legs import (
    UI_LEG_PRIORITY,
    load_weights,
    owner_marker,
    parse_shard,
    selects,
    shard_modules,
)

pytestmark = pytest.mark.unit

TEST_WORKFLOW: Path = REPO_ROOT / ".github" / "workflows" / "test.yml"


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_every_declared_integration_marker_has_a_ci_matrix_row() -> None:
    """
    GIVEN the markers declared in pytest.ini
    WHEN they are compared with the Tests-Integration matrix in test.yml
    THEN every non-UI marker has a matrix row, so CI actually runs it
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    matrix_rows: list[list[object]] = workflow["jobs"]["Tests-Integration"]["strategy"][
        "matrix"
    ]["worker"]
    matrix_markers: set[str] = {str(row[1]) for row in matrix_rows}

    integration_markers: set[str] = {
        marker
        for marker in read_declared_markers(PYTEST_INI)
        if not marker.endswith(UI_SUFFIX)
    }

    missing = sorted(integration_markers - matrix_markers)
    assert not missing, (
        f"pytest.ini markers with no Tests-Integration matrix row in {TEST_WORKFLOW.name}: "
        f"{missing}"
    )


def _ui_matrix_rows(workflow: dict) -> list[tuple[str, int, int]]:
    """`(marker, shard index, shard count)` per Tests-UI row; no 4th element is 1/1."""
    rows = workflow["jobs"]["Tests-UI"]["strategy"]["matrix"]["worker"]
    parsed: list[tuple[str, int, int]] = []
    for row in rows:
        marker = str(row[1])
        shard = parse_shard(str(row[3])) if len(row) > 3 else (1, 1)
        parsed.append((marker, shard[0], shard[1]))
    return parsed


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_ui_matrix_shard_columns_are_well_formed() -> None:
    """
    GIVEN the Tests-UI matrix rows
    WHEN each row's shard is read
    THEN it is i/n with 1<=i<=n, rows of one marker agree on n, and no (marker, i) repeats
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    rows = workflow["jobs"]["Tests-UI"]["strategy"]["matrix"]["worker"]
    for row in rows:
        if len(row) > 3:
            parse_shard(str(row[3]))  # raises ValueError on a malformed value

    by_marker: dict[str, list[tuple[int, int]]] = {}
    for marker, index, count in _ui_matrix_rows(workflow):
        by_marker.setdefault(marker, []).append((index, count))
    for marker, shards in by_marker.items():
        counts = {count for _, count in shards}
        indices = [index for index, _ in shards]
        assert len(counts) == 1, f"{marker}: rows disagree on shard count {counts}"
        assert len(indices) == len(set(indices)), f"{marker}: repeated shard {indices}"
        assert sorted(indices) == list(range(1, counts.pop() + 1)), (
            f"{marker}: shards {indices} are not 1..n"
        )


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_every_ui_test_runs_in_exactly_one_ci_leg() -> None:
    """
    GIVEN the Tests-UI matrix, the real weights and one collect-only run of tests/functional
    WHEN each UI test is checked against every (marker, shard) row
    THEN it is selected by exactly one leg, every row selects at least one test, and every
         declared *_ui marker has a priority entry and a matrix row
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    rows = _ui_matrix_rows(workflow)
    matrix_markers = {marker for marker, _, _ in rows}

    declared_ui = {
        marker
        for marker in read_declared_markers(PYTEST_INI)
        if marker.endswith(UI_SUFFIX)
    }
    assert declared_ui <= set(UI_LEG_PRIORITY), (
        f"declared *_ui markers missing from UI_LEG_PRIORITY: "
        f"{sorted(declared_ui - set(UI_LEG_PRIORITY))}"
    )
    assert set(UI_LEG_PRIORITY) <= matrix_markers, (
        f"UI_LEG_PRIORITY markers with no Tests-UI row: "
        f"{sorted(set(UI_LEG_PRIORITY) - matrix_markers)}"
    )

    functional_root = REPO_ROOT / "tests" / "functional"
    for test_file in sorted(functional_root.rglob("test_*.py")):
        file_ui_markers = {
            mark
            for mark in _applied_marks(test_file.read_text())
            if mark.endswith(UI_SUFFIX)
        }
        if not file_ui_markers:
            continue
        assert file_ui_markers & matrix_markers, (
            f"{test_file.relative_to(REPO_ROOT)} carries UI markers "
            f"{sorted(file_ui_markers)} with no Tests-UI row"
        )

    item_markers = collect_item_markers(REPO_ROOT)
    weights = load_weights(WEIGHTS_PATH)
    ui_items = {
        nodeid: set(names)
        for nodeid, names in item_markers.items()
        if owner_marker(names) is not None
    }
    assert ui_items, "no UI tests collected; the parity check would pass vacuously"

    shard_counts: dict[str, int] = {}
    for marker, _, count in rows:
        shard_counts[marker] = count
    hits: dict[str, list[tuple[str, int]]] = {nodeid: [] for nodeid in ui_items}
    selected_per_row: dict[tuple[str, int], int] = {}
    for marker, count in shard_counts.items():
        owned_modules = {
            nodeid.split("::")[0]
            for nodeid, names in ui_items.items()
            if owner_marker(names) == marker
        }
        shard_sets = shard_modules(owned_modules, weights, count)
        for index in range(1, count + 1):
            selected_per_row[(marker, index)] = 0
            for nodeid, names in ui_items.items():
                if selects(
                    names, nodeid.split("::")[0], marker, index, shard_sets[index]
                ):
                    hits[nodeid].append((marker, index))
                    selected_per_row[(marker, index)] += 1

    unowned = sorted(nodeid for nodeid, legs in hits.items() if not legs)
    duplicated = sorted(nodeid for nodeid, legs in hits.items() if len(legs) > 1)
    assert not unowned, f"UI tests in no CI leg: {unowned[:10]} ({len(unowned)} total)"
    assert not duplicated, (
        f"UI tests in several CI legs: {duplicated[:10]} ({len(duplicated)} total)"
    )
    empty_rows = sorted(
        row for row, selected in selected_per_row.items() if not selected
    )
    assert not empty_rows, f"Tests-UI rows that select no test: {empty_rows}"


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_ui_tests_gate_job_shape() -> None:
    """
    GIVEN the test.yml workflow
    WHEN the Tests-UI-Gate job is parsed
    THEN it is named 'UI Tests Gate', needs Tests-UI, runs always and checks the Tests-UI result
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    gate = workflow["jobs"]["Tests-UI-Gate"]

    assert gate["name"] == "UI Tests Gate"
    assert gate["needs"] == "Tests-UI"
    assert gate["if"] == "always()"
    assert "needs.Tests-UI.result" in str(gate["steps"])
    assert '== "success"' in str(gate["steps"])


# Leg display names before sharding: each must still be the shard-1 row's name.
BASELINE_UI_LEG_NAMES: dict[str, str] = {
    "splash_ui": "UI Splash Functional Tests",
    "home_ui": "UI Home Functional Tests",
    "utubs_ui": "UI UTub Functional Tests",
    "members_ui": "UI Member Functional Tests",
    "urls_ui": "UI URL Functional Tests",
    "create_urls_ui": "UI Create URL Functional Tests",
    "update_urls_ui": "UI Update URL Functional Tests",
    "tags_ui": "UI Tags Functional Tests",
    "mobile_ui": "UI Mobile Functional Tests",
    "metrics_ui": "UI Metrics Dashboard Functional Tests",
    "settings_ui": "UI Settings Functional Tests",
    "search_ui": "UI Cross-UTub Search Functional Tests",
    "admin_ui": "UI Admin Functional Tests",
    "admin_webhooks_ui": "UI Admin Webhooks Functional Tests",
    "trash_ui": "UI Trash Functional Tests",
    "invite_links_ui": "UI Invite Links Functional Tests",
}


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_ui_matrix_keeps_baseline_names_and_names_extra_shards() -> None:
    """
    GIVEN the Tests-UI matrix
    WHEN each row's display name is read
    THEN shard 1 keeps the baseline leg name and shard i>1 is '<old name> (part i/n)'
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    rows = workflow["jobs"]["Tests-UI"]["strategy"]["matrix"]["worker"]
    names: dict[tuple[str, int], str] = {}
    for row in rows:
        shard = parse_shard(str(row[3])) if len(row) > 3 else (1, 1)
        names[(str(row[1]), shard[0])] = str(row[0])
        marker = str(row[1])
        base = BASELINE_UI_LEG_NAMES[marker]
        expected = base if shard[0] == 1 else f"{base} (part {shard[0]}/{shard[1]})"
        assert row[0] == expected, f"{marker} shard {shard}: {row[0]!r} != {expected!r}"
    for marker, base in BASELINE_UI_LEG_NAMES.items():
        assert names.get((marker, 1)) == base, f"baseline leg name {base!r} is gone"
    assert len(set(names.values())) == len(names), "two Tests-UI rows share a name"


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_ui_shard_env_and_artifact_name_are_per_shard() -> None:
    """
    GIVEN the Tests-UI job steps
    WHEN the shard and artifact steps are read
    THEN GITHUB_TEST_SHARD and SHARD_TAG come from matrix.worker[3] ('/' -> 'of') and the
         failure artifact name embeds the tag, so no two shards upload the same name
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    steps = workflow["jobs"]["Tests-UI"]["steps"]
    shard_step = next(step for step in steps if step.get("name") == "Set test shard")
    assert "GITHUB_TEST_SHARD=${{ matrix.worker[3] }}" in shard_step["run"]
    assert 'shard="${{ matrix.worker[3] }}"' in shard_step["run"]
    assert 'SHARD_TAG=${shard//\\//of}" >> "$GITHUB_ENV"' in shard_step["run"]
    upload = next(
        step for step in steps if step.get("name") == "Upload UI failure artifacts"
    )
    assert (
        upload["with"]["name"]
        == "ui-failure-artifacts-${{ matrix.worker[1] }}-${{ env.SHARD_TAG }}"
    )


@pytest.mark.skipif(
    not TEST_WORKFLOW.exists(),
    reason=".github is not mounted in web; runs on the host and in CI",
)
def test_ui_run_tests_step_does_not_suppress_the_exit_code() -> None:
    """
    GIVEN the Tests-UI 'Run tests' step and job
    WHEN their text is read
    THEN nothing swallows pytest's exit code (no '|| true', no continue-on-error), so a
         leg that selects zero tests (exit 5) still fails
    """
    workflow = yaml.safe_load(TEST_WORKFLOW.read_text())
    job = workflow["jobs"]["Tests-UI"]
    run_step = next(step for step in job["steps"] if step.get("name") == "Run tests")
    assert "|| true" not in run_step["run"]
    assert "continue-on-error" not in run_step
    assert "continue-on-error" not in job
