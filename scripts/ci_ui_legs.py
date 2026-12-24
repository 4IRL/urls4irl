"""Ownership and shard selection for the CI UI legs.

Each UI test is owned by exactly one leg (the first marker of `UI_LEG_PRIORITY`
it carries) and each module of that leg lands in exactly one shard, so every UI
test runs in exactly one (marker, shard) CI leg. Pure functions: no pytest
import and no subprocess code (collection lives in `scripts/ci_collect_dump.py`).
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Collection, Mapping
from pathlib import Path
from statistics import median
from typing import Any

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
