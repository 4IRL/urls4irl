"""Weekly delivery tally for ops alerts sent through the 4irl-notifs hub.

Reads the send ledger (``OPS_SEND_LEDGER``, one ``lane=ops op=send`` line per
production send attempt), looks each distinct idempotency key up on the hub and
logs how many alerts were actually delivered. It only observes: it never sends a
message, never calls ``/v1/admin`` and always exits 0.

Window: keys whose first ``ts`` satisfies ``now - 8 days <= ts <= now - 24 hours``
(both ends inclusive, so a key exactly on a boundary may be counted in two
consecutive weekly runs).

A key is delivered only when the lookup is ``ok``, has at least one delivery row
and every row is ``delivered``. Everything else is failed with a result of
``dead``, ``pending``, ``no_rows``, ``not_found``, ``lookup_error`` (``timeout``,
``error``, ``http_*``, and a mid-run ``missing_key``/``skip``) or ``unchecked``.
After ``TALLY_MAX_CONSECUTIVE_LOOKUP_ERRORS`` consecutive lookup errors the tally
stops looking keys up and counts the rest failed as ``unchecked``.

Log lines (stderr, like every ``lane=ops`` line)::

    notifs_hub lane=<ops|activity|contact> op=tally ts= window_start= window_end= keys= delivered= failed= unchecked= malformed= outcome= [ledger=ok|missing|unreadable]
    notifs_hub lane=<lane> op=tally_key ts= idempotency_key= result=
    notifs_hub lane=web op=tally_prune ts= file= outcome=<ok|error>

The activity and contact lanes are read from the web's daily ledger files
(``notifs-web-sends-<UTC date>.log`` in ``WEB_SEND_LEDGER_DIR``); only the web
lane lines carry ``ledger=``. A prelude failure emits one summary line per lane.
Whole web files dated before the window start's UTC date are deleted after the
lookups (never rewritten). The consecutive lookup error counter is shared by all
lanes. The ``main()`` catch-all deliberately stays one ``lane=ops`` error line.

CLI: no arguments runs the tally; ``--key <idempotency_key>`` looks one key up and
prints its result line. The delivery key is read by the client on every lookup and
never logged. With ``PRODUCTION != "true"`` no request is made.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

from scripts import notifs_hub

TALLY_LOOKUP_TIMEOUT_SECONDS: float = 5.0
TALLY_MAX_CONSECUTIVE_LOOKUP_ERRORS: int = 10
WINDOW_START_SECONDS: int = 8 * 24 * 3600
WINDOW_END_SECONDS: int = 24 * 3600

RESULT_DELIVERED: str = "delivered"
RESULT_DEAD: str = "dead"
RESULT_PENDING: str = "pending"
RESULT_NO_ROWS: str = "no_rows"
RESULT_NOT_FOUND: str = "not_found"
RESULT_LOOKUP_ERROR: str = "lookup_error"
RESULT_UNCHECKED: str = "unchecked"

LEDGER_OK: str = "ok"
LEDGER_MISSING: str = "missing"
LEDGER_UNREADABLE: str = "unreadable"

WEB_LANES: frozenset[str] = notifs_hub.WEB_LANES
LANES: tuple[str, ...] = ("ops", "activity", "contact")

_LEDGER_LINE_RE = re.compile(
    r"^notifs_hub lane=ops op=send ts=(\d+) "
    r"channel=\S+ kind=\S+ idempotency_key=(\S+) path=hub "
)
_WEB_LEDGER_LINE_RE = re.compile(
    r"^notifs_hub lane=(activity|contact) op=send ts=(\d+) "
    r"channel=\S+ kind=\S+ idempotency_key=(\S+) path=hub "
)
_WEB_FILE_RE = re.compile(r"^notifs-web-sends-(\d{4}-\d{2}-\d{2})\.log$")


class TallyResult(NamedTuple):
    keys: int
    delivered: int
    failed: int
    unchecked: int
    malformed: int
    outcome: str


def _emit(line: str) -> None:
    try:
        print(line, file=sys.stderr, flush=True)
    except OSError, ValueError:
        pass  # a closed stderr must never change the exit status


def parse_ledger(path: Path) -> tuple[dict[str, int], int]:
    """Return ``({idempotency_key: earliest ts}, malformed line count)``."""
    first_seen: dict[str, int] = {}
    malformed = 0
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return first_seen, malformed
    for line in lines:
        if not line.strip():
            continue
        match = _LEDGER_LINE_RE.match(line)
        if match is None:
            malformed += 1
            continue
        timestamp = int(match.group(1))
        key = match.group(2)
        if key not in first_seen or timestamp < first_seen[key]:
            first_seen[key] = timestamp
    return first_seen, malformed


def trim_ledger(path: Path, *, cutoff: int) -> int:
    """Drop ledger lines with ``ts < cutoff`` (atomic rewrite); return the count.

    Unparseable lines are kept. Any failure only warns and returns 0.
    """
    temp_path = path.with_name(path.name + ".trim")
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        kept: list[str] = []
        for line in lines:
            match = _LEDGER_LINE_RE.match(line)
            if match is None or int(match.group(1)) >= cutoff:
                kept.append(line)
        trimmed = len(lines) - len(kept)
        if trimmed == 0:
            return 0
        temp_path.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
        temp_path.replace(path)
    except FileNotFoundError:
        return 0
    except OSError as exc:
        _emit(
            f"notifs_hub lane=ops op=tally_trim ts={int(time.time())} "
            f"outcome=error error={notifs_hub._line_error(f'{type(exc).__name__}: {exc}')}"
        )
        return 0
    _emit(
        f"notifs_hub lane=ops op=tally_trim ts={int(time.time())} "
        f"outcome=ok trimmed={trimmed} cutoff={cutoff}"
    )
    return trimmed


def classify(lookup: notifs_hub.LookupResult) -> str:
    """Map a hub lookup to a per-key result."""
    if lookup.outcome == "not_found":
        return RESULT_NOT_FOUND
    if lookup.outcome != "ok":
        return RESULT_LOOKUP_ERROR
    states = lookup.delivery_states
    if not states:
        return RESULT_NO_ROWS
    if all(state == "delivered" for state in states):
        return RESULT_DELIVERED
    if "dead" in states:
        return RESULT_DEAD
    return RESULT_PENDING


def _key_line(
    *, key: str, result: str, lane: str = "ops", outcome: str | None = None
) -> str:
    suffix = f" outcome={outcome}" if outcome is not None else ""
    return (
        f"notifs_hub lane={lane} op=tally_key ts={int(time.time())} "
        f"idempotency_key={notifs_hub._token(key)} result={result}{suffix}"
    )


def _summary_line(
    *,
    now: int,
    window_start: int,
    window_end: int,
    result: TallyResult,
    lane: str = "ops",
    ledger: str | None = None,
) -> str:
    ledger_token = "" if ledger is None else f" ledger={ledger}"
    return (
        f"notifs_hub lane={lane} op=tally ts={now} window_start={window_start} "
        f"window_end={window_end} keys={result.keys} delivered={result.delivered} "
        f"failed={result.failed} unchecked={result.unchecked} "
        f"malformed={result.malformed} outcome={result.outcome}{ledger_token}"
    )


class WebLedger(NamedTuple):
    first_seen: dict[str, dict[str, int]]  # lane -> {key: earliest ts}
    malformed: int
    state: str  # LEDGER_OK | LEDGER_MISSING | LEDGER_UNREADABLE


def _web_ledger_files(directory: Path) -> list[Path]:
    """The ``notifs-web-sends-*.log`` files in ``directory``; raises ``OSError``."""
    return sorted(
        path
        for path in directory.iterdir()
        if _WEB_FILE_RE.match(path.name) is not None
    )


def read_web_ledger(directory: Path) -> WebLedger:
    """Earliest ``ts`` per key and lane across every web daily ledger file."""
    first_seen: dict[str, dict[str, int]] = {lane: {} for lane in WEB_LANES}
    malformed = 0
    try:
        is_directory = directory.is_dir()
    except OSError:
        return WebLedger(first_seen, malformed, LEDGER_UNREADABLE)
    if not is_directory:
        return WebLedger(first_seen, malformed, LEDGER_MISSING)
    state = LEDGER_OK
    try:
        files = _web_ledger_files(directory)
    except OSError:
        return WebLedger(first_seen, malformed, LEDGER_UNREADABLE)
    for path in files:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            state = LEDGER_UNREADABLE
            continue
        for line in lines:
            if not line.strip():
                continue
            match = _WEB_LEDGER_LINE_RE.match(line)
            if match is None:
                malformed += 1
                continue
            lane, key, timestamp = match.group(1), match.group(3), int(match.group(2))
            seen = first_seen[lane]
            if key not in seen or timestamp < seen[key]:
                seen[key] = timestamp
    return WebLedger(first_seen, malformed, state)


def prune_web_ledger(directory: Path, *, window_start: int) -> int:
    """Delete whole web ledger files dated before ``window_start``'s UTC date."""
    cutoff_date = datetime.fromtimestamp(window_start, tz=timezone.utc).date()
    try:
        files = _web_ledger_files(directory)
    except OSError:
        return 0
    pruned = 0
    for path in files:
        match = _WEB_FILE_RE.match(path.name)
        if match is None:
            continue
        try:
            file_date = datetime.strptime(match.group(1), "%Y-%m-%d").date()
        except ValueError:
            continue  # a malformed date is left alone
        if file_date >= cutoff_date:
            continue
        error = ""
        try:
            path.unlink()
            pruned += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            error = f"{type(exc).__name__}: {exc}"
        outcome = "error" if error else "ok"
        suffix = f" error={notifs_hub._line_error(error)}" if error else ""
        _emit(
            f"notifs_hub lane=web op=tally_prune ts={int(time.time())} "
            f"file={notifs_hub._token(path.name)} outcome={outcome}{suffix}"
        )
    return pruned


@dataclass
class _RunState:
    """Lookup-error counter shared by every lane in one run."""

    consecutive_errors: int = 0
    aborted: bool = False


def _tally_lane(
    *,
    lane: str,
    in_window: list[tuple[int, str]],
    malformed: int,
    run_state: _RunState,
) -> TallyResult:
    delivered = 0
    failed = 0
    unchecked = 0
    for index, (_timestamp, key) in enumerate(in_window):
        if run_state.aborted:
            unchecked = len(in_window) - index
            failed += unchecked
            break
        lookup = notifs_hub.lookup_message(
            key, timeout_seconds=TALLY_LOOKUP_TIMEOUT_SECONDS, lane=lane
        )
        key_result = classify(lookup)
        if key_result == RESULT_DELIVERED:
            delivered += 1
        else:
            failed += 1
            _emit(_key_line(key=key, result=key_result, lane=lane))
        if key_result == RESULT_LOOKUP_ERROR:
            run_state.consecutive_errors += 1
            if run_state.consecutive_errors >= TALLY_MAX_CONSECUTIVE_LOOKUP_ERRORS:
                run_state.aborted = True
        else:
            run_state.consecutive_errors = 0
    return TallyResult(
        delivered + failed,
        delivered,
        failed,
        unchecked,
        malformed,
        "error" if unchecked > 0 else "ok",
    )


def _window_keys(
    first_seen: dict[str, int], *, window_start: int, window_end: int
) -> list[tuple[int, str]]:
    return sorted(
        (timestamp, key)
        for key, timestamp in first_seen.items()
        if window_start <= timestamp <= window_end
    )


def run_tally(now: int | None = None) -> TallyResult:
    """Tally every lane's window keys against the hub; return the ops result."""
    current = int(time.time()) if now is None else now
    window_start = current - WINDOW_START_SECONDS
    window_end = current - WINDOW_END_SECONDS
    web_dir = notifs_hub.WEB_SEND_LEDGER_DIR
    prelude = notifs_hub._prelude()
    if prelude.outcome:
        result = TallyResult(0, 0, 0, 0, 0, prelude.outcome)
        web_state = read_web_ledger(web_dir).state
        for lane in LANES:
            _emit(
                _summary_line(
                    now=current,
                    window_start=window_start,
                    window_end=window_end,
                    result=result,
                    lane=lane,
                    ledger=None if lane == "ops" else web_state,
                )
            )
        return result
    run_state = _RunState()
    first_seen, malformed = parse_ledger(notifs_hub.OPS_SEND_LEDGER)
    ops_result = _tally_lane(
        lane="ops",
        in_window=_window_keys(
            first_seen, window_start=window_start, window_end=window_end
        ),
        malformed=malformed,
        run_state=run_state,
    )
    _emit(
        _summary_line(
            now=current,
            window_start=window_start,
            window_end=window_end,
            result=ops_result,
        )
    )
    trim_ledger(notifs_hub.OPS_SEND_LEDGER, cutoff=window_start)
    web = read_web_ledger(web_dir)
    for lane in sorted(WEB_LANES):
        lane_result = _tally_lane(
            lane=lane,
            in_window=_window_keys(
                web.first_seen[lane], window_start=window_start, window_end=window_end
            ),
            malformed=web.malformed,
            run_state=run_state,
        )
        _emit(
            _summary_line(
                now=current,
                window_start=window_start,
                window_end=window_end,
                result=lane_result,
                lane=lane,
                ledger=web.state,
            )
        )
    if web.state != LEDGER_MISSING:
        prune_web_ledger(web_dir, window_start=window_start)
    return ops_result


def lane_for_key(key: str) -> str:
    """The lane an idempotency key belongs to, from its prefix (default ``ops``)."""
    for lane in sorted(WEB_LANES):
        if key.startswith(f"{lane}:"):
            return lane
    return "ops"


def lookup_one(key: str) -> str:
    """Look one key up, print its result line and return the result."""
    lane = lane_for_key(key)
    lookup = notifs_hub.lookup_message(
        key, timeout_seconds=notifs_hub.DEFAULT_TIMEOUT_SECONDS, lane=lane
    )
    key_result = classify(lookup)
    _emit(_key_line(key=key, result=key_result, lane=lane, outcome=lookup.outcome))
    return key_result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Weekly ops-alert delivery tally.")
    parser.add_argument(
        "--key", help="Look up one idempotency key and print its result"
    )
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 0
    try:
        if args.key is not None:
            lookup_one(args.key)
        else:
            run_tally()
    except Exception as exc:  # noqa: BLE001 - an observability job always exits 0
        _emit(
            f"notifs_hub lane=ops op=tally ts={int(time.time())} outcome=error "
            f"error={notifs_hub._line_error(f'{type(exc).__name__}: {exc}')}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
