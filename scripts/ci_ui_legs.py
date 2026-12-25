"""Ownership and shard selection for the CI UI legs.

Each UI test is owned by exactly one leg (the first marker of `UI_LEG_PRIORITY`
it carries) and each module of that leg lands in exactly one shard, so every UI
test runs in exactly one (marker, shard) CI leg. The selection and prediction
functions are pure; only the `--check` CLI (`make ci-ui-check`) collects tests,
through `scripts/ci_collect_dump.py`.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Collection, Mapping
from pathlib import Path
from statistics import median
from typing import Any

import yaml

from scripts.ci_collect_dump import collect_item_markers
from scripts.ci_module_weights import REPO_ROOT, WEIGHTS_PATH

# Seconds from the `Run tests` step start to the first `tests/functional` result line,
# the median across all UI legs of the three Step 1 runs (research-weights.md).
LEG_SETUP_SECONDS: int = 32
# Per-shard wall-time target for `--check` (advisory; not run in CI).
SHARD_TARGET_SECONDS: int = 270
DEFAULT_WORKFLOW: Path = REPO_ROOT / ".github" / "workflows" / "test.yml"

# Ordered, complete list of the declared `*_ui` markers. `members_ui` precedes
# `home_ui`, and `mobile_ui` is last so a mobile test that also carries another
# UI marker is owned by that other leg.
UI_LEG_PRIORITY: tuple[str, ...] = (
    "splash_ui",
    "members_ui",
    "home_ui",
    "utubs_ui",
    "urls_ui",
    "create_urls_ui",
    "update_urls_ui",
    "tags_ui",
    "metrics_ui",
    "settings_ui",
    "search_ui",
    "admin_ui",
    "admin_webhooks_ui",
    "trash_ui",
    "invite_links_ui",
    "mobile_ui",
)

DEFAULT_SHARD: str = "1/1"
_SHARD_PATTERN = re.compile(r"^([1-9][0-9]*)/([1-9][0-9]*)$")


def is_ui_leg_marker(marker: str) -> bool:
    return marker in UI_LEG_PRIORITY


def owner_marker(markers: Collection[str]) -> str | None:
    """The first `UI_LEG_PRIORITY` marker in `markers`, or None for a non-UI test."""
    for candidate in UI_LEG_PRIORITY:
        if candidate in markers:
            return candidate
    return None


def parse_shard(value: str) -> tuple[int, int]:
    """Parse `"i/n"` into `(i, n)` with `1 <= i <= n`; anything else raises."""
    match = _SHARD_PATTERN.match(value.strip()) if isinstance(value, str) else None
    if match is None:
        raise ValueError(f"shard must be 'i/n' with 1 <= i <= n, got {value!r}")
    index, count = int(match.group(1)), int(match.group(2))
    if not 1 <= index <= count:
        raise ValueError(f"shard must be 'i/n' with 1 <= i <= n, got {value!r}")
    return index, count


def validate_weights(weights: object) -> dict[str, float]:
    """Return `weights` as `{path: seconds}`; a non-mapping or bad entry raises."""
    if not isinstance(weights, Mapping):
        raise ValueError("weights must be a mapping of module path to seconds")
    checked: dict[str, float] = {}
    for module, seconds in weights.items():
        if not isinstance(module, str) or not module:
            raise ValueError(f"weights key must be a non-empty string, got {module!r}")
        if isinstance(seconds, bool) or not isinstance(seconds, int | float):
            raise ValueError(f"weight for {module} must be a number, got {seconds!r}")
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError(f"weight for {module} must be >= 0, got {seconds!r}")
        checked[module] = float(seconds)
    return checked


def load_weights(path: Path) -> dict[str, float]:
    """Read and validate the weights file at `path`."""
    return validate_weights(json.loads(path.read_text()))


def shard_modules(
    owned_modules: Collection[str],
    weights: Mapping[str, Any],
    shards: int,
) -> dict[int, frozenset[str]]:
    """Partition `owned_modules` into shards `1..shards` (1-based keys).

    Known modules are packed longest-processing-time-first (descending weight,
    ties by path). Modules missing from `weights` then get the file's median
    weight and are placed in path order. Every module goes to the shard with
    the lowest total weight, ties to the fewest modules, then the lowest index.
    """
    if not isinstance(shards, int) or isinstance(shards, bool) or shards < 1:
        raise ValueError(f"shards must be an int >= 1, got {shards!r}")
    checked = validate_weights(weights)
    if not checked:
        raise ValueError("weights must not be empty")
    default_weight = float(median(checked.values()))

    modules = set(owned_modules)
    known = sorted(
        (module for module in modules if module in checked),
        key=lambda module: (-checked[module], module),
    )
    unknown = sorted(module for module in modules if module not in checked)

    totals = {index: 0.0 for index in range(1, shards + 1)}
    members: dict[int, set[str]] = {index: set() for index in totals}

    def place(module: str, weight: float) -> None:
        target = min(
            totals, key=lambda index: (totals[index], len(members[index]), index)
        )
        totals[target] += weight
        members[target].add(module)

    for module in known:
        place(module, checked[module])
    for module in unknown:
        place(module, default_weight)
    return {index: frozenset(found) for index, found in members.items()}


def selects(
    item_markers: Collection[str],
    module: str,
    leg_marker: str,
    shard_index: int,
    shard_module_set: Collection[str],
) -> bool:
    """Whether a test runs in this (leg, shard): owned by the leg and in its module set."""
    del shard_index  # the module set is already the chosen shard's
    return owner_marker(item_markers) == leg_marker and module in shard_module_set


def predicted_shard_seconds(
    shard_module_weights: Collection[float], xdist_n: int
) -> float:
    """Predicted wall time of one shard: `max(sum / xdist_n, largest) + LEG_SETUP_SECONDS`."""
    if xdist_n < 1:
        raise ValueError(f"xdist_n must be >= 1, got {xdist_n!r}")
    module_weights = list(shard_module_weights)
    if not module_weights:
        return float(LEG_SETUP_SECONDS)
    return max(sum(module_weights) / xdist_n, max(module_weights)) + LEG_SETUP_SECONDS


def predict_shard_times(
    item_markers: Mapping[str, Collection[str]],
    rows: Collection[tuple[str, int, int]],
    weights: Mapping[str, Any],
    xdist_n: int,
) -> dict[tuple[str, int], float]:
    """Predicted seconds per `(marker, shard index)` for the matrix `rows`.

    `item_markers` is `{nodeid: marker names}`; `rows` is `(marker, index, count)`.
    Per leg the owned modules are derived once and packed once with `shard_modules`;
    a module missing from `weights` counts at the file's median.
    """
    checked = validate_weights(weights)
    if not checked:
        raise ValueError("weights must not be empty")
    default_weight = float(median(checked.values()))
    counts: dict[str, int] = {}
    for marker, _, count in rows:
        if counts.setdefault(marker, count) != count:
            raise ValueError(f"{marker}: matrix rows disagree on shard count")
    times: dict[tuple[str, int], float] = {}
    for marker, count in counts.items():
        owned_modules = {
            nodeid.split("::")[0]
            for nodeid, names in item_markers.items()
            if owner_marker(names) == marker
        }
        if not owned_modules:
            raise ValueError(f"{marker}: no collected test is owned by this leg")
        shards = shard_modules(owned_modules, checked, count)
        for index in range(1, count + 1):
            times[(marker, index)] = predicted_shard_seconds(
                [checked.get(module, default_weight) for module in shards[index]],
                xdist_n,
            )
    return times


def matrix_rows(workflow: Mapping[str, Any]) -> list[tuple[str, int, int]]:
    """`(marker, shard index, shard count)` per Tests-UI row; a row with no 4th column is 1/1."""
    rows = workflow["jobs"]["Tests-UI"]["strategy"]["matrix"]["worker"]
    parsed: list[tuple[str, int, int]] = []
    for row in rows:
        index, count = parse_shard(str(row[3])) if len(row) > 3 else (1, 1)
        parsed.append((str(row[1]), index, count))
    return parsed


def xdist_workers(workflow: Mapping[str, Any]) -> int:
    """The Tests-UI `xdist_n` (column 3); rows that disagree raise."""
    rows = workflow["jobs"]["Tests-UI"]["strategy"]["matrix"]["worker"]
    values = {int(row[2]) for row in rows}
    if len(values) != 1:
        raise ValueError(f"Tests-UI rows disagree on xdist_n: {sorted(values)}")
    return values.pop()


def main(argv: list[str] | None = None) -> int:
    """`--check`: print predicted shard times; exit 1 if any exceeds `SHARD_TARGET_SECONDS`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", required=True)
    parser.add_argument("--workflow", type=Path, default=DEFAULT_WORKFLOW)
    args = parser.parse_args(argv)

    workflow = yaml.safe_load(args.workflow.read_text())
    rows = matrix_rows(workflow)
    weights = load_weights(WEIGHTS_PATH)
    item_markers = collect_item_markers(REPO_ROOT)
    times = predict_shard_times(item_markers, rows, weights, xdist_workers(workflow))

    over = {
        row: seconds for row, seconds in times.items() if seconds > SHARD_TARGET_SECONDS
    }
    for (marker, index), seconds in sorted(times.items(), key=lambda pair: -pair[1]):
        flag = "OVER" if (marker, index) in over else "ok"
        print(f"{seconds:7.1f}s  {flag:4}  {marker} {index}")
    print(f"target {SHARD_TARGET_SECONDS}s; {len(over)} shard(s) over")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
