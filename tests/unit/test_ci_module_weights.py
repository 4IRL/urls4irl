"""Unit tests for `scripts/ci_module_weights.py` and the checked-in weights file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import ci_module_weights
from scripts.ci_module_weights import (
    REPO_ROOT,
    WEIGHTS_PATH,
    build_weights,
    main,
    parse_leg_log,
    render_weights,
)

pytestmark = pytest.mark.unit

MODULE_A = "tests/functional/home_ui/test_a.py"
MODULE_B = "tests/functional/tags_ui/test_b.py"

TWO_WORKER_LEG = "\n".join(
    [
        "============ slowest durations ============",
        f"10.00s setup    {MODULE_A}::test_first",
        f"9.00s setup    {MODULE_B}::test_first",
        f"2.00s call     {MODULE_A}::test_one[param with spaces]",
        f"1.50s call     {MODULE_B}::test_two",
        f"0.50s setup    {MODULE_A}::test_one",
        f"0.25s teardown {MODULE_A}::test_one",
        "not a duration line",
        "",
    ]
)


def test_parse_sums_phases_per_module_and_drops_the_largest_setups() -> None:
    """
    GIVEN a two-worker leg log with one big first-test setup per worker
    WHEN it is parsed with the default of two excluded setup lines
    THEN both big setups are dropped and the rest is summed per module
    """
    totals = parse_leg_log(TWO_WORKER_LEG, 2)

    assert totals == {MODULE_A: 2.75, MODULE_B: 1.5}


def test_parse_keeps_everything_when_nothing_is_excluded() -> None:
    totals = parse_leg_log(TWO_WORKER_LEG, 0)

    assert totals == {MODULE_A: 12.75, MODULE_B: 10.5}


def test_parse_excludes_exactly_the_requested_count_on_a_tie() -> None:
    """
    GIVEN three setup lines with the same seconds
    WHEN two are excluded
    THEN exactly two are dropped, not all three
    """
    log = "\n".join(f"5.00s setup    {MODULE_A}::test_{index}" for index in range(3))

    assert parse_leg_log(log, 2) == {MODULE_A: 5.0}


def test_parse_with_a_single_setup_line_excludes_it() -> None:
    log = f"7.00s setup    {MODULE_A}::test_only\n1.00s call     {MODULE_A}::test_only"

    assert parse_leg_log(log, 2) == {MODULE_A: 1.0}


def test_timestamp_prefixed_lines_parse_like_unprefixed_ones() -> None:
    stamp = "2026-12-23T12:00:00.0000000Z "
    prefixed = "\n".join(stamp + line for line in TWO_WORKER_LEG.splitlines())
    job_prefixed = "\n".join(
        f"Test / UI Home\tUNKNOWN STEP\t{stamp}{line}"
        for line in TWO_WORKER_LEG.splitlines()
    )

    expected = parse_leg_log(TWO_WORKER_LEG, 2)

    assert parse_leg_log(prefixed, 2) == expected
    assert parse_leg_log(job_prefixed, 2) == expected


def test_runs_take_the_max_across_legs_then_the_mean_across_runs() -> None:
    """
    GIVEN a module present in two legs of run one and one leg of run two
    WHEN the weights are built
    THEN run one contributes its larger leg total and the runs are averaged
    """
    run_one = [
        f"4.00s call     {MODULE_A}::test_x",
        f"6.00s call     {MODULE_A}::test_x\n2.00s call     {MODULE_B}::test_y",
    ]
    run_two = [f"2.00s call     {MODULE_A}::test_x"]

    weights = build_weights([run_one, run_two], 0)

    assert weights == {MODULE_A: 4.0, MODULE_B: 1.0}


def test_weights_are_sorted_with_one_decimal() -> None:
    log = f"1.26s call     {MODULE_B}::test_y\n1.04s call     {MODULE_A}::test_x"

    weights = build_weights([[log]], 0)

    assert list(weights) == [MODULE_A, MODULE_B]
    assert weights == {MODULE_A: 1.0, MODULE_B: 1.3}


def test_regenerating_from_the_same_logs_is_byte_identical(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    (run / "leg.log").write_text(TWO_WORKER_LEG, encoding="utf-8")
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    assert main([str(run), "--output", str(first)]) == 0
    assert main([str(run), "--output", str(second)]) == 0

    assert first.read_bytes() == second.read_bytes()
    assert first.read_text(encoding="utf-8") == render_weights(
        {MODULE_A: 2.8, MODULE_B: 1.5}
    )


def test_zero_matching_lines_fails_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log = tmp_path / "empty.log"
    log.write_text("nothing to see\n", encoding="utf-8")
    output = tmp_path / "out.json"

    assert main([str(log), "--output", str(output)]) == 1

    assert not output.exists()
    assert "no '<seconds>s <phase> <nodeid>' lines" in capsys.readouterr().err


def test_every_weights_key_exists_on_disk() -> None:
    """
    GIVEN the checked-in CI weights file
    WHEN each module path is checked
    THEN every key names a file that exists; a module missing from the file is fine
    """
    weights = json.loads(WEIGHTS_PATH.read_text(encoding="utf-8"))

    missing = sorted(path for path in weights if not (REPO_ROOT / path).is_file())

    assert not missing, (
        "tests/functional/ci_module_weights.json names modules that do not exist; "
        "delete or rename these keys by hand in that file (a full refresh from CI "
        "logs with `python scripts/ci_module_weights.py <logs...>` is only needed "
        f"to rebalance): {missing}"
    )


def test_weights_file_is_sorted_and_positive() -> None:
    weights = json.loads(WEIGHTS_PATH.read_text(encoding="utf-8"))

    assert list(weights) == sorted(weights)
    assert all(seconds >= 0 for seconds in weights.values())
    assert WEIGHTS_PATH.read_text(encoding="utf-8") == render_weights(weights)


def test_module_exports_the_default_exclusion_count() -> None:
    assert ci_module_weights.DEFAULT_EXCLUDE_SETUP_LINES == 2
