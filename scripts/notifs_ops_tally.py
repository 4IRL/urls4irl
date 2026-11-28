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

    notifs_hub lane=ops op=tally ts= window_start= window_end= keys= delivered= failed= unchecked= malformed= outcome=
    notifs_hub lane=ops op=tally_key ts= idempotency_key= result=

CLI: no arguments runs the tally; ``--key <idempotency_key>`` looks one key up and
prints its result line. The delivery key is read by the client on every lookup and
never logged. With ``PRODUCTION != "true"`` no request is made.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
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

_LEDGER_LINE_RE = re.compile(
    r"^notifs_hub lane=ops op=send ts=(\d+) "
    r"channel=\S+ kind=\S+ idempotency_key=(\S+) path=hub "
)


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


def _key_line(*, key: str, result: str, outcome: str | None = None) -> str:
    suffix = f" outcome={outcome}" if outcome is not None else ""
    return (
        f"notifs_hub lane=ops op=tally_key ts={int(time.time())} "
        f"idempotency_key={notifs_hub._token(key)} result={result}{suffix}"
    )


def _summary_line(
    *, now: int, window_start: int, window_end: int, result: TallyResult
) -> str:
    return (
        f"notifs_hub lane=ops op=tally ts={now} window_start={window_start} "
        f"window_end={window_end} keys={result.keys} delivered={result.delivered} "
        f"failed={result.failed} unchecked={result.unchecked} "
        f"malformed={result.malformed} outcome={result.outcome}"
    )


def run_tally(now: int | None = None) -> TallyResult:
    """Tally the window's keys against the hub and log the summary."""
    current = int(time.time()) if now is None else now
    window_start = current - WINDOW_START_SECONDS
    window_end = current - WINDOW_END_SECONDS
    prelude = notifs_hub._prelude()
    if prelude.outcome:
        result = TallyResult(0, 0, 0, 0, 0, prelude.outcome)
        _emit(
            _summary_line(
                now=current,
                window_start=window_start,
                window_end=window_end,
                result=result,
            )
        )
        return result
    first_seen, malformed = parse_ledger(notifs_hub.OPS_SEND_LEDGER)
    in_window = sorted(
        (timestamp, key)
        for key, timestamp in first_seen.items()
        if window_start <= timestamp <= window_end
    )
    delivered = 0
    failed = 0
    unchecked = 0
    consecutive_errors = 0
    aborted = False
    for index, (_timestamp, key) in enumerate(in_window):
        if aborted:
            unchecked = len(in_window) - index
            failed += unchecked
            break
        lookup = notifs_hub.lookup_message(
            key, timeout_seconds=TALLY_LOOKUP_TIMEOUT_SECONDS
        )
        key_result = classify(lookup)
        if key_result == RESULT_DELIVERED:
            delivered += 1
        else:
            failed += 1
            _emit(_key_line(key=key, result=key_result))
        if key_result == RESULT_LOOKUP_ERROR:
            consecutive_errors += 1
            if consecutive_errors >= TALLY_MAX_CONSECUTIVE_LOOKUP_ERRORS:
                aborted = True
        else:
            consecutive_errors = 0
    result = TallyResult(
        delivered + failed,
        delivered,
        failed,
        unchecked,
        malformed,
        "error" if unchecked > 0 else "ok",
    )
    _emit(
        _summary_line(
            now=current, window_start=window_start, window_end=window_end, result=result
        )
    )
    trim_ledger(notifs_hub.OPS_SEND_LEDGER, cutoff=window_start)
    return result


def lookup_one(key: str) -> str:
    """Look one key up, print its result line and return the result."""
    lookup = notifs_hub.lookup_message(
        key, timeout_seconds=notifs_hub.DEFAULT_TIMEOUT_SECONDS
    )
    key_result = classify(lookup)
    _emit(_key_line(key=key, result=key_result, outcome=lookup.outcome))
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
