# URLS4IRL Daily Workflow Cron Jobs
#
# IMPORTANT — env-var inheritance for cron jobs:
# Cron runs each line in a fresh /bin/sh with NO container env vars present.
# To give a job access to REDIS_URI, POSTGRES_*, etc., the job must source
# /app/container_environment (a `KEY=value` dump written by startup-workflow.sh).
# However: the `.` / `source` builtin only SETS shell variables — it does NOT
# mark them as exported, so child processes (python, psql, …) inherit nothing.
# Wrap the source with `set -a` / `set +a` to auto-export every assignment:
#
#   * * * * * set -a && . /app/container_environment && set +a && /path/to/cmd
#
# Self-contained scripts (like daily-docker.sh) that do their own env-loading
# don't need this — see the daily backup line below.
#
# Guaranteed env vars (sourced from /app/container_environment):
#   ACCESS_KEY
#   DEV_SERVER
#   METRICS_FLUSH_LIVENESS_THRESHOLD_SECONDS
#   METRICS_REDIS_URI
#   NOTIFS_BASE_URL
#   NOTIFS_KEY_DIR
#   POSTGRES_DB
#   POSTGRES_HOST
#   POSTGRES_PASSWORD
#   POSTGRES_PORT
#   POSTGRES_USER
#   PRODUCTION
#   R2_ENDPOINT
#   SECRET_ACCESS_KEY
# Deliberately excluded are container metadata (HOSTNAME, HOME, PATH, LANG, LC_*,
# TERM, SHLVL, PWD), the raw REDIS_PASSWORD (replaced by the pre-assembled
# METRICS_REDIS_URI), and workflow-service env vars that the cron scripts do not
# read at runtime (e.g. METRICS_BUCKET_SECONDS — consumed only by the web container).
# Canonical allow-list lives in scripts/build_container_env.py:ALLOW_VARS. tests/unit/test_workflow_env_allowlist.py
# auto-enforces drift for both the Python cron scripts (flush_metrics.py, check_flush_liveness.py) and the bash
# cron scripts (daily-docker.sh and its sourced helpers), so adding a new sourced var to either must be matched
# by an ALLOW_VARS entry or the test fails.
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
MAILTO=""

# Daily backup workflow at 1 AM (daily-docker.sh handles its own env-loading)
0 1 * * * /app/daily-docker.sh >> /app/workflow_logs/cron.log 2>&1

# On-demand backup trigger poller — every minute, consumes the admin portal's
# metrics:backup:trigger_requested flag and starts daily-docker.sh when set
* * * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/run_backup_if_requested.py >> /app/workflow_logs/backup-trigger.log 2>&1

# Every job below (and the daily backup above) sends a hub heartbeat when it finishes
# (success, or /fail on error; never changes the exit status) — see scripts/notifs_hub.py.
# metrics_flush has a 1m period / 5m grace, so a deploy that recreates this container
# can leave a pings gap (documented in docs/notifs-hub.md).
# Anonymous metrics flush — every minute (uses the set -a env pattern above)
* * * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/flush_metrics.py >> /app/workflow_logs/metrics-flush.log 2>&1

# Anonymous metrics gauge sample — hourly point-in-time snapshot (uses the set -a env pattern above)
0 * * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/sample_gauges.py >> /app/workflow_logs/metrics-gauge.log 2>&1

# Admin audit-log retention purge — daily at 2 AM, deletes AuditLogs rows older than 90 days (uses the set -a env pattern above)
0 2 * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/purge_audit_log.py >> /app/workflow_logs/audit-purge.log 2>&1

# Trash retention purge — daily at 3 AM, hard-deletes Trash rows past TRASH_RETENTION_DAYS (30), skipping locked UTubs (uses the set -a env pattern above)
0 3 * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/purge_trash.py >> /app/workflow_logs/trash-purge.log 2>&1

# Expired short-link purge — daily at 4 AM, hard-deletes ShortLinks rows whose expiresAt has passed, skipping no UTub (uses the set -a env pattern above)
0 4 * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/purge_short_links.py >> /app/workflow_logs/short-link-purge.log 2>&1

# Invite-link purge — daily at 5 AM, hard-deletes UtubInviteLinks rows revoked or expired more than 30 days ago, never one with acceptances (uses the set -a env pattern above)
0 5 * * * set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/purge_invite_links.py >> /app/workflow_logs/invite-link-purge.log 2>&1

# Ops-alert delivery tally — Sundays at 6:30 AM, looks each alert sent 1-8 days ago up on the hub and logs delivered/failed counts (observe only; uses the set -a env pattern above)
30 6 * * 0 set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/notifs_ops_tally.py >> /app/workflow_logs/notifs-ops-tally.log 2>&1
