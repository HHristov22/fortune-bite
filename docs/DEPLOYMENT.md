# Deployment and recovery

## Production

[Production](https://fortune-bite.vercel.app) runs in the `fortune-bite` project with root `./` and the services defined in [vercel.json](../vercel.json). The Neon database in Frankfurt is reserved for Production. Verify the target and backup before migrating.

**The last confirmed production schema is 0030.** Update this record with a date and commit only after verifying a Production migration. Local migrations and CI leave this record unchanged.

### 31 December 2026 · 0029 and 0030

We restored an encrypted 0028 backup in isolated PostgreSQL 18 and verified migrations in both directions before applying 0029 and 0030 to Neon Production. A separate transaction updated the existing catalog. Its ten active fortunes each have verified Lora and Yavor recordings. See [replacing a text](AUDIO.md#replace-a-text) for subsequent edits. The seed JSON loads only into an empty catalog.

[PR #4](https://github.com/HHristov22/fortune-bite/pull/4) triggered deployment of [bb1436f](https://github.com/HHristov22/fortune-bite/commit/bb1436ffb570e49ceaed12d0b4fc374c2565fb3d) from `main`. We verified the public domain, `fra1` region, three schedules, API, mail configuration and 27 JavaScript and CSS assets. No temporary rules or drafts remained after traffic resumed. All 17 data integrity checks passed.

### 29–30 December 2026 · 0024 through 0028

- On 29 December we [applied 0024 and 0025](../PROGRESS.md#29-december-2026--feedback-rollout).
- On 30 December we verified a backup restore and upgraded Neon Production to **0026**. [PR #1](https://github.com/HHristov22/fortune-bite/pull/1) deployed [37073b2](https://github.com/HHristov22/fortune-bite/commit/37073b2e85e2086f3e1cfe44e045d9618a2ccf6b) from `main`. We checked `alembic current`, the `event_deadline_fixed` trigger, domain and schedules. After traffic resumed, `/api/v1/ready` returned 200.
- Later on 30 December we verified a fresh encrypted backup by restoring it, then applied **0027**. [PR #2](https://github.com/HHristov22/fortune-bite/pull/2) deployed [417ebba](https://github.com/HHristov22/fortune-bite/commit/417ebbadece4bc99c1d35da9339d41b0cd3ee3f3) from `main`. Checks covered `fra1`, the public domain, three Vercel schedules, API readiness, six new notification triggers and the existing deadline trigger. All 17 data integrity indicators were clear.
- On 30 December we restored a current encrypted backup and rehearsed the migration before applying **0028**. [PR #3](https://github.com/HHristov22/fortune-bite/pull/3) deployed [7446f54](https://github.com/HHristov22/fortune-bite/commit/7446f5489b7ecda9257d70d074910592bd56d024) from `main`. Existing data matched the backup apart from the schema version. The [midnight email queue](04-DATA.md#midnight-email) started empty. We verified the public domain, `fra1`, three schedules, API readiness, mail configuration and 27 JavaScript and CSS files. No temporary rules or drafts remained after traffic resumed.

### Configuration checks

Keep environment values out of logs. Integration URLs identify a specific database. Variables marked Sensitive are available only at deployment. Check `/api/v1/status` for mail settings. A successful `/api/v1/ready` response does not test mail. Registration and password resets by code need working mail. See [owner actions](MANUAL-ACTIONS.md).

## Schema compatibility

1. From `apps/api` at the approved commit, run `uv run --locked alembic heads`. The [migrations](../apps/api/migrations/versions/) define the target of `upgrade head`.
2. The [operations routes](../apps/api/presentation/routers/operations.py) accept only revisions in `SUPPORTED_REVISIONS`. Before migrating, [CI](../.github/workflows/ci.yml) runs a [test](../apps/api/tests/test_schema.py) for a single Alembic head supported by the API. Any additional supported revisions must exist in Alembic history.
3. Check the actual target database with `uv run --locked alembic current`. For Production, compare with the [last confirmed revision](#production). Resolve discrepancies before changing anything.

Stop the old API and background jobs for the target database before migrating. Verify the backup. Follow the [transition procedure](FEEDBACK.md#production-activation-after-separate-approval) only with approval for that environment. [Migration 0026](../apps/api/migrations/versions/immutable_deadline.py) protects saved deadlines without changing existing dates. Recheck `alembic current` and `/api/v1/ready` after migration. Locally, `scripts/qa.sh restore` compares the restored schema with the current Alembic target and tests deadline protection.

## Before deployment

Use Node 24, Python 3.12 and Vercel CLI 69.8.0. The installed global version 54.9.1 rejects objects with `destination.service`. Stop standalone Vite, since a second process locks the same project directory. With PostgreSQL and Mailpit running, start the following from the root.

```bash
APP_ORIGIN=http://localhost:5391 npx --yes vercel@69.8.0 dev --local --listen 127.0.0.1:5391
```

In another terminal, run `python3 scripts/verify_routes.py http://localhost:5391`. Services preserves the `/api/` prefix. Limit the SPA rewrite to React pages. A catch-all rewrite to `index.html` caused the local CLI to return HTML for JavaScript requests.

## Deploy only through GitHub from main

Vercel tracks `HHristov22/fortune-bite` with `main` as the Production branch. The [Git rule](https://vercel.com/docs/project-configuration/git-configuration#git.deploymentenabled) in the root `vercel.json` disables `**` and enables only `main`. The allow rule wins when both match. This covers branch names containing slashes. Update older branches with this configuration before publishing.

Other branches run CI with temporary PostgreSQL and no automatic Preview. Never deploy from the CLI, Dashboard, deploy hooks or a separate CI step. The Git rule leaves administrators with manual deployment rights. Ship changes to released code through a new approved commit on `main`.

In Deployments, compare the source, branch and SHA with GitHub. Verify `/`, `/login`, `/register`, `/groups`, static assets, JSON from `/api/v1/ready` and `/api/v1/health` and a JSON 404 for an unknown API path. Check Alembic and the catalog separately after migrations. Never run write tests in Production.

On 27 December 2026 we verified the [main protection rule](../infra/main-rules.json). It requires a successful GitHub Actions `verify` check and blocks deletion and force pushes. Test the exact commit on a separate branch before merging. Compare the deployed SHA with `main`. For schema changes, observe the maintenance window below.

After deployment, check the [background job](../.github/workflows/audio.yml), the `audio-tick` report in `maintenance_runs` and the value of `inbox_connections`. Measure schedule delay, Neon active hours and cost per processed text from the actual bill. Headers in `vercel.json` block framing and set a report-only content policy. Check them in a browser, including audio, fonts and Analytics. Keep URLs containing identifiers out of external collectors.

## Maintenance and rollback

While traffic is paused, verify which deployment the public domain and schedules target before reopening. During the 0023 transition, Vercel showed READY while the domain still targeted 0015. After activating the ready build from `main`, we matched both identifiers to the approved commit's deployment. When traffic resumes, run `python3 scripts/verify_routes.py https://fortune-bite.vercel.app`.

### Completed transition from 0015 to 0023

This transition includes [0022](../apps/api/migrations/versions/one_table.py) and [0023](../apps/api/migrations/versions/catalog_proposals.py). The old API created events in a second request. Keep it offline throughout this transition and never run it against 0023.

1. Obtain approval for the exact commit and migrations. Check the direct connection for LISTEN and Alembic, private bucket, object deletion rights and separate `CRON_SECRET` and `AUDIO_TICK_SECRET` keys. Prevent indefinite retention of old audio object versions.
2. Stop the old API and background jobs. Wait for in-flight transactions to finish. Use a fresh backup of the current 0015 database. Never automatically restore backups made before data cleanup. Verify the restore point, encrypted backup and a trial restore of 0015. Compare personal fortune counts and review which legacy author lists will disappear. Check the file backup policy separately. PostgreSQL backups exclude MP3s.
3. From `apps/api` at the approved version, run `uv run alembic upgrade 0023` and `uv run alembic current`. Check the [report](../scripts/data_review.sql), personal text counts and catalog. Compare legacy event IDs with pre-migration IDs. Check `proposals_by_builtin` and `events_one_primary`, the flags on extra events and the [rules for empty tables](04-DATA.md#one-table-per-event).
4. Publish through GitHub from `main`. Verify successful Actions runs, the Vercel commit SHA, `/api/v1/ready` and three cron jobs. Check invitation receipt, approval and denial of access to expired audio using authorized accounts. Run protected cleanup for old MP3s and inspect `retired_objects`. Reopen access only after verification.
5. On failure, keep traffic paused. Reversing 0019 or 0020 requires a backup. Restore 0015 separately from the verified point and release compatible code through `main`, or apply an approved fix. Pending catalog proposals block downgrade from 0023 to 0022. Going from 0022 to 0021 removes the index and column but leaves changed titles and newly created banitsas in place. Use a verified backup for an exact prior state.

### Historical transition from 0013 to 0015

1. Obtain approval for the exact commit and both migrations. Verify the Neon project, branch, schema and recovery point. Stop if this query returns a nonzero count on 0013. Wait for normal expiry cleanup. The migration also checks this condition without deleting codes.

```sql
SELECT count(*) FROM otp_challenges WHERE purpose <> 'reset' OR reset_user_id IS NULL;
```

2. Use a protected migration process from `apps/api` with the direct Neon Production URL. During the scheduled window run `uv run alembic upgrade 0014`. This keeps old columns, adds defaults and permits only password resets. The old API requires exactly 0013 and returns 503 on `/ready` at 0014. Coordinate this window with automatic deployment of the approved commit from `main`.
3. Check the Git SHA, `/ready`, `/status` and GitHub Actions with the new API on 0014. Confirm that all requests and background jobs use the new code. Keep the old version out of traffic after the next step.
4. Only then run `uv run alembic upgrade 0015` and `uv run alembic current`. Verify `/ready`, table counts, the [aggregate report](../scripts/data_review.sql) and personal history access. The new API accepts 0014 and 0015. Running `upgrade head` directly on 0013 would skip the mandatory transition check.
5. If checks fail on 0014, stop writes, run `uv run alembic downgrade 0013` and restore compatible code through `main`. There is no automatic downgrade after 0015. If needed, restore the verified point in a separate branch and reconcile subsequent writes before switching. Prefer a new compatible fix.

### Release checklist

- [ ] Obtain separate approval for the exact commit and domain. Confirm passing checks, quotas, budget, data and backup retention, incident contact and account deletion procedure.
- [ ] Confirm an isolated database and private storage. Verify permissions, region, verified sender and separate keys. Migrate only after checking the target and backup.
- [ ] Build the approved commit with Production settings. Verify protected routes, sign-in, sign-out, MP3 Range, logs and worker failure behavior before opening traffic.
- [ ] Monitor 5xx responses, mail failures, capacity shortages, p95 latency, queue metrics and failed backups. Vercel Cron runs daily maintenance. Run `uv run python -m housekeeping` for a report without deletions.
- [ ] On failure, stop writes, return to the last compatible deployment and preserve new draws. Migration 0001 has no destructive downgrade. Never replace the database with an old backup before reconciling confirmed results.

## Backup and recovery

Locally, `scripts/restore_check.sh` runs `pg_dump -Fc`, restores with `pg_restore` in a fresh temporary database in the container, checks the revision, catalog and uniqueness, then removes only the temporary backup and database. It does not restore MP3s.

For cloud recovery, agree on acceptable data loss and recovery time with the operator. Check the actual Neon recovery window. Keep a separate encrypted backup in a restricted bucket and version audio objects.

During an incident, stop the worker and writes. Preserve a snapshot, then restore the chosen point in time into a separate branch and a separate bucket for the same point. Compare schemas, row counts, unique pairs in `draws` and key availability in `audio_assets`. Invalidate restored sessions and one-time codes, enforce expired deadlines and reapply deletions. Document missing changes, measured recovery time and the decision before switching. Rehearse regularly with test data.
