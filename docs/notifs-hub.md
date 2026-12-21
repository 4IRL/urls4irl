# Notifs hub: deploy wiring and heartbeats

urls4irl checks in with the 4irl-notifs hub so a backup, metrics or purge job that fails or silently stops raises an alert on the `urls4irl_ops` Discord destination.

## What the workflow does

`.github/workflows/notifs-exchange.yml` ("Notifs Exchange") runs after every successful "Build and Deploy Production Server" run, or by hand (`workflow_dispatch`, from `main` only). One job, `exchange`, with `id-token: write`:

1. Sparse-checks out `scripts/notifs-resolve-release-sha.sh` from `main` HEAD, then runs it to pick the manifest commit: the deploy's head sha (`workflow_run`), the dispatch `sha` input, or (empty input) the commit of the latest published release tag, dereferencing annotated tags. Anything unresolved fails the job; it never falls back to `main`.
2. Checks out the manifest at that commit (`release/.notifs/manifest.json`).
3. Preflights the host key directory (`notifs-key-write.sh --check`), lints the manifest offline with 4irl-notifs checked out at the same SHA as the action pin, then runs the pinned `notifs-app` action (OIDC exchange, lint, apply).
4. Writes the new key and the Access service token on the host (`notifs-key-write.sh --write`, three stdin lines, atomic), then compares the key's sha256 on the host with the hash read inside `u4i-prod-flask` and `u4i-prod-workflow`.
5. If the action failed (apply error, approval pending) the run still fails visibly at the last step, after the key (when one was minted) is installed.

Runs are serialized by the `notifs-exchange-urls4irl` concurrency group on the job (never cancelling). Bump the 4irl-notifs SHA in the lint checkout and the action `uses:` together; a test enforces one SHA.

## Key directory

`/home/u4i/notifs-key/` on the host: owner = deploy user, group gid `1001`, mode `2750`, files `640`: `delivery_key`, `access_client_id`, `access_client_secret` (one line each). Mounted read-only at `/run/notifs` in `web` and `workflow`; env `NOTIFS_BASE_URL` and `NOTIFS_KEY_DIR=/run/notifs`. The production deploy creates or repairs the directory before anything else; on a fresh or rebuilt host without the workflow image run once: `sudo chgrp 1001 /home/u4i/notifs-key` (the deploy fails naming this command).

## cloudflared pin

cloudflared is installed from an exact release with its sha256 verified; bump `CLOUDFLARED_VERSION` and `CLOUDFLARED_SHA256` together (checksums are in the release notes).

## First run and approval

Run the first exchange only after the first production deploy that contains this change; before it, the key-directory preflight fails because the directory and `notifs-key-write.sh` are not on the host yet. A `workflow_dispatch` `sha` and a `workflow_run` head sha must both be reachable from `main` (the resolver refuses anything else), and only `.notifs/manifest.json` is downloaded from that commit through the contents API (the commit is never checked out).

The first exchange files an identity request and the action fails ("pending") until the operator approves it in the hub admin UI. Approve, then re-run: `workflow_dispatch` from `main` (leave `sha` empty for the latest release, or pass a commit). Verify the checks appear in the hub and that a ping returns 200.

## Re-running after a failed write

A key stays valid for 24 hours after the next exchange supersedes it. If the write or the post-write hash check failed, re-run within 24 hours with `workflow_dispatch` from `main`; it mints a fresh key and rewrites the directory.

## Adding or removing a check

Edit `.notifs/manifest.json` (names must equal the names pinged by the scripts: `daily_backup`, `metrics_flush`, `gauge_sample`, `purge_audit_log`, `purge_trash`, `purge_short_links`, `purge_invite_links`; `period` and `grace` are at least `60s`). The next release applies it, or dispatch with an explicit `sha`. The action never prunes: delete a removed check in the admin UI, or run `node scripts/onboard.mjs apply --manifest <path> --target app --prune` from the 4irl-notifs repo.

The manifest is read at the release tag's commit while the deploy checks out `main`, so they can differ by the commits between the tag and `main` (and the resolve script itself runs from `main` HEAD through the sparse checkout): a manifest can name checks whose pings are not deployed yet, or the reverse.

`metrics_flush` (1m period, 5m grace) may alert once while `workflow` is recreated on a release; grace is raised only if that actually happens.

## Hub-held destinations

The manifest declares three destinations in the runtime form (`"registered": "runtime"`) and none carries a URL: `urls4irl_ops` (`health`), `urls4irl_contact` (`business`) and `urls4irl_activity` (`business`), all `discord`. Routes: `ops` to `urls4irl_ops`, `contact` to `urls4irl_contact`, `activity` to `urls4irl_activity` (`contact` and `activity` are unused until notifs-adoption Step 7). Apply creates a missing runtime destination as pending and never sends a secret for an existing one; a declared `kind` that differs from the stored kind blocks the apply (`kind-mismatch`).

- **Reclassify (one-off, operator):** `urls4irl_ops` was stored as `business`, so before the first apply with this manifest run `PATCH https://notifs-delivery.4irl.app/v1/admin/destinations/urls4irl_ops` with `{"kind":"health"}` and the Cloudflare Access service-token headers. The id and URL are kept; check with `GET /v1/admin/destinations/urls4irl_ops`.
- **Fill or re-save:** app admins fill (or replace) the webhook URL of `urls4irl_contact` and `urls4irl_activity` on the admin Webhooks page (`/admin/webhooks`), which writes through the app's own delivery key and never shows, stores or logs the URL. A destination an operator disabled stays locked on that page until the operator re-enables it in the hub admin UI. The operator still fills `urls4irl_ops` (health, never shown in the app) in the hub admin UI; re-saving it there records it as operator-filled.
- **Local check:** `make lint-manifest NOTIFS_SRC=<4irl-notifs checkout at the sha pinned in lint.yml>` (CI's `lint.yml` runs the same target).

## Ops lane

The workflow container's alerts (metrics flush and gauge sampler failure and recovery, the daily-backup per-step failures, the nightly summary) are sent through the hub with `notifs_hub.send_message`; there is no direct Discord path left (no `restricted_curl`, no `curl` in the image, no webhook env in `workflow`). `wget` and Python stdlib HTTP remain in the image.

- **Channel and route:** channel `ops`; the manifest route is `{"channel": "ops", "destinations": ["urls4irl_ops"]}`. The sender never sets `to`. Apply the route (release) before deploying the code.
- **Idempotency keys:**
  - flush/gauge failure and recovery: `<flag key>:<epoch token>:<failure|recovery>`, e.g. `metrics:flush:failure_notified:1800000000:failure`. The failure flag holds the outage-start epoch; the pre-deploy value `1` (or any non-decimal) is the token `legacy`.
  - daily per-step: `daily:<JOB>:<status lowercased>:scheduled:<YYYY-MM-DD UTC>:<epoch seconds>` or `daily:<JOB>:<status lowercased>:manual:<epoch seconds>`.
  - daily summary: `daily_summary:scheduled:<YYYY-MM-DD UTC>:<epoch seconds>` or `daily_summary:manual:<epoch seconds>`.
- **Recovery-pending marker:** a failed recovery send writes `<flag key>:recovery_pending` (value = epoch token, TTL 6 h); each later successful run makes one retry attempt until it succeeds, the marker is dropped (below) or the TTL expires. A newer outage's recovery supersedes an older marker. On a retry whose outcome is `status_dead`, `status_partial` or `status_cancelled` the original can never change, so the marker is dropped instead of retried until the TTL.
- **Send ledger:** every send attempt with `PRODUCTION=true` (every outcome except `skip`) also appends its `lane=ops` log line to `/app/workflow_logs/notifs-ops-sends.log`. It is unbounded (a handful of lines a week, up to about one a minute during a long hub or metrics outage) and is only read by the tally, which trims lines whose `ts` is older than 8 days after each run (atomic rewrite; logs `op=tally_trim trimmed=<n>`; a trim failure only warns and never changes the tally outcome).
- **`unrouted`:** the hub holds a message with no matching route and releases it when a route appears, so the sender treats it as accepted for the failure flag and recovery marker (no flag delete, no marker write, CLI exit 0) while still logging `outcome=unrouted`. The tally counts it failed (`no_rows`) while the hub still holds it and delivered once the hub releases it. This depends on the hub's hold-unrouted setting (`DELIVERY_HOLD_UNROUTED`, on by default in prod): with it off the hub answers `422`, which stays a failure, so a missing route then costs one request and one ledger line per minute per failing job until the route is applied.
- **At-least-once failure flag:** the flag is deleted on any non-zero send, including `timeout`, `http_5xx` and `error`, where the hub may already have stored the message. A lost response can therefore give a duplicate failure alert on the next run, and a failure the hub delivered but the client counted failed gets no recovery message for that epoch (the next epoch's recovery covers the outage).
- **Labelled test message from prod:** `docker exec -u 1001 u4i-prod-workflow /opt/metrics-venv/bin/python /app/scripts/notify.py --job OPS_LANE_TEST --status FAILURE --detail "TEST: ops lane cutover" --trigger manual`. Locally (`PRODUCTION` unset) the same command prints `outcome=skip` and exits 0.
- **Weekly delivery tally:** `scripts/notifs_ops_tally.py` runs Sundays 06:30 container time (cron `30 6 * * 0`) and appends to `/app/workflow_logs/notifs-ops-tally.log`. It reads the send ledger (the web lanes' ledgers are covered under "Web lanes" below), takes each distinct key's first `ts`, keeps keys first sent between 8 days and 24 hours ago (both ends inclusive) and looks each up on the hub (5 s per lookup). It only observes: it sends nothing, never calls `/v1/admin` and always exits 0. With `PRODUCTION` unset it logs `outcome=skip` and makes no request; with the key directory missing it logs `outcome=missing_key keys=0` (a `not_found` result can also mean a send the hub never accepted, e.g. one refused locally). All its lines go to stderr.
  - **Reading it:** one summary line `notifs_hub lane=ops op=tally ... keys= delivered= failed= unchecked= malformed= outcome=` (`keys = delivered + failed`; `unchecked` is a subset of `failed`; `malformed` counts ledger lines it could not parse) plus one `op=tally_key idempotency_key=<key> result=<result>` line per failed key that was looked up. A key is delivered only with at least one delivery row and every row `delivered`. Failed results: `dead` (any row dead), `pending` (rows not yet delivered, already older than 24 h), `no_rows` (the hub holds the message with no delivery rows, e.g. `unrouted`), `not_found` (404: never stored, wrong app or past the 30-day retention), `lookup_error` (timeout, error, `http_*`, or a missing key file).
  - **`unchecked` and `outcome=error unchecked=<n>`:** after 10 consecutive `lookup_error` results the tally stops looking up (the hub is probably down), counts every remaining key failed as `unchecked` (no per-key line) and logs the summary with `outcome=error`. Rerun later (locally `make ops-tally`, on prod the `docker exec` form under "Running it").
  - **Running it:** `make ops-tally` runs the whole tally now against the LOCAL compose stack only (it cannot reach prod). On prod, run the same script in the workflow container: `docker exec -u 1001 u4i-prod-workflow sh -c 'set -a && . /app/container_environment && set +a && /opt/metrics-venv/bin/python /app/notifs_ops_tally.py'`. A key younger than 24 hours is not counted yet, so a fresh test send shows `keys=0` until the next day. For one key (also the post-deploy live check): `docker exec -u 1001 u4i-prod-workflow /opt/metrics-venv/bin/python /app/notifs_ops_tally.py --key <idempotency_key>` prints `op=tally_key ... result=<result> outcome=<lookup outcome>`.
  - **Cross-check:** the operator-only `state=dead` listing on the hub is a cross-check only; a result with 200 rows is truncated and invalid, so redo it by key.
- **Rollback:** revert the change and redeploy the workflow image.

## Web lanes

The web app's two notification senders (`backend/extensions/notifications/notifications.py`) go through the hub with `notifs_hub.send_message`. There is no direct Discord path, no `NOTIFICATION_URL` / `CONTACT_US_URL` config and no web webhook secret.

- **Channels and routes:** `activity` (new-user and unexpected-error pings) routes to `urls4irl_activity`; `contact` routes to `urls4irl_contact`. Both are hub-held runtime destinations: the operator (an app admin on `/admin/webhooks`) fills their webhook URLs; until filled, deliveries park as `pending`.
- **Keys:** activity `activity:<uuid4 hex>` (one per call, generated on the request thread); contact `contact:<entry id>`; undelivered alert `contact-undelivered:<entry id>`.
- **Contact wait and flag:** the contact send uses `?wait=10` with a 15 s client timeout. `ContactFormEntries.delivered` is `True` only for an accepted `202` whose deliveries are non-empty and all `delivered`. `pending` (including parked and still pending at the wait limit), `dead`, unknown states, `unrouted`, duplicates, non-2xx, timeout and a missing key leave it `False`; it is never reconciled later (the hub delivery log is the truth). The user-facing response is always 200 "Sent! Thanks for reaching out.". The form shows a "Sending..." busy state and ignores a second submit while in flight.
- **Undelivered alert:** in production an unconfirmed entry logs one `contact_undelivered entry_id=<id> outcome=<o> delivery_states=<list>` line and sends one `ops` channel message (`ledger=False`, 5 s timeout, no subject, content or username). Its result is only logged, so it cannot loop. The timeouts apply per socket operation: the typical worst request is about 20 s (15 + 5), not a hard total; gunicorn's default worker timeout is 30 s.
- **Dev behaviour:** only the exact `PRODUCTION=true` env enables the client. Elsewhere `send_notification` starts no thread and the contact send returns `False` (entry saved), each logging one `outcome=skip` line. No local, dev or built compose may set `PRODUCTION=true` (test-pinned).
- **Web ledger:** non-skip sends on `activity` and `contact` append their log line to `/app/volume/logs/notifs-web-sends-<YYYY-MM-DD UTC>.log` (shared `app_logs` volume; the write never creates the directory and a failure is one swallowed `op=ledger outcome=error` line). Ops sends keep `notifs-ops-sends.log`.
- **Weekly tally of the web lanes:** the same job (`notifs_ops_tally.py`, Sundays 06:30) also reads every `notifs-web-sends-*.log`, with the same window, classification and 5 s lookups as ops, and writes one `op=tally` summary line per lane: `lane=ops` (unchanged), `lane=activity` and `lane=contact`, plus an `op=tally_key` line per failed key. Lookup lines carry the lane of the key (`lane=activity op=lookup`); `--key` derives the lane from the key prefix (`activity:`, `contact:`, otherwise `ops`). The 10-consecutive-lookup-error stop is shared by all lanes in one run, so a hub outage can leave later lanes `unchecked`. A prelude failure (`skip`, `missing_key`, bad base URL) still emits three `op=tally` lines (`keys=0 outcome=<prelude outcome>`), so a broken key never hides a lane.
  - **`ledger=` on the web lane lines:** `ok`; `missing` (the directory does not exist: check that `app_logs` is mounted at `/app/volume` in both `web` and `workflow`); `unreadable` (listing the directory or reading a daily file raised `OSError`: check the file mode of the web-written daily files, which the workflow user must be able to read). Precedence `missing` > `unreadable` > `ok`; an unreadable file contributes no keys and is still pruned when old.
  - **Prune:** after the lookups the tally deletes whole `notifs-web-sends-<date>.log` files dated before the window start's UTC date (one `lane=web op=tally_prune file=<name> outcome=<ok|error>` line each; a delete failure is logged and swallowed; non-matching names are left alone). It never rewrites a web file, because four gunicorn workers may be appending.
  - **No prune** runs on any prelude outcome or when the directory is missing. A `malformed=` count from the web files is reported on both web lane lines.
  - **Catch-all:** the `main()` catch-all deliberately stays a single `lane=ops op=tally ... outcome=error` line; an unexpected exception can hide the web lanes for that week. Exit stays `0`.
- **Synthetic check:** `flask utils notifs-activity-test` sends `TEST: activity lane cutover` synchronously and exits 0 only when accepted. On prod bare `flask` is not on the PATH and the app crashes without the secrets, so export them and activate the venv first: `docker exec -u 1001 u4i-prod-flask bash -c 'for f in /run/secrets/*; do export "$(basename $f)=$(cat $f)"; done; . /code/venv/bin/activate; flask utils notifs-activity-test; echo "rc=$?"'`. Confirm delivery with `--key activity:<key>` (see "Running it" above). For contact, submit the contact form on the deployed site and read the `lane=contact` line and the destination in the hub delivery log.
- **Rollback:** revert the change and redeploy. The deploy workflows no longer pass or write the old webhook secrets (`NOTIFICATION_URL`, `CONTACT_US_URL`), so a revert needs those secrets and the deploy lines restored.

## Failure meanings

- 401/403 on the exchange: the OIDC identity binding does not match (workflow path, ref, environment) or `id-token: write` is missing.
- 404 on a ping: the manifest was not applied.
- A check "Waiting" forever: wrong period, or the key is not mounted in `workflow` (see the key directory above).
