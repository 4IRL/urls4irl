from __future__ import annotations

from unittest.mock import MagicMock

import pytest

import scripts.flush_metrics as flush_metrics
import scripts.sample_gauges as sample_gauges
from scripts.flush_metrics import (
    FLUSH_FAILURE_FLAG_KEY,
    run_flush_job,
)

pytestmark = pytest.mark.unit

_MARKER_KEY = f"{FLUSH_FAILURE_FLAG_KEY}:recovery_pending"


def _patch_run_flush(monkeypatch, *, return_value=None, side_effect=None) -> None:
    """Replace ``flush_metrics.run_flush`` with a stub returning/raising as given."""
    stub = MagicMock(return_value=return_value, side_effect=side_effect)
    monkeypatch.setattr(flush_metrics, "run_flush", stub)


def _redis(
    *,
    set_result=None,
    getdel_result=None,
    get_result=None,
    exists_result=0,
) -> MagicMock:
    """Redis mock with every call the alert flow makes configured explicitly."""
    redis_client = MagicMock()
    redis_client.set.return_value = set_result
    redis_client.getdel.return_value = getdel_result
    redis_client.get.return_value = get_result
    redis_client.exists.return_value = exists_result
    redis_client.delete.return_value = 0
    return redis_client


def _run(redis_client, notifier):
    return run_flush_job(
        redis_client=redis_client, pg_conn=MagicMock(), notifier=notifier
    )


def test_success_no_prior_failure_does_not_notify(monkeypatch):
    """
    GIVEN run_flush succeeds with no failure flag and no pending marker
    WHEN run_flush_job is invoked
    THEN no notifier call is made and the upserted count is returned.
    """
    _patch_run_flush(monkeypatch, return_value=7)
    redis_client = _redis()
    notifier = MagicMock()

    assert _run(redis_client, notifier) == 7

    redis_client.getdel.assert_called_once_with(FLUSH_FAILURE_FLAG_KEY)
    notifier.assert_not_called()


def test_success_after_failure_recovers_with_stored_epoch(monkeypatch):
    """
    GIVEN run_flush succeeds and the flag holds an outage epoch
    WHEN run_flush_job is invoked
    THEN one RECOVERED call uses the stored epoch in its key (3 s timeout).
    """
    _patch_run_flush(monkeypatch, return_value=3)
    redis_client = _redis(getdel_result=b"1800000000")
    notifier = MagicMock(return_value=0)

    assert _run(redis_client, notifier) == 3

    notifier.assert_called_once()
    assert "RECOVERED" in notifier.call_args.args[0]
    assert "METRICS_FLUSH" in notifier.call_args.args[0]
    assert notifier.call_args.kwargs == {
        "idempotency_key": f"{FLUSH_FAILURE_FLAG_KEY}:1800000000:recovery",
        "kind": "recovery",
        "timeout_seconds": 3.0,
    }
    redis_client.delete.assert_called_once_with(_MARKER_KEY)


def test_legacy_flag_recovers_with_legacy_token(monkeypatch):
    """
    GIVEN a pre-deploy flag value of "1"
    WHEN the next run succeeds
    THEN the recovery key carries the legacy token.
    """
    _patch_run_flush(monkeypatch, return_value=1)
    redis_client = _redis(getdel_result=b"1")
    notifier = MagicMock(return_value=0)

    _run(redis_client, notifier)

    assert notifier.call_args.kwargs["idempotency_key"] == (
        f"{FLUSH_FAILURE_FLAG_KEY}:legacy:recovery"
    )


def test_first_failure_sends_epoch_keyed_message_and_reraises(monkeypatch):
    """
    GIVEN run_flush raises and the failure flag was absent
    WHEN run_flush_job is invoked
    THEN one FAILURE call with key <flag>:<epoch>:failure is made, the flag
        stores the epoch with NX, and the original exception re-raises.
    """
    _patch_run_flush(monkeypatch, side_effect=RuntimeError("postgres down"))
    monkeypatch.setattr(flush_metrics.time, "time", lambda: 1_800_000_123.9)
    redis_client = _redis(set_result=True)
    notifier = MagicMock(return_value=0)

    with pytest.raises(RuntimeError, match="postgres down"):
        _run(redis_client, notifier)

    redis_client.set.assert_called_once_with(
        FLUSH_FAILURE_FLAG_KEY, "1800000123", nx=True
    )
    notifier.assert_called_once()
    assert "FAILURE" in notifier.call_args.args[0]
    assert "postgres down" in notifier.call_args.args[0]
    assert notifier.call_args.kwargs == {
        "idempotency_key": f"{FLUSH_FAILURE_FLAG_KEY}:1800000123:failure",
        "kind": "failure",
        "timeout_seconds": 3.0,
    }
    redis_client.delete.assert_not_called()


def test_repeated_failure_sends_nothing_but_reraises(monkeypatch):
    """
    GIVEN run_flush raises and the failure flag is already set
    WHEN run_flush_job is invoked
    THEN no notifier call is made but the exception still re-raises.
    """
    _patch_run_flush(monkeypatch, side_effect=RuntimeError("still down"))
    redis_client = _redis(set_result=None)
    notifier = MagicMock()

    with pytest.raises(RuntimeError, match="still down"):
        _run(redis_client, notifier)

    notifier.assert_not_called()


def test_non_accepted_failure_send_deletes_flag(monkeypatch):
    """
    GIVEN the failure send returns non-zero
    WHEN run_flush_job fails
    THEN the flag is deleted so the next run re-notifies.
    """
    _patch_run_flush(monkeypatch, side_effect=RuntimeError("down"))
    redis_client = _redis(set_result=True)

    with pytest.raises(RuntimeError):
        _run(redis_client, MagicMock(return_value=1))

    redis_client.delete.assert_called_once_with(FLUSH_FAILURE_FLAG_KEY)


def test_unrouted_failure_send_keeps_flag(monkeypatch):
    """
    GIVEN send() returns 0 for an unrouted hold
    WHEN run_flush_job fails
    THEN the flag is kept (no new epoch, key or held message per minute).
    """
    _patch_run_flush(monkeypatch, side_effect=RuntimeError("down"))
    redis_client = _redis(set_result=True)

    with pytest.raises(RuntimeError):
        _run(redis_client, MagicMock(return_value=0))

    redis_client.delete.assert_not_called()


def test_failed_recovery_writes_marker_with_ttl(monkeypatch):
    """
    GIVEN a recovery send that fails
    WHEN run_flush_job succeeds
    THEN the marker stores the epoch token with TTL 21600.
    """
    _patch_run_flush(monkeypatch, return_value=1)
    redis_client = _redis(getdel_result=b"1800000000")

    _run(redis_client, MagicMock(return_value=1))

    redis_client.set.assert_called_once_with(_MARKER_KEY, "1800000000", ex=21600)


def test_next_run_retries_marker_with_same_key_and_deletes_it(monkeypatch):
    """
    GIVEN a pending marker, no failure flag
    WHEN the next run succeeds and the retry is accepted
    THEN the retry uses the marker token's recovery key and deletes the marker.
    """
    _patch_run_flush(monkeypatch, return_value=1)
    redis_client = _redis(get_result=b"1800000000", exists_result=0)
    notifier = MagicMock(return_value=0)

    _run(redis_client, notifier)

    notifier.assert_called_once()
    assert notifier.call_args.kwargs["idempotency_key"] == (
        f"{FLUSH_FAILURE_FLAG_KEY}:1800000000:recovery"
    )
    redis_client.delete.assert_called_once_with(_MARKER_KEY)


def test_retry_skipped_while_failure_flag_is_set(monkeypatch):
    """
    GIVEN a pending marker and a failure flag that exists
    WHEN the job succeeds with no flag cleared to notify
    THEN the retry is skipped.
    """
    _patch_run_flush(monkeypatch, return_value=1)
    redis_client = _redis(get_result=b"1800000000", exists_result=1, getdel_result=None)
    notifier = MagicMock(return_value=0)

    _run(redis_client, notifier)

    notifier.assert_not_called()
    redis_client.delete.assert_not_called()


def test_terminal_retry_outcome_drops_marker_other_failures_keep_it(monkeypatch):
    """
    GIVEN a marker retry that fails
    WHEN the caller's own notify module reports a terminal vs non-terminal outcome
    THEN status_dead drops the marker and every other non-zero keeps it.
    """
    _patch_run_flush(monkeypatch, return_value=1)
    notify_module = flush_metrics._notify_module

    def _failing_notifier(outcome):
        def _notifier(*_args, **_kwargs):
            monkeypatch.setattr(notify_module, "last_send_outcome", outcome)
            return 1

        return _notifier

    dropped = _redis(get_result=b"5", exists_result=0)
    _run(dropped, _failing_notifier("status_dead"))
    dropped.delete.assert_called_once_with(_MARKER_KEY)

    kept = _redis(get_result=b"5", exists_result=0)
    _run(kept, _failing_notifier("http_500"))
    kept.delete.assert_not_called()


def test_hub_down_never_changes_job_result_or_exception(monkeypatch):
    """
    GIVEN a notifier that raises (hub down)
    WHEN the job succeeds or fails
    THEN the success return value and the original exception are untouched.
    """
    notifier = MagicMock(side_effect=RuntimeError("hub down"))

    _patch_run_flush(monkeypatch, return_value=9)
    assert _run(_redis(getdel_result=b"7"), notifier) == 9

    _patch_run_flush(monkeypatch, side_effect=ValueError("flush broke"))
    with pytest.raises(ValueError, match="flush broke"):
        _run(_redis(set_result=True), notifier)


def test_callers_use_different_keys_for_the_same_epoch():
    """
    GIVEN the flush and gauge flag keys
    WHEN the same epoch builds a failure key for each
    THEN the two keys differ.
    """
    build_key = flush_metrics._notify_module.build_ops_idempotency_key
    assert build_key(FLUSH_FAILURE_FLAG_KEY, "1800000000", "failure") != build_key(
        sample_gauges.GAUGE_FAILURE_FLAG_KEY, "1800000000", "failure"
    )
