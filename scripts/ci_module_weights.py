"""Build `tests/functional/ci_module_weights.json` from saved CI UI-leg logs.

The weights only balance the CI UI shards (seconds of worker time per test
module); they never decide which tests run.

Input: one or more paths, each one CI run. A path is a directory (every `*.log`
in it is one leg of that run) or a single log file (a run with one leg). Each
log must come from a `pytest --durations=0 --durations-min=0` run, so it carries
one `<seconds>s <phase> <nodeid>` line per test phase. A line may carry a
leading GitHub timestamp prefix (`2026-12-23T12:00:00.0000000Z `), optionally
after a `<job>\\t<step>\\t` column pair from `gh run view --log`.

Per leg log: sum `setup`, `call` and `teardown` seconds per module path (the
nodeid before `::`), after dropping the `--exclude-setup-lines` largest `setup`
lines (one first-test session-fixture setup per xdist worker, carried once by
`LEG_SETUP_SECONDS` instead). Per run: the maximum module total across legs (a
dual-marked module runs in several legs). Across runs: the average.

Refresh: `python scripts/ci_module_weights.py <run-dir-or-log>...`
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WEIGHTS_PATH = REPO_ROOT / "tests" / "functional" / "ci_module_weights.json"
DEFAULT_EXCLUDE_SETUP_LINES = 2

_DURATION_LINE = re.compile(
    r"^(?:.*?\t)?(?:\d{4}-\d{2}-\d{2}T[\d:.]+Z )?"
    r"(?P<seconds>\d+(?:\.\d+)?)s +(?P<phase>setup|call|teardown) +"
    r"(?P<module>\S+\.py)::"
)


def parse_leg_log(text: str, exclude_setup_lines: int) -> dict[str, float]:
    """Seconds per module path in one leg log, minus its largest setup lines."""
    phases: list[tuple[str, str, float]] = []
    for line in text.splitlines():
        match = _DURATION_LINE.match(line)
        if match is None:
            continue
        phases.append((match["module"], match["phase"], float(match["seconds"])))
    setups = sorted(
        (index for index, entry in enumerate(phases) if entry[1] == "setup"),
        key=lambda index: (-phases[index][2], index),
    )
    excluded = set(setups[:exclude_setup_lines])
    totals: dict[str, float] = defaultdict(float)
    for index, (module, _phase, seconds) in enumerate(phases):
        if index not in excluded:
            totals[module] += seconds
    return dict(totals)


def combine_runs(runs: list[list[dict[str, float]]]) -> dict[str, float]:
    """Max module total across the legs of a run, then the mean across runs."""
    per_run: list[dict[str, float]] = []
    for legs in runs:
        best: dict[str, float] = {}
        for leg in legs:
            for module, seconds in leg.items():
                best[module] = max(best.get(module, 0.0), seconds)
        per_run.append(best)
    modules = {module for run in per_run for module in run}
    return {
        module: sum(run.get(module, 0.0) for run in per_run) / len(per_run)
        for module in modules
    }


def build_weights(
    run_texts: list[list[str]], exclude_setup_lines: int
) -> dict[str, float]:
    """Weights per module path from the leg log texts of each run.

    Raises ValueError when no log carries a duration line.
    """
    runs = [
        [parse_leg_log(text, exclude_setup_lines) for text in legs]
        for legs in run_texts
    ]
    if not any(leg for legs in runs for leg in legs):
        raise ValueError("no '<seconds>s <phase> <nodeid>' lines in any input")
    combined = combine_runs(runs)
    return {module: round(combined[module], 1) for module in sorted(combined)}


def render_weights(weights: dict[str, float]) -> str:
    return json.dumps(weights, indent=2, sort_keys=True) + "\n"


def _read_run(path: Path) -> list[str]:
    files = sorted(path.glob("*.log")) if path.is_dir() else [path]
    return [file.read_text(encoding="utf-8", errors="replace") for file in files]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("runs", nargs="+", type=Path, help="run dir or leg log")
    parser.add_argument(
        "--exclude-setup-lines",
        type=int,
        default=DEFAULT_EXCLUDE_SETUP_LINES,
        help="largest setup lines dropped per leg log (default: %(default)s)",
    )
    parser.add_argument("--output", type=Path, default=WEIGHTS_PATH)
    args = parser.parse_args(argv)
    try:
        weights = build_weights(
            [_read_run(path) for path in args.runs], args.exclude_setup_lines
        )
    except (OSError, ValueError) as error:
        print(f"ci_module_weights: {error}", file=sys.stderr)
        return 1
    args.output.write_text(render_weights(weights), encoding="utf-8")
    print(f"wrote {len(weights)} modules to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
