"""Unit tests for scripts/notifs_ops_tally.py (weekly ops-alert delivery tally)."""

from __future__ import annotations

import email.message
import json
import os
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Any, Callable
from unittest.mock import MagicMock

import pytest

from scripts import notifs_hub, notifs_ops_tally
from tests.unit.stdlib_only_utils import assert_module_is_stdlib_only

pytestmark = pytest.mark.unit

_NOW = 1_800_000_000
_DAY = 86_400
_KEY = "dak_supersecretkey"
_BASE_URL = "https://hub.example.test"
_TALLY_PREFIX = "notifs_hub lane=ops op=tally "
_TALLY_KEY_PREFIX = "notifs_hub lane=ops op=tally_key "

Behavior = Callable[[str], Any]


def _ledger_line(ts: int, key: str, outcome: str = "ok") -> str:
    return (
        f"notifs_hub lane=ops op=send ts={ts} channel=ops kind=daily_step "
        f"idempotency_key={key} path=hub outcome={outcome} duration_ms=3 error="
    )


def _response(status: int, body: dict[str, Any] | None = None) -> MagicMock:
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.read.return_value = json.dumps(body or {}).encode()
    return response


def _states(*states: str) -> MagicMock:
    return _response(
        200, {"message": {"deliveries": [{"state": state} for state in states]}}
    )


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(_BASE_URL, code, "err", email.message.Message(), None)


def _looked_up_key(request: Any) -> str:
    if request.get_method() == "POST":
        return json.loads(request.data)["idempotency_key"]
    query = urllib.parse.urlparse(request.full_url).query
    return urllib.parse.parse_qs(query)["idempotency_key"][0]


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    key_dir = tmp_path / "notifs"
    key_dir.mkdir()
    (key_dir / "delivery_key").write_text(_KEY + "\n")
    (key_dir / "access_client_id").write_text("client-id-value\n")
    (key_dir / "access_client_secret").write_text("client-secret-value\n")
    monkeypatch.setenv("PRODUCTION", "true")
    monkeypatch.setenv("NOTIFS_BASE_URL", _BASE_URL)
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    monkeypatch.setattr(
        notifs_hub, "CONTAINER_ENVIRONMENT_FILE", str(tmp_path / "no-dump")
    )
    return key_dir


@pytest.fixture
def ledger(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "notifs-ops-sends.log"
    monkeypatch.setattr(notifs_hub, "OPS_SEND_LEDGER", path)
    return path


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Patch the opener; answers are set per key via ``hub.behaviors``."""
    behaviors: dict[str, Behavior] = {}
    default: list[Behavior] = [lambda _key: _states("delivered")]

    def fake_open(_self: Any, request: Any, timeout: float | None = None) -> Any:
        key = _looked_up_key(request)
        outcome = behaviors.get(key, default[0])(key)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    mock = MagicMock(side_effect=fake_open)
    monkeypatch.setattr(
        "urllib.request.OpenerDirector.open",
        lambda self, request, timeout=None: mock(self, request, timeout=timeout),
    )
    mock.behaviors = behaviors
    mock.default = default
    return mock


def _write_ledger(ledger: Path, entries: list[tuple[int, str]]) -> None:
    ledger.write_text("".join(_ledger_line(ts, key) + "\n" for ts, key in entries))


@pytest.fixture(autouse=True)
def web_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The web ledger directory on a tmp path; it is NOT created (missing)."""
    path = tmp_path / "weblogs"
    monkeypatch.setattr(notifs_hub, "WEB_SEND_LEDGER_DIR", path)
    return path


def _web_line(ts: int, key: str, lane: str) -> str:
    return (
        f"notifs_hub lane={lane} op=send ts={ts} channel={lane} kind={lane} "
        f"idempotency_key={key} path=hub outcome=ok duration_ms=3 error="
    )


def _write_web(
    web_dir: Path, date: str, entries: list[tuple[int, str, str]], mode: int = 0o644
) -> Path:
    web_dir.mkdir(exist_ok=True)
    path = web_dir / f"notifs-web-sends-{date}.log"
    path.write_text(
        "".join(_web_line(ts, key, lane) + "\n" for ts, key, lane in entries)
    )
    path.chmod(mode)
    return path


def _date_of(ts: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def _lane_summaries(err: str, lane: str) -> list[dict[str, str]]:
    prefix = f"notifs_hub lane={lane} op=tally "
    return [
        dict(token.split("=", 1) for token in text.split()[3:])
        for text in err.splitlines()
        if text.startswith(prefix)
    ]


def _summary(err: str, lane: str = "ops") -> dict[str, str]:
    (fields,) = _lane_summaries(err, lane)
    return fields


def _key_results(err: str) -> dict[str, str]:
    results: dict[str, str] = {}
    for line in err.splitlines():
        if line.startswith(_TALLY_KEY_PREFIX):
            fields = dict(token.split("=", 1) for token in line.split()[3:])
            results[fields["idempotency_key"]] = fields["result"]
    return results


def _in_window_ts() -> int:
    return _NOW - 2 * _DAY


@pytest.mark.parametrize(
    ("ts_offset", "counted"),
    [
        (_DAY, True),
        (_DAY - 1, False),
        (8 * _DAY, True),
        (8 * _DAY + 1, False),
    ],
)
def test_window_edges_are_inclusive_and_one_second_outside_is_excluded(
    ledger: Path, hub: MagicMock, capsys, ts_offset: int, counted: bool
):
    """
    GIVEN a single ledger key at a window boundary or one second outside it
    WHEN the tally runs
    THEN both exact boundaries are counted and one second outside either is not.
    """
    _write_ledger(ledger, [(_NOW - ts_offset, "k1")])
    result = notifs_ops_tally.run_tally(now=_NOW)
    assert result.keys == (1 if counted else 0)
    summary = _summary(capsys.readouterr().err)
    assert summary["window_start"] == str(_NOW - 8 * _DAY)
    assert summary["window_end"] == str(_NOW - _DAY)
    assert hub.call_count == (1 if counted else 0)


def test_duplicate_keys_count_once_by_their_earliest_ts(ledger: Path, hub: MagicMock):
    """
    GIVEN one key sent twice, first inside the window and again after it
    WHEN the tally runs
    THEN it is looked up once, by its earliest ts (so it is in the window).
    GIVEN a key whose earliest send is outside the window but a later one inside
    THEN it is not counted at all.
    """
    _write_ledger(
        ledger,
        [
            (_in_window_ts(), "dup"),
            (_NOW - 100, "dup"),
            (_NOW - 9 * _DAY, "old"),
            (_in_window_ts(), "old"),
        ],
    )
    result = notifs_ops_tally.run_tally(now=_NOW)
    assert result.keys == 1
    assert hub.call_count == 1
    assert _looked_up_key(hub.call_args.args[1]) == "dup"


def test_every_per_key_result_and_the_summary_counts(
    ledger: Path, hub: MagicMock, capsys
):
    """
    GIVEN keys that are delivered, dead, pending, row-less, 404, timing out and mixed
    WHEN the tally runs
    THEN each failed key logs its result and the summary counts add up.
    """
    hub.behaviors.update(
        {
            "delivered": lambda _k: _states("delivered", "delivered"),
            "dead": lambda _k: _states("dead"),
            "pending": lambda _k: _states("pending"),
            "norows": lambda _k: _states(),
            "notfound": lambda _k: _http_error(404),
            "timeout": lambda _k: TimeoutError("timed out"),
            "mixed_dead": lambda _k: _states("pending", "dead", "delivered"),
            "mixed_pending": lambda _k: _states("delivered", "pending"),
        }
    )
    _write_ledger(ledger, [(_in_window_ts(), key) for key in sorted(hub.behaviors)])
    result = notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert _key_results(err) == {
        "dead": "dead",
        "pending": "pending",
        "norows": "no_rows",
        "notfound": "not_found",
        "timeout": "lookup_error",
        "mixed_dead": "dead",
        "mixed_pending": "pending",
    }
    summary = _summary(err)
    assert (summary["keys"], summary["delivered"], summary["failed"]) == ("8", "1", "7")
    assert summary["outcome"] == "ok"
    assert result.keys == result.delivered + result.failed


@pytest.mark.parametrize("outcome", ["missing_key", "skip"])
def test_a_mid_run_missing_key_or_skip_lookup_is_a_lookup_error(
    ledger: Path, monkeypatch: pytest.MonkeyPatch, capsys, outcome: str
):
    """
    GIVEN the client returning missing_key or skip for a lookup mid-run
    WHEN the tally runs
    THEN the key is failed as lookup_error and counts toward the abort bound.
    """
    calls: list[str] = []

    def fake_lookup(
        key: str, *, timeout_seconds: float, lane: str = "ops"
    ) -> notifs_hub.LookupResult:
        calls.append(key)
        return notifs_hub.LookupResult(outcome, ())

    monkeypatch.setattr(notifs_hub, "lookup_message", fake_lookup)
    keys = [f"k{index:02d}" for index in range(12)]
    _write_ledger(
        ledger, [(_in_window_ts() + index, key) for index, key in enumerate(keys)]
    )
    result = notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert len(calls) == notifs_ops_tally.TALLY_MAX_CONSECUTIVE_LOOKUP_ERRORS
    assert set(_key_results(err).values()) == {"lookup_error"}
    assert result.unchecked == 2


def test_a_kind_token_is_never_parsed_as_the_idempotency_key(ledger: Path):
    """
    GIVEN a ledger line whose kind token looks like an idempotency_key field
    WHEN the ledger is parsed
    THEN the real key after the fixed channel/kind fields is the one recorded.
    """
    ledger.write_text(
        f"notifs_hub lane=ops op=send ts={_in_window_ts()} channel=ops "
        "kind=idempotency_key=fake idempotency_key=real path=hub outcome=ok\n"
    )
    first_seen, malformed = notifs_ops_tally.parse_ledger(ledger)
    assert list(first_seen) == ["real"]
    assert malformed == 0


def test_malformed_lines_are_counted_and_skipped(ledger: Path, hub: MagicMock, capsys):
    """
    GIVEN a ledger with garbage, a truncated line, a blank line and one good line
    WHEN the tally runs
    THEN the good key is tallied and the bad lines are counted as malformed.
    """
    ledger.write_text(
        "garbage\n"
        "\n"
        "notifs_hub lane=ops op=send ts=abc idempotency_key=x outcome=ok\n"
        f"notifs_hub lane=ops op=send ts={_in_window_ts()}\n"
        + _ledger_line(_in_window_ts(), "good")
        + "\n"
    )
    notifs_ops_tally.run_tally(now=_NOW)
    summary = _summary(capsys.readouterr().err)
    assert summary["malformed"] == "3"
    assert summary["keys"] == "1"
    assert summary["delivered"] == "1"


def test_missing_ledger_logs_zero_keys(ledger: Path, hub: MagicMock, capsys):
    """
    GIVEN no ledger file
    WHEN the tally runs
    THEN it logs keys=0 outcome=ok and makes no request.
    """
    notifs_ops_tally.run_tally(now=_NOW)
    summary = _summary(capsys.readouterr().err)
    assert (summary["keys"], summary["outcome"], summary["malformed"]) == (
        "0",
        "ok",
        "0",
    )
    assert hub.call_count == 0


@pytest.mark.parametrize("production", [None, "false", "True", ""])
def test_dev_gate_makes_zero_requests(
    ledger: Path,
    hub: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    production: str | None,
):
    """
    GIVEN PRODUCTION is anything but exactly "true"
    WHEN the tally runs
    THEN it logs outcome=skip and makes no hub request.
    """
    if production is None:
        monkeypatch.delenv("PRODUCTION")
    else:
        monkeypatch.setenv("PRODUCTION", production)
    _write_ledger(ledger, [(_in_window_ts(), "k1")])
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    for lane in ("ops", "activity", "contact"):
        assert _summary(err, lane)["outcome"] == "skip"
    assert hub.call_count == 0


def test_no_line_contains_the_bearer_key(ledger: Path, hub: MagicMock, capsys):
    """
    GIVEN failing lookups whose error text could echo credentials
    WHEN the tally runs and one key is looked up with --key
    THEN neither the delivery key nor the Access secret appears in any line.
    """
    hub.default[0] = lambda _k: OSError(f"boom {_KEY} client-secret-value")
    _write_ledger(ledger, [(_in_window_ts(), "k1"), (_in_window_ts() + 1, "k2")])
    notifs_ops_tally.run_tally(now=_NOW)
    notifs_ops_tally.main(["--key", "k1"])
    err = capsys.readouterr().err
    assert "lane=ops op=tally" in err
    assert _KEY not in err
    assert "client-secret-value" not in err


def test_abort_after_ten_consecutive_errors_stops_lookups(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN 15 keys whose lookups all time out
    WHEN the tally runs
    THEN exactly 10 lookups are made with the 5 s timeout, the other 5 are
    unchecked (no per-key line), and the summary pins the subset relation.
    """
    hub.default[0] = lambda _k: TimeoutError("timed out")
    timeouts: list[float | None] = []
    original_lookup = notifs_hub.lookup_message

    lanes: list[str] = []

    def spy(
        key: str, *, timeout_seconds: float, lane: str = "ops"
    ) -> notifs_hub.LookupResult:
        timeouts.append(timeout_seconds)
        lanes.append(lane)
        return original_lookup(key, timeout_seconds=timeout_seconds, lane=lane)

    monkeypatch.setattr(notifs_hub, "lookup_message", spy)
    _write_ledger(
        ledger, [(_in_window_ts() + index, f"k{index:02d}") for index in range(15)]
    )
    result = notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert hub.call_count == 10
    assert timeouts == [5.0] * 10
    assert lanes == ["ops"] * 10
    assert len(_key_results(err)) == 10
    summary = _summary(err)
    assert summary["outcome"] == "error"
    assert (summary["keys"], summary["delivered"], summary["failed"]) == (
        "15",
        "0",
        "15",
    )
    assert summary["unchecked"] == "5"
    assert result.unchecked <= result.failed
    assert result.keys == result.delivered + result.failed


@pytest.mark.parametrize("separator", ["ok", "not_found"])
def test_a_success_between_errors_resets_the_abort_count(
    ledger: Path, hub: MagicMock, capsys, separator: str
):
    """
    GIVEN 9 timeouts, an ok or not_found, then 9 more timeouts
    WHEN the tally runs
    THEN no abort happens and every key is looked up (calls == keys).
    """
    keys = [f"k{index:02d}" for index in range(19)]
    for index, key in enumerate(keys):
        if index == 9:
            hub.behaviors[key] = (
                (lambda _k: _states("delivered"))
                if separator == "ok"
                else (lambda _k: _http_error(404))
            )
        else:
            hub.behaviors[key] = lambda _k: TimeoutError("timed out")
    _write_ledger(
        ledger, [(_in_window_ts() + index, key) for index, key in enumerate(keys)]
    )
    notifs_ops_tally.run_tally(now=_NOW)
    summary = _summary(capsys.readouterr().err)
    assert hub.call_count == 19
    assert summary["outcome"] == "ok"
    assert summary["unchecked"] == "0"


def test_the_tally_never_calls_admin_or_posts(ledger: Path, hub: MagicMock):
    """
    GIVEN a ledger with keys
    WHEN the tally runs
    THEN every request is a GET on /v1/messages (no admin path, no POST).
    """
    _write_ledger(ledger, [(_in_window_ts(), "k1"), (_in_window_ts() + 1, "k2")])
    notifs_ops_tally.run_tally(now=_NOW)
    for call in hub.call_args_list:
        request = call.args[1]
        assert request.get_method() == "GET"
        assert "/v1/messages?" in request.full_url
        assert "/v1/admin" not in request.full_url


def test_round_trip_send_ledger_is_parsed_by_the_tally(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN real send_message calls writing the ledger for each documented key shape
    WHEN the tally parser reads that file
    THEN it recovers the exact key and the send ts, so format drift fails here.
    """
    sent_keys = [
        "metrics:flush:failure_notified:1800000000:failure",
        "metrics:gauge:failure_notified:legacy:recovery",
        "daily:BACKUP:failed:scheduled:2026-11-28:1800000000",
        "daily:BACKUP:failed:manual:1800000000",
        "daily_summary:scheduled:2026-11-28:1800000000",
        "daily_summary:manual:1800000000",
    ]
    clock = iter(range(1_790_000_000, 1_790_000_100))
    monkeypatch.setattr(notifs_hub.time, "time", lambda: next(clock))

    def accepted(_key: str) -> MagicMock:
        return _response(202, {"message": {"status": "pending"}, "duplicate": False})

    hub.default[0] = accepted
    for key in sent_keys:
        result = notifs_hub.send_message("text", idempotency_key=key, kind="daily_step")
        assert result.accepted
    parsed, malformed = notifs_ops_tally.parse_ledger(ledger)
    assert malformed == 0
    assert sorted(parsed) == sorted(sent_keys)
    assert sorted(parsed.values()) == sorted(set(parsed.values())), (
        "each key keeps its own ts"
    )
    assert all(1_790_000_000 <= value < 1_790_000_100 for value in parsed.values())
    assert [parsed[key] for key in sent_keys] == sorted(parsed.values())


def test_round_trip_includes_free_form_keys_as_sanitized_tokens(
    ledger: Path, hub: MagicMock
):
    """
    GIVEN a send refused locally for a key with a space (invalid for the hub)
    WHEN the tally parser reads the ledger
    THEN the sanitized one-token key is parsed (the lookup will report not_found).
    """
    notifs_hub.send_message("text", idempotency_key="a b", kind="k")
    parsed, malformed = notifs_ops_tally.parse_ledger(ledger)
    assert malformed == 0
    assert list(parsed) == ["a_b"]


def test_key_mode_prints_the_result_line(hub: MagicMock, capsys):
    """
    GIVEN a delivered key
    WHEN the CLI runs with --key
    THEN it prints an op=tally_key line with the result and lookup outcome, exit 0.
    """
    assert notifs_ops_tally.main(["--key", "daily:X:ok:manual:1"]) == 0
    err = capsys.readouterr().err
    assert (
        "notifs_hub lane=ops op=tally_key" in err
        and "idempotency_key=daily:X:ok:manual:1 result=delivered outcome=ok" in err
    )
    assert _looked_up_key(hub.call_args.args[1]) == "daily:X:ok:manual:1"


def test_no_arguments_runs_the_tally_and_exits_zero(
    ledger: Path, hub: MagicMock, capsys
):
    """
    GIVEN a ledger with one in-window key
    WHEN main() runs with no arguments
    THEN the summary is logged and the exit status is 0.
    """
    _write_ledger(ledger, [(int(time.time()) - 2 * _DAY, "k1")])
    assert notifs_ops_tally.main([]) == 0
    assert _summary(capsys.readouterr().err)["keys"] == "1"


@pytest.mark.parametrize("argv", [[], ["--key", "k1"], ["--bogus"]])
def test_exit_zero_on_every_path(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, argv: list[str]
):
    """
    GIVEN the tally internals raising unexpectedly
    WHEN main() runs (also with bad arguments)
    THEN it still returns 0.
    """

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("unexpected")

    monkeypatch.setattr(notifs_ops_tally, "run_tally", boom)
    monkeypatch.setattr(notifs_ops_tally, "lookup_one", boom)
    assert notifs_ops_tally.main(argv) == 0


def test_closed_stderr_does_not_change_the_exit_status(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN a stderr whose writes raise OSError
    WHEN the tally runs
    THEN main() still returns 0.
    """
    monkeypatch.setattr(
        notifs_ops_tally.sys, "stderr", MagicMock(write=MagicMock(side_effect=OSError))
    )
    assert notifs_ops_tally.main([]) == 0


def test_earliest_ts_wins_whatever_the_line_order(ledger: Path, hub: MagicMock):
    """
    GIVEN a key whose later-ts line precedes its earlier-ts line in the file
    WHEN the ledger is parsed
    THEN the earliest ts is kept, so the window decision uses it.
    """
    _write_ledger(
        ledger,
        [
            (_NOW - 100, "late_first"),
            (_in_window_ts(), "late_first"),
            (_in_window_ts(), "early_first"),
            (_NOW - 9 * _DAY, "early_first"),
        ],
    )
    parsed, _malformed = notifs_ops_tally.parse_ledger(ledger)
    assert parsed == {"late_first": _in_window_ts(), "early_first": _NOW - 9 * _DAY}
    assert notifs_ops_tally.run_tally(now=_NOW).keys == 1


@pytest.mark.parametrize("with_keys", [True, False])
def test_missing_key_directory_logs_missing_key_and_makes_no_request(
    ledger: Path,
    hub: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    with_keys: bool,
):
    """
    GIVEN PRODUCTION=true but no readable key directory
    WHEN the tally runs, with or without in-window keys
    THEN the summary is outcome=missing_key keys=0 and no request is made.
    """
    monkeypatch.delenv("NOTIFS_KEY_DIR")
    if with_keys:
        _write_ledger(ledger, [(_in_window_ts(), "k1")])
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    summary = _summary(err)
    assert (summary["outcome"], summary["keys"]) == ("missing_key", "0")
    for lane in ("activity", "contact"):
        web_summary = _summary(err, lane)
        assert (web_summary["outcome"], web_summary["keys"]) == ("missing_key", "0")
    assert hub.call_count == 0


def test_ten_error_keys_exactly_abort_with_nothing_unchecked(
    ledger: Path, hub: MagicMock, capsys
):
    """
    GIVEN exactly 10 keys whose lookups all fail
    WHEN the tally runs
    THEN all 10 are looked up, none is unchecked, and the outcome is ok
    (error is reserved for runs that left keys unchecked).
    """
    hub.default[0] = lambda _k: TimeoutError("timed out")
    _write_ledger(
        ledger, [(_in_window_ts() + index, f"k{index:02d}") for index in range(10)]
    )
    notifs_ops_tally.run_tally(now=_NOW)
    summary = _summary(capsys.readouterr().err)
    assert hub.call_count == 10
    assert (summary["failed"], summary["unchecked"], summary["outcome"]) == (
        "10",
        "0",
        "ok",
    )


def test_trim_drops_only_lines_older_than_eight_days(
    ledger: Path, hub: MagicMock, capsys
):
    """
    GIVEN ledger lines just outside, on, and inside the 8-day boundary plus junk
    WHEN the tally runs
    THEN only the line older than 8 days is dropped and the count is logged.
    """
    _write_ledger(
        ledger,
        [
            (_NOW - 8 * _DAY - 1, "old"),
            (_NOW - 8 * _DAY, "edge"),
            (_NOW - 2 * _DAY, "mid"),
            (_NOW - 10, "fresh"),
        ],
    )
    with ledger.open("a") as handle:
        handle.write("garbage line\n")
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    remaining = ledger.read_text().splitlines()
    assert len(remaining) == 4
    assert not any("idempotency_key=old " in line for line in remaining)
    assert "garbage line" in remaining
    assert "op=tally_trim ts=" in err
    assert "trimmed=1" in err
    assert not (ledger.parent / (ledger.name + ".trim")).exists()


def test_trim_failure_only_warns_and_keeps_the_outcome(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN a ledger whose atomic rename fails
    WHEN the tally runs
    THEN the summary outcome is unchanged and a trim error line is logged.
    """
    _write_ledger(ledger, [(_NOW - 9 * _DAY, "old"), (_in_window_ts(), "mid")])

    def boom(_self: Path, _target: Path) -> Path:
        raise PermissionError("denied")

    monkeypatch.setattr(Path, "replace", boom)
    result = notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert result.outcome == "ok"
    assert "op=tally_trim" in err
    assert "outcome=error" in err
    assert "idempotency_key=old " in ledger.read_text()


def test_an_empty_key_argument_is_a_lookup_not_the_full_tally(
    ledger: Path, hub: MagicMock, capsys
):
    """
    GIVEN --key with an empty string
    WHEN main() runs
    THEN one key line is printed and no tally summary is.
    """
    assert notifs_ops_tally.main(["--key", ""]) == 0
    err = capsys.readouterr().err
    assert "op=tally_key" in err
    assert _TALLY_PREFIX not in err.replace(_TALLY_KEY_PREFIX, "")


def test_key_mode_without_production_makes_no_request(
    hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN PRODUCTION unset
    WHEN --key runs
    THEN no request is made and the line reports lookup_error with outcome=skip.
    """
    monkeypatch.delenv("PRODUCTION")
    assert notifs_ops_tally.main(["--key", "k1"]) == 0
    err = capsys.readouterr().err
    assert hub.call_count == 0
    assert "result=lookup_error outcome=skip" in err


def test_an_unexpected_failure_logs_the_fallback_error_line_and_exits_zero(
    ledger: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN the client's lookup raising unexpectedly
    WHEN main() runs
    THEN it logs an op=tally outcome=error line and returns 0.
    """

    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("unexpected")

    _write_ledger(ledger, [(int(time.time()) - 2 * _DAY, "k1")])
    monkeypatch.setattr(notifs_hub, "lookup_message", boom)
    assert notifs_ops_tally.main([]) == 0
    err = capsys.readouterr()
    assert "op=tally ts=" in err.err and "outcome=error error=RuntimeError" in err.err
    assert err.out == ""


def test_web_keys_are_tallied_per_lane_across_two_daily_files(
    ledger: Path, web_dir: Path, hub: MagicMock, capsys
):
    """
    GIVEN activity and contact keys spread over two daily files, one key in both
    WHEN the tally runs
    THEN each lane has its own summary with exact counters and the duplicate key
    counts once (earliest ts), and the ops line is unaffected.
    """
    base = _in_window_ts()
    _write_web(
        web_dir,
        _date_of(base),
        [(base, "activity:a1", "activity"), (base + 1, "contact:1", "contact")],
    )
    _write_web(
        web_dir,
        _date_of(base + _DAY),
        [
            (base + 10, "activity:a1", "activity"),
            (base + 11, "activity:a2", "activity"),
        ],
    )
    hub.behaviors["contact:1"] = lambda _k: _states("dead")
    _write_ledger(ledger, [(base, "ops-1")])
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    activity = _summary(err, "activity")
    contact = _summary(err, "contact")
    assert (activity["keys"], activity["delivered"], activity["failed"]) == (
        "2",
        "2",
        "0",
    )
    assert (contact["keys"], contact["delivered"], contact["failed"]) == ("1", "0", "1")
    assert activity["ledger"] == contact["ledger"] == "ok"
    assert _summary(err)["keys"] == "1"
    assert "ledger" not in _summary(err)
    assert "lane=contact op=tally_key" in err
    assert "lane=activity op=lookup" in err
    assert "lane=contact op=lookup" in err


@pytest.mark.parametrize("lane", ["activity", "contact"])
@pytest.mark.parametrize(
    ("ts_offset", "counted"),
    [(_DAY, True), (_DAY - 1, False), (8 * _DAY, True), (8 * _DAY + 1, False)],
)
def test_web_window_edges_are_inclusive_per_lane(
    web_dir: Path, hub: MagicMock, capsys, lane: str, ts_offset: int, counted: bool
):
    """
    GIVEN one web key at a window edge
    WHEN the tally runs
    THEN it is counted only inside the inclusive window, on its own lane only.
    """
    ts = _NOW - ts_offset
    _write_web(web_dir, _date_of(ts), [(ts, f"{lane}:1", lane)])
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert _summary(err, lane)["keys"] == ("1" if counted else "0")
    other = "contact" if lane == "activity" else "activity"
    assert _summary(err, other)["keys"] == "0"


def test_the_abort_counter_is_shared_across_lanes(
    ledger: Path, web_dir: Path, hub: MagicMock, capsys
):
    """
    GIVEN 4 ops, 4 activity and 4 contact keys whose lookups all time out
    WHEN the tally runs
    THEN lookups stop at 10 in total and the remainder is unchecked on contact.
    """
    hub.default[0] = lambda _k: TimeoutError("timed out")
    base = _in_window_ts()
    _write_ledger(ledger, [(base + idx, f"ops-{idx}") for idx in range(4)])
    _write_web(
        web_dir,
        _date_of(base),
        [(base + idx, f"activity:{idx}", "activity") for idx in range(4)]
        + [(base + idx, f"contact:{idx}", "contact") for idx in range(4)],
    )
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert hub.call_count == 10
    contact = _summary(err, "contact")
    assert (contact["keys"], contact["unchecked"], contact["outcome"]) == (
        "4",
        "2",
        "error",
    )
    assert _summary(err, "activity")["unchecked"] == "0"
    assert _summary(err)["unchecked"] == "0"


def test_prune_deletes_only_files_before_the_window_start_date(
    web_dir: Path, hub: MagicMock, capsys
):
    """
    GIVEN web files before, on and after the window-start date plus odd names
    WHEN the tally runs
    THEN only the older file is deleted (one tally_prune line), the boundary
    file, a newer file and non-matching names stay, and no file is rewritten.
    """
    window_start = _NOW - 8 * _DAY
    old = _write_web(web_dir, _date_of(window_start - _DAY), [])
    boundary = _write_web(web_dir, _date_of(window_start), [])
    newer = _write_web(web_dir, _date_of(_NOW), [])
    odd = web_dir / "notifs-web-sends-2020-13-45.log"
    odd.write_text("")
    other = web_dir / "other.log"
    other.write_text("")
    before = boundary.stat().st_mtime_ns
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert not old.exists()
    assert boundary.exists() and newer.exists() and odd.exists() and other.exists()
    assert boundary.stat().st_mtime_ns == before
    prune_lines = [text for text in err.splitlines() if "op=tally_prune" in text]
    assert len(prune_lines) == 1
    assert f"file={old.name} outcome=ok" in prune_lines[0]


def test_a_prune_delete_failure_is_swallowed(
    web_dir: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN an old web file that cannot be deleted
    WHEN the tally runs
    THEN a tally_prune outcome=error line is logged and the run completes.
    """
    old = _write_web(web_dir, _date_of(_NOW - 10 * _DAY), [])

    def boom(_self: Path, *_args: Any, **_kwargs: Any) -> None:
        raise PermissionError("nope")

    monkeypatch.setattr(Path, "unlink", boom)
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert old.exists()
    assert "op=tally_prune ts=" in err and "outcome=error error=PermissionError" in err
    assert _summary(err, "activity")["ledger"] == "ok"


def test_a_missing_web_directory_is_visible_and_ok_when_present(
    web_dir: Path, hub: MagicMock, capsys
):
    """
    GIVEN no web ledger directory, then an empty one
    WHEN the tally runs
    THEN both web lanes read keys=0 ledger=missing, then ledger=ok.
    """
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    for lane in ("activity", "contact"):
        summary = _summary(err, lane)
        assert (summary["keys"], summary["ledger"]) == ("0", "missing")
    web_dir.mkdir()
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    for lane in ("activity", "contact"):
        assert _summary(err, lane)["ledger"] == "ok"


def test_an_unreadable_web_file_is_visible_and_others_still_count(
    ledger: Path, web_dir: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN one web file whose read raises PermissionError, a readable one, and an
    unreadable file old enough to prune
    WHEN the tally runs
    THEN both web lanes read ledger=unreadable, the readable file still counts,
    the ops line is unaffected and the old unreadable file is still pruned.
    """
    base = _in_window_ts()
    bad_name = f"notifs-web-sends-{_date_of(base)}.log"
    old = _write_web(web_dir, _date_of(_NOW - 12 * _DAY), [])
    _write_web(web_dir, _date_of(base), [(base, "activity:1", "activity")])
    _write_web(web_dir, _date_of(base + _DAY), [(base + _DAY, "contact:1", "contact")])
    real_read_text = Path.read_text

    def guarded(self: Path, *args: Any, **kwargs: Any) -> str:
        if self.name in (bad_name, old.name):
            raise PermissionError("denied")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded)
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert _summary(err, "activity")["ledger"] == "unreadable"
    assert _summary(err, "contact")["ledger"] == "unreadable"
    assert _summary(err, "activity")["keys"] == "0"
    assert _summary(err, "contact")["keys"] == "1"
    assert "ledger" not in _summary(err)
    assert not old.exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="file modes are not enforced for root")
def test_a_chmod_000_web_file_reads_as_unreadable(
    web_dir: Path, hub: MagicMock, capsys
):
    """
    GIVEN a web ledger file with mode 000
    WHEN the tally runs
    THEN both web lanes read ledger=unreadable.
    """
    base = _in_window_ts()
    _write_web(web_dir, _date_of(base), [(base, "activity:1", "activity")], mode=0)
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert _summary(err, "activity")["ledger"] == "unreadable"
    assert _summary(err, "contact")["ledger"] == "unreadable"


def test_round_trip_web_sends_are_recovered_by_the_tally(
    web_dir: Path, hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN real send_message calls on activity and contact writing the web ledger
    WHEN the tally reads the directory and then runs over it
    THEN it recovers the exact keys and send ts per lane, each web summary reads
    keys=1, and no bearer key leaks into the files or any logged line.
    """
    web_dir.mkdir()
    send_ts = {"now": 1_790_000_000}
    real_time = time.time
    monkeypatch.setattr(notifs_hub.time, "time", lambda: send_ts["now"])
    hub.default[0] = lambda _k: _response(
        202, {"message": {"status": "pending"}, "duplicate": False}
    )
    activity = notifs_hub.send_message(
        "x", idempotency_key="activity:abc123", kind="activity", channel="activity"
    )
    send_ts["now"] = 1_790_000_050
    contact = notifs_hub.send_message(
        "x",
        idempotency_key="contact:7",
        kind="contact_form",
        channel="contact",
        wait_seconds=10,
        timeout_seconds=15.0,
    )
    assert activity.accepted and contact.accepted
    web = notifs_ops_tally.read_web_ledger(web_dir)
    assert web.malformed == 0 and web.state == "ok"
    assert list(web.first_seen["activity"]) == ["activity:abc123"]
    assert list(web.first_seen["contact"]) == ["contact:7"]
    assert web.first_seen["activity"] == {"activity:abc123": 1_790_000_000}
    assert web.first_seen["contact"] == {"contact:7": 1_790_000_050}
    monkeypatch.setattr(notifs_hub.time, "time", real_time)
    capsys.readouterr()
    notifs_ops_tally.run_tally(now=1_790_000_050 + 2 * _DAY)
    err = capsys.readouterr().err
    assert _summary(err, "activity")["keys"] == "1"
    assert _summary(err, "contact")["keys"] == "1"
    contents = "".join(path.read_text() for path in web_dir.iterdir())
    assert _KEY not in contents
    assert _KEY not in err


@pytest.mark.parametrize(
    ("key", "lane"),
    [
        ("activity:abc", "activity"),
        ("contact:7", "contact"),
        ("ops-heartbeat:x", "ops"),
        ("plainkey", "ops"),
    ],
)
def test_key_mode_derives_the_lane_from_the_key_prefix(
    hub: MagicMock, capsys, key: str, lane: str
):
    """
    GIVEN a key with an activity:, contact:, other or no prefix
    WHEN the CLI runs with --key
    THEN the lookup line and the tally_key line carry the derived lane.
    """
    assert notifs_ops_tally.main(["--key", key]) == 0
    err = capsys.readouterr().err
    assert f"lane={lane} op=lookup " in err
    assert f"lane={lane} op=tally_key " in err


@pytest.mark.parametrize("failure", ["missing_key", "error", "skip"])
def test_a_prelude_failure_emits_three_summary_lines(
    ledger: Path,
    web_dir: Path,
    hub: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
    failure: str,
):
    """
    GIVEN a prelude failure with keys on every lane
    WHEN the tally runs
    THEN exactly three op=tally lines (ops, activity, contact) each keys=0 with
    the prelude outcome, the web lines carry ledger=ok, nothing is looked up and
    nothing is pruned.
    """
    if failure == "missing_key":
        monkeypatch.delenv("NOTIFS_KEY_DIR")
    elif failure == "error":
        monkeypatch.setenv("NOTIFS_BASE_URL", "http://insecure.example.test")
    else:
        monkeypatch.setenv("PRODUCTION", "false")
    base = _in_window_ts()
    _write_ledger(ledger, [(base, "ops-1")])
    old = _write_web(web_dir, _date_of(_NOW - 12 * _DAY), [])
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert len([text for text in err.splitlines() if " op=tally " in text]) == 3
    for lane in ("ops", "activity", "contact"):
        summary = _summary(err, lane)
        assert (summary["keys"], summary["outcome"]) == ("0", failure)
    assert _summary(err, "activity")["ledger"] == "ok"
    assert _summary(err, "contact")["ledger"] == "ok"
    assert hub.call_count == 0
    assert old.exists()


def test_a_prelude_failure_reports_a_missing_web_directory(
    hub: MagicMock, monkeypatch: pytest.MonkeyPatch, capsys
):
    """
    GIVEN a missing key directory and no web ledger directory
    WHEN the tally runs
    THEN the web lines read ledger=missing.
    """
    monkeypatch.delenv("NOTIFS_KEY_DIR")
    notifs_ops_tally.run_tally(now=_NOW)
    err = capsys.readouterr().err
    assert _summary(err, "activity")["ledger"] == "missing"
    assert _summary(err, "contact")["ledger"] == "missing"


def test_module_is_stdlib_only_beyond_the_client():
    """
    GIVEN scripts/notifs_ops_tally.py
    WHEN its imports are inspected
    THEN it imports no third-party module and only the project's own client.
    """
    source = Path(notifs_ops_tally.__file__).read_text()
    for name in ("requests", "redis", "flask", "backend", "yaml", "sqlalchemy"):
        assert f"import {name}" not in source
        assert f"from {name}" not in source
    assert "from scripts import notifs_hub" in source
    assert_module_is_stdlib_only(
        Path(notifs_hub.__file__),
        ("requests", "redis", "flask", "backend", "yaml", "sqlalchemy"),
    )
