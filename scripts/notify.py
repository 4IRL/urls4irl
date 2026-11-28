"""Single source of truth for every workflow-container ops alert.

The ``workflow`` container's three scheduled jobs (daily backup, every-minute
metrics flush, hourly gauge sample) all route their alerts through this
module. It owns message construction, the idempotency keys, the daily-summary
decision, the point-in-time metrics-health snapshot, and the Redis-backed
failure/recovery flow (outage-start epoch flag plus a recovery-pending marker).
Delivery goes through the notification hub client ``notifs_hub.py``; no HTTP
code lives here.

Stdlib-only plus ``redis`` (already resident in ``/opt/metrics-venv``, the
workflow venv that has no Flask/SQLAlchemy). Mirrors the
``check_flush_liveness.py`` shape: pure decision functions are unit-tested with
a ``MagicMock`` Redis client and an injected ``now_epoch``; the thin impure
``send``/``main`` shims handle the hub call + Redis I/O.

The two sentinel keys this module reads are hardcoded literals (matching the
``check_flush_liveness.py`` precedent) because importing ``metrics_strs`` would
drag in ``backend/__init__.py`` and crash on the missing Flask install. A unit
test cross-checks the literals against ``METRICS_REDIS`` so a rename on either
side is caught.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import redis

HUB_MODULE_NAME: str = "_notifs_hub"


def _load_hub_module() -> ModuleType:
    """Return the shared hub client, loading it from this file's directory.

    Reuses an already-loaded ``sys.modules["_notifs_hub"]`` (the flush and
    gauge callers load it before this module) so exactly one hub-client
    instance exists per process; otherwise side-loads ``notifs_hub.py`` that
    sits beside this file (``/app/scripts`` in the image, ``scripts/`` in the
    repo).
    """
    existing = sys.modules.get(HUB_MODULE_NAME)
    if existing is not None:
        return existing
    hub_path = Path(__file__).resolve().parent / "notifs_hub.py"
    spec = importlib.util.spec_from_file_location(HUB_MODULE_NAME, hub_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load spec for {hub_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[HUB_MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


_notifs_hub = _load_hub_module()

MESSAGE_PREFIX: str = "DOCKER: "
CONTAINER_ENVIRONMENT_FILE: str = "/app/container_environment"
RECOVERY_PENDING_TTL_SECONDS: int = 21600
LEGACY_EPOCH_TOKEN: str = "legacy"
KIND_FAILURE: str = "failure"
KIND_RECOVERY: str = "recovery"
KIND_SUMMARY: str = "summary"
_ALLOWED_KEY_KINDS: frozenset[str] = frozenset((KIND_FAILURE, KIND_RECOVERY))
_TERMINAL_DUPLICATE_OUTCOMES: frozenset[str] = frozenset(
    ("status_dead", "status_partial", "status_cancelled")
)

# Hub outcome of the most recent ``send()`` call ("" when the client raised).
# ``notify_job_success`` reads it to spot a terminal duplicate on the retry.
last_send_outcome: str = ""

STATUS_SUCCESS: str = "SUCCESS"
STATUS_FAILURE: str = "FAILURE"
STATUS_RECOVERED: str = "RECOVERED"
STATUS_INFO: str = "INFO"

# What kicked off a backup run: the 1 AM cron ("scheduled") or an admin's
# "Trigger Backup" action ("manual"). Surfaced in every backup Discord message
# so a manual run is distinguishable from the nightly one at a glance.
TRIGGER_SCHEDULED: str = "scheduled"
TRIGGER_MANUAL: str = "manual"
MANUAL_TRIGGER_MARKER: str = "(manual)"
_ALLOWED_TRIGGERS: frozenset[str] = frozenset((TRIGGER_SCHEDULED, TRIGGER_MANUAL))

STATUS_OK_GLYPH: str = "✅"
STATUS_FAIL_GLYPH: str = "❌"
STATUS_SKIP_GLYPH: str = "💤"

HEALTH_OK_GLYPH: str = "🟢"
HEALTH_STALE_GLYPH: str = "🔴"
HEALTH_UNKNOWN_GLYPH: str = "❔"

AREA_DB: str = "💾"
AREA_LOGS: str = "📄"
AREA_REMOTE: str = "☁️"
AREA_METRICS: str = "📊"

SUMMARY_TITLE_TEMPLATE: str = "**Daily Backup — {status}**"
SUMMARY_TITLE_MANUAL_TEMPLATE: str = "**Manual Backup — {status}**"
METRICS_HEADER_TEMPLATE: str = "**Metrics — {verdict}**"
METRICS_VERDICT_HEALTHY: str = "HEALTHY"
METRICS_VERDICT_STALE: str = "STALE"
METRICS_VERDICT_UNKNOWN: str = "UNKNOWN"

DATABASE_LABEL: str = "Database"
LOGS_LABEL: str = "Logs"
REMOTE_DB_LABEL: str = "R2 daily"
REMOTE_MONTHLY_LABEL: str = "R2 monthly"
REMOTE_LOGS_LABEL: str = "R2 logs"
FLUSH_JOB_LABEL: str = "Minute Flush"
GAUGE_JOB_LABEL: str = "Hourly Snapshot"

HEALTH_STALE_AFTER_SECONDS: int = 5400
FLUSH_LAST_SUCCESS_KEY: str = "metrics:flush:last_success_epoch"
GAUGE_LAST_SUCCESS_KEY: str = "metrics:gauges:last_sample_epoch"

_REMOTE_STATUS_OK: str = "ok"
_REMOTE_STATUS_FAIL: str = "fail"
_REMOTE_STATUS_SKIP: str = "skip"
_ALLOWED_REMOTE_STATUSES: frozenset[str] = frozenset(
    (_REMOTE_STATUS_OK, _REMOTE_STATUS_FAIL, _REMOTE_STATUS_SKIP)
)

_HEALTH_STATE_HEALTHY: str = "healthy"
_HEALTH_STATE_STALE: str = "stale"
_HEALTH_STATE_UNKNOWN: str = "unknown"

_MISSING_JOB_STATUS_ERROR: str = "--job and --status are required without --summary"


def _validate_trigger(trigger: str) -> None:
    """Raise ``ValueError`` for an unexpected trigger token."""
    if trigger not in _ALLOWED_TRIGGERS:
        raise ValueError(
            f"unexpected trigger {trigger!r}; "
            f"expected one of {sorted(_ALLOWED_TRIGGERS)}"
        )


def build_message(
    *, job: str, status: str, detail: str = "", trigger: str = TRIGGER_SCHEDULED
) -> str:
    """Build a single-line ``DOCKER: <job> <status>[ (manual)][ — <detail>]`` message.

    The ``(manual)`` marker is inserted only when ``trigger`` is ``"manual"``,
    so an admin-triggered backup failure is distinguishable from a scheduled
    one. The detail clause is only appended when ``detail`` is non-empty. The
    text is returned raw (the hub client scrubs it). Pure.
    """
    _validate_trigger(trigger)
    message = f"{MESSAGE_PREFIX}{job} {status}"
    if trigger == TRIGGER_MANUAL:
        message = f"{message} {MANUAL_TRIGGER_MARKER}"
    if detail:
        message = f"{message} — {detail}"
    return message


def _remote_glyph(status: str) -> str:
    """Map a tri-state remote status token to its glyph, validating the token."""
    if status not in _ALLOWED_REMOTE_STATUSES:
        raise ValueError(
            f"unexpected remote status {status!r}; "
            f"expected one of {sorted(_ALLOWED_REMOTE_STATUSES)}"
        )
    if status == _REMOTE_STATUS_OK:
        return STATUS_OK_GLYPH
    if status == _REMOTE_STATUS_FAIL:
        return STATUS_FAIL_GLYPH
    return STATUS_SKIP_GLYPH


def build_summary_message(
    *,
    database_ok: bool,
    logs_ok: bool,
    remote_db: str,
    remote_monthly: str,
    remote_logs: str,
    trigger: str = TRIGGER_SCHEDULED,
) -> tuple[str, int]:
    """Build the itemized end-of-run backup digest (BACKUP SECTION ONLY).

    The three ``remote_*`` params are tri-state ``"ok" | "fail" | "skip"``
    tokens, where ``skip`` means the sub-step legitimately did not run (e.g.
    ``remote_monthly`` on a non-1st-of-month day, or a remote leg bypassed
    because its local stage failed, or the whole remote leg skipped in dev
    mode). ``trigger`` selects the digest title: ``"scheduled"`` -> "Daily
    Backup", ``"manual"`` -> "Manual Backup" (an admin's Trigger Backup action).
    Returns ``(message, exit_code)`` where ``exit_code == 0`` iff both local
    stages succeeded AND no remote sub-step is ``fail`` — a ``skip`` is not a
    failure. Raises ``ValueError`` on an unexpected ``remote_*`` or ``trigger``
    token.

    Returns real-newline text; ``main()`` joins both sections. Pure.
    """
    _validate_trigger(trigger)
    local_failed = (not database_ok) or (not logs_ok)
    remote_failed = any(
        status == _REMOTE_STATUS_FAIL
        for status in (remote_db, remote_monthly, remote_logs)
    )
    exit_code = 1 if (local_failed or remote_failed) else 0
    status_word = STATUS_FAILURE if exit_code else STATUS_SUCCESS

    db_glyph = STATUS_OK_GLYPH if database_ok else STATUS_FAIL_GLYPH
    logs_glyph = STATUS_OK_GLYPH if logs_ok else STATUS_FAIL_GLYPH

    title_template = (
        SUMMARY_TITLE_MANUAL_TEMPLATE
        if trigger == TRIGGER_MANUAL
        else SUMMARY_TITLE_TEMPLATE
    )
    lines = [
        title_template.format(status=status_word),
        f"{db_glyph} {AREA_DB} {DATABASE_LABEL}",
        f"{logs_glyph} {AREA_LOGS} {LOGS_LABEL}",
        f"{_remote_glyph(remote_db)} {AREA_REMOTE} {REMOTE_DB_LABEL}",
        f"{_remote_glyph(remote_monthly)} {AREA_REMOTE} {REMOTE_MONTHLY_LABEL}",
        f"{_remote_glyph(remote_logs)} {AREA_REMOTE} {REMOTE_LOGS_LABEL}",
    ]
    return "\n".join(lines), exit_code


def format_age(*, seconds: int) -> str:
    """Compact human age string.

    ``<60`` -> seconds, ``<3600`` -> whole minutes, else whole hours. Pure.

    Examples:
        >>> format_age(seconds=38)
        '38s'
        >>> format_age(seconds=750)
        '12m'
        >>> format_age(seconds=7200)
        '2h'
    """
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h"


def format_job_health(
    *,
    label: str,
    last_success_epoch: int | None,
    now_epoch: int,
    stale_after_seconds: int,
) -> tuple[str, str]:
    """Return ``(row_str, state)`` for a single metrics job's health.

    ``state`` is one of ``"healthy"``, ``"stale"``, or ``"unknown"`` and feeds
    ``read_metrics_health``'s section-verdict derivation.

    ``last_success_epoch is None`` -> ``unknown`` row (sentinel absent: the job
    has never stamped, or Redis was unreadable). Otherwise the age is the
    elapsed time since the stamp, clamped to ``0`` on clock skew; ``age <=
    stale_after_seconds`` -> ``healthy``, else ``stale``. Pure.

    Examples:
        >>> format_job_health(label="X", last_success_epoch=None,
        ...                   now_epoch=100, stale_after_seconds=90)[1]
        'unknown'
        >>> format_job_health(label="X", last_success_epoch=80,
        ...                   now_epoch=100, stale_after_seconds=90)[1]
        'healthy'
        >>> format_job_health(label="X", last_success_epoch=0,
        ...                   now_epoch=100, stale_after_seconds=90)[1]
        'stale'
    """
    if last_success_epoch is None:
        row = f"{HEALTH_UNKNOWN_GLYPH} {AREA_METRICS} {label} · unknown"
        return row, _HEALTH_STATE_UNKNOWN

    age = now_epoch - last_success_epoch
    if age < 0:
        age = 0

    if age <= stale_after_seconds:
        row = (
            f"{HEALTH_OK_GLYPH} {AREA_METRICS} {label} · {format_age(seconds=age)} ago"
        )
        return row, _HEALTH_STATE_HEALTHY

    row = (
        f"{HEALTH_STALE_GLYPH} {AREA_METRICS} {label} · STALE "
        f"{format_age(seconds=age)} ago"
    )
    return row, _HEALTH_STATE_STALE


def _read_sentinel_epoch(redis_client: redis.Redis, key: str) -> int | None:
    """Best-effort decode of a sentinel epoch; any miss/non-int/error -> None."""
    try:
        raw_value = redis_client.get(key)
    except Exception:
        return None
    if raw_value is None:
        return None
    if isinstance(raw_value, bytes):
        decoded_value = raw_value.decode("utf-8", errors="replace")
    else:
        decoded_value = str(raw_value)
    try:
        return int(decoded_value)
    except ValueError:
        return None


def read_metrics_health(*, redis_client: redis.Redis | None, now_epoch: int) -> str:
    """Return the full METRICS SECTION string (real newlines).

    Best-effort reads both sentinels (never raises). The section verdict:
    ``HEALTHY`` only when BOTH job states are ``healthy``; ``STALE`` when any
    state is ``stale`` OR ``unknown``; ``UNKNOWN`` is reserved EXCLUSIVELY for a
    falsy ``redis_client`` (Redis unreadable) and is never derived from a
    ``state="unknown"`` row.
    """
    if not redis_client:
        return (
            f"{METRICS_HEADER_TEMPLATE.format(verdict=METRICS_VERDICT_UNKNOWN)}\n"
            f"{HEALTH_UNKNOWN_GLYPH} {AREA_METRICS} metrics health unavailable"
        )

    flush_epoch = _read_sentinel_epoch(redis_client, FLUSH_LAST_SUCCESS_KEY)
    gauge_epoch = _read_sentinel_epoch(redis_client, GAUGE_LAST_SUCCESS_KEY)

    flush_row, flush_state = format_job_health(
        label=FLUSH_JOB_LABEL,
        last_success_epoch=flush_epoch,
        now_epoch=now_epoch,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )
    gauge_row, gauge_state = format_job_health(
        label=GAUGE_JOB_LABEL,
        last_success_epoch=gauge_epoch,
        now_epoch=now_epoch,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )

    if flush_state == _HEALTH_STATE_HEALTHY and gauge_state == _HEALTH_STATE_HEALTHY:
        verdict = METRICS_VERDICT_HEALTHY
    else:
        verdict = METRICS_VERDICT_STALE

    header = METRICS_HEADER_TEMPLATE.format(verdict=verdict)
    return f"{header}\n{flush_row}\n{gauge_row}"


def _load_env_from_container_dump(path: str | None = None) -> None:
    """Best-effort merge of the container env dump into ``os.environ``.

    Parses ``KEY=value`` lines and only sets entries not already present in
    ``os.environ`` so genuine env-var overrides win. Silently no-ops if the
    file is missing or unreadable. Mirrors
    ``flush_metrics._load_env_from_container_dump`` — needed because
    ``daily-docker.sh`` sources the dump without ``set -a``, so child processes
    do not inherit the vars. The dump path is resolved from the module-level
    ``CONTAINER_ENVIRONMENT_FILE`` at call time (so tests can monkeypatch it)
    unless an explicit ``path`` is supplied.
    """
    if path is None:
        path = CONTAINER_ENVIRONMENT_FILE
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as dump_file:
            for raw_line in dump_file.read().splitlines():
                stripped_line = raw_line.strip()
                if not stripped_line or stripped_line.startswith("#"):
                    continue
                if "=" not in stripped_line:
                    continue
                key, _, value = stripped_line.partition("=")
                key = key.strip()
                if not key or key in os.environ:
                    continue
                os.environ[key] = value
    except OSError:
        return


def _flow_log_text(value: object) -> str:
    """Single-line, secret-masked text for a ``notify job=...`` log line."""
    return _notifs_hub._line_error(_notifs_hub._mask(str(value), ()))


def _log_flow_error(*, job: str, phase: str, error: object) -> None:
    """Write one ``notify job=<job> phase=<phase> outcome=error`` stderr line."""
    print(
        f"notify job={_notifs_hub._token(job)} phase={phase} outcome=error "
        f"error={_flow_log_text(error)}",
        file=sys.stderr,
    )


def send(
    message: str,
    *,
    idempotency_key: str,
    kind: str,
    timeout_seconds: float = 10.0,
) -> int:
    """Send ``message`` through the hub; return ``0`` unless the send failed.

    ``0`` for an accepted send, a dev ``skip`` and an ``unrouted`` hold (the hub
    keeps the message and releases it when the route appears, so it counts as
    accepted for flag, marker and exit-code purposes); ``1`` for every other
    outcome. Never raises. Records the hub outcome in ``last_send_outcome``
    (``""`` when the client call itself raised).
    """
    global last_send_outcome
    last_send_outcome = ""
    try:
        result = _notifs_hub.send_message(
            message,
            idempotency_key=idempotency_key,
            kind=kind,
            timeout_seconds=timeout_seconds,
        )
    except Exception as error:  # noqa: BLE001 - an alert must never raise
        print(
            f"notify send outcome=error error={_flow_log_text(error)}",
            file=sys.stderr,
        )
        return 1
    last_send_outcome = result.outcome
    if result.accepted or result.outcome in ("skip", "unrouted"):
        return 0
    return 1


def _decode(raw_value: object) -> str:
    if isinstance(raw_value, bytes):
        return raw_value.decode("utf-8", errors="replace")
    return str(raw_value)


def mark_failure_and_should_notify(
    redis_client: redis.Redis, failure_flag_key: str, *, now_epoch: int
) -> str | None:
    """Set the failure flag to the outage-start epoch with ``NX``.

    Returns ``str(now_epoch)`` (the epoch token) only on the first failure of an
    outage, else ``None``. Atomic.
    """
    token = str(now_epoch)
    if redis_client.set(failure_flag_key, token, nx=True):
        return token
    return None


def clear_failure_and_should_notify_recovery(
    redis_client: redis.Redis, failure_flag_key: str
) -> str | None:
    """Atomically take (``GETDEL``) the failure flag; return its epoch token.

    ``None`` when no flag existed. A decimal value is the token; the pre-epoch
    ``"1"`` or any non-decimal value is the token ``legacy``.
    """
    raw_value = redis_client.getdel(failure_flag_key)
    if raw_value is None:
        return None
    return _epoch_token(_decode(raw_value))


def _epoch_token(value: str) -> str:
    if value.isascii() and value.isdecimal() and value != "1":
        return value
    return LEGACY_EPOCH_TOKEN


def build_ops_idempotency_key(flag_key: str, epoch_token: str, kind: str) -> str:
    """Return ``<flag key>:<epoch token>:<failure|recovery>``."""
    if kind not in _ALLOWED_KEY_KINDS:
        raise ValueError(
            f"unexpected key kind {kind!r}; expected one of {sorted(_ALLOWED_KEY_KINDS)}"
        )
    return f"{flag_key}:{epoch_token}:{kind}"


def recovery_pending_key(flag_key: str) -> str:
    """Return the Redis key of the recovery-pending marker for ``flag_key``."""
    return f"{flag_key}:recovery_pending"


def notify_job_failure(
    redis_client: redis.Redis,
    *,
    flag_key: str,
    job: str,
    detail: str,
    now_epoch: int,
    notifier: Callable[..., int] = send,
    timeout_seconds: float = 10.0,
) -> None:
    """Alert once per outage; never raises into the calling job.

    The first failure sets the epoch flag and sends. A non-zero send deletes the
    flag so the next run re-notifies (an ``unrouted`` hold returns ``0`` and
    keeps it).
    """
    try:
        token = mark_failure_and_should_notify(
            redis_client, flag_key, now_epoch=now_epoch
        )
        if token is None:
            return
        send_status = notifier(
            build_message(job=job, status=STATUS_FAILURE, detail=detail),
            idempotency_key=build_ops_idempotency_key(flag_key, token, KIND_FAILURE),
            kind=KIND_FAILURE,
            timeout_seconds=timeout_seconds,
        )
        if send_status != 0:
            redis_client.delete(flag_key)
    except Exception as error:  # noqa: BLE001 - never mask the job's exception
        _log_flow_error(job=job, phase="failure", error=error)


def _retry_pending_recovery(
    redis_client: redis.Redis,
    *,
    flag_key: str,
    job: str,
    notifier: Callable[..., int],
    timeout_seconds: float,
) -> None:
    """Re-send a recovery whose earlier send failed (one attempt per run)."""
    marker_key = recovery_pending_key(flag_key)
    raw_marker = redis_client.get(marker_key)
    if raw_marker is None or redis_client.exists(flag_key):
        return
    marker_token = _decode(raw_marker)
    global last_send_outcome
    last_send_outcome = ""
    send_status = notifier(
        build_message(job=job, status=STATUS_RECOVERED),
        idempotency_key=build_ops_idempotency_key(
            flag_key, marker_token, KIND_RECOVERY
        ),
        kind=KIND_RECOVERY,
        timeout_seconds=timeout_seconds,
    )
    if send_status == 0:
        redis_client.delete(marker_key)
    elif last_send_outcome in _TERMINAL_DUPLICATE_OUTCOMES:
        redis_client.delete(marker_key)
        print(
            f"notify job={_notifs_hub._token(job)} phase=success "
            "outcome=marker_dropped_terminal",
            file=sys.stderr,
        )


def notify_job_success(
    redis_client: redis.Redis,
    *,
    flag_key: str,
    job: str,
    notifier: Callable[..., int] = send,
    timeout_seconds: float = 10.0,
) -> None:
    """Retry a pending recovery, then send the recovery for a cleared outage.

    A failed recovery send leaves a TTL'd marker (value = epoch token) for the
    next successful run. Never raises into the calling job.
    """
    try:
        try:
            _retry_pending_recovery(
                redis_client,
                flag_key=flag_key,
                job=job,
                notifier=notifier,
                timeout_seconds=timeout_seconds,
            )
        except Exception as retry_error:  # noqa: BLE001 - retry must not block recovery
            _log_flow_error(job=job, phase="success", error=retry_error)
        token = clear_failure_and_should_notify_recovery(redis_client, flag_key)
        if token is None:
            return
        send_status = notifier(
            build_message(job=job, status=STATUS_RECOVERED),
            idempotency_key=build_ops_idempotency_key(flag_key, token, KIND_RECOVERY),
            kind=KIND_RECOVERY,
            timeout_seconds=timeout_seconds,
        )
        marker_key = recovery_pending_key(flag_key)
        if send_status == 0:
            redis_client.delete(marker_key)
        else:
            redis_client.set(marker_key, token, ex=RECOVERY_PENDING_TTL_SECONDS)
    except Exception as error:  # noqa: BLE001 - never fail a successful run
        _log_flow_error(job=job, phase="success", error=error)


def _utc_date(epoch: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(epoch))


def build_daily_step_key(*, job: str, status: str, trigger: str, epoch: int) -> str:
    """Key for a per-step daily-backup message (process epoch = run id)."""
    prefix = f"daily:{job}:{status.lower()}"
    if trigger == TRIGGER_MANUAL:
        return f"{prefix}:manual:{epoch}"
    return f"{prefix}:scheduled:{_utc_date(epoch)}:{epoch}"


def build_daily_summary_key(*, trigger: str, epoch: int) -> str:
    """Key for the nightly (or manual) summary digest."""
    if trigger == TRIGGER_MANUAL:
        return f"daily_summary:manual:{epoch}"
    return f"daily_summary:scheduled:{_utc_date(epoch)}:{epoch}"


def _build_metrics_redis_client() -> redis.Redis | None:
    """Best-effort metrics-DB Redis client; ``None`` on any failure.

    Reads ``METRICS_REDIS_URI`` from ``os.environ``; if missing, merges the
    container dump then re-reads. Any missing key, empty string, or connection
    error returns ``None`` rather than raising — the daily summary must never
    fail because the metrics Redis was unreachable. Used only by the
    ``--summary`` path.
    """
    try:
        metrics_uri = os.environ.get("METRICS_REDIS_URI")
        if not metrics_uri:
            _load_env_from_container_dump()
            metrics_uri = os.environ.get("METRICS_REDIS_URI")
        if not metrics_uri:
            return None
        return redis.Redis.from_url(metrics_uri)
    except Exception:
        return None


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Workflow Discord notifier.")
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--job")
    parser.add_argument("--status")
    parser.add_argument("--detail", default="")
    parser.add_argument("--database", choices=("ok", "fail"), default=_REMOTE_STATUS_OK)
    parser.add_argument("--logs", choices=("ok", "fail"), default=_REMOTE_STATUS_OK)
    parser.add_argument(
        "--remote-db", choices=("ok", "fail", "skip"), default=_REMOTE_STATUS_SKIP
    )
    parser.add_argument(
        "--remote-monthly", choices=("ok", "fail", "skip"), default=_REMOTE_STATUS_SKIP
    )
    parser.add_argument(
        "--remote-logs", choices=("ok", "fail", "skip"), default=_REMOTE_STATUS_SKIP
    )
    parser.add_argument(
        "--trigger",
        choices=(TRIGGER_SCHEDULED, TRIGGER_MANUAL),
        default=TRIGGER_SCHEDULED,
    )
    return parser


def main(argv: list[str]) -> int:
    """CLI entrypoint: single-message (``--job/--status``) or ``--summary``."""
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    if not args.summary and (not args.job or not args.status):
        parser.error(_MISSING_JOB_STATUS_ERROR)
    process_epoch = int(time.time())

    if args.summary:
        backup_section, exit_code = build_summary_message(
            database_ok=(args.database == "ok"),
            logs_ok=(args.logs == "ok"),
            remote_db=args.remote_db,
            remote_monthly=args.remote_monthly,
            remote_logs=args.remote_logs,
            trigger=args.trigger,
        )
        redis_client = _build_metrics_redis_client()
        metrics_section = read_metrics_health(
            redis_client=redis_client, now_epoch=process_epoch
        )
        combined = backup_section + "\n\n" + metrics_section
        send(
            combined,
            idempotency_key=build_daily_summary_key(
                trigger=args.trigger, epoch=process_epoch
            ),
            kind=KIND_SUMMARY,
        )
        return exit_code

    message = build_message(
        job=args.job, status=args.status, detail=args.detail, trigger=args.trigger
    )
    return send(
        message,
        idempotency_key=build_daily_step_key(
            job=args.job,
            status=args.status,
            trigger=args.trigger,
            epoch=process_epoch,
        ),
        kind=args.status.lower(),
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
