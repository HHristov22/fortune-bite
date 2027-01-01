# Testing the local pilot

Use only a local test database and Mailpit. `scripts/qa.sh` creates and removes a separate database per run. Its `browser` and `firefox` commands start their own processes on ports 5190 and 8019. Run them sequentially. With `E2E_VOICE=1` the script also starts a dedicated worker. Never point `npm run e2e` or `scripts/outage_check.sh` at the demo. If Firefox fails on macOS, use Docker. After [local setup](DEVELOPMENT.md), run these commands from the repository root.

```bash
python3 scripts/check_kit.py
docker compose exec -T db psql -U fortune_bite -v ON_ERROR_STOP=1 -f /reference/check.sql
scripts/qa.sh restore
scripts/client.sh
(cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy)
scripts/qa.sh -qs
(cd apps/web && npm run check && npm test && npm run build)
python3 scripts/check_bundle.py
python3 scripts/verify_routes.py http://localhost:5189
```

`python3 scripts/check_kit.py` checks nested `AGENTS.md` files in the Git working tree, including new files outside ignore rules. It checks relative Markdown links, heading references in agent guides and fenced blocks. For script tests, run `python3 -B -m unittest discover -s scripts -p 'test_*.py'` from the root.

For focused architecture checks, run `scripts/qa.sh -q tests/test_architecture.py tests/test_adapter_contracts.py tests/test_auth_domain.py tests/test_table_services.py tests/test_event_domain.py`. In `apps/web`, `npm test` also checks dependencies between feature modules. After API changes, run `scripts/client.sh` and inspect the diff in `packages/api-client` and `apps/web/src/api/generated`.

For [full audio coverage](AUDIO.md), install FFmpeg on the test machine. RustFS uses a temporary container on local port 19867.

```bash
REAL_GLASLAB=1 TEST_S3_DOCKER=1 scripts/qa.sh -qs
(cd apps/web && npx playwright install)
E2E_VOICE=1 scripts/qa.sh browser --project=chromium
scripts/qa.sh firefox
```

If local Firefox is blocked, use the [Linux fallback](../apps/web/README.md). Run tests sequentially. After many requests from one IP, allow the mail rate limit to expire. Playwright creates test accounts and messages only in the local environment. Controlled identities in some permission tests exist only in the test process.

For an outage check, run [scripts/outage_check.sh](../scripts/outage_check.sh) from the root. It starts its own PostgreSQL container and uses a temporary audio directory. The [target check](../scripts/outage_check.py) compares the API and Alembic connections with the published local port, database name and server identifier before migration and cleanup. Any mismatch stops the test. After stopping the container, expect 200 from `/api/v1/health` and 503 from `/api/v1/ready`.

## Midnight email

Run `scripts/qa.sh -q tests/test_recaps.py` and `scripts/qa.sh restore`. The [tests](../apps/api/tests/test_recaps.py) cover individual messages in Mailpit, draw order, exclusion of unverified addresses, late joins, departures and retries. They also cover seasonal schedules, catch-up runs, two events at one table and parallel workers. The restore check includes the 0028 queue and pending delivery index.

## Table performance

Use `scripts/qa.sh benchmark` to compare four sequential HTTP reads with a single overview of the same table with 20 fortunes. The first read is reported separately. Across 21 subsequent runs, the scenario reports median latency, p95 and SQL statement count including session validation. These are local TestClient timings. In the browser, measure total load time and time to API headers separately using `Server-Timing`. After an approved deployment, verify the actual region and compare the first load after idle time with subsequent loads.

[Browser tests](../apps/web/tests/resilience.spec.ts) delay the profile response, verify a single overview read, trigger an external change and simulate missing EventSource support. Also check interrupted draw responses and revoked access. `scripts/qa.sh restore` verifies all six triggers from 0027 after restoration.

## Immutable deadlines and concurrency

1. Create a table and open **Manage**. Check the inclusive last day and the absence of an editable date before and after the first fortune. Changing the voice of an empty banitsa must omit `ends_on`.
2. On a legacy draft with no date, save a deadline from two tabs. Only one write should succeed. A subsequent date change with the current version must return 409. Closing early must preserve `ends_at`.
3. Open the approval mode selector. Change the mode in another tab. After refresh, the first tab must show the new mode and require acknowledgment before the next write.

## Acceptance scenario

1. Register Maria, Hristo and Yana from the [pilot](../reference/pilot.json) in separate contexts with first, middle and last names, gender, email, avatar and password. Use the handles actually assigned by the server.
2. Maria selects **Set the table**, enters the Hristovi family name, sets a future deadline and enables free contributions. For the audio run she chooses Yavor. For other runs she chooses text only. After saving, expect one `POST /groups`, a single matching heading and visible **Add fortunes** and **Invite guests** buttons. There should be no second event form or automatically opened dialog.
3. Hristo joins with the table code and invites Yana by her exact @handle. Yana accepts. Hristo and Maria each write one text. Confirm Yana can also contribute. Maria adds two catalog texts in one action. The first accepted fortune has already opened the banitsa.
4. Each participant draws once. Check three different texts, authorship, reload, personal history and sign-in from another context. For audio, verify playback and replay. Before midnight, participants see only the number of pieces others have drawn.
5. Hristo draws again. Verify an empty plate, a count of two for Hristo and one each for the others, with no private texts visible to the group. After signing in again, Hristo should see both results in history.
6. Maria adds a new handwritten fortune and one more from the catalog. Expect two available pieces out of six after audio preparation. Retrying the same `request_id` must preserve the previous result. Only the recipient can play audio by `draw_id` through the personal route.

Import the catalog twice into a fresh database and confirm exactly ten active texts. Full [catalog preparation](AUDIO.md) covers 20 recordings for Lora and Yavor. Use `--limit 1 --voice lora --voice yavor` to check a single text.

## Historical measurements from 23 December 2026

- 30 pytest tests passed with the real model and local S3, including 11 name subtests. Four separate contract tests used a synthetic signal, and two Vitest tests passed. All six voices were checked in small and full variants. A code from an older attempt could not replace a newer version.
- Six Playwright scenarios passed with audio in Chromium and WebKit on Mac and Firefox on Linux with PulseAudio. Screenshots covered 360, 390, 768, 1024 and 1440 px, with checks for overflow, keyboard use and reduced motion. Checks were repeated after the 200% zoom fix.
- Two HTTP tests each launched 100 concurrent requests with separate SQLAlchemy sessions and a pool of up to 24 physical connections. One group hosted two celebrations. PostgreSQL `count` and `count distinct` checks ran before deleting test rows. One account produced 1 × 201 and 99 × 200 with one row and a p95 of 308.6 ms. For 100 accounts, 100 × 201 produced 100 rows with distinct recipients and fortunes and a p95 of 470.7 ms. These are local results from one run.
- Stopping a separate PostgreSQL container yielded 200 for health and 503 for readiness. Restoring to a fresh database confirmed migration 0001, 210 active fortunes and uniqueness.
- Vercel CLI 69.8.0 with `--local` recognized FastAPI and Vite. Responses included JS assets, HTML for internal pages, JSON 404 for an unknown API route, 401 for `/me` without an account and 202 for a code request through Mailpit. For any Preview check, follow the [deployment procedure](DEPLOYMENT.md).

## Dialogs, avatars and winter scene

Check registration with no avatar selected, 20 distinct radio buttons and persistence after an avatar change and reload. Test Escape, back navigation and focus. In a group, verify first and last names with no middle name.

`tests/snow.spec.ts` sends synthetic tilt events and checks direction reversal, permission, disabling, mouse input and reduced motion. On a physical phone, test over HTTPS with sensor access allowed and denied in both orientations. `tests/pilot.spec.ts` captures the scroll tied with a ribbon and after opening. Use `E2E_VOICE=1` for actual playback on the scroll.

## M7–M10

Tests require an empty temporary database and Mailpit. CI uses tmpfs. Never point pytest, Playwright or a trial restore at Production. Coverage includes both contribution modes, permission changes across two sessions, permanent table deletion, access to counts, personal history after event deletion, retries after storage failures and cron protection. Compare active draws with personal history using `scripts/restore_check.sh`.

## Migration checks

From `apps/api`, run `uv run --locked pytest -q tests/test_schema.py` for [API and migration compatibility](DEPLOYMENT.md#schema-compatibility). The test reads revisions without connecting to a database. From the root, `scripts/qa.sh -q` migrates a temporary database to `head`. Use `scripts/qa.sh restore` to verify deadline protection after restoration.

`tests/test_data.py` covers migrations from older schemas with sessions, verified addresses, a recovery code and fortunes from deleted events. Check that active fortune references survive, deleting an event creates archived texts and the final unused title disappears.

## One table, one banitsa · 0022

- In a temporary 0021 database, create tables with zero, one and several events. Include an archived table and one with history only in `archived_occasions`. After migration, verify [primary banitsa selection](04-DATA.md#one-table-per-event), old UUIDs and personal texts. A unique index must reject a second primary banitsa at the same table.
- Send only a name to `POST /groups`. Verify `event_id`, matching title, version 1, `collecting` status, a deadline seven calendar days ahead in Sofia, audio and `review` mode. Also test `all` and `text_only`. An invalid date must leave no table, membership, code or banitsa behind.
- The legacy new-banitsa URL must redirect to the table without writing. OpenAPI should list only GET for `/groups/{g}/events`. Renaming a table must preserve titles on closed and extra events. Verify that table edits reject `default_voice_id`.

## Adding fortunes and deleting tables

- In `tests/table-fortunes.spec.ts`, expect exactly one `POST /groups` without `fortunes` on creation. Check that the creation form omits the fortune editor and catalog picker. Including `fortunes`, even an empty list, must return 422 with no partial writes.
- After saving, verify a shared name, version 1 and zero pieces. The first accepted fortune should open the banitsa automatically. Select several catalog texts and add a custom text. Check author names after reloading. With audio enabled, draw only ready pieces. There should be no fortune quantity field anywhere.
- In review mode, propose a specific built-in text as a guest. Check authorship, no piece before approval and availability afterward. Verify the centered result dialog, Escape to close and no history deletion button. In `/manage` guests should see only their own texts. Guests can generate a code but cannot list or revoke codes, change settings or close the banitsa.
- Check the 200-text cap, duplicate rejection and rejection of text without letters or digits when audio is enabled. Confirm a single text field. For a Bulgarian phrase meaning “12 occasions,” keep the digits visible on the slip while the worker spells out twelve in Bulgarian for synthesis.
- Test denial for guests and unrelated accounts, cancellation without changes and permanent owner deletion with 204. Check the list of legacy archived tables and the absence of archive and restore actions. After deletion, verify personal texts, denied audio access, keys in `retired_objects` and no active invitations, codes or jobs for that table.

## Interrupted requests and permission changes

Run from the root with a temporary database and Mailpit.

```sh
scripts/qa.sh -q tests/test_http_contract.py tests/test_events.py tests/test_groups.py tests/test_feedback.py
E2E_VOICE=0 scripts/qa.sh browser tests/resilience.spec.ts tests/table-fortunes.spec.ts --project=chromium
```

The [HTTP contract tests](../apps/api/tests/test_http_contract.py) create a temporary PostgreSQL session and run the app with its actual authorization and CSRF dependencies. They use local files and observe calls in place of cloud queue processing. Verify 409 with the current version, 422 without input values, transaction rollback, repair of missing audio and closure when the deletion queue fails.

[Playwright scenarios](../apps/web/tests/resilience.spec.ts) interrupt responses after real writes. After losing two draw responses, check matching identifiers, one personal history entry and exactly one dialog opening. A delayed response after a second draw must leave the first fortune closed. A temporarily unavailable banitsa must retain the draft. After access is revoked, even a subsequent network failure must keep the content hidden. Use two distinct test accounts to change the mode between opening and submitting the form.

## Checks since schema 0013

Test late joins after opening, departure, rejoining and draw access with a pending proposal. Check migration of legacy draws and a removed member's personal history. Run the [trial restore](../scripts/restore_check.sh) only in a test environment. The [aggregate SQL report](../scripts/data_review.sql) is a separate read-only check. See [interpreting the results](DATA-REVIEW.md).

Test Sofia midnight across daylight saving changes, blocking writes and draws for everyone, text access without audio and access revocation after leaving. Compare names and signatures in the archive and email. Early closure must hide recipients until the deadline.

## Account recovery

Check that a code sent to an unverified address omits the name and avatar. A successful reset must verify the address, revoke old sessions and reject code reuse. For a legacy account without email, test concurrent use of the recovery key. After seven days of inactivity, test sign-in by username, @handle and email before and after verification. All three forms should share one rate limit and send no email. Check recovery after entering an email and after entering a username. In `tests/snow.spec.ts`, verify tilt without a button, sensor denial and reduced motion.

From the root, run `scripts/qa.sh -q tests/test_mail_delivery.py tests/test_auth.py` with a temporary database and Mailpit. Test doubles handle Gmail and Resend network connections. Checks cover email registration codes, password sign-in without mail, verification and reset codes, TLS, environment separation, SMTP refusal and code invalidation. Live delivery requires a [separate check](MANUAL-ACTIONS.md).

Use only sample codes in the [email preview](email/preview.html). Check HTML and plain text versions, first name, updated avatar, rendering with images disabled and a long name at 320 px. Verify the three inline images in Mailpit. From `apps/web` with an isolated test API running, use `npx playwright test tests/auth.spec.ts --project=chromium --project=webkit`.

## Tables, departure and counts

In `tests/inbox.spec.ts`, check the protected SSE stream, notification, vibration request and roles. Verify actual vibration on a phone separately. `tests/writers.spec.ts` covers proposals, approval and free contributions. In `tests/test_groups.py`, check concurrent acceptance and code entry, 24-hour expiry, the limit of 15 actions per 60 seconds, code reuse and revocation. `tests/test_audio.py` checks expiry without cron, manual closure, temporary failure and partial deletion. Check all three protected jobs.

For legacy compatibility in `tests/test_events.py`, set up two tables with the same name, a shared member and one extra legacy event. Serve them in reverse creation order and compare the card, list and count. Verify 404 for another table's `event_id`. Check zero counts for everyone at a new table, after joining and after removing the last undrawn fortune in an otherwise empty banitsa. Preserve actual counts after drawing the final fortune.

In `tests/writers.spec.ts`, check proposals immediately after joining and after a mode change. Verify the position of **Close** at all five widths. In `tests/pilot.spec.ts` and `tests/auth.spec.ts`, check the illustrated cards and red delete button.
