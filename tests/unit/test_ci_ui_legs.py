"""Unit tests for the CI UI leg ownership/shard selector, the conftest hook and the collect dump."""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median
from types import ModuleType, SimpleNamespace

import pytest

from scripts import ci_collect_dump, ci_ui_legs
from scripts.ci_module_weights import WEIGHTS_PATH
from scripts.ci_ui_legs import (
    UI_LEG_PRIORITY,
    owner_marker,
    parse_shard,
    selects,
    shard_modules,
)

pytestmark = pytest.mark.unit

WEIGHTS: dict[str, float] = {
    "tests/functional/a_ui/test_a.py": 40.0,
    "tests/functional/a_ui/test_b.py": 30.0,
    "tests/functional/a_ui/test_c.py": 20.0,
    "tests/functional/a_ui/test_d.py": 10.0,
    "tests/functional/a_ui/test_e.py": 10.0,
}


def test_priority_is_complete_and_ordered() -> None:
    assert len(UI_LEG_PRIORITY) == 16
    assert len(set(UI_LEG_PRIORITY)) == 16
    assert UI_LEG_PRIORITY[-1] == "mobile_ui"
    assert UI_LEG_PRIORITY.index("members_ui") < UI_LEG_PRIORITY.index("home_ui")


def test_owner_is_first_priority_marker() -> None:
    assert owner_marker({"home_ui", "members_ui", "mobile_ui"}) == "members_ui"
    assert owner_marker({"mobile_ui", "tags_ui"}) == "tags_ui"
    assert owner_marker({"mobile_ui"}) == "mobile_ui"
    assert owner_marker({"home_ui"}) == "home_ui"
    assert owner_marker({"unit", "integration"}) is None
    assert owner_marker(set()) is None


def test_function_level_mobile_mark_in_other_ui_module_is_owned_by_module_leg() -> None:
    # module-level urls_ui plus a function-level mobile_ui on one test
    assert owner_marker({"urls_ui", "mobile_ui"}) == "urls_ui"


def test_module_with_two_owners_is_in_both_legs_and_each_item_selected_once() -> None:
    module = "tests/functional/mixed/test_mixed.py"
    items = {
        "tests/functional/mixed/test_mixed.py::test_one": {"urls_ui"},
        "tests/functional/mixed/test_mixed.py::test_two": {"mobile_ui"},
    }
    weights = {module: 5.0}
    hits: dict[str, list[str]] = {nodeid: [] for nodeid in items}
    for leg in ("urls_ui", "mobile_ui"):
        owned = {
            nodeid.split("::")[0]
            for nodeid, names in items.items()
            if owner_marker(names) == leg
        }
        assert owned == {module}
        shard_set = shard_modules(owned, weights, 1)[1]
        for nodeid, names in items.items():
            if selects(names, module, leg, 1, shard_set):
                hits[nodeid].append(leg)
    assert hits == {
        "tests/functional/mixed/test_mixed.py::test_one": ["urls_ui"],
        "tests/functional/mixed/test_mixed.py::test_two": ["mobile_ui"],
    }


def test_lpt_packing_is_balanced() -> None:
    result = shard_modules(set(WEIGHTS), WEIGHTS, 2)
    totals = sorted(
        sum(WEIGHTS[module] for module in result[shard]) for shard in result
    )
    assert totals == [50.0, 60.0]


def test_unknown_module_goes_to_lightest_shard_at_median_weight() -> None:
    unknown = "tests/functional/a_ui/test_new.py"
    owned = {
        "tests/functional/a_ui/test_a.py",
        "tests/functional/a_ui/test_d.py",
        unknown,
    }
    result = shard_modules(owned, WEIGHTS, 2)
    heavy = next(
        shard for shard in result if "tests/functional/a_ui/test_a.py" in result[shard]
    )
    assert unknown in result[3 - heavy]


@pytest.mark.parametrize("shards", [1, 2, 3, 4])
def test_shards_partition_without_gaps_or_overlap(shards: int) -> None:
    owned = set(WEIGHTS) | {"tests/functional/a_ui/test_new.py"}
    result = shard_modules(owned, WEIGHTS, shards)
    assert sorted(result) == list(range(1, shards + 1))
    assert all(isinstance(found, frozenset) for found in result.values())
    union: set[str] = set()
    for found in result.values():
        assert not union & found
        union |= found
    assert union == owned
    total = sum(
        WEIGHTS.get(module, median(WEIGHTS.values()))
        for found in result.values()
        for module in found
    )
    assert total == sum(WEIGHTS.values()) + median(WEIGHTS.values())


@pytest.mark.parametrize("shards", [1, 2, 3, 4, 5])
def test_every_shard_non_empty_up_to_module_count(shards: int) -> None:
    result = shard_modules(set(WEIGHTS), WEIGHTS, shards)
    assert all(result[shard] for shard in result)


@pytest.mark.parametrize("shards", [2, 3, 4])
def test_zero_weight_modules_still_fill_every_shard(shards: int) -> None:
    zero = {f"tests/functional/z_ui/test_{idx}.py": 0.0 for idx in range(4)}
    result = shard_modules(set(zero), zero, shards)
    assert all(result[shard] for shard in result)


def test_selects_only_for_owner_leg_and_module_in_set() -> None:
    module = "tests/functional/a_ui/test_a.py"
    assert selects({"home_ui"}, module, "home_ui", 1, frozenset({module}))
    assert not selects({"home_ui"}, module, "home_ui", 1, frozenset())
    assert not selects({"home_ui", "members_ui"}, module, "home_ui", 1, {module})
    assert not selects({"unit"}, module, "home_ui", 1, {module})


@pytest.mark.parametrize(
    "bad", [[], {"m.py": -1}, {"m.py": "1"}, {"m.py": True}, {"": 1}, {1: 1}]
)
def test_malformed_weights_raise(bad: object) -> None:
    with pytest.raises(ValueError):
        shard_modules({"m.py"}, bad, 1)  # type: ignore[arg-type]


def test_empty_weights_raise() -> None:
    with pytest.raises(ValueError):
        shard_modules({"m.py"}, {}, 1)


@pytest.mark.parametrize("bad", ["", "1", "0/2", "3/2", "a/b", "1/0", "1/2/3", "-1/2"])
def test_malformed_shard_raises(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_shard(bad)


def test_parse_shard_accepts_valid() -> None:
    assert parse_shard("1/1") == (1, 1)
    assert parse_shard("2/3") == (2, 3)


def test_tie_breaks_equal_weights_fill_lowest_index_first() -> None:
    weights = {"a.py": 5.0, "b.py": 5.0, "c.py": 5.0}
    result = shard_modules(set(weights), weights, 2)
    assert result == {1: frozenset({"a.py", "c.py"}), 2: frozenset({"b.py"})}


def test_tie_break_on_equal_total_prefers_fewest_modules() -> None:
    # after 10 -> s1 and 5+5 -> s2 (totals 10/10, modules 1/2), 1 goes to s1
    weights = {"a.py": 10.0, "b.py": 5.0, "c.py": 5.0, "d.py": 1.0}
    result = shard_modules(set(weights), weights, 2)
    assert result == {1: frozenset({"a.py", "d.py"}), 2: frozenset({"b.py", "c.py"})}


def test_unknown_modules_placed_in_path_order_at_exact_median() -> None:
    weights = {"a.py": 10.0, "b.py": 4.0, "c.py": 6.0}  # median 6.0
    owned = {"a.py", "z_new.py", "y_new.py"}
    result = shard_modules(owned, weights, 2)
    # a -> s1 (10); y_new -> s2 (6); z_new -> s2 (12 > 10? no: 6 < 10 -> s2)
    assert result == {1: frozenset({"a.py"}), 2: frozenset({"y_new.py", "z_new.py"})}


def test_weights_must_be_finite() -> None:
    with pytest.raises(ValueError):
        shard_modules({"m.py"}, {"m.py": float("inf")}, 1)


def test_conftest_weights_path_is_the_weights_builder_path(
    conftest_module: ModuleType,
) -> None:
    assert conftest_module.CI_MODULE_WEIGHTS_PATH == WEIGHTS_PATH


def test_collect_item_markers_raises_on_collection_failure() -> None:
    with pytest.raises(RuntimeError):
        ci_collect_dump.collect_item_markers(
            Path(__file__).resolve().parents[2], target="tests/does_not_exist_dir"
        )


def test_load_weights_rejects_non_mapping(tmp_path: Path) -> None:
    path = tmp_path / "w.json"
    path.write_text("[1, 2]")
    with pytest.raises(ValueError):
        ci_ui_legs.load_weights(path)


# --- conftest hook ---------------------------------------------------------


class _StubItem:
    def __init__(self, nodeid: str, markers: set[str]) -> None:
        self.nodeid = nodeid
        self._markers = markers

    def iter_markers(self) -> list[SimpleNamespace]:
        return [SimpleNamespace(name=name) for name in sorted(self._markers)]

    def get_closest_marker(self, name: str) -> object | None:
        return object() if name in self._markers else None


class _StubConfig:
    def __init__(self) -> None:
        self.deselected: list[_StubItem] = []
        self.hook = SimpleNamespace(pytest_deselected=self._record)

    def _record(self, items: list[_StubItem]) -> None:
        self.deselected.extend(items)


@pytest.fixture
def conftest_module(request: pytest.FixtureRequest) -> ModuleType:
    for plugin in request.config.pluginmanager.get_plugins():
        if hasattr(plugin, "pytest_collection_modifyitems") and hasattr(
            plugin, "CI_MODULE_WEIGHTS_PATH"
        ):
            return plugin
    pytest.fail("tests/conftest plugin not registered")


def _hook_items() -> list[_StubItem]:
    return [
        _StubItem("tests/functional/a_ui/test_a.py::t1", {"home_ui", "mobile_ui"}),
        _StubItem("tests/functional/a_ui/test_b.py::t2", {"home_ui"}),
        _StubItem("tests/functional/m_ui/test_m.py::t3", {"mobile_ui"}),
        _StubItem("tests/unit/test_x.py::t4", {"unit"}),
    ]


def test_hook_marker_unset_leaves_items_untouched(
    conftest_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_TEST_MARKER", raising=False)
    items = _hook_items()
    config = _StubConfig()
    conftest_module.pytest_collection_modifyitems(None, config, items)
    assert len(items) == 4
    assert config.deselected == []


def test_hook_non_ui_marker_uses_old_filter(
    conftest_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_TEST_MARKER", "unit")
    monkeypatch.delenv("GITHUB_TEST_SHARD", raising=False)
    items = _hook_items()
    config = _StubConfig()
    conftest_module.pytest_collection_modifyitems(None, config, items)
    assert [item.nodeid for item in items] == ["tests/unit/test_x.py::t4"]
    assert len(config.deselected) == 3
    assert capsys.readouterr().out.strip() == "Running marker: unit"


def test_hook_ui_marker_selects_by_owner_and_shard(
    conftest_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "weights.json"
    weights.write_text(
        json.dumps(
            {
                "tests/functional/a_ui/test_a.py": 10.0,
                "tests/functional/a_ui/test_b.py": 5.0,
                "tests/functional/m_ui/test_m.py": 1.0,
            }
        )
    )
    monkeypatch.setattr(conftest_module, "CI_MODULE_WEIGHTS_PATH", weights)
    monkeypatch.setenv("GITHUB_TEST_MARKER", "home_ui")
    monkeypatch.setenv("GITHUB_TEST_SHARD", "1/2")
    items = _hook_items()
    config = _StubConfig()
    conftest_module.pytest_collection_modifyitems(None, config, items)
    # home owns test_a and test_b; the heaviest module (test_a) is shard 1.
    assert [item.nodeid for item in items] == ["tests/functional/a_ui/test_a.py::t1"]
    assert len(config.deselected) == 3
    assert (
        capsys.readouterr().out.strip()
        == "Running marker: home_ui shard 1/2 (selected 1, deselected 3)"
    )


def test_hook_ui_marker_default_shard_selects_all_owned(
    conftest_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    weights = tmp_path / "weights.json"
    weights.write_text(json.dumps({"tests/functional/m_ui/test_m.py": 1.0}))
    monkeypatch.setattr(conftest_module, "CI_MODULE_WEIGHTS_PATH", weights)
    monkeypatch.setenv("GITHUB_TEST_MARKER", "mobile_ui")
    monkeypatch.delenv("GITHUB_TEST_SHARD", raising=False)
    items = _hook_items()
    conftest_module.pytest_collection_modifyitems(None, _StubConfig(), items)
    assert [item.nodeid for item in items] == ["tests/functional/m_ui/test_m.py::t3"]


def test_hook_malformed_shard_raises(
    conftest_module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TEST_MARKER", "home_ui")
    monkeypatch.setenv("GITHUB_TEST_SHARD", "3/2")
    with pytest.raises(ValueError):
        conftest_module.pytest_collection_modifyitems(
            None, _StubConfig(), _hook_items()
        )


# --- collect dump plugin ---------------------------------------------------


def test_collect_item_markers_reports_module_and_function_marks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = tmp_path / "test_dump_sample.py"
    module.write_text(
        "import pytest\n"
        "pytestmark = [pytest.mark.home_ui, pytest.mark.members_ui]\n"
        "@pytest.mark.mobile_ui\n"
        "def test_one():\n"
        "    pass\n"
    )
    monkeypatch.setenv("GITHUB_TEST_MARKER", "splash_ui")
    monkeypatch.setenv("GITHUB_TEST_SHARD", "9/9")
    dump = ci_collect_dump.collect_item_markers(
        Path(__file__).resolve().parents[2], target=str(module)
    )
    assert list(dump) == [next(iter(dump))]
    assert next(iter(dump)).endswith("test_dump_sample.py::test_one")
    assert dump[next(iter(dump))] == ["home_ui", "members_ui", "mobile_ui"]


# --- predicted shard wall time and the `--check` CLI ---------------------------------

SETUP = 10
PREDICT_WEIGHTS: dict[str, float] = {
    "m/a.py": 100.0,
    "m/b.py": 60.0,
    "m/c.py": 40.0,
    "m/d.py": 10.0,
    "m/x.py": 50.0,
}
PREDICT_ITEMS: dict[str, list[str]] = {
    "m/a.py::t": ["home_ui"],
    "m/b.py::t": ["home_ui"],
    "m/c.py::t": ["mobile_ui"],
    "m/d.py::t": ["home_ui", "mobile_ui"],
    "m/x.py::one": ["home_ui"],
    "m/x.py::two": ["tags_ui"],
}


@pytest.fixture
def fixed_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ci_ui_legs, "LEG_SETUP_SECONDS", SETUP)


def test_predicted_seconds_sum_term_wins(fixed_setup: None) -> None:
    assert ci_ui_legs.predicted_shard_seconds([30.0, 30.0, 30.0, 30.0], 2) == 60 + SETUP


def test_predicted_seconds_largest_module_term_wins(fixed_setup: None) -> None:
    assert ci_ui_legs.predicted_shard_seconds([90.0, 10.0], 2) == 90 + SETUP


def test_predicted_seconds_rejects_bad_xdist_n() -> None:
    with pytest.raises(ValueError):
        ci_ui_legs.predicted_shard_seconds([1.0], 0)


def test_predict_shard_times_per_marker_and_shard(fixed_setup: None) -> None:
    rows = [
        ("home_ui", 1, 2),
        ("home_ui", 2, 2),
        ("tags_ui", 1, 1),
        ("mobile_ui", 1, 1),
    ]
    times = ci_ui_legs.predict_shard_times(PREDICT_ITEMS, rows, PREDICT_WEIGHTS, 2)
    assert times == {
        # home owns a, b, d, x: LPT puts {a, d} in shard 1 and {b, x} in shard 2
        ("home_ui", 1): max(110 / 2, 100) + SETUP,
        ("home_ui", 2): max(110 / 2, 60) + SETUP,
        # x carries two owners, so tags packs it at its full weight too
        ("tags_ui", 1): max(50 / 2, 50) + SETUP,
        # d is owned by home, so mobile holds only c
        ("mobile_ui", 1): max(40 / 2, 40) + SETUP,
    }


def test_predict_shard_times_unknown_module_counts_at_median(fixed_setup: None) -> None:
    items = {"m/new.py::t": ["tags_ui"]}
    times = ci_ui_legs.predict_shard_times(
        items, [("tags_ui", 1, 1)], PREDICT_WEIGHTS, 1
    )
    assert times == {("tags_ui", 1): median(PREDICT_WEIGHTS.values()) + SETUP}


def test_predict_shard_times_fails_closed_on_ownerless_leg_and_count_mismatch(
    fixed_setup: None,
) -> None:
    with pytest.raises(ValueError):
        ci_ui_legs.predict_shard_times(
            PREDICT_ITEMS, [("admin_ui", 1, 1)], PREDICT_WEIGHTS, 2
        )
    with pytest.raises(ValueError):
        ci_ui_legs.predict_shard_times(
            PREDICT_ITEMS,
            [("home_ui", 1, 2), ("home_ui", 2, 3)],
            PREDICT_WEIGHTS,
            2,
        )


def _run_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, heavy_seconds: float
) -> int:
    workflow = tmp_path / "test.yml"
    workflow.write_text(
        "jobs:\n"
        "  Tests-UI:\n"
        "    strategy:\n"
        "      matrix:\n"
        "        worker:\n"
        "          - ['Home', 'home_ui', 2, '1/1']\n"
        "          - ['Tags', 'tags_ui', 2, '1/1']\n"
    )
    weights = {**PREDICT_WEIGHTS, "m/a.py": heavy_seconds}
    monkeypatch.setattr(ci_ui_legs, "LEG_SETUP_SECONDS", SETUP)
    monkeypatch.setattr(ci_ui_legs, "collect_item_markers", lambda _root: PREDICT_ITEMS)
    monkeypatch.setattr(ci_ui_legs, "load_weights", lambda _path: weights)
    return ci_ui_legs.main(["--check", "--workflow", str(workflow)])


def test_check_returns_zero_when_every_shard_within_target(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert _run_check(monkeypatch, tmp_path, heavy_seconds=100.0) == 0


def test_check_returns_nonzero_when_a_shard_is_over_target(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    over = ci_ui_legs.SHARD_TARGET_SECONDS + 1
    assert _run_check(monkeypatch, tmp_path, heavy_seconds=float(over)) == 1
