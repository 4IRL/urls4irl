from __future__ import annotations

import importlib.util
import json
import os
import sys
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.utils.strings.metrics_strs import METRICS_REDIS
from scripts import flush_metrics, notify, sample_gauges
from scripts.notify import (
    FLUSH_LAST_SUCCESS_KEY,
    GAUGE_LAST_SUCCESS_KEY,
    HEALTH_OK_GLYPH,
    HEALTH_STALE_AFTER_SECONDS,
    HEALTH_STALE_GLYPH,
    HEALTH_UNKNOWN_GLYPH,
    MANUAL_TRIGGER_MARKER,
    MESSAGE_PREFIX,
    RECOVERY_PENDING_TTL_SECONDS,
    STATUS_FAILURE,
    STATUS_INFO,
    STATUS_SUCCESS,
    TRIGGER_MANUAL,
    build_daily_step_key,
    build_daily_summary_key,
    build_message,
    build_ops_idempotency_key,
    build_summary_message,
    clear_failure_and_should_notify_recovery,
    format_age,
    format_job_health,
    main,
    mark_failure_and_should_notify,
    notify_job_failure,
    notify_job_success,
    read_metrics_health,
    recovery_pending_key,
    send,
)

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _reset_last_send_outcome(monkeypatch):
    """Keep the ``last_send_outcome`` global from leaking between tests."""
    monkeypatch.setattr(notify, "last_send_outcome", "")


_FIXED_NOW_EPOCH = 1_800_000_000


# ---------------------------------------------------------------------------
# build_message
# ---------------------------------------------------------------------------


def test_build_message_without_detail():
    """
    GIVEN a job and status with no detail
    WHEN building the message
    THEN it is the prefix + job + status with no detail clause.
    """
    assert build_message(job="DB_BACKUP", status=STATUS_SUCCESS) == (
        f"{MESSAGE_PREFIX}DB_BACKUP SUCCESS"
    )


def test_build_message_with_detail():
    """
    GIVEN a job, status, and detail
    WHEN building the message
    THEN the detail is appended after an em-dash separator.
    """
    assert build_message(job="DB_BACKUP", status=STATUS_FAILURE, detail="oops") == (
        f"{MESSAGE_PREFIX}DB_BACKUP FAILURE — oops"
    )


def test_build_message_info_status_single_prefix():
    """
    GIVEN STATUS_INFO and a detail
    WHEN building a DAILY INFO message
    THEN the prefix appears exactly once and the INFO constant is wired in.
    """
    assert build_message(job="DAILY", status=STATUS_INFO, detail="msg") == (
        "DOCKER: DAILY INFO — msg"
    )


def test_build_message_manual_trigger_inserts_marker():
    """
    GIVEN a manual trigger
    WHEN building a failure message with a detail
    THEN the (manual) marker sits between the status and the detail clause.
    """
    assert build_message(
        job="DB_BACKUP",
        status=STATUS_FAILURE,
        detail="oops",
        trigger=TRIGGER_MANUAL,
    ) == (f"{MESSAGE_PREFIX}DB_BACKUP FAILURE {MANUAL_TRIGGER_MARKER} — oops")


def test_build_message_scheduled_trigger_omits_marker():
    """
    GIVEN the default (scheduled) trigger
    WHEN building a message
    THEN no manual marker appears (unchanged from the pre-trigger behavior).
    """
    assert MANUAL_TRIGGER_MARKER not in build_message(
        job="DB_BACKUP", status=STATUS_SUCCESS
    )


def test_build_message_invalid_trigger_raises():
    """
    GIVEN an unrecognized trigger token
    WHEN building a message
    THEN a ValueError is raised before any message is produced.
    """
    with pytest.raises(ValueError):
        build_message(job="DAILY", status=STATUS_SUCCESS, trigger="cron")


# ---------------------------------------------------------------------------
# build_summary_message
# ---------------------------------------------------------------------------


def test_build_summary_message_all_ok_with_monthly_skip():
    """
    GIVEN all local stages ok, R2 daily/logs ok, R2 monthly skipped
    WHEN building the summary
    THEN exit code is 0 and the SUCCESS title with each exact row appears.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="ok",
        remote_monthly="skip",
        remote_logs="ok",
    )
    assert exit_code == 0
    assert message.startswith("**Daily Backup — SUCCESS**")
    assert "✅ 💾 Database" in message
    assert "✅ 📄 Logs" in message
    assert "✅ ☁️ R2 daily" in message
    assert "💤 ☁️ R2 monthly" in message
    assert "✅ ☁️ R2 logs" in message


def test_build_summary_message_manual_trigger_uses_manual_title():
    """
    GIVEN an all-ok run flagged as a manual trigger
    WHEN building the summary
    THEN the title reads "Manual Backup" (not "Daily Backup") so an admin's
         Trigger Backup run is distinguishable, and the exit code is unchanged.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="ok",
        remote_monthly="skip",
        remote_logs="ok",
        trigger=TRIGGER_MANUAL,
    )
    assert exit_code == 0
    assert message.startswith("**Manual Backup — SUCCESS**")
    assert "Daily Backup" not in message


def test_build_summary_message_invalid_trigger_raises():
    """
    GIVEN an unrecognized trigger token
    WHEN building the summary
    THEN a ValueError is raised.
    """
    with pytest.raises(ValueError):
        build_summary_message(
            database_ok=True,
            logs_ok=True,
            remote_db="ok",
            remote_monthly="skip",
            remote_logs="ok",
            trigger="cron",
        )


def test_build_summary_message_database_failure():
    """
    GIVEN the database stage failed
    WHEN building the summary
    THEN exit code is 1 with a FAILURE title and a failing database row.
    """
    message, exit_code = build_summary_message(
        database_ok=False,
        logs_ok=True,
        remote_db="ok",
        remote_monthly="skip",
        remote_logs="ok",
    )
    assert exit_code == 1
    assert message.startswith("**Daily Backup — FAILURE**")
    assert "❌ 💾 Database" in message


def test_build_summary_message_logs_failure():
    """
    GIVEN the logs stage failed
    WHEN building the summary
    THEN exit code is 1 with a failing logs row.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=False,
        remote_db="ok",
        remote_monthly="skip",
        remote_logs="ok",
    )
    assert exit_code == 1
    assert "❌ 📄 Logs" in message


def test_build_summary_message_remote_logs_failure():
    """
    GIVEN the R2 logs upload failed
    WHEN building the summary
    THEN exit code is 1 with a failing R2 logs row.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="ok",
        remote_monthly="skip",
        remote_logs="fail",
    )
    assert exit_code == 1
    assert "❌ ☁️ R2 logs" in message


def test_build_summary_message_remote_db_failure():
    """
    GIVEN the R2 daily upload failed
    WHEN building the summary
    THEN exit code is 1 with a failing R2 daily row.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="fail",
        remote_monthly="skip",
        remote_logs="ok",
    )
    assert exit_code == 1
    assert "❌ ☁️ R2 daily" in message


def test_build_summary_message_remote_monthly_failure():
    """
    GIVEN the R2 monthly upload failed
    WHEN building the summary
    THEN exit code is 1 with a failing R2 monthly row.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="ok",
        remote_monthly="fail",
        remote_logs="ok",
    )
    assert exit_code == 1
    assert "❌ ☁️ R2 monthly" in message


def test_build_summary_message_skip_never_fails():
    """
    GIVEN every remote destination skipped
    WHEN building the summary
    THEN exit code is 0 and skip rows render with the skip glyph.
    """
    message, exit_code = build_summary_message(
        database_ok=True,
        logs_ok=True,
        remote_db="skip",
        remote_monthly="skip",
        remote_logs="skip",
    )
    assert exit_code == 0
    assert "💤 ☁️ R2 daily" in message
    assert "💤 ☁️ R2 logs" in message


def test_build_summary_message_invalid_remote_token_raises():
    """
    GIVEN an unexpected remote status token
    WHEN building the summary
    THEN a ValueError is raised.
    """
    with pytest.raises(ValueError):
        build_summary_message(
            database_ok=True,
            logs_ok=True,
            remote_db="bogus",
            remote_monthly="skip",
            remote_logs="ok",
        )


# ---------------------------------------------------------------------------
# format_age
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "seconds,expected",
    [
        (38, "38s"),
        (59, "59s"),
        (60, "1m"),
        (750, "12m"),
        (3599, "59m"),
        (3600, "1h"),
        (7200, "2h"),
    ],
)
def test_format_age(seconds, expected):
    """
    GIVEN a number of seconds
    WHEN formatting a compact age
    THEN the unit boundaries at 60s and 3600s switch as documented.
    """
    assert format_age(seconds=seconds) == expected


# ---------------------------------------------------------------------------
# format_job_health
# ---------------------------------------------------------------------------


def test_format_job_health_none_is_unknown():
    """
    GIVEN a missing last-success epoch (None)
    WHEN formatting job health
    THEN the row contains "unknown" and the state is "unknown".
    """
    row, state = format_job_health(
        label="Minute Flush",
        last_success_epoch=None,
        now_epoch=_FIXED_NOW_EPOCH,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )
    assert "unknown" in row
    assert HEALTH_UNKNOWN_GLYPH in row
    assert state == "unknown"


def test_format_job_health_fresh_is_healthy():
    """
    GIVEN a recent last-success epoch
    WHEN formatting job health
    THEN the row shows the healthy glyph + "ago" and state is "healthy".
    """
    row, state = format_job_health(
        label="Minute Flush",
        last_success_epoch=_FIXED_NOW_EPOCH - 38,
        now_epoch=_FIXED_NOW_EPOCH,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )
    assert HEALTH_OK_GLYPH in row
    assert "ago" in row
    assert state == "healthy"


def test_format_job_health_old_is_stale():
    """
    GIVEN a last-success epoch older than the stale threshold
    WHEN formatting job health
    THEN the row shows the stale glyph + "STALE" and state is "stale".
    """
    row, state = format_job_health(
        label="Hourly Snapshot",
        last_success_epoch=_FIXED_NOW_EPOCH - (HEALTH_STALE_AFTER_SECONDS + 1),
        now_epoch=_FIXED_NOW_EPOCH,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )
    assert HEALTH_STALE_GLYPH in row
    assert "STALE" in row
    assert state == "stale"


def test_format_job_health_negative_age_clamped():
    """
    GIVEN a last-success epoch in the future (clock skew)
    WHEN formatting job health
    THEN the age is clamped to 0 and renders "0s ago" as healthy.
    """
    row, state = format_job_health(
        label="Minute Flush",
        last_success_epoch=_FIXED_NOW_EPOCH + 500,
        now_epoch=_FIXED_NOW_EPOCH,
        stale_after_seconds=HEALTH_STALE_AFTER_SECONDS,
    )
    assert "0s ago" in row
    assert state == "healthy"


# ---------------------------------------------------------------------------
# read_metrics_health
# ---------------------------------------------------------------------------


def _redis_mock_for_keys(values: dict[str, bytes | str | None]) -> MagicMock:
    """Build a Redis mock whose GET returns values keyed by the sentinel key."""
    redis_mock = MagicMock()
    redis_mock.get.side_effect = lambda key: values.get(key)
    return redis_mock


def test_read_metrics_health_both_fresh_is_healthy():
    """
    GIVEN both sentinels fresh
    WHEN reading metrics health
    THEN the section starts with HEALTHY and shows two healthy rows.
    """
    redis_mock = _redis_mock_for_keys(
        {
            FLUSH_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 38).encode("utf-8"),
            GAUGE_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 720).encode("utf-8"),
        }
    )
    section = read_metrics_health(redis_client=redis_mock, now_epoch=_FIXED_NOW_EPOCH)
    assert section.startswith("**Metrics — HEALTHY**")
    assert section.count(HEALTH_OK_GLYPH) == 2


def test_read_metrics_health_missing_sentinel_is_stale():
    """
    GIVEN one sentinel missing
    WHEN reading metrics health
    THEN the section is STALE and the missing job row is unknown.
    """
    redis_mock = _redis_mock_for_keys(
        {
            FLUSH_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 38).encode("utf-8"),
            GAUGE_LAST_SUCCESS_KEY: None,
        }
    )
    section = read_metrics_health(redis_client=redis_mock, now_epoch=_FIXED_NOW_EPOCH)
    assert section.startswith("**Metrics — STALE**")
    assert HEALTH_UNKNOWN_GLYPH in section
    assert "unknown" in section


def test_read_metrics_health_stale_sentinel():
    """
    GIVEN one sentinel older than the stale threshold
    WHEN reading metrics health
    THEN the section is STALE with a stale row.
    """
    redis_mock = _redis_mock_for_keys(
        {
            FLUSH_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 38).encode("utf-8"),
            GAUGE_LAST_SUCCESS_KEY: str(
                _FIXED_NOW_EPOCH - (HEALTH_STALE_AFTER_SECONDS + 100)
            ).encode("utf-8"),
        }
    )
    section = read_metrics_health(redis_client=redis_mock, now_epoch=_FIXED_NOW_EPOCH)
    assert section.startswith("**Metrics — STALE**")
    assert HEALTH_STALE_GLYPH in section


def test_read_metrics_health_non_int_is_unknown():
    """
    GIVEN a non-integer sentinel value
    WHEN reading metrics health
    THEN that job renders an unknown row and the section is STALE.
    """
    redis_mock = _redis_mock_for_keys(
        {
            FLUSH_LAST_SUCCESS_KEY: b"not-a-number",
            GAUGE_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 720).encode("utf-8"),
        }
    )
    section = read_metrics_health(redis_client=redis_mock, now_epoch=_FIXED_NOW_EPOCH)
    assert section.startswith("**Metrics — STALE**")
    assert HEALTH_UNKNOWN_GLYPH in section
    assert "unknown" in section


def test_read_metrics_health_get_raising_is_unknown():
    """
    GIVEN redis_client.get raising for one job
    WHEN reading metrics health
    THEN the exception does not propagate and that job is unknown.
    """
    redis_mock = MagicMock()

    def _raising_get(key):
        if key == FLUSH_LAST_SUCCESS_KEY:
            raise RuntimeError("redis down")
        return str(_FIXED_NOW_EPOCH - 720).encode("utf-8")

    redis_mock.get.side_effect = _raising_get
    section = read_metrics_health(redis_client=redis_mock, now_epoch=_FIXED_NOW_EPOCH)
    assert HEALTH_UNKNOWN_GLYPH in section
    assert "unknown" in section


def test_read_metrics_health_none_client_is_unknown_fallback():
    """
    GIVEN redis_client is None (Redis unreadable)
    WHEN reading metrics health
    THEN the exact UNKNOWN fallback section is returned.
    """
    section = read_metrics_health(redis_client=None, now_epoch=_FIXED_NOW_EPOCH)
    assert section == ("**Metrics — UNKNOWN**\n❔ 📊 metrics health unavailable")


# ---------------------------------------------------------------------------
# Drift guard: hardcoded keys match METRICS_REDIS
# ---------------------------------------------------------------------------


def test_sentinel_keys_match_metrics_redis():
    """
    GIVEN notify.py's hardcoded sentinel keys
    WHEN compared with METRICS_REDIS
    THEN both match exactly so a rename on either side is caught.
    """
    assert FLUSH_LAST_SUCCESS_KEY == METRICS_REDIS.FLUSH_LAST_SUCCESS_KEY
    assert GAUGE_LAST_SUCCESS_KEY == METRICS_REDIS.GAUGE_LAST_SUCCESS_KEY


# ---------------------------------------------------------------------------
# _load_env_from_container_dump
# ---------------------------------------------------------------------------


_INJECTED_DUMP_KEY = "U4I_NOTIFY_DUMP_TEST_KEY"


def test_load_env_from_container_dump_unreadable_path_no_raise_no_pollution(
    monkeypatch, tmp_path
):
    """
    GIVEN CONTAINER_ENVIRONMENT_FILE points at a file with no read permission
    WHEN the dump loader runs
    THEN the swallowed OSError does not propagate and os.environ is unchanged.
    """
    dump_file = tmp_path / "container_environment"
    dump_file.write_text(f"{_INJECTED_DUMP_KEY}=should-not-be-set\n")
    dump_file.chmod(0o000)
    monkeypatch.delenv(_INJECTED_DUMP_KEY, raising=False)
    monkeypatch.setattr(notify, "CONTAINER_ENVIRONMENT_FILE", str(dump_file))

    environ_before = set(os.environ)
    notify._load_env_from_container_dump()

    assert set(os.environ) == environ_before
    assert _INJECTED_DUMP_KEY not in os.environ


def test_load_env_from_container_dump_skips_comment_and_malformed_lines(
    monkeypatch, tmp_path
):
    """
    GIVEN a dump file whose only lines are a comment and a malformed (no '=')
        line
    WHEN the dump loader runs
    THEN neither line raises and os.environ gains no new keys.
    """
    dump_file = tmp_path / "container_environment"
    dump_file.write_text("# a comment line\nMALFORMED_LINE_NO_EQUALS\n")
    monkeypatch.setattr(notify, "CONTAINER_ENVIRONMENT_FILE", str(dump_file))

    environ_before = set(os.environ)
    notify._load_env_from_container_dump()

    assert set(os.environ) == environ_before


# ---------------------------------------------------------------------------
# _build_metrics_redis_client
# ---------------------------------------------------------------------------


def test_build_metrics_redis_client_dump_fallback(monkeypatch):
    """
    GIVEN METRICS_REDIS_URI absent from os.environ but injected by the dump
        loader
    WHEN building the metrics Redis client
    THEN redis.Redis.from_url is called with the injected URI.
    """
    monkeypatch.delenv("METRICS_REDIS_URI", raising=False)

    def _inject_dump(*args, **kwargs):
        import os

        os.environ["METRICS_REDIS_URI"] = "redis://injected:6379/0"

    monkeypatch.setattr(notify, "_load_env_from_container_dump", _inject_dump)
    from_url_mock = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(notify.redis.Redis, "from_url", from_url_mock)

    notify._build_metrics_redis_client()
    from_url_mock.assert_called_once_with("redis://injected:6379/0")
    monkeypatch.delenv("METRICS_REDIS_URI", raising=False)


def test_build_metrics_redis_client_missing_returns_none(monkeypatch):
    """
    GIVEN METRICS_REDIS_URI absent everywhere
    WHEN building the metrics Redis client
    THEN None is returned rather than raising.
    """
    monkeypatch.delenv("METRICS_REDIS_URI", raising=False)
    monkeypatch.setattr(
        notify, "_load_env_from_container_dump", lambda *args, **kwargs: None
    )
    assert notify._build_metrics_redis_client() is None


# ---------------------------------------------------------------------------
# main --summary end-to-end
# ---------------------------------------------------------------------------


def test_main_summary_composes_both_sections_with_real_newlines(monkeypatch):
    """
    GIVEN a --summary invocation with all-ok flags and a healthy metrics client
    WHEN main runs
    THEN the message sent contains both the backup and metrics sections joined
        by a real blank line, and the exit code matches.
    """

    redis_mock = _redis_mock_for_keys(
        {
            FLUSH_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 38).encode("utf-8"),
            GAUGE_LAST_SUCCESS_KEY: str(_FIXED_NOW_EPOCH - 720).encode("utf-8"),
        }
    )
    monkeypatch.setattr(notify, "_build_metrics_redis_client", lambda: redis_mock)
    monkeypatch.setattr(notify.time, "time", lambda: _FIXED_NOW_EPOCH)

    send_spy = MagicMock(return_value=0)
    monkeypatch.setattr(notify, "send", send_spy)

    exit_code = main(
        [
            "--summary",
            "--database",
            "ok",
            "--logs",
            "ok",
            "--remote-db",
            "ok",
            "--remote-monthly",
            "skip",
            "--remote-logs",
            "ok",
        ]
    )

    assert exit_code == 0
    send_spy.assert_called_once()
    sent_message = send_spy.call_args.args[0]
    assert "**Daily Backup — SUCCESS**" in sent_message
    assert "**Metrics — " in sent_message
    assert "\n\n**Metrics — " in sent_message
    assert "\\n" not in sent_message
    assert send_spy.call_args.kwargs["kind"] == "summary"
    assert send_spy.call_args.kwargs["idempotency_key"] == (
        f"daily_summary:scheduled:2027-01-15:{_FIXED_NOW_EPOCH}"
    )


def test_main_summary_exit_code_ignores_failed_send(monkeypatch):
    """
    GIVEN a --summary invocation with an all-ok backup and a failing send
    WHEN main runs
    THEN the exit code is still 0 (delivery never changes the summary result).
    """
    monkeypatch.setattr(notify, "_build_metrics_redis_client", lambda: None)
    monkeypatch.setattr(notify, "send", MagicMock(return_value=1))
    assert main(["--summary"]) == 0


def test_main_summary_failure_exit_code(monkeypatch):
    """
    GIVEN a --summary invocation where the database stage failed
    WHEN main runs
    THEN the exit code is 1 (skip/health do not flip it).
    """
    monkeypatch.setattr(notify, "_build_metrics_redis_client", lambda: None)
    monkeypatch.setattr(notify, "send", MagicMock(return_value=0))

    exit_code = main(
        [
            "--summary",
            "--database",
            "fail",
            "--logs",
            "ok",
            "--remote-db",
            "skip",
            "--remote-monthly",
            "skip",
            "--remote-logs",
            "skip",
        ]
    )
    assert exit_code == 1


def test_main_single_message_returns_send_code(monkeypatch):
    """
    GIVEN a --job/--status single-message invocation
    WHEN main runs
    THEN send's return code is returned and Redis is never touched.
    """
    build_redis_spy = MagicMock()
    monkeypatch.setattr(notify, "_build_metrics_redis_client", build_redis_spy)
    send_spy = MagicMock(return_value=0)
    monkeypatch.setattr(notify, "send", send_spy)
    monkeypatch.setattr(notify.time, "time", lambda: _FIXED_NOW_EPOCH)

    exit_code = main(
        ["--job", "DB_BACKUP", "--status", "SUCCESS", "--detail", "file.gz"]
    )
    assert exit_code == 0
    build_redis_spy.assert_not_called()
    sent_message = send_spy.call_args.args[0]
    assert "DB_BACKUP SUCCESS" in sent_message
    assert "file.gz" in sent_message
    assert send_spy.call_args.kwargs["kind"] == "success"
    assert send_spy.call_args.kwargs["idempotency_key"] == (
        f"daily:DB_BACKUP:success:scheduled:2027-01-15:{_FIXED_NOW_EPOCH}"
    )


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--job", "DB_BACKUP"],
        ["--status", "SUCCESS"],
    ],
)
def test_main_missing_job_or_status_without_summary_errors(argv, monkeypatch):
    """
    GIVEN a non-summary invocation missing --job and/or --status
    WHEN main runs
    THEN argparse exits with code 2 and never sends a message.
    """
    monkeypatch.setenv("PRODUCTION", "false")
    monkeypatch.setenv("NOTIFICATION_URL", "")
    send_spy = MagicMock(return_value=0)
    monkeypatch.setattr(notify, "send", send_spy)

    with pytest.raises(SystemExit) as exit_info:
        main(argv)

    assert exit_info.value.code == 2
    send_spy.assert_not_called()


def test_main_summary_without_remote_flags_uses_skip_defaults(monkeypatch):
    """
    GIVEN a --summary invocation that omits every remote-status flag
    WHEN main runs
    THEN the skip defaults keep _remote_glyph from raising and the run succeeds.
    """
    monkeypatch.setenv("PRODUCTION", "false")
    monkeypatch.setenv("NOTIFICATION_URL", "")
    monkeypatch.setattr(notify, "_build_metrics_redis_client", lambda: None)
    send_spy = MagicMock(return_value=0)
    monkeypatch.setattr(notify, "send", send_spy)

    exit_code = main(["--summary"])

    assert exit_code == 0
    send_spy.assert_called_once()
    sent_message = send_spy.call_args.args[0]
    assert f"**Daily Backup — {STATUS_SUCCESS}**" in sent_message


# ---------------------------------------------------------------------------
# idempotency keys
# ---------------------------------------------------------------------------


def test_build_ops_idempotency_key_exact_strings():
    """
    GIVEN a flag key, an epoch token and each valid kind
    WHEN building keys
    THEN they are exactly <flag key>:<token>:<kind>; any other kind raises.
    """
    flag = "metrics:flush:failure_notified"
    assert build_ops_idempotency_key(flag, "1800000000", "failure") == (
        "metrics:flush:failure_notified:1800000000:failure"
    )
    assert build_ops_idempotency_key(
        "metrics:gauge:failure_notified", "legacy", "recovery"
    ) == ("metrics:gauge:failure_notified:legacy:recovery")
    with pytest.raises(ValueError):
        build_ops_idempotency_key(flag, "1", "summary")
    assert recovery_pending_key(flag) == f"{flag}:recovery_pending"


def test_daily_keys_carry_process_epoch_and_utc_date():
    """
    GIVEN two runs on the same UTC date with different process epochs
    WHEN building scheduled and manual per-step and summary keys
    THEN each key embeds its own epoch (so two real runs never dedupe) and the
        scheduled key also embeds the UTC date.
    """
    first = build_daily_step_key(
        job="DB_BACKUP", status="FAILURE", trigger="scheduled", epoch=_FIXED_NOW_EPOCH
    )
    second = build_daily_step_key(
        job="DB_BACKUP",
        status="FAILURE",
        trigger="scheduled",
        epoch=_FIXED_NOW_EPOCH + 60,
    )
    assert first == f"daily:DB_BACKUP:failure:scheduled:2027-01-15:{_FIXED_NOW_EPOCH}"
    assert first != second
    assert (
        build_daily_step_key(
            job="DB_BACKUP", status="FAILURE", trigger="manual", epoch=_FIXED_NOW_EPOCH
        )
        == f"daily:DB_BACKUP:failure:manual:{_FIXED_NOW_EPOCH}"
    )
    assert build_daily_summary_key(trigger="scheduled", epoch=_FIXED_NOW_EPOCH) == (
        f"daily_summary:scheduled:2027-01-15:{_FIXED_NOW_EPOCH}"
    )
    assert build_daily_summary_key(trigger="manual", epoch=_FIXED_NOW_EPOCH) == (
        f"daily_summary:manual:{_FIXED_NOW_EPOCH}"
    )
    assert build_daily_summary_key(
        trigger="scheduled", epoch=_FIXED_NOW_EPOCH
    ) != build_daily_summary_key(trigger="scheduled", epoch=_FIXED_NOW_EPOCH + 1)


# ---------------------------------------------------------------------------
# flag helpers
# ---------------------------------------------------------------------------


def test_mark_failure_first_failure_returns_epoch_token():
    """
    GIVEN the failure flag was absent (SET NX succeeds)
    WHEN marking failure
    THEN the epoch token is returned and SET stored it with nx=True.
    """
    redis_mock = MagicMock()
    redis_mock.set.return_value = True
    token = mark_failure_and_should_notify(redis_mock, "flag", now_epoch=1234)
    assert token == "1234"
    redis_mock.set.assert_called_once_with("flag", "1234", nx=True)


def test_mark_failure_repeated_failure_returns_none():
    """
    GIVEN the failure flag already present (SET NX returns None)
    WHEN marking failure
    THEN None is returned.
    """
    redis_mock = MagicMock()
    redis_mock.set.return_value = None
    assert mark_failure_and_should_notify(redis_mock, "flag", now_epoch=1234) is None


@pytest.mark.parametrize(
    ("stored", "expected"),
    [
        (b"1800000000", "1800000000"),
        ("1800000000", "1800000000"),
        (b"1", "legacy"),
        (b"abc", "legacy"),
        (b"", "legacy"),
        (None, None),
    ],
)
def test_clear_failure_returns_token(stored, expected):
    """
    GIVEN a stored flag value (bytes or str, decimal, legacy "1", non-decimal, absent)
    WHEN clearing failure
    THEN the decimal string, "legacy" or None is returned, via GETDEL.
    """
    redis_mock = MagicMock()
    redis_mock.getdel.return_value = stored
    assert clear_failure_and_should_notify_recovery(redis_mock, "flag") == expected
    redis_mock.getdel.assert_called_once_with("flag")


# ---------------------------------------------------------------------------
# send (hub adapter)
# ---------------------------------------------------------------------------


def _hub_result(outcome: str, accepted: bool = False):
    return notify._notifs_hub.SendResult(accepted, outcome)


@pytest.mark.parametrize(
    ("accepted", "outcome", "expected"),
    [
        (True, "ok", 0),
        (True, "duplicate", 0),
        (False, "skip", 0),
        (False, "unrouted", 0),
        (False, "status_dead", 1),
        (False, "status_release_failed", 1),
        (False, "status_unknown", 1),
        (False, "http_500", 1),
        (False, "timeout", 1),
        (False, "error", 1),
        (False, "missing_key", 1),
    ],
)
def test_send_return_code_and_last_outcome(monkeypatch, accepted, outcome, expected):
    """
    GIVEN the hub client returns each outcome
    WHEN send() runs
    THEN it returns 0 for accepted/skip/unrouted and 1 otherwise, and records
        the hub outcome in last_send_outcome.
    """
    stub = MagicMock(return_value=_hub_result(outcome, accepted))
    monkeypatch.setattr(notify._notifs_hub, "send_message", stub)
    assert send("hi", idempotency_key="k", kind="failure", timeout_seconds=3.0) == (
        expected
    )
    assert notify.last_send_outcome == outcome
    stub.assert_called_once_with(
        "hi", idempotency_key="k", kind="failure", timeout_seconds=3.0
    )


def test_send_client_raising_returns_one_and_clears_outcome(monkeypatch):
    """
    GIVEN a stale last_send_outcome and a hub client that raises
    WHEN send() runs
    THEN 1 is returned without raising and last_send_outcome is "".
    """
    monkeypatch.setattr(notify, "last_send_outcome", "status_dead")
    monkeypatch.setattr(
        notify._notifs_hub, "send_message", MagicMock(side_effect=RuntimeError("x"))
    )
    assert send("hi", idempotency_key="k", kind="failure") == 1
    assert notify.last_send_outcome == ""


@pytest.fixture
def real_hub(monkeypatch, tmp_path):
    """Production-configured hub client with a patched HTTP opener and ledger."""
    hub = notify._notifs_hub
    key_dir = tmp_path / "notifs"
    key_dir.mkdir()
    (key_dir / "delivery_key").write_text("dak_key\n")
    (key_dir / "access_client_id").write_text("cid\n")
    (key_dir / "access_client_secret").write_text("csecret\n")
    monkeypatch.setenv("PRODUCTION", "true")
    monkeypatch.setenv("NOTIFS_BASE_URL", "https://hub.example.test")
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    monkeypatch.setattr(hub, "OPS_SEND_LEDGER", tmp_path / "ledger.log")
    monkeypatch.setattr(hub, "CONTAINER_ENVIRONMENT_FILE", str(tmp_path / "no-dump"))
    return hub


def _patch_http(
    monkeypatch, *, status: int, message_status: str = "pending", duplicate=False
):
    response = MagicMock()
    response.status = status
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.read.return_value = json.dumps(
        {"message": {"status": message_status}, "duplicate": duplicate}
    ).encode()
    monkeypatch.setattr(
        "urllib.request.OpenerDirector.open", MagicMock(return_value=response)
    )


class _FakeRedis:
    """Minimal in-memory Redis: set(nx, ex), get, getdel, delete, exists."""

    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}
        self.ttls: dict[str, int | None] = {}

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.values:
            return None
        self.values[key] = str(value).encode()
        self.ttls[key] = ex
        return True

    def get(self, key):
        return self.values.get(key)

    def getdel(self, key):
        self.ttls.pop(key, None)
        return self.values.pop(key, None)

    def delete(self, key):
        self.ttls.pop(key, None)
        return 1 if self.values.pop(key, None) is not None else 0

    def exists(self, key):
        return 1 if key in self.values else 0


_FLAG = "metrics:test:failure_notified"
_MARKER = f"{_FLAG}:recovery_pending"


def test_unrouted_failure_keeps_flag_with_real_send(real_hub, monkeypatch):
    """
    GIVEN the hub answers 202 with message status unrouted (real send())
    WHEN notify_job_failure runs
    THEN the flag is kept so a missing route cannot mint a message per minute.
    """
    _patch_http(monkeypatch, status=202, message_status="unrouted")
    fake_redis = _FakeRedis()
    notify_job_failure(
        fake_redis, flag_key=_FLAG, job="JOB", detail="boom", now_epoch=111
    )
    assert fake_redis.values == {_FLAG: b"111"}
    assert notify.last_send_outcome == "unrouted"


def test_unrouted_recovery_deletes_marker_with_real_send(real_hub, monkeypatch):
    """
    GIVEN a flag, a stale marker and an unrouted 202 (real send())
    WHEN notify_job_success runs
    THEN the recovery counts as sent and the marker is deleted.
    """
    _patch_http(monkeypatch, status=202, message_status="unrouted")
    fake_redis = _FakeRedis()
    fake_redis.set(_FLAG, "111")
    fake_redis.set(_MARKER, "50")
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB")
    assert fake_redis.values == {}


def test_failed_failure_send_deletes_flag(monkeypatch):
    """
    GIVEN the first failure and a notifier returning non-zero
    WHEN notify_job_failure runs
    THEN one message with the epoch key is sent and the flag is deleted.
    """
    fake_redis = _FakeRedis()
    notifier = MagicMock(return_value=1)
    notify_job_failure(
        fake_redis,
        flag_key=_FLAG,
        job="JOB",
        detail="boom",
        now_epoch=222,
        notifier=notifier,
        timeout_seconds=3.0,
    )
    notifier.assert_called_once()
    assert notifier.call_args.kwargs == {
        "idempotency_key": f"{_FLAG}:222:failure",
        "kind": "failure",
        "timeout_seconds": 3.0,
    }
    assert "FAILURE" in notifier.call_args.args[0]
    assert fake_redis.values == {}


def test_repeat_failure_sends_nothing():
    """
    GIVEN the flag is already set
    WHEN notify_job_failure runs again
    THEN nothing is sent and the original epoch stays.
    """
    fake_redis = _FakeRedis()
    fake_redis.set(_FLAG, "100")
    notifier = MagicMock()
    notify_job_failure(
        fake_redis,
        flag_key=_FLAG,
        job="JOB",
        detail="d",
        now_epoch=200,
        notifier=notifier,
    )
    notifier.assert_not_called()
    assert fake_redis.values == {_FLAG: b"100"}


@pytest.mark.parametrize(("flag_value", "token"), [(b"333", "333"), (b"1", "legacy")])
def test_recovery_uses_stored_epoch_or_legacy(flag_value, token):
    """
    GIVEN a failure flag holding an epoch (or the legacy "1")
    WHEN notify_job_success runs
    THEN one recovery is sent with that token and no marker remains.
    """
    fake_redis = _FakeRedis()
    fake_redis.values[_FLAG] = flag_value
    notifier = MagicMock(return_value=0)
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB", notifier=notifier)
    notifier.assert_called_once()
    assert notifier.call_args.kwargs["idempotency_key"] == f"{_FLAG}:{token}:recovery"
    assert notifier.call_args.kwargs["kind"] == "recovery"
    assert "RECOVERED" in notifier.call_args.args[0]
    assert fake_redis.values == {}


def test_failed_recovery_writes_marker_with_ttl_then_retry_deletes_it():
    """
    GIVEN a recovery send that fails
    WHEN the next run succeeds
    THEN the marker (token, TTL 21600) exists after the first run and the next
        run re-sends with the same key and deletes the marker once accepted.
    """
    fake_redis = _FakeRedis()
    fake_redis.values[_FLAG] = b"444"
    notify_job_success(
        fake_redis, flag_key=_FLAG, job="JOB", notifier=MagicMock(return_value=1)
    )
    assert fake_redis.values == {_MARKER: b"444"}
    assert fake_redis.ttls[_MARKER] == RECOVERY_PENDING_TTL_SECONDS == 21600

    retry = MagicMock(return_value=0)
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB", notifier=retry)
    retry.assert_called_once()
    assert retry.call_args.kwargs["idempotency_key"] == f"{_FLAG}:444:recovery"
    assert fake_redis.values == {}


def test_marker_retry_skipped_while_failure_flag_set():
    """
    GIVEN a pending marker and a newer outage's flag
    WHEN notify_job_success runs
    THEN the old marker is not retried, the new recovery supersedes it (marker
        deleted on an accepted send).
    """
    fake_redis = _FakeRedis()
    fake_redis.values[_MARKER] = b"1"
    fake_redis.values[_FLAG] = b"555"
    notifier = MagicMock(return_value=0)
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB", notifier=notifier)
    notifier.assert_called_once()
    assert notifier.call_args.kwargs["idempotency_key"] == f"{_FLAG}:555:recovery"
    assert fake_redis.values == {}


def test_newer_failed_recovery_overwrites_older_marker():
    """
    GIVEN an older marker and a newer outage whose recovery send fails
    WHEN notify_job_success runs
    THEN the marker now holds the newer token.
    """
    fake_redis = _FakeRedis()
    fake_redis.values[_MARKER] = b"1"
    fake_redis.values[_FLAG] = b"666"
    notify_job_success(
        fake_redis, flag_key=_FLAG, job="JOB", notifier=MagicMock(return_value=1)
    )
    assert fake_redis.values == {_MARKER: b"666"}


def test_marker_retry_does_not_reset_ttl_when_it_fails():
    """
    GIVEN a pending marker and a retry that fails with a non-terminal outcome
    WHEN notify_job_success runs
    THEN the marker stays and its TTL is untouched.
    """
    fake_redis = _FakeRedis()
    fake_redis.set(_MARKER, "777", ex=100)
    notify_job_success(
        fake_redis, flag_key=_FLAG, job="JOB", notifier=MagicMock(return_value=1)
    )
    assert fake_redis.values == {_MARKER: b"777"}
    assert fake_redis.ttls[_MARKER] == 100


@pytest.mark.parametrize(
    ("outcome", "marker_kept"),
    [
        ("status_dead", False),
        ("status_partial", False),
        ("status_cancelled", False),
        ("status_release_failed", True),
        ("status_scheduled", True),
        ("http_500", True),
        ("timeout", True),
    ],
)
def test_marker_retry_terminal_duplicates_drop_marker_real_send(
    real_hub, monkeypatch, capsys, outcome, marker_kept
):
    """
    GIVEN a pending marker and a duplicate 202 whose original has a given status
        (real send())
    WHEN notify_job_success retries
    THEN terminal statuses drop the marker; every other failure keeps it.
    """
    fake_redis = _FakeRedis()
    fake_redis.set(_MARKER, "888")
    if outcome.startswith("status_"):
        _patch_http(
            monkeypatch,
            status=202,
            message_status=outcome.removeprefix("status_"),
            duplicate=True,
        )
    elif outcome == "http_500":
        monkeypatch.setattr(
            "urllib.request.OpenerDirector.open",
            MagicMock(
                side_effect=urllib.error.HTTPError(
                    "https://hub.example.test", 500, "err", None, None
                )
            ),
        )
    else:
        monkeypatch.setattr(
            "urllib.request.OpenerDirector.open",
            MagicMock(side_effect=TimeoutError("slow")),
        )
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB")
    assert (_MARKER in fake_redis.values) is marker_kept
    assert notify.last_send_outcome == outcome
    assert ("outcome=marker_dropped_terminal" in capsys.readouterr().err) is (
        not marker_kept
    )


def test_stale_terminal_outcome_never_drops_marker(monkeypatch):
    """
    GIVEN last_send_outcome pre-seeded to status_dead and a notifier that
        returns 1 without setting it
    WHEN the marker retry runs
    THEN the marker is kept (the pre-call reset prevents the stale value from
        dropping it).
    """
    monkeypatch.setattr(notify, "last_send_outcome", "status_dead")
    fake_redis = _FakeRedis()
    fake_redis.set(_MARKER, "999")
    notify_job_success(
        fake_redis, flag_key=_FLAG, job="JOB", notifier=MagicMock(return_value=1)
    )
    assert fake_redis.values == {_MARKER: b"999"}


def test_flows_never_raise_on_redis_or_notifier_errors(capsys):
    """
    GIVEN Redis and the notifier raising
    WHEN either flow runs
    THEN nothing propagates and one error line is logged.
    """
    broken_redis = MagicMock()
    broken_redis.set.side_effect = RuntimeError("redis down\nsecond line")
    broken_redis.get.side_effect = RuntimeError("redis down")
    broken_redis.getdel.side_effect = RuntimeError("redis down")
    notify_job_failure(broken_redis, flag_key=_FLAG, job="JOB", detail="d", now_epoch=1)
    notify_job_success(broken_redis, flag_key=_FLAG, job="JOB")
    err_lines = capsys.readouterr().err.splitlines()
    assert len(err_lines) == 3
    assert "phase=failure outcome=error" in err_lines[0]
    assert "second line" in err_lines[0]
    assert "phase=success outcome=error" in err_lines[1]
    assert "phase=success outcome=error" in err_lines[2]

    fake_redis = _FakeRedis()
    raising = MagicMock(side_effect=RuntimeError("notifier down"))
    notify_job_failure(
        fake_redis, flag_key=_FLAG, job="JOB", detail="d", now_epoch=2, notifier=raising
    )
    fake_redis.values[_FLAG] = b"3"
    notify_job_success(fake_redis, flag_key=_FLAG, job="JOB", notifier=raising)
    err_lines = capsys.readouterr().err.splitlines()
    assert len(err_lines) == 2
    assert all("notifier down" in line for line in err_lines)
    assert "phase=failure outcome=error" in err_lines[0]
    assert "phase=success outcome=error" in err_lines[1]


@pytest.mark.parametrize("module_name", ["flush_metrics", "sample_gauges"])
def test_each_caller_shares_one_hub_client_with_notify(
    module_name, monkeypatch, tmp_path
):
    """
    GIVEN a caller loaded in isolation (its own _notify and _notifs_hub)
    WHEN its notify module sends
    THEN the hub that send uses is that caller's own _notifs_hub instance
        (observed through the ledger write patched on that object).
    """
    monkeypatch.setitem(sys.modules, "_notify", None)
    monkeypatch.setitem(sys.modules, "_notifs_hub", None)
    del sys.modules["_notify"]
    del sys.modules["_notifs_hub"]
    script_path = Path(notify.__file__).resolve().parent / f"{module_name}.py"
    spec = importlib.util.spec_from_file_location(
        f"{module_name}_isolated", script_path
    )
    caller = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, caller)
    spec.loader.exec_module(caller)

    hub = caller._notifs_hub_module
    assert sys.modules["_notifs_hub"] is hub
    assert caller._notify_module._notifs_hub is hub

    key_dir = tmp_path / "notifs"
    key_dir.mkdir()
    (key_dir / "delivery_key").write_text("dak_key\n")
    (key_dir / "access_client_id").write_text("cid\n")
    (key_dir / "access_client_secret").write_text("csecret\n")
    ledger = tmp_path / "ledger.log"
    monkeypatch.setenv("PRODUCTION", "true")
    monkeypatch.setenv("NOTIFS_BASE_URL", "https://hub.example.test")
    monkeypatch.setenv("NOTIFS_KEY_DIR", str(key_dir))
    monkeypatch.setattr(hub, "OPS_SEND_LEDGER", ledger)
    _patch_http(monkeypatch, status=202)
    assert (
        caller._notify_module.send("hi", idempotency_key="k:1:failure", kind="failure")
        == 0
    )
    assert "idempotency_key=k:1:failure" in ledger.read_text()


def test_flush_and_gauge_flows_use_distinct_keys_for_same_epoch():
    """
    GIVEN both callers' flag keys and the same outage epoch
    WHEN building failure keys
    THEN the keys differ.
    """
    assert build_ops_idempotency_key(
        flush_metrics.FLUSH_FAILURE_FLAG_KEY, "1800000000", "failure"
    ) != build_ops_idempotency_key(
        sample_gauges.GAUGE_FAILURE_FLAG_KEY, "1800000000", "failure"
    )
