# syntax=docker/dockerfile:1.5
FROM python:3.14.10-slim-bookworm
LABEL org.opencontainers.image.source="https://github.com/4IRL/urls4irl/daily-workflow"

# Install system dependencies
ARG RCLONE_VERSION=v1.72.1
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        curl \
        jq \
        tar \
        gzip \
        cron \
        wget \
        gnupg \
        ca-certificates \
        unzip \
        file \
        procps \
    && wget --quiet -O - https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/postgresql.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/postgresql.gpg] http://apt.postgresql.org/pub/repos/apt $(. /etc/os-release && echo "$VERSION_CODENAME")-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && RCLONE_VERSION=${RCLONE_VERSION} curl -fsSL https://rclone.org/install.sh | bash \
    && unset RCLONE_VERSION \
    && rclone version \
    && apt-get purge -y curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

# Create Python venv with metrics dependencies (versions match requirements/requirements-prod.txt)
RUN python3 -m venv /opt/metrics-venv \
    && /opt/metrics-venv/bin/pip install --no-cache-dir --upgrade pip==26.2.1 \
    && /opt/metrics-venv/bin/pip install --no-cache-dir \
         redis==5.0.1 \
         psycopg2-binary==2.9.13

# Create non-root user for running cron jobs
RUN groupadd --gid 1001 workflow \
    && useradd --uid 1001 --gid workflow --shell /bin/bash --create-home workflow

# Create app directory with proper permissions
WORKDIR /app
RUN mkdir -p /app/workflow_logs \
    && chown -R workflow:workflow /app

# Copy scripts
COPY --chown=workflow:workflow docker/startup-workflow.sh /app/
COPY --chown=workflow:workflow scripts/daily-docker.sh /app/
COPY --chown=workflow:workflow scripts/backup-database.sh /app/
COPY --chown=workflow:workflow scripts/backup-logs.sh /app/
COPY --chown=workflow:workflow scripts/remote-object-storage.sh /app/

# Copy the cron-environment dump builder (called by startup-workflow.sh).
COPY --chown=workflow:workflow scripts/build_container_env.py /app/build_container_env.py
COPY --chown=workflow:workflow scripts/backup_maintenance.py /app/backup_maintenance.py

# Copy metrics flush + liveness scripts. flush_metrics.py side-loads three backend
# leaf modules by absolute path (see _load_module_direct); copy only those three
# files at their source-tree paths so the loader's "/app/<rel>" probe finds them.
COPY --chown=workflow:workflow scripts/flush_metrics.py /app/flush_metrics.py
COPY --chown=workflow:workflow scripts/check_flush_liveness.py /app/check_flush_liveness.py
COPY --chown=workflow:workflow scripts/sample_gauges.py /app/sample_gauges.py
COPY --chown=workflow:workflow scripts/purge_audit_log.py /app/purge_audit_log.py
COPY --chown=workflow:workflow scripts/purge_trash.py /app/purge_trash.py
COPY --chown=workflow:workflow scripts/purge_short_links.py /app/purge_short_links.py
COPY --chown=workflow:workflow scripts/purge_invite_links.py /app/purge_invite_links.py
COPY --chown=workflow:workflow scripts/trash_retention.py /app/scripts/trash_retention.py
COPY --chown=workflow:workflow scripts/backup_sentinel.py /app/backup_sentinel.py
COPY --chown=workflow:workflow scripts/run_backup_if_requested.py /app/run_backup_if_requested.py
COPY --chown=workflow:workflow scripts/notify.py /app/scripts/notify.py
COPY --chown=workflow:workflow scripts/notifs_hub.py /app/scripts/notifs_hub.py
COPY --chown=workflow:workflow scripts/notifs_ops_tally.py /app/notifs_ops_tally.py
COPY --chown=workflow:workflow backend/extensions/metrics/buckets.py /app/backend/extensions/metrics/buckets.py
COPY --chown=workflow:workflow backend/metrics/gauges.py /app/backend/metrics/gauges.py
COPY --chown=workflow:workflow backend/metrics/latency.py /app/backend/metrics/latency.py
COPY --chown=workflow:workflow backend/utils/strings/metrics_strs.py /app/backend/utils/strings/metrics_strs.py
COPY --chown=workflow:workflow backend/utils/notifs_hub_credentials.py /app/backend/utils/notifs_hub_credentials.py

# Copy crontab job
COPY docker/crontab.workflow /tmp/crontab.workflow

# Make scripts executable
RUN chmod +x /app/*.sh \
    && chmod +x /app/flush_metrics.py \
    && chmod +x /app/check_flush_liveness.py \
    && chmod +x /app/sample_gauges.py \
    && chmod +x /app/purge_audit_log.py \
    && chmod +x /app/purge_trash.py \
    && chmod +x /app/purge_short_links.py \
    && chmod +x /app/purge_invite_links.py \
    && chmod +x /app/backup_sentinel.py \
    && chmod +x /app/run_backup_if_requested.py \
    && chmod +x /app/scripts/notify.py \
    && chmod +x /app/scripts/notifs_hub.py \
    && chmod +x /app/notifs_ops_tally.py

# Set up cron for workflow user
RUN crontab -u workflow /tmp/crontab.workflow \
    && rm /tmp/crontab.workflow

# Add healthcheck — fails when no successful metrics flush has been recorded
# in Redis within METRICS_FLUSH_LIVENESS_THRESHOLD_SECONDS (default 180s).
# Replaces the prior `pgrep cron` check, which only proved the cron daemon
# was alive, not that flushes were succeeding.
HEALTHCHECK --interval=60s --timeout=5s --start-period=200s --retries=3 \
    CMD /opt/metrics-venv/bin/python /app/check_flush_liveness.py || exit 1

# Container runs as root to start cron daemon
# Cron jobs themselves run as 'workflow' user (set via crontab -u)
ENTRYPOINT ["/app/startup-workflow.sh"]
