# FortuneBite · 23 December 2026

This log records decisions as they happened. Later entries supersede earlier plans and pilot rules.

## M1 · Verified locally

PostgreSQL 17 and Mailpit ran in Docker. The initial migration included dependent tables for the entire pilot. Two Alembic upgrades to head, `current` (0001) and `reference/check.sql` passed. Authentication and username tests passed again (12 tests, 11 subtests), including Mailpit OTPs, concurrency, rate limits, CSRF, revocation, login and a simulated database outage. Vitest, build and Chromium Playwright passed registration, logout, login and five viewport widths. We used port 5189 because 5173 was busy. Push required approval. Preview, Neon, Resend and Production remained unverified.

## M2 · Verified locally

Implemented groups, settings, roles, limited codes, incoming invitations and access revocation. Both PostgreSQL group tests passed again, including a race between accepting an invitation and using a code. Chromium with three sessions, Vitest and build passed. Cloud dependencies were unchanged.

## M3 · Verified locally

Running `uv run python -m catalog` twice left 210 active texts. All eight group and event tests passed on PostgreSQL, covering concurrent fills, duplicates, clock changes, authorship and blocking draws when audio was missing. The last check used M5 work in progress.

## M4 · Verified locally

The first load run stalled while releasing SQL sessions. We moved transaction completion off the busy threads. Against real Uvicorn, `uv run pytest -qs tests/test_draws.py` started two batches of 100 HTTP requests behind a barrier, with one Session per request and up to 24 connections. PostgreSQL counts for rows, distinct profiles and distinct fortunes were (1,1,1) with one 201 and 99 responses of 200, then (100,100,100) with 100 responses of 201. Repeat p95 was 316.7 and 429.0 ms. No unexpected responses. Chromium verified history and reload for three participants. Vitest and build passed.

## M5 · Verified locally

Ran six syntheses each with Docker bgmtts3 `SMALL=1` and `0`, FFmpeg and private MP3 storage. `REAL_TTS=1 TEST_S3_DOCKER=1 uv run pytest tests/test_audio*.py` passed seven checks covering RustFS, expiry, retries and recovery. Four synthetic signal contract tests passed separately. Ready audio played with the synthesis container stopped. Chromium and WebKit passed the voice pilot. Firefox startup on macOS, WebKit keyboard handling and Vercel SPA routing for static files carried over to M6.

## M6 · Local checks complete, cloud checks pending

- Chromium and WebKit on macOS and Firefox in Docker with PulseAudio passed six Playwright audio scenarios in total, including signing in again in another context. Native Firefox would not start on this Mac. WebKit keyboard and 200% zoom fixes passed on rerun.
- `REAL_TTS=1 TEST_S3_DOCKER=1 uv run pytest -qs` passed 30 tests and 11 subtests with a Starlette warning about httpx. Four TTS contract checks and two Vitest tests passed separately. The final parallel batches of 100 requests reproduced the database results at p95 of 308.6 and 470.7 ms. The queue drained to zero.
- `uv run ruff check .`, `uv run ruff format --check .`, `npm run check`, `npm run build`, `scripts/client.sh`, `scripts/check_bundle.py` and `scripts/check_kit.py` passed. `scripts/restore_check.sh` restored a temporary database. `scripts/outage_check.sh` verified 200/503 with PostgreSQL stopped.
- Fixed global Vercel CLI incompatibility and HTML responses for JS. `npx vercel@69.8.0 dev --local` and `scripts/verify_routes.py` verified Vercel Services locally. Added CI and the [deployment procedure](docs/DEPLOYMENT.md).
- [Known issues](docs/KNOWN-ISSUES.md) covered physical phones, hosted GitHub Actions, cloud services and Neon wake time. The Linux Firefox suite had no outstanding failures.
- The plan, pending owner approval, was to push the tested commits to `pilot` without changing GitHub `main`, then configure an isolated Preview database, migration, verified sender, private storage and protected Preview. Production required separate approval. No purchases or real email.

## Christmas theme

Added SVG decorations, a Christmas cookie and snowfall with reduced motion support. Verified five widths, build, Prettier, two Vitest tests and two text-only Chromium scenarios.

## Bulgarian logo

Used the supplied banitsa with a fortune on the home screen and in navigation. Kept the decorations and draw animation. Build and both Chromium scenarios passed.

## 24 December 2026 · Password login and 168 hours of inactivity

Applied 0002. Users signed in with email or @username and password. Legacy accounts set their first password after one email verification. Devices had separate sessions. Reauthentication codes depended on account activity, and background GETs did not renew sessions. Verified 167 and 168 hours, a 45-day active session, repeat login, migration, recovery and database outage. Passed 32 pytest tests with real audio and local S3, two Vitest tests and four Chromium/WebKit scenarios. Firefox was not rerun. Cloud work awaited approval.

The sole password rule was an eight-character minimum. Seven auth tests, Chromium registration and login, and build passed. Adding password visibility toggles to login and registration passed build and six Chromium/WebKit checks.

## 24 December 2026 · M2–M6 · Menu, banitsa and repeat draws

Local migration 0003 preserved previous results. Each draw gained separate UUIDs for retries and personal history. Depending on mode, admins and owners could add custom or catalog fortunes to scheduled or open events up to 200 entries. New audio ran separately. Guests could draw until supplies ran out, with no reservations. Groups showed only handles and counts within retained history. The right menu, group cards, management, history and banitsa worked on mobile. One local demo account had admin and guest roles in different groups. Credentials stayed outside Git.

`REAL_TTS=1 TEST_S3_DOCKER=1 uv run pytest` passed 38 tests and 11 subtests. PostgreSQL recorded one row for 100 retries and 100 unique fortunes for 100 profiles. Ruff, `scripts/client.sh`, `scripts/restore_check.sh`, `scripts/check_kit.py`, Prettier, build and two Vitest tests passed. Four Playwright scenarios passed in Chromium, WebKit, Docker Firefox and Chromium with real synthesis. Tested 360, 390, 768, 1024 and 1440 px. Fixed a WebKit animation timeout and count refresh on transition to `ready`. No remaining local failures, deployment or purchases. Push and isolated Preview with 0003 still required approval. See [deployment](docs/DEPLOYMENT.md) and [known issues](docs/KNOWN-ISSUES.md).

## 24 December 2026 · Christmas scene, profiles and scroll

Applied 0004 and updated the OpenAPI client. Login and registration opened over the home screen. Registration required one of 20 SVG portraits, changeable in the profile. The demo accounts used Kevin and Santa. Groups showed avatar, first and last names, handle and slice count. Labels became Occasions, Head Baker, Host and Lucky Guest. After a confirmed draw, a ribbon untied and the scroll opened with audio if available. Other ideas remained in [UI copy](docs/UI-COPY.md).

Passed 40 pytest tests with real synthesis and S3-compatible storage, 11 subtests, two Vitest tests and six Playwright scenarios each in voice-enabled Chromium, Docker Firefox and WebKit. WebKit passed on rerun after a label change during the first run. Verified build, formatting, Ruff, bundle, restore and seven screens at the five widths above. Simulated tilt worked. Physical devices over HTTPS and copy review remained pending. No push or cloud deployment. Preview required approval and 0004.

## 24 December 2026 · Christmas PNG avatars

Replaced SVGs with 20 PNGs from `FortuneBite-Christmas-Avatars.zip` in original order, preserving saved numbers. Demo avatar 11 became the penguin. Only character names changed. All 20 source and built files matched the archive byte for byte. Checked mobile and desktop. Build, secret scan, formatting, two Vitest tests and 12 Chromium/WebKit checks passed. Cloud checks awaited push approval.

## 25 December 2026 · M5 · Full model

Local API, TTS and worker used `SMALL=0`. Migration 0005 added Mila, Boris and Alex. Prepared three MP3 samples and 61 recordings for 13 events, preserving all 106 draws. After the pilot, 67 active recordings were `ready` at revision `full`. Older objects became `obsolete`. Verified history and three protected samples. Passed 41 pytest tests with real TTS and local S3, 11 subtests, four TTS contract tests, Ruff, `restore_check` and the `E2E_VOICE=1` Chromium pilot. No voice training, push or cloud deployment. Future characters still needed a recording source and technology.

## 26 December 2026 · M5/M6 · GlasLab FastAPI

Removed the old service and applied 0006. The local worker used standalone GlasLab at `127.0.0.1:8765`. Verified six samples, 67 regenerated fortunes and 12 new recordings across two browser pilots. All 110 pre-migration `draws` matched the backup. Public GlasLab returned an MP3 for a separate test phrase. Personal texts stayed local.

Passed `scripts/client.sh`, `scripts/restore_check.sh`, `check_kit`, `check_bundle`, `docker compose --profile voice config`, Ruff, `REAL_GLASLAB=1 TEST_S3_DOCKER=1 uv run pytest` (47 tests, 11 subtests), `npm run check`, `npm test` (2), `npm run build` and `E2E_VOICE=1 npx playwright test --project chromium` (6). The Starlette TestClient warning remained. Preview required push approval, `GLASLAB_URL` and separate worker storage. No cloud deployment.

## 26 December 2026 · Public GlasLab

Worker, Compose and `.env` switched to public GlasLab on Cloud Run without a local fallback. Updated six samples and kept ready recordings. Service health, Compose, Ruff, `check_kit`, 12 `REAL_GLASLAB=1` tests and the `E2E_VOICE=1` Chromium pilot passed. Saved six new pilot recordings. Preview awaited push approval.

## 26 December 2026 · Architecture review and registration

Applied the new username rule only to new registrations. The existing demo profile and revision 0006 stayed intact. Ruff, pytest with `REAL_GLASLAB=1 TEST_S3_DOCKER=1` (48 tests, 19 subtests), Prettier, two Vitest tests, build, three Chromium auth tests and `scripts/check_kit.py` passed with the existing TestClient warning. The [architecture review](docs/ARCHITECTURE-REVIEW.md) proposals for history, counts and cleanup remained open. Next steps were to count visible events only and decide retention before changing deletion. No push.

## 26 December 2026 · M7

Simplified groups and events. Migration 0007 separated writing permission from draw access per event. Contributions determined count and origin, capped at 200. Ready and pending slices appeared separately. Twelve event tests, six group tests and Chromium with two registrations and permission changes ran on temporary in-memory PostgreSQL. Removed the old database and persistent volume at the owner's request.

## 26 December 2026 · M8

Migrations 0008 and 0009 added password recovery, global logout, account erasure, transfer and archiving. Recipients gained independent draw records, deletion without returning slices, event filters and pagination. Only new draws in empty Production were supported. No demo data transfer. Passed 53 pytest tests, 19 subtests, Ruff, tsc, build, two Vitest tests and four Chromium account scenarios. Three external checks skipped. Real mail awaited Resend.

## 26 December 2026 · M9

Applied 0010 in Neon too. Used effective text for identical readings, added refreshable GlasLab voices and MP3 validation, and kept unavailable voice choices until explicitly replaced. Repeat runs hit a test rate limit. Clearing only test limits yielded 57 passes and 19 subtests including real GlasLab and S3. Ruff, Prettier and two Vitest tests passed. Automated maintenance, deployment and Production checks were next.

## 26 December 2026 · M10 · Production with a test sender

- Deployed [FortuneBite](https://fortune-bite.vercel.app) to Vercel Services with Frankfurt Neon 0011, 210 fortunes, a private bucket and six public GlasLab samples. No Preview or demo profile import.
- Vercel processed bounded batches after writes. Clients requested more work while the preparation screen was open. Added daily Vercel Cron. Two manual runs logged no errors in Neon. Verified routes, assets, unauthenticated access, maintenance authorization, health, status and ready.
- On tmpfs, 60 tests and 19 subtests passed including concurrent draws, real GlasLab and S3. Ruff, TypeScript, Prettier, two Vitest tests, build, client verification and restore with 24 draws passed. Chromium with six syntheses and WebKit passed nine tests each.
- GitHub integration returned `401 Bad credentials`. The public repository awaited renewed Vercel access and first push approval. `RESEND_API_KEY` was protected. General delivery required a verified custom domain. [Manual actions](docs/MANUAL-ACTIONS.md) included testing the allowed address and a live voice event.
- Fixed delayed permissions by applying confirmed changes immediately. Used an HTTP proxy with separate connections for Docker interruptions. Linux Firefox passed 9/9 for 27 browser checks overall. Removed temporary PostgreSQL and stopped test processes. Kept the private pre-GlasLab backup outside Git. No local database stayed active.

## 26 December 2026 · After M10 · Production 0012

- Active members could draw without a second roster. Writer selection remained. Removed members kept personal texts. Protected closed author accounts, archived groups and transitions from silent custom text to GlasLab. See the [data review](docs/DATA-REVIEW.md).
- `scripts/client.sh`, Ruff, pytest (65 tests, 19 subtests), `npm run check`, `npm test` (2), `npm run build`, `scripts/check_bundle.py` and ten Playwright tests per browser (Chromium, WebKit and Linux Firefox) passed. `scripts/restore_check.sh` confirmed 0012, 210 texts and 15 draws. Corrected an invalid test avatar, reran npm from `apps/web` and removed the temporary database.
- Neon held no groups, events or draw rosters. Ran `alembic upgrade head` and promoted via CLI to [Production](https://fortune-bite.vercel.app). `scripts/verify_routes.py`, ready and status passed. All 13 `scripts/data_review.sql` indicators were zero. Live code delivery and registration remained untested.
- Resolved GitHub 401. Vercel API showed `HHristov22/fortune-bite` and `main`. First public push awaited approval, followed by Actions and Git deployment checks. No separate Preview. [Next steps](docs/MANUAL-ACTIONS.md) included owner testing with the existing Resend key and allowed address, then domain verification.

## 26 December 2026 · Gmail pilot

- `fortunebite.qzz.io` returned NXDOMAIN, which did not confirm availability. DigitalPlat prohibited automated registrations. No DNS changes or purchases.
- Deployed a choice of certificate-verified Gmail SMTP, Resend or local Mailpit with existing settings preserved and no cross-provider retries. No migration. Production `/api/v1/status` showed `mail=test`. `/api/v1/ready` and `scripts/verify_routes.py` passed.
- `smtp.gmail.com:465` returned 250 for EHLO over TLS 1.3. Authentication and delivery were pending. The plan required a dedicated account and app password through a secure channel, login without sending, protected `GMAIL_USER` and `GMAIL_APP_PASSWORD`, `MAIL_BACKEND=gmail`, redeployment and owner registration.
- Ruff, `scripts/client.sh` (contract unchanged), `scripts/check_bundle.py`, `scripts/check_kit.py` and pytest (72 tests, 19 subtests) passed. Three optional GlasLab/S3 integrations skipped. Removed temporary PostgreSQL. No push.

## 26 December 2026 · Gmail enabled in Production

SMTP authentication over TLS returned 235. Protected both credentials in Vercel and selected Gmail without changing DNS, database or site address. Checked status and ready before activation. Afterwards, `database=true`, `mail=configured` and all nine route checks passed. No email sent. The owner would register and enter the code only in the app. See [manual actions](docs/MANUAL-ACTIONS.md).

## 26 December 2026 · Code delivery and email design

The owner confirmed Gmail delivery and successful Production registration. Tested the [interactive mockup](docs/email/preview.html) for registration, login and password reset with sample codes at six widths in Chromium and WebKit on mobile and desktop layouts. Outgoing mail stayed unchanged pending design selection and real client checks.

## 26 December 2026 · Personalized emails in Production

Deployed all three messages with embedded avatars, first names and plain text codes. Registration used form data and subsequent mail used the current profile. No database or public API changes.

Ruff, `scripts/client.sh`, 77 pytest tests with 19 subtests, two Vitest tests, formatting, bundle size, build and eight Chromium/WebKit scenarios passed. Mailpit verified three images and the current reset avatar. A long-name fix passed 72 layout checks at 320–1440 px. Removed the test database. Vercel confirmed resources, database and mail. All nine route checks passed. No real test email. Real client review and first GitHub push awaited approval. Vercel tracked `main`, though this CLI deployment lacked Git metadata.

## 26 December 2026 · First GitHub deployment

After owner approval for initial and subsequent non-force pushes, checked history and pushed 27 commits through `3a37d76` to `main`. Vercel API confirmed GitHub, branch and SHA for the live domain. Nine route checks, database access and mail configuration passed.

Enabled Vercel Web Analytics at project level. A separate local `@vercel/analytics/react` 2.0.1 prototype passed build, 17 Vitest tests and intercepted Chromium/WebKit request checks. It allowed known pages, generalized group/event paths and stripped queries and fragments. Activation and UI terminology awaited a decision.

[GitHub Actions](https://github.com/HHristov22/fortune-bite/actions/runs/51946829320) passed 74 Python tests, two Vitest tests and 30 Playwright scenarios for `3a37d76`. Three optional integrations ran locally only. Node 20 actions needed updating.

## 26 December 2026 · Tables, banitsas and Web Analytics

Updated signed-in screens, roles, invitations, named voices, API messages and help. `DELETE /api/v1/groups/{g}/membership` checked the current user's rights, revoked access, writing and invitations, and retained history. Synchronized OpenAPI and both TypeScript clients without schema changes.

Passed 80 pytest tests and 19 subtests, 18 Vitest tests, 20 Chromium/WebKit scenarios and a real GlasLab synth/play/replay scenario. Reviewed 360, 390, 768, 1024 and 1440 px. Ruff, formatting, build, kit and client checks passed. Used a temporary test database. Restricted analytics to the primary Production address and intercepted requests locally in both browsers without sending test visits. GitHub rollout, public routes and first real traffic still needed confirmation.

## 26 December 2026 · 0013 · Handle login, tables and archive

- Registration required three names, avatar and password and showed the assigned handle. Login still used handle and password after 168 idle hours. New users could opt for a single-use recovery key. Older accounts retained email recovery.
- Only creators managed tables. Hosts and companions could invite by username or code. One banitsa form covered writers and the inclusive last day. Writes stopped at the following midnight in `Europe/Sofia`. Active members had up to 90 days of archive access for served banitsas without recipient details. Unpublished texts stayed protected and personal history remained separate.
- Temporary PostgreSQL and Mailpit verified Alembic, catalog and migration with legacy memberships and personal fortunes. Fixed a SQL date shift. Passed 84 pytest tests and 19 subtests with `REAL_GLASLAB=1 TEST_S3_DOCKER=1`. Restore verified 210 texts and 24 draws. Starlette warned about future httpx removal.
- Ruff, `scripts/client.sh`, Prettier, 18 Vitest tests, build, `check_bundle` and `check_kit` passed, as did 20 Chromium/WebKit scenarios, ten Linux Firefox scenarios and real audio including archive playback. Fixed lost registration messages, outdated role checks and a QR loading layout shift. Reviewed all five widths.
- Read-only Production inspection found one linked Neon database (`neondb`, 0012), no active accounts without passwords, admins or events. No real email. GitHub verification, restore proof, exact release approval and coordinated Neon migration with `main` were required. Preview lacked an isolated database.

## 26 December 2026 · Production 0013

- Approved [78fda35](https://github.com/HHristov22/fortune-bite/commit/78fda3536044c649390b28c7e9a1a9ad2543e842) reached `main` and [Production](https://fortune-bite.vercel.app). Confirmed Git source and live SHA. [Preflight](https://github.com/HHristov22/fortune-bite/actions/runs/52002917058) and [main rerun](https://github.com/HHristov22/fortune-bite/actions/runs/52004065779) passed.
- Encrypted a `pg_dump` of `neondb.public` under `private` outside Git with the key in macOS Keychain. Restored to isolated in-memory PostgreSQL 18.7, compared 22 tables, rehearsed migration and removed the container. External audio was excluded.
- Upgraded the verified Neon branch from 0012 to 0013. All 22 row counts matched and 13 aggregate checks passed. Verified routes, JS, CSS, Analytics, health, ready and status. Chromium at 390 px showed login and registration without email or code and 20 avatars. Profile, tables, history and archive returned 401 without a session. No live test accounts or draws.
- No blockers. Preview isolation and Node 20 action updates remained outstanding. Kept rollout notes local to preserve the approved release.

## 26 December 2026 · Username or email login and main-only releases

Unified password login with username, @username or verified email and a shared attempt limit. Registration still omitted email. Fixed an extra recovery choice when an email was already filled in. Added a vacant chair SVG and automatic tilt without a button. Simulated permission grants and refusals passed. Physical phone testing remained open.

Reviewed [22 tables](docs/TABLE-REVIEW.md) and 14 read-only Neon 0013 indicators without anomalies or data changes. Passed 86 pytest tests and 19 subtests, 18 Vitest tests, 39 Playwright scenarios across Chromium, WebKit and Docker Firefox at 360–1440 px, separate Chromium/WebKit email logins, Ruff, Prettier, build, client contract, `check_bundle`, `check_kit` and `restore_check`.

The `vercel.json` rule passed official schema validation and eight branch names. Branches containing the rule disabled automatic Preview. Privileged manual actions remained outside Git controls. The verified release was `78fda35` pending exact commit approval, publication via `main`, Actions, SHA and route checks.

### Decision on 190a88c

The owner kept this version local. No push, migration or deployment. GitHub and Production stayed on `78fda35`. Vercel CLI 69.8.0 with `--local` passed nine `scripts/verify_routes.py` checks. Removed the test database. A new approval was required to publish.

## Local data simplification

- Retained all 22 tables from the review. Schema 0014 prepared the transition and 0015 dropped six columns. Updated API, generated client, UI and docs.
- Each session renewed independently for 168 hours by PostgreSQL time, eliminating a second write to `users`. Owner-only access followed the host. Removed obsolete login/registration code types and emails. Limited audit logging to access and removals.
- Expired drafts became read-only with a warning. Added indicator 15 and `uv run python -m housekeeping --measure-drafts`. No automatic deletion or retention deadline. Production volume was unmeasured.
- Tested 0013 → 0014 → 0013, clean install, 0015 and repeated upgrade to head. Legacy migration and `scripts/restore_check.sh` passed with 210 catalog rows and 15 draws.
- Isolated run identifiers after six API tests hit the shared IP limit on rerun. Passed 87 tests on 0014 and 88 with 19 subtests on 0015 using `REAL_GLASLAB=1 TEST_S3_DOCKER=1 uv run pytest -q -rs`. The Starlette warning persisted.
- Passed 18 Vitest tests, Ruff, Prettier, build, `scripts/client.sh`, `check_bundle`, `check_kit`, 26 Chromium/WebKit scenarios at five widths and separate expired draft checks.
- Linux Firefox intermittently dropped navigation and invite requests via the dev server. Removing the extra proxy yielded four successful repeats but another QR failure. All 13 passed with Vite preview serving the built client in Docker. Root cause remained unconfirmed.
- Removed the test database. No push or Neon/Vercel changes. Production stayed on `78fda35` and 0013 pending [approval](docs/DEPLOYMENT.md) of the exact commit and both migrations.

## 26 December 2026 · Production 57c2786 and Neon 0015

- With explicit approval and an encrypted backup check, deleted five expired, used or revoked login/registration codes in one transaction. Preserved recovery code IDs.
- Ran `alembic upgrade 0014` and pushed normally to `main`. Vercel deployed [57c2786](https://github.com/HHristov22/fortune-bite/commit/57c278665e01174019ce70522947f590d7180366) from GitHub to all three project addresses.
- After [Actions](https://github.com/HHristov22/fortune-bite/actions/runs/52008420615), 0014 checks and a second encrypted backup, ran `alembic upgrade 0015` and `alembic current`. Checked decryption and `pg_restore` readability for both archives without restoring live data in tests. Archives stayed outside Git, keys in Keychain.
- Both Neon connections showed 0015 with 22 tables and 210 active catalog fortunes. All 15 `scripts/data_review.sql` indicators were zero. Compared row counts and checked the first history page query through aggregates.
- `scripts/verify_routes.py`, `/api/v1/status` and Chromium passed on both revisions including public forms and anonymous access denial. No third-party logins, test registrations or mail in Production.
- CI passed 85 API tests with 19 subtests, 18 Vitest tests and 39 Playwright scenarios. Skipped two live GlasLab checks and one Docker S3 test. GitHub warned about Node 20 actions running on 24. No release blocker. Daily maintenance was next. See [rollback after 0015](docs/DEPLOYMENT.md).

## 27 December 2026 · Local 0016–0019 release candidate

- 0016 required email and gender for new accounts. Address verification for recovery was separate. Older users completed missing fields after login. Membership and gender determined role labels.
- 0017 added 24-hour invites and PostgreSQL/SSE notifications. New codes admitted unlimited guests. Code creation and invitations shared 15 attempts per person per 60 seconds.
- 0018 replaced writer lists with proposals. Creators removed guests, selected modes and moderated. Active members had management, invitations and draws without another roster.
- 0019 linked history to slices, retained text through cleanup, removed duplicated handles and used SHA-256 for duplicates. Audio access ended on closure. Deletion required per-object confirmation and retries. Updated icon, profile, statistics, invitations and history. See [23 tables](docs/TABLE-REVIEW.md) and [transition from 0015](docs/DEPLOYMENT.md).
- Temporary PostgreSQL 17 and Mailpit restore verified 210 active fortunes, 70 draws and 16 zero `scripts/data_review.sql` indicators. Daily maintenance passed. `REAL_GLASLAB=1 TEST_S3_DOCKER=1 uv run pytest -q -rs` passed 98 tests and 19 subtests including both 100-request races, GlasLab and temporary RustFS, with one TestClient warning. Ruff, `scripts/client.sh`, `scripts/check_kit.py`, `scripts/check_bundle.py` and `scripts/verify_routes.py` against Vite passed.
- Passed 18 Vitest tests, TypeScript, build, Prettier, 42 Chromium/WebKit/Linux Firefox scenarios at five widths and two `pilot.spec.ts` Chromium scenarios with `E2E_VOICE=1` and replay. Fixed stale permission tests and Vercel sample. Docker Firefox passed two full runs after closing SSE on `pagehide` and reusing proxy connections.
- Vibration was verified as a browser command only. Physical devices, Vercel SSE and cloud deletion remained open. Notifications required an open page. Production stayed at `57c2786` and 0015 pending approval, backup verification and a migration window via GitHub `main` only.

## 27 December 2026 · Local pilot and critical review of 0019

Added persistent illustrated cards, a separate red delete button, fixed close button position and early audio deletion warning. Counts were specific to a banitsa even with identical names or reversed serving order. Former guests lost current table names.

Passed Ruff, `scripts/client.sh` (unchanged), isolated pytest (99 tests, 19 subtests with real GlasLab and Docker S3, TestClient warning), Prettier, 18 Vitest tests, TypeScript, build, kit, bundle and route checks. After correcting an expected single slice suggestion when a second guest joined, all 42 three-browser Playwright scenarios and two voice Chromium scenarios passed. Rechecked ordering across browsers and demo. Reviewed dashboard and closure at five widths, profile and counts. `scripts/restore_check.sh` verified 0019, 210 active fortunes, 47 draws and 16 clean indicators.

Left Vite on `localhost:5189`, FastAPI on 8000, worker with separate storage, tmpfs PostgreSQL and Mailpit running. Demo had two tables, three events and different roles. Access stayed in ignored `private/table-preview.txt`. Stopping PostgreSQL discarded changes. [Review](docs/PROJECT-REVIEW.md) called for deferred work with the client closed and over 500 objects. No migration, push or cloud changes. Production still needed approval, backup, rehearsal from 0015 and `main` access control.

## 27 December 2026 · Ownership, backups and isolated tests · 0021

- With explicit approval, encrypted Neon 0015 and local 0019 backups. Restored separately, compared fingerprints of 22 and 23 tables, rehearsed 0021 on both and rechecked fingerprints under lock. Cleared personal and operational data including three Neon and 103 local accounts. No active audio existed. Kept revisions, 210 texts and six voices. Production stayed online at 0015 with `57c278665` matching `origin/main`. No publication.
- Applied 0020–0021 to clean local tmpfs. Created two independent accounts via API, verified UI login/logout by name and email and checked a session-free private dump via `scripts/local_demo.sh check`. Kept credentials, backups and keys outside Git. Automated tests used a separate temporary database and audio directory.
- A random active guest inherited ownership on departure or account closure. Sole members first archived or invited. Owners could inspect, copy and version-check deletion of expired or undated drafts. Logged early closures. Browser-bound codes released unverified email without granting account access. Added shared invite notification, throttled activity, targeted refresh and ten-banitsa pages. See [benchmarks](docs/BENCHMARKS.md).
- Passed 116 pytest tests and 19 subtests with real GlasLab and Docker S3. Verified one result for 100 retries, 100 distinct slices for 100 users, 600 objects with partial failure, controlled 429 and browser-free retries. Passed 33 Vitest tests, 17 scenarios per browser and six voice checks in Chromium/WebKit including replay. Ruff, formatting, TypeScript, build, contract, assets, local routes, Vercel schema and 16 demo SQL indicators passed.
- Fixed `event.close` expectations, used Vite preview on another port to avoid contention with the demo, and moved tests to httpx2 to eliminate TestClient warnings.
- `main` required `verify` and blocked force pushes. Configured `AUDIO_TICK_SECRET` in GitHub and Vercel. S3 did not report enabled versioning. New scheduling awaited approval. Costs, schedule latency, physical sensors and screen readers remained unmeasured.
- Next came Actions on a non-deploying branch, exact release and 0016–0021 approval, fresh backup and a [maintenance window](docs/DEPLOYMENT.md). Never automatically restore pre-reset backups.

## 27 December 2026 · One table, one banitsa · 0022

One form and `POST /groups` created the table, membership, banitsa and code atomically. Name-only requests defaulted to seven calendar days ahead in Sofia. Invitations and adding fortunes were immediately available, code display optional. The same screen showed served slices, personal results and counts, then texts after closure.

Removed event creation POST and redirected the old page. A partial unique index protected the primary banitsa. Legacy extras kept IDs. Checked empty, archived, single and multi-event tables plus personal history. A sole active banitsa inherited the table name.

Verified a private backup restore before upgrading local 0021. Preserved two profiles, one table, one membership and one banitsa. All 17 SQL checks, `scripts/restore_check.sh` and `scripts/local_demo.sh check` passed. Demo dump still required upgrade from 0021.

Fixed four draw fixtures to use independent tables. `REAL_GLASLAB=1 TEST_S3_DOCKER=1 scripts/qa.sh` passed 118 tests and 19 subtests, including both 100-request races. Passed 35 Vitest tests, Ruff, Prettier, TypeScript, build, docs, routes, assets and live local OpenAPI comparison. Chromium/WebKit passed 34 checks plus eight with audio. After unifying management and history links, 17 Firefox and eight affected Chromium/WebKit reruns passed. Reviewed five widths. Local only at `localhost:5189/groups/new` pending Actions, release and 0016–0022 approval, fresh backup and [maintenance](docs/DEPLOYMENT.md).

## 27 December 2026 · Initial fortunes and permanent deletion

Creation allowed previewing and removing catalog choices, editing personal texts and including the last filled entry. One transaction saved table, banitsa, invitation and optional fortunes. No count input. Later additions retained moderation and the 200 limit. Owners alone could confirm permanent deletion including old archived tables. Personal history stayed, audio stopped and files queued for deletion. Tested competing draws and ownership changes.

Passed 124 isolated pytest tests and 19 subtests including GlasLab, S3 and both races, 35 Vitest tests, Ruff, Prettier, TypeScript, build, docs, routes, assets and OpenAPI parity. Seven scenarios across Chromium/WebKit/Firefox, editing and duplicate reruns per browser and both real voice Chromium pilots passed. Reviewed five widths. Local 0022 only, pending Actions and approval.

## 27 December 2026 · Automatic pronunciation

Creation, addition, editing and proposals used one field. Removed `spoken_text` from public contract and client. Worker `speech_text.py` prepared Bulgarian readings for GlasLab and fingerprints while supporting existing audio and jobs. No migration.

Updated a stale bracket test to expect square brackets on paper and parentheses in speech. `REAL_GLASLAB=1 TEST_S3_DOCKER=1 scripts/qa.sh -qs --tb=short` passed 134 tests and 19 subtests. Passed 35 Vitest tests and five scenarios per browser with real Chromium audio. Reviewed 360 and 1440 px. Ruff, Prettier, build, docs, assets, routes and OpenAPI parity passed.

Included finalization and text preparation modules in the worker image and fixed source permissions. Rebuilt and tested `--help` and Bulgarian number expansion offline. Restarted local API and worker. Cloud unchanged pending approval, Actions and compatible API/worker rollout.

## 27 December 2026 · Add fortunes after creation

Creation retained name, type, end date, moderation and audio. One request created an empty banitsa. Users then added custom text or one catalog item. Removed preselection, its route and `fortunes` from `POST /groups`. Old payloads returned 422. Updated OpenAPI and client types.

Checked only Compose `fortune_bite` on 0022. No tables, invitations or personal fortunes existed. Cleared sessions, rate limits and maintenance reports. Preserved both profiles, schema, 210 texts and six voices. Verified both passwords privately and restarted API.

Passed 134 isolated pytest tests and 19 subtests with real GlasLab and Docker S3, 35 Vitest tests, Ruff, Prettier, TypeScript, build, docs, assets, local routes and OpenAPI. Five Chromium scenarios passed. A WebKit invitation timeout during concurrent builds cleared when all five ran alone. Firefox verified empty creation, addition and editing. Reviewed 360, 768 and 1440 px. Local login only, no migration or remote changes.

## 27 December 2026 · Automatic opening and six-voice catalog

- On local 0022 the first accepted text opened the banitsa. Counts updated immediately, audio slices became drawable individually and drawn texts were immutable. Banitsa appeared left of the list and add button, above them on small screens. Owners controlled settings. Guests invited and proposed or added according to mode.
- Users selected exact texts in a dialog. Retained ten of 210 texts with UUIDs. Generated six private GlasLab MP3s for one text, then 54 more reusing the first six. With synthesis disabled, an isolated table per voice drew all 60 slices with distinct `request_id` values. Matched protected responses against expected MP3s and decoded via FFmpeg. Verified reuse, revocation and separate personal storage.
- Mailpit recovery used email, one-time code and new password. Recovery also verified the address, so an incorrectly supplied mailbox could give its owner access.
- Encrypted and restored 0022, compared all tables, retained two verified profiles and cleared tables, invites, sessions, history, queues and ten old recordings. Refreshed the private demo archive with two accounts, ten texts and six voices. Both restore scripts passed.
- Passed 141 pytest tests and 19 subtests with PostgreSQL, Mailpit, Docker S3 and 60 recordings. Three external GlasLab checks had run separately. Passed 35 Vitest tests, 36 Chromium/WebKit scenarios and nine Firefox checks. A Chromium catalog timeout cleared on three repeats and full rerun. Ruff, Prettier, TypeScript, build, OpenAPI, bundle, docs and routes passed. No migration, push or cloud changes. Deployment required approval, migrations, catalog import, private recordings and target checks.

## 27 December 2026 · Centered result dialog and catalog proposals

Successful draws opened a scroll with author and optional playback. Only the draw button remained under the banitsa while ready slices existed. Reload did not reopen old results. Removed individual history deletion. Previously hidden entries stayed hidden. Guests proposed exact catalog choices for individual review, referencing both original and guest. Approval then preserved FortuneBite attribution and shared audio. Free mode added directly.

After isolated restore, applied 0023 locally preserving two profiles, one table, four draws and four personal fortunes. Separately refreshed the empty two-account demo archive. Verified `scripts/local_demo.sh check`, `scripts/restore_check.sh` and 0023 → 0022 → 0023 without tables.

`scripts/qa.sh` with PostgreSQL, Mailpit, test S3 and 60 MP3s passed 144 tests and 19 subtests. Three external checks skipped without synthesis. Passed 35 Vitest tests and 38 Chromium/WebKit scenarios. Fixed white behind light title text and passed four reruns plus six Firefox tests. Ruff, Prettier, TypeScript, `npm run build`, `scripts/client.sh`, kit, bundle, routes and OpenAPI comparison passed. Local review at `localhost:5189/groups` pending approval through 0023.

## 27 December 2026 · List roles and fortune removal

Only current owners could remove accepted undrawn fortunes in either mode. Authors could withdraw pending proposals. `PATCH /groups/{g}` accepted only names. Counts and guest lists showed roles based on current membership and profile.

Passed client generation, Ruff, Prettier, TypeScript, build, bundle, kit, routes and isolated `scripts/qa.sh` with local catalog and test S3 (144 tests, 19 subtests, three live checks skipped). Passed 35 Vitest tests, 38 Chromium/WebKit scenarios and eight permissions and rename reruns after ownership change. Reviewed 390 and 1440 px.

After verifying an encrypted restore, reset local data. Verified both accounts, retained ten texts, six voices and 60 shared files. Cleared tables, related data, sessions and two personal recordings. Both restore scripts and OpenAPI comparison passed. No migration, push or cloud change.

## 27 December 2026 · Empty banitsa counts

Slice counts used the same visible events as the table. All active members showed zero from creation or after last undrawn removal, and actual counts after exhaustion. The heading fit one line at 360 px.

Passed 144 tests and 19 subtests with PostgreSQL, S3 and prepared audio, skipping three live checks. Passed 35 Vitest tests, 38 Chromium/WebKit scenarios, two narrow-screen checks, Ruff, Prettier, TypeScript, build, client, kit, bundle and routes. Verified encrypted restore before a local reset. Kept both verified accounts, ten texts, six voices and 60 shared files. Cleared tables, invites, personal fortunes, history, sessions and one personal recording. Both restore scripts passed. No migration or remote changes.

## 27 December 2026 · Table buttons and invitations

Removed the temporary first-code button. All members could invite and generate codes and QR invitations. Only owners saw settings, which no longer loaded codes. API and expiry stayed unchanged. Passed 38 isolated `scripts/qa.sh browser` Chromium/WebKit checks covering creation, generation, reload, settings return and code reuse. `npm run check`, `npm test` (35), `npm run build`, kit, bundle and local routes passed. Publication and Neon migrations awaited approval.

## 27 December 2026 · First and last names in invitations

`GET /invitations` returned the sender's first and last names as `invited_by`. Added `@......` placeholder. Updated contract via `scripts/client.sh` without migration. Passed `scripts/qa.sh tests/test_groups.py` (17), `npm test` (35), four Chromium/WebKit invitation checks, Ruff, npm checks, build, bundle, kit and routes. Reviewed the notice at 360 px. Restarted and verified local API on 8000. Production unchanged.

## 27 December 2026 · Choosing Lora or Yavor

Creation and management offered only active Lora and Yavor, with Lora the default. Preserved catalog, recordings and API. npm checks, 35 tests, build, six Chromium/WebKit checks including Yavor and reload, kit, bundle and routes passed. Local review only.

## 27 December 2026 · Twenty fortunes with Lora and Yavor

Imported 20 new IDs. With no local tables or personal fortunes, removed ten old texts and 60 unused MP3s. Updated the two-account backup and passed both restore scripts. From `apps/api`, `uv run python -m audio_worker prewarm --limit 20 --voice lora --voice yavor` generated 40 GlasLab recordings, preserving the Bulgarian railway abbreviation while spelling it out for speech. Isolated `test_full_catalog_playback_without_synthesis` verified every version. Kept the local player and ZIP outside Git. Chromium and WebKit verified voice switching and sequential playback.

`scripts/qa.sh -q` passed 143 tests and 19 subtests with five skips including the separately verified prepared files. Passed 38 Playwright scenarios, 35 Vitest tests, Ruff, Prettier, build, kit, bundle and routes. Local player at `localhost:5189/private/fortunes.html`. Publication, Neon import and Production upload awaited approval.

## 27 December 2026 · Revised readings for 15, 16 and 19

Updated text 15 in catalog, database and demo backup. Generated six new Lora/Yavor MP3s for 15, 16 and 19. The other 34 matched the prior ZIP. Kit, `scripts/local_demo.sh check` and synthesis-free playback of all 40 passed. Checked both local players and all six new recordings in Chromium/WebKit. Local preview at `localhost:5189/private/fortunes-15-16-19.html`. Production unchanged.

## Preparing 0023 for Production

Neon 0015 held 210 old fortunes and no accounts or tables. Private storage held six samples. Both demo accounts stayed local. Removed unused styles, redundant owner checks and obsolete code list refreshes without changing permissions. `npm run check`, `npm test` (35), `npm run build` and `scripts/check_bundle.py` passed. Next came commit verification, fresh backup rehearsal, 40 recording checks and rollout through `main`.

## 27 December 2026 · Production ae61cb5

- [GitHub Actions](https://github.com/HHristov22/fortune-bite/actions/runs/52143307486) verified the same commit before `main`. Passed 144 API tests, 35 client tests and 19 per browser, skipping four API tests. Separately verified 40 recordings via `test_full_catalog_playback_without_synthesis`.
- Restored encrypted 0015 in isolation, compared tables and rehearsed upgrades. Ran `alembic upgrade 0023` and `import_catalog` in Neon. No accounts, tables or personal fortunes. Demo stayed local.
- Matched texts and voices to local data and checked SHA-256 for 40 MP3s using Neon-derived keys. Audio backup was separate. Cleared local temporary copies and Vercel CDN and Data caches.
- After the pause the domain still served the old deployment. Activated the ready `main` build and verified domain and three Cron jobs by deployment ID. `scripts/verify_routes.py`, `/api/v1/status`, [audio job](https://github.com/HHristov22/fortune-bite/actions/runs/52144877078), daily maintenance and 17 SQL checks passed.
- Future upgrades needed a verified 0023 backup and compatibility check. Do not repeat the 0015 transition.

## 28 December 2026 · Local feedback feature

On `feature/feedback` added the [form and two deliveries](docs/FEEDBACK.md). Tested HTML reference, three sections, five ratings and draft preservation through email verification. Retrying after a lost response delivered exactly two Mailpit messages with one reference. Only the owner's copy contained the text.

Ran `uv run alembic upgrade head` and `uv run alembic current` locally, restarted API and restored 0024 separately with `scripts/restore_check.sh`. Demo retained two profiles and 20 active texts without tables, draws or feedback jobs.

Passed `scripts/client.sh`, Ruff check and formatting, `npm run check`, `npm test` (35), `npm run build` with TypeScript, bundle and kit. `QA_CATALOG_DIR="$PWD/private/audio21" TEST_S3_DOCKER=1 scripts/qa.sh -q -rs` passed 162 tests and 19 subtests with three live GlasLab skips. `scripts/qa.sh browser --project=chromium`, `scripts/qa.sh browser --project=webkit` and `scripts/qa.sh firefox` in Linux each passed 22 scenarios. Reran three Chromium form tests after checking SMTP acceptance with failed QUIT. Anonymized mail and screenshots stayed in `private/feedback`. No push, Neon change or real mail. Production required verified `FEEDBACK_TO_EMAIL`, backup, approval and coordinated 0024 release via `main`.

## 28 December 2026 · Mandatory signup code, local

Introduced `/auth/register/start` and a required one-time code for `/auth/register`. Verification created account and session atomically. Mail failure invalidated the code. Preserved password login and verification for older accounts. Ratings showed labels only on selection. Removed extra feedback password dialog. Set recipient only in an ignored file. The Gmail sender could receive feedback. Tested separate messages via Mailpit with examples in `private/feedback/signup`.

Stopped API and worker, ran `uv run alembic upgrade 0025` from 0024 and `uv run alembic current`, restarted and verified `/api/v1/ready`. Restore passed with two profiles, 20 texts and no tables. Repeated client, Ruff, web checks, 35 tests, build, bundle and docs. Local S3/catalog suite passed 167 tests and 19 subtests with three live skips. Passed 22 scenarios per browser and reran nine Chromium auth and feedback checks after mail failure handling. No push or live changes pending recipient configuration, backup, 0024–0025, approved `main` release and real mail checks.

## 28 December 2026 · Three feedback templates and local mail selection

Mailpit captured mail intended for external addresses. Added `test_mail` hints and explicit [local Gmail selection](docs/FEEDBACK.md). Codes remained valid after SMTP acceptance even if QUIT failed. QA stayed on Mailpit. Each submission produced a general confirmation and a team message. Problem titles and descriptions appeared in red. Gmail defaulted to its sender as recipient. Examples stayed in `private/feedback/three-templates`.

Client, Ruff, npm checks, 35 tests, build, bundle and docs passed. Passed 169 API tests, 19 subtests and nine auth/feedback scenarios per browser. Skipped three live GlasLab checks. Gmail used simulated SMTP. Real Gmail TLS worked, but the missing local app password blocked authentication and delivery. Mailpit stayed active pending secure credential setup, login test, API switch and new code request. Production unchanged.

## 29 December 2026 · Local Gmail enabled

Configured the service account for signup and feedback with the app password only in a local mode-0600 file outside Git. Restarted FastAPI. SMTP TLS login and NOOP passed using app settings. `curl` verified `/api/v1/ready` and `/api/v1/status` with mail `configured`. `python3 scripts/check_bundle.py` passed. Awaited a new registration for delivery confirmation. No test email to real addresses or Production changes.

## 29 December 2026 · Feedback confirmation

The user confirmed code delivery and registration. Updated confirmation subject, heading and body. Its job retained only the category until delivery so retries used the same greeting. Older jobs used generic text. Team mail stayed unchanged.

Passed `scripts/client.sh` without contract changes, Ruff, `npm run check`, `tsc --noEmit`, 31 tests via `scripts/qa.sh -q tests/test_feedback.py tests/test_mail_delivery.py` and three Chromium `tests/feedback.spec.ts` scenarios with Mailpit. Restarted and checked local API readiness. Examples in `private/feedback/confirmations`. Production unchanged.

## 29 December 2026 · Team report category

Team mail showed category under the date with an unspecified fallback. Matched all eight form labels against HTML and plain text. Confirmation unchanged. Repeated Ruff, unchanged client generation, npm check, TypeScript, 31 mail tests and three Chromium/Mailpit scenarios successfully. Restarted and verified local API. Production unchanged.

## 29 December 2026 · Required problem category

The form required a category for problem reports. API rejected missing, empty and invalid choices before queuing mail. Opinion and idea rules stayed unchanged. Ruff, client generation, npm check, TypeScript, 31 mail tests and three Chromium/Mailpit scenarios passed. Restart verified local API and updated OpenAPI. Production unchanged.

## 29 December 2026 · Feedback rollout

Fast-forwarded `feature/feedback`. [Verification for 1e885c1](https://github.com/HHristov22/fortune-bite/actions/runs/52482385702) passed. After approval and pause, restored encrypted 0023 in a temporary container. Checksums matched for 23 tables. Rehearsed migrations and applied 0024–0025 in Neon. Verified 24 tables and 17 integrity indicators.

GitHub accepted `1e885c1` on `main`. Vercel blocked automatic build while paused. Republishing via `main` added only the log entry to verified code. Domain, version and job checks were next.

## 29 December 2026 · Architecture review

After `git status --short --branch` and `git remote -v`, ran `git switch -c refactor/architecture` from clean `main` at `908df02`. `uv run --locked alembic heads` showed 0025 as the sole head and supported readiness revision. Passed `python3 scripts/check_kit.py`, `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `scripts/client.sh` without differences, bundle, npm check, 35 tests and typed build.

`TEST_S3_DOCKER=1 QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q -rs` passed 169 tests and 19 subtests using temporary PostgreSQL, Mailpit, RustFS and local recording copies. Three live GlasLab checks skipped. `E2E_VOICE=0 scripts/qa.sh browser --project=chromium --reporter=dot` and equivalent WebKit and Docker Firefox runs passed 22 scenarios each.

The [SOLID review](docs/SOLID-REVIEW.md) used 11 extra temporary API diagnostics and four in Chromium to reproduce 12 problems. Priorities were former guests' history titles, mode changes before submission and draw recovery. Measured 43 idle requests per minute and mismatched 422 responses in 62 of 74 OpenAPI operations. Diagnostics were excluded from suite counts. Kit and `git diff --check` passed again. Docs only, no push, rollout, live access or mail. Next was a rename regression after departure or removal, covering history before and after deletion.

## 29 December 2026 · SOLID fixes

- Started at `d1feac9` on `refactor/architecture` without changing 0025. `scripts/qa.sh -q tests/test_groups.py tests/test_events.py tests/test_draws.py` passed 67 access, attribution, intent, deadline, voice and race checks. Both shared titles fell back to a generic table label without proven active membership, including deletion.
- Separated contribution rules, access, voice selection and audio jobs from routes. Signaled work only after successful writes. Closure revoked audio immediately with retryable physical deletion. Feedback limits and both messages committed together. Interrupted SMTP remained indeterminate even on the last attempt.
- `QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q tests/test_audio.py tests/test_feedback.py tests/test_glaslab_migration.py tests/test_http_contract.py -rs` passed 63 tests with three live skips. Loaded worker from only Dockerfile inputs. Two old OpenAPI checks failed initially. Added a shared error model and five success models, verified real 422/409 and regenerated types.
- Ownership transfer could change intent without a version bump. Extended `expected_approval` to catalog selections, required it in both web operations and kept it optional for legacy clients. Split editor, actions, draw recovery, HTTP and cache refresh into modules. Lost successful draws reused `request_id`. Transient errors after revocation stopped exposing old content.
- `npm exec -- tsc --noEmit` exposed an empty 204 result issue. After correction, web checks, 38 tests, build, bundle, Ruff and client regeneration passed. Reviewed all 74 operations. Paths stayed unchanged and five empty response schemas gained models.
- Ran `REAL_GLASLAB=0 REAL_CATALOG_AUDIO=0 TEST_S3_DOCKER=1 QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q -rs --tb=short --show-capture=no` twice. Each isolated PostgreSQL/Mailpit/RustFS run with local recordings passed 191 tests and 19 subtests with three live GlasLab skips.
- Moved [benchmark](docs/BENCHMARKS.md) setup to `scripts/qa.sh benchmark`. It and `uv run --offline --locked python ../../scripts/benchmark.py` from `apps/api` passed on transient 0025. Setup took seven SQL queries for 200 entries. Each run checked 30 rounds of six concurrent draw/add/close operations. Stale and closed 409s were expected.
- Chromium, WebKit and Docker Firefox passed 28 scenarios each without voice. Editing the runner mid-run caused a late readiness probe after shutdown in Firefox. A clean rerun exited 0.
- [All 12 cases](docs/SOLID-REVIEW.md#what-the-new-tests-cover) gained permanent tests. Kit, diff and worker loading from eight Python files passed. Local commits were `233ebba` (history), `1630d0b` (feedback), `327d2bf` (API) and `fca3d16` (client). No remote actions or mail. Next came auth/session separation and reducing background requests.

## 29 December 2026 · Three API layers and feature-based React

- From `a7b314e` split HTTP, rules and adapters into `presentation`, `domain` and `data` wired by `bootstrap.py`. Kept `main:app`, worker commands, applied migrations and 0025. Client generation preserved OpenAPI and types.
- The full isolated run passed 201 tests and 19 subtests with three failures from shared configuration. Added independent `create_app()` instances. `scripts/qa.sh -q tests/test_http_contract.py tests/test_mail_delivery.py tests/test_audio.py::test_cron_is_private` passed 23 checks. Benchmarks verified 180 concurrent operations and seven setup queries for 200 entries.
- Split React into `app`, `shared` and 11 features. npm checks, 54 tests and build passed. Added dependency and cycle checks in both languages. `scripts/qa.sh -q tests/test_architecture.py tests/test_event_domain.py tests/test_events.py tests/test_http_contract.py tests/test_feedback.py::test_scheduler_attempts_both_queues_on_failure` passed 64 checks. If one queue failed the scheduler still processed the other and returned 503. Full run passed 217 tests and 19 subtests.
- Separated retry policy, shared GlasLab backoff and queue capacity. Fixed two stale login imports after moving service creation. Full isolated suite passed 224 tests and 19 subtests with three live skips. Benchmark results held.
- Passed locked Ruff checks, Alembic heads and `--help` for `audio_worker` and `housekeeping`. Loaded a temporary Git archive excluding tests in isolated Python, verified 74 operations on 67 paths and email illustrations. Loaded worker with only `Dockerfile.worker` COPY inputs without FastAPI. No image build. `sh scripts/outage_check.sh` stopped only the test PostgreSQL container. Health returned 200 and ready 503.
- Passed npm checks, 57 tests across 11 files, build, `./node_modules/.bin/tsc --noEmit --noUnusedLocals --noUnusedParameters` and bundle checks. All three browsers passed 28 scenarios each. Repeated Chromium after final wiring and worker changes.
- Local API `be156e3` and React `18cd1a8` preserved the `a7b314e` contract. Updated [architecture](docs/ARCHITECTURE.md) and [SOLID review](docs/SOLID-REVIEW.md), checked historical links against commits and passed kit and diff checks. No push, deployment, Production access or real mail. Idle requests still needed measuring.

## 29 December 2026 · SOLID reassessment

Reviewed `4b1f886` on `refactor/architecture`. The [principle-by-principle assessment](docs/SOLID-REVIEW.md) recorded behavior, substitution risks and future tests. Documentation only.

Passed the same isolated suite (224 tests, 19 subtests, three live skips), Ruff, `uv run --locked python -B ../../reference/test_username.py` (9), web checks, 57 tests, strict unused symbol checks, SDK TypeScript, `main.app.openapi()` comparison, `cmp` of both type copies, bundle, kit and diff checks.

Two temporary Chromium scenarios reproduced a deadline change failure and approval preference overwrite by another tab. `inspect.signature`, simulated S3, SQLAlchemy and TypeScript probes exposed contract gaps. Outside CI, `uvx` with `mypy --python-version 3.12 --check-untyped-defs --ignore-missing-imports` reported 11 messages across seven files. Next came permanent browser regressions, form fixes and consistent missing-object handling across two S3 operations. No push, deployment or Production access.

## 29 December 2026 · Twelve changes after reassessment

- Preserved review work on `refactor/architecture`. The latest owner decision superseded editable deadlines. Show a saved date as text. Only undated legacy drafts can receive a first date. Migration 0026 also enforced immutability in direct SQL. Early closure preserved the date.
- Alembic reported 0026. `REAL_GLASLAB=0 REAL_CATALOG_AUDIO=0 TEST_S3_DOCKER=1 QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q -rs --tb=short --show-capture=no tests/test_events.py tests/test_groups.py tests/test_draws.py tests/test_audio_s3.py tests/test_auth.py` passed 107 event, group, draw, audio S3 and auth tests covering competing first dates, immutable deadlines, early closure, RustFS, invites and sessions. Applied 0026 only to disposable test databases.
- Separated unsent code cancellation from sending. Domain owned retry rules, services gained read interfaces and missing audio recovery on 503 explicitly completed a `UnitOfWork`. A full run stalled at 100 concurrent draws. Stopped only that test and restored prompt `FOR UPDATE` release on repeated POST. `scripts/qa.sh -q tests/test_draws.py tests/test_table_services.py` passed 16 checks. `uv run --locked pytest -q tests/test_adapter_contracts.py tests/test_table_services.py tests/test_architecture.py` passed 45.
- Moved cache rules to React features and used the supplied client. Two Playwright attempts could not start during TypeScript edits. After correction six Chromium `writers.spec.ts` and `table-fortunes.spec.ts` scenarios passed. Fixed stale deadline copy, dated draft access, optional invitation body and rejected test email. `scripts/client.sh` also generated shared limits.
- Full isolated suite passed 281 tests and 19 subtests with three live skips. Passed Ruff, `uv run --locked mypy` (116 files) and nine username tests. Checked 24 interfaces and 150 methods. Documented two mypy limitations concerning Pydantic decorators.
- `scripts/qa.sh restore` verified 0026, 20 active texts and enabled trigger. `scripts/qa.sh -q tests/test_data.py --tb=short` checked old data and rollback. Fixed an obsolete draw constructor call in `scripts/qa.sh benchmark`, then passed 180 concurrent operations and seven setup queries for 200 entries.
- Passed web checks, 60 tests, TypeScript unused checks, build and SDK compilation. All three browsers passed 29 scenarios each after rerunning WebKit following a mid-run shell script edit.
- API `af6d093` and React `92db36b` preserved 74 operations and 67 paths against `4b1f886`. Only `Edit.ends_on` description and allowed type changed. Client regeneration, kit, bundle and diff passed. The [final review](docs/SOLID-REVIEW.md) covered all twelve items and limitations. No demo, Production, push or deployment changes. Release required approval and the [0026 procedure](docs/DEPLOYMENT.md).

## 29 December 2026 · Three remaining architectural limitations

- Presentation validated event and feedback HTTP fields. Domain received immutable commands and an injected login email normalizer. Dependency tests loaded Domain with only the standard library. Seven interfaces covered distinct fortune actions. The adapter converted catalog IDs to PostgreSQL arrays.
- `uv run --locked pytest -q tests/test_architecture.py tests/test_feedback_contract.py tests/test_feedback_domain.py tests/test_adapter_contracts.py tests/test_event_domain.py --tb=short` passed 90 tests. Also verified mypy, nine username checks, unchanged client generation, web checks, 60 tests and build. Audio format extraction initially broke migration 0006 imports. Restored the original calculation without number conversion. Alembic again reported only 0026. Four audio format tests passed.
- Direct Domain commands validated confirmations, versions, text, IDs and modes and distinguished omissions from explicit `null`. `uv run --locked pytest -q tests/test_event_commands.py --tb=short` passed 25 tests. The initial isolated suite passed 357 tests and 19 subtests, skipping three live checks. Chromium passed 29 scenarios.
- The registry selected stored format revisions, preserving them on reprocessing or later additions. Workers skipped unknown revisions. Checked two revisions in one queue, playback after voice disablement and rejection of incompatible keys before reads. `scripts/qa.sh -q tests/test_audio.py::test_two_revisions_share_a_queue_and_retain_ready_audio tests/test_audio_formats.py --tb=short --show-capture=no` passed nine checks before final sample validation. The second format was a test double. Benchmarks covered 180 operations, 108 expected conflicts and seven setup queries for 200 entries.
- Commit `6d6ebed` passed 362 tests and 19 subtests with three live skips. `uv run --locked ruff check . ../../scripts/benchmark.py` and `uv run --locked ruff format --check . ../../scripts/benchmark.py` covered 174 files. Also checked mypy on 121 files, Alembic revision 0026 and nine username cases. `python -B -m audio_worker --help` loaded from Dockerfile inputs alone. Verified 46 standard-library-only Domain modules, 30 contracts and 151 implementation/method pairs.
- `scripts/client.sh` and `git diff --exit-code 6b204b0 --stat -- packages/api-client apps/web/src/api/generated apps/api/migrations` confirmed unchanged contract, generated client and migrations. Fixed a moved audio link and passed kit, bundle and diff. Updated [audit](docs/SOLID-REVIEW.md) and [recording compatibility](docs/AUDIO.md#recording-versions). GlasLab MP3 remained the real service. No demo, Production or remote changes pending [release approval](docs/DEPLOYMENT.md).

## 29 December 2026 · Independent SOLID review after three changes

Reviewed clean `b51c7c0` across API layers, adapters, jobs, migrations, React, SDK and CI. The isolated suite passed 362 tests and 19 subtests with three live skips. Restore, Ruff, mypy (121 files), Alembic 0026, nine username tests, in-memory OpenAPI parity, web checks, 60 tests, unused symbol checks, build, SDK compilation and 29 Chromium scenarios passed.

Temporary `scripts/qa.sh -s -q` and Chromium probes on 0026 reproduced inconsistent draw/playback rules, unsent jobs marked finished, HTTP 500 closing undated legacy events and stale recordings after a second fortune became ready.

The [nine findings](docs/SOLID-REVIEW.md) also covered cached audio delayed during GlasLab pauses, a redundant catalog query, shared session dependency in profile edits, binary responses parsed as JSON and divergent name limits. mypy showed locked events degrading to `Any`. Kit, bundle and diff passed. Only review and log changed. Next were permanent tests for the first four findings and fixes. No publication or deployment.

## 29 December 2026 · Nine findings fixed

- Preserved the audit and log at `b51c7c0`. For 2 and 5, workers claimed compatible mail jobs and repositories explicitly saved profile, password and address changes. `REAL_GLASLAB=0 REAL_CATALOG_AUDIO=0 scripts/qa.sh -q -rs tests/test_{auth,auth_domain,feedback,feedback_contract,feedback_domain,adapter_contracts}.py --tb=short --show-capture=no` passed 148 tests.
- For 3 and 6, undated legacy closures set closure time while preserving `ends_at=NULL`. Split event interfaces and removed proposal reads for catalog requests. `REAL_GLASLAB=0 REAL_CATALOG_AUDIO=0 scripts/qa.sh -q tests/{test_events,test_event_commands,test_event_domain,test_adapter_contracts}.py --tb=short --show-capture=no` passed 145 tests.
- For 4, 8 and 9, React tracked audio content and state, JSON transport excluded binary and streaming calls, and shared name limits followed the existing 100-character API rule. Regenerated limits and binary responses. Web checks, 67 tests and strict unused symbol checks passed.
- For 1 and 7, initial audio, format, S3 and draw suites passed 63 tests with three live skips. [Stock checks](apps/api/data/repositories/stock.py) unified counts, draws and playback links. Workers separated provider quotas, used cached audio during pauses, retained HTTP 429 pauses after closure or lease expiry and restored exact attempt counts on deferral even for reclaimed final attempts. Added permanent regressions. Replaced a random ID in the deletion fixture with a valid audio fingerprint and key.
- Rechecking 3 exposed retention filters hiding undated events from lists and management. Unified manual closure access across screens. PostgreSQL verified roles, versions, unchanged deadlines and rejection of additions and draws. Owners saw the close action.
- Compared adapter pairs via `inspect.signature` and mypy. Typed 66 missing returns and all incomplete parameters. Distinguished SQLAlchemy results from read contract dictionaries. Statically checked all 41 contracts. Verified annotations, positional and keyword calls for 156 methods.
- Final isolated run passed 425 tests and 19 subtests, skipping three live checks. Passed Ruff, mypy (121 files), nine username cases and Alembic 0026 without migration. Against `b51c7c0` only three audio responses across 67 paths changed. `cmp packages/api-client/types.ts apps/web/src/api/generated/types.ts`, strict SDK compilation, build, kit, bundle and diff passed.
- Restore passed. Benchmarks verified the archive, 200 jobs in seven SQL queries and 180 concurrent operations with 99 expected conflicts. Sharing one test database across two browsers hit registration limits. Awaited Playwright handlers in two tests and reran browsers separately without changing limits.

## 29 December 2026 · SOLID audit after nine fixes

Local `040637c` contained code and tests. The [audit](docs/SOLID-REVIEW.md) covered nine fixes, five principles and verification limits across 67 paths, 74 operations, three API layers and 11 React features. Updated architecture, audio, delivery and product guidance for 20 catalog texts.

All 93 isolated runs passed, 31 per browser with unchanged registration limits. An extra temporary probe verified agreement across management, table, preparation and draws with 197 ready, one pending and two incompatible recordings. Replaying a request left 196 available and one personal result. This probe was outside suite counts.

Kit, bundle and diff passed again. No publication, deployment, Production changes or real mail. Future SQL projection work needed explicit required dictionary fields. Live GlasLab stayed outside the audit.

## 29 December 2026 · Strict SQL result types

- From clean `ecaced2` replaced generic dictionaries with explicit required and optional fields for events, fortunes, tables, invites, draws, audio, profiles, sessions and feedback. Data used a [shared validator](apps/api/data/projections.py) for column names and types. Domain retained standard-library-only dependencies. `uv lock --offline` changed only the declared minimum for Pydantic `extra="forbid"` support. Locked version stayed 2.14.4.
- Overlapping targeted runs of `REAL_GLASLAB=0 REAL_CATALOG_AUDIO=0 scripts/qa.sh -q` passed 150 event, 84 table/invitation, 126 profile/feedback and 131 audio/draw tests with Docker S3 and local catalog, skipping three live tests. Added coverage for malformed feedback jobs and hidden closed author IDs. Regenerated OpenAPI, both type files and limits without changes. Fixed a 422 fixture that placed the contribution mode outside `writers`.
- Initial full run passed 443 tests and 19 subtests. `mypy --strict` exposed scalar SQL and annotation gaps. Validated scalars, typed domain error fields and tightened `pyproject.toml`. Distinguished missing results, zero and booleans. Rerun passed 444 tests and 19 subtests with three live skips.
- Management hid closed author IDs while preserving internal attribution. Invalid feedback payloads or scores no longer delayed other recipients, consumed attempts, changed deadlines or exposed personal data in errors.
- The standalone TypeScript SDK had allowed JSON for MP3 and invitation streams. Restricted calls by OpenAPI response type and added `scripts/check_sdk.sh` to CI. Type checks, seven forbidden calls and one offline read/cookie/CSRF test passed. React and JavaScript runtime behavior remained unchanged.

## 29 December 2026 · SOLID audit after SQL result validation

- Backend `d775133` and SDK `acbf645`. The [audit](docs/SOLID-REVIEW.md) found no cycles in 128 Python modules and 98 React files across 11 features. Matched 41 contracts to 156 method pairs. mypy rejected six intentional errors.
- Passed Ruff, mypy (129 files), `uv run --locked mypy --strict --follow-imports=silent domain data/projections.py data/repositories data/audio/queue.py data/audio/jobs.py data/models/feedback.py` (72 files), nine username tests and Alembic 0026. No migration changes.
- `scripts/client.sh` preserved 67 paths, 74 operations, both type files and generated limits against `ecaced2`. Verified 60 React operations. Passed npm checks, 67 tests, unused symbol checks, build and `scripts/check_sdk.sh`.
- Isolated PostgreSQL, Mailpit and S3 suite passed 444 tests and 19 subtests with three live GlasLab skips. Verified immutable deadlines through API and database. Restore recovered 20 active texts. Benchmark inserted 200 jobs in seven queries and checked 180 concurrent operations with 106 expected conflicts.
- Separate database per browser yielded 93 passes, 31 each. Kit, bundle and diff passed. Future SQL edits should verify the corresponding model with PostgreSQL. No live synthesis, push, deployment, Neon access or real email.

## 29 December 2026 · Agent instructions

Starting from clean `4bcb10d`, connected [root instructions](AGENTS.md) to [API](apps/api/AGENTS.md) and [React](apps/web/AGENTS.md). Existing scripts and docs covered SDK, migrations and validation. Clarified development and Production revisions, code-based signup, temporary databases and separate browser runs. [Documented inherited cloud configuration risks](docs/TESTING.md). Recommended target and port checks before outage migrations and cleanup.

`python3 -B scripts/check_kit.py`, `sh -n` on four scripts and `git diff --check` passed. Compared links, scope, commands, OpenAPI and Alembic revisions with source files. Markdown only. No app, generator, application tests or migrations ran.

## 30 December 2026 · Local safeguards and schema compatibility

Continued from `4bcb10d` on `refactor/architecture`, preserving pending docs after status and remote checks.

1. The [outage test](scripts/outage_check.sh) isolated environment and audio storage. Its [target check](scripts/outage_check.py) compared host, dynamic port, database, user and PostgreSQL identity for API and Alembic before migration and cleanup. Two runs including dummy cloud settings returned health 200 and ready 503 after shutdown. A mismatched identity stopped before creating tables.
2. `python3 -B scripts/check_kit.py` verified 37 documents including three agent guides. An untracked nested guide test located a missing file and open fence precisely. `python3 -B -m unittest discover -s scripts -p 'test_*.py'` passed ten guide and database isolation tests.
3. [Schema test](apps/api/tests/test_schema.py) compared Alembic's graph with `SUPPORTED_REVISIONS` before [CI](.github/workflows/ci.yml) migrations. [Deployment](docs/DEPLOYMENT.md#production) tracked the verified Production revision. Alembic heads, `uv run --locked pytest -q tests/test_schema.py`, Ruff and mypy passed. Restore recovered 20 active texts at Alembic's 0026. A different revision was rejected.

`scripts/qa.sh -q -rs --tb=short --show-capture=no` with local catalog and Docker S3 passed 445 tests and 19 subtests with three live skips. Shell syntax, YAML and diff checks passed. No application or migration change, live access or publication. New Actions steps awaited the next approved branch push.

## 30 December 2026 · Preparing the branch for GitHub

After commit and push approval, checked status, remotes and `git ls-remote --heads origin`. `refactor/architecture` was 19 commits ahead of `origin/main` with 20 files for the last commit. Passed `git diff --check origin/main`, ten script tests, kit, shell syntax for both scripts and the API schema test. `git push --dry-run origin HEAD:refs/heads/refactor/architecture` confirmed separate branch creation. Next came `git push -u origin HEAD:refs/heads/refactor/architecture` and comparison with local `HEAD`.

## 30 December 2026 · Pre-merge checks

- After `git push --set-upstream origin HEAD:refs/heads/refactor/architecture`, verified `070a9ea` remotely. All 20 commits matched. Confirmed base `908df02`.
- `vercel inspect`, `vercel api` and `GET /api/v1/ready` confirmed live `main` at `908df02`, HTTP 200 and 0025-only compatibility. Corrected the [Production record](docs/DEPLOYMENT.md#production) against this and the 29 December log. No Neon or Vercel changes.
- Alembic heads, schema test, `scripts/qa.sh -q tests/test_data.py --tb=short --show-capture=no`, kit and diff against `origin/main` passed. New API required 0026 before automatic deployment.
- Opened [PR #1](https://github.com/HHristov22/fortune-bite/pull/1). [Required verify](https://github.com/HHristov22/fortune-bite/actions/runs/52641706328/job/162904869662) passed on `9121dcb` without conflicts or unresolved comments. Remote heads matched and readiness remained 200. Merge awaited separate pause, backup and migration approval.

## 30 December 2026 · Preparing 0026

Owner approved the short pause, restore check and 0025 → 0026 before merge. Verified Git state, domain and schedules against `908df02`. Local variables shadowed some cloud settings from the root, so ran `vercel env run` for the specific project from an isolated directory. Confirmed Neon project and branch, direct TLS, `alembic current` at 0025 and 17 clean indicators.

Created a PostgreSQL 18 `pg_dump`, verified decryption with a separate key and compared all 24 tables after isolated `pg_restore`. Rehearsed `alembic upgrade 0026`, `alembic downgrade 0025` and another upgrade. All non-version data matched. Verified trigger and removed temporary database. Planned a fresh comparison after pausing traffic.

## 30 December 2026 · Merge and deployment of 0026

- Applied one temporary Vercel traffic rule preserving automatic GitHub builds. Confirmed public 403 responses. Local Python lacked `datetime.UTC` for timestamp display. Repeated pause checks before database changes. No active workers or other busy connections. All 24 tables still matched backup.
- From verified `9121dcb` ran `alembic upgrade 0026` and `alembic current` directly on Neon. Confirmed `event_deadline_fixed`, unchanged checksums for 23 non-version tables including event dates and 17 clean indicators.
- Merged [PR #1](https://github.com/HHristov22/fortune-bite/pull/1) as [37073b2](https://github.com/HHristov22/fortune-bite/commit/37073b2e85e2086f3e1cfe44e045d9618a2ccf6b) with the verified tree. Vercel built `main` automatically. Domain and schedules matched. Matched the displayed rule ID to the pause and removed only that rule. No rules or drafts remained. Traffic resumed after about 105 seconds.
- `python3 -B scripts/verify_routes.py https://fortune-bite.vercel.app` verified pages, JS, CSS, API health, readiness and JSON 404. Status confirmed database and mail. No test emails. Rechecked revision and integrity. After confirming fast-forward, ran `git fetch origin refs/heads/main:refs/heads/main` and `git switch main`.
- Three active schedules and four security headers matched configuration. Automatic GitHub audio runs were 21 minutes 50 seconds apart. The [first post-merge run](https://github.com/HHristov22/fortune-bite/actions/runs/52693701921) passed on `37073b2`. Post-recovery `audio-tick` reported no errors, pending synthesis or deletion. `inbox_connections` was zero. All 17 checks passed again.
- Kit and diff passed. Rollout notes and [verified revision](docs/DEPLOYMENT.md#production) remained local pending the next approved docs commit.

## 30 December 2026 · M11 · Region and connections

On `perf/m11-m14` configured `fra1` near Neon, caching only versioned Vite assets and a bounded SQLAlchemy pool through Neon Pooler. Added Server-Timing to response headers and a table opening benchmark. With 20 fortunes, four sequential HTTP reads used 19 SQL statements at a local median of 20.16 ms over 21 runs without internet latency. Vercel schema, kit and 62 tests via `scripts/qa.sh -q tests/test_draws.py tests/test_feedback.py tests/test_auth.py` passed. Next came combining reads. Live region and timing required an approved rollout.

## 30 December 2026 · M12 · Table overview

`GET /api/v1/groups/{g}/overview` returned membership, primary event, permitted texts, proposals, availability and counts in one snapshot. Legacy multi-event selection stayed available. Catalog copies used one guarded `INSERT SELECT`. Regenerated the contract, ran `npm ci` in both packages and passed `scripts/check_sdk.sh`.

Over 21 benchmark runs the combined read took a median 4.81 ms with two SQL statements including session lookup. Separate reads totaled 20.03 ms and 19 statements. Passed 123 event, table and adapter tests, Ruff and mypy. Browser adoption was next.

## 30 December 2026 · M13 · Browser loading and caching

Loaded routes on demand and prefetched overview alongside the profile for valid sessions. Kept private data in memory only, clearing it on account changes or access loss. Keyed catalogs by banitsa version too. Draws awaited confirmation. Personal history supported recovery and legacy events. Avatar changes applied immediately with rollback on error.

Web checks, 68 tests and build passed. Chromium exposed stale voice data and failed return from a closed event. Refreshing voices on edit fixed three targeted scenarios including a single overview read with a delayed profile.

## 30 December 2026 · M14 · Notifications and jobs

Added six triggers in 0027. Invitation SSE also signaled membership, table, proposal, draw and recording changes. Browsers coalesced signals, checked deadlines, caught up after reconnect and resumed polling on disconnect. Private data stayed behind protected routes.

Workers skipped locks on empty queues. Cleanup used one SQL statement. Ready catalog validation used one bounded GET and retained retries on interruption. Restore verified six triggers. Tested populated 0026 → 0027 → 0026 → 0027, PostgreSQL outage and 100 parallel requests at both pool limits. Confirmed notifications only after COMMIT and none after removal. Local catalog and RustFS tests passed without external synthesis. Client and SDK checks passed.

WebKit exposed home screen remounting on anonymous session responses. Three targeted tests passed after correction. Native Firefox failed to launch, prompting Linux container checks. Production unchanged.

## 30 December 2026 · M11–M14 final checks

`scripts/qa.sh -q` passed 455 API tests and 19 subtests with RustFS and local catalog, skipping three live synthesis tests. Web checks, 70 tests and build passed. `scripts/qa.sh firefox` passed 34 Linux scenarios. Reran five Chromium and three WebKit scenarios including focus retention.

With 20 fortunes and 21 warm runs, `scripts/qa.sh benchmark` measured median overview 4.59 ms (one HTTP, two SQL) versus 20.25 ms separately (four HTTP, 19 SQL). Timings included API and PostgreSQL only. `617c292` reached GitHub on `perf/m11-m14` pending approval, backup, 0027 and live region and timing checks.

## 30 December 2026 · Production preparation for 0027

After owner approval renamed the branch locally and remotely to `perf/faster-table-loading-and-live-updates` preserving history. `git ls-remote --heads origin` confirmed `57a6c78` and `main` at `37073b2`. Opened [PR #2](https://github.com/HHristov22/fortune-bite/pull/2) pending verify.

Matched Vercel project, domain, three schedules and source SHA. Route checks passed. One readiness request traversed fra1 to iad1 in 1165 ms. JS and CSS required revalidation.

Confirmed Neon identity over direct TLS, head 0027, current 0026 and 17 clean indicators. Encrypted `pg_dump` with separate key matched all 24 checksums after isolated PostgreSQL 18 restore. Rehearsed 0026 → 0027 → 0026 → 0027 and matched 23 non-version tables. Removed temporary container. Traffic remained live on 0026 pending Actions, pause, backup comparison, migration and merge.

## 30 December 2026 · Merge and deployment of 0027

- [Required verify](https://github.com/HHristov22/fortune-bite/actions/runs/52773453697/job/163343835108) passed for `57a6c78`. A scheduled `maintenance_runs` update prompted a fresh encrypted 0026 backup with separate key. Repeated isolated PostgreSQL 18 restore, 24-table comparison and migration round trip.
- Applied one temporary Vercel rule. Waited for 200 to become 403, confirmed idle workers and connections and rechecked backup parity. Ran `alembic upgrade 0027` and `alembic current` over direct TLS. Six new triggers and deadline protection were active. All 23 data checksums stayed unchanged.
- Merged [PR #2](https://github.com/HHristov22/fortune-bite/pull/2) as [417ebba](https://github.com/HHristov22/fortune-bite/commit/417ebbadece4bc99c1d35da9339d41b0cd3ee3f3) matching the verified tree. Vercel built `main` automatically in `fra1`. Domain and three schedules matched. Removed only the temporary rule. No custom rules or drafts remained.
- Verified pages, JS, CSS, API, JSON 404, security headers, versioned asset caching, `Server-Timing` and API `private, no-store`. One `/api/v1/ready` returned 200 within `fra1` in 210 ms overall, 10.7 ms to app headers. This excluded full page load. Mail configured. No test email.
- All 27 public JS/CSS files matched the local build and had `immutable`. `python3 -B scripts/check_bundle.py` passed. Automatic `audio-tick` returned 200 at 17:11:36 Sofia time on 30 December. The 17:11:37 report had no errors. No pending audio/deletion jobs or inbox connections. All 17 indicators passed. Only `alembic_version` and `maintenance_runs` changed since backup.
- Checked history and updated local `main` via `git fetch origin refs/heads/main:refs/heads/main` and `git switch main`. Kit and diff passed. Rollout notes remained local.

## 30 December 2026 · End-of-table email proposal

Verified Git state and created `feature/midnight-fortune-recap` from `main` via `git switch -c` and `git push --set-upstream`. Both pointed to `417ebba`. Preserved local docs.

Prepared an HTML mockup outside Git with fictional names, avatars and four draws including a repeat participant. Checked embedded images at 360 and 728 px. No application, database or schedule changes. No email. The proposal awaited approval for separate deliveries of a common list at the deadline in Sofia.

## 30 December 2026 · Recipients at midnight

Reviewed schedules and both automatic closure paths on the recap branch. Preserved existing docs. Migration 0028 added a queue per event and member. Only unfinished events with future or missing deadlines were flagged for future delivery. Recorded when returning guests rejoined. `scripts/qa.sh -q tests/test_data.py tests/test_schema.py --tb=short` passed two tests including rollback to 0027 and reapplication. Email rendering and delivery were next.

## 30 December 2026 · Shared content, individual deliveries

Implemented the approved HTML with embedded images and a plain text alternative. Above 40 draws, compact rows omitted avatars. Sorted by draw time then ID.

Connected the queue to seasonal midnight jobs, periodic checks and local worker. Each delivery used a separate address and key. Ambiguous SMTP outcomes did not retry automatically. Local delivery used Mailpit only. `uv run --locked ruff check --fix` sorted imports, `uv run --locked ruff format` formatted changes and `uv run --locked mypy` passed for 131 files.

## 30 December 2026 · Recap tests

- `scripts/qa.sh -q tests/test_recaps.py --tb=short -x` initially passed eight tests. Mailpit received three separate messages with distinct IDs, identical text and HTML and no other addresses. Verified repeat draws, parallel attempts, late rejoining and both DST transitions. `scripts/qa.sh restore` recovered 0028.
- Added cases for two events at one table, a departed guest and unavailable audio storage. Fixed an old cleanup fixture missing `recap_outbox`. `TEST_S3_DOCKER=1 scripts/qa.sh -q --tb=short -rs` with local `QA_CATALOG_DIR` passed 466 tests and 19 subtests with three live GlasLab skips. Ruff and mypy passed.
- Explained result sharing for open banitsas with deadlines. Passed web checks, 70 tests, build, bundle and four scenarios via `scripts/qa.sh browser tests/table-fortunes.spec.ts --project=chromium`.
- After `npm ci` in both packages, `scripts/client.sh` and `scripts/check_sdk.sh` passed without contract changes. Ten script tests and kit passed. Documented recipients, timing, retries and cleanup. Branch publication and review were next. No real mail or Neon changes.

## 30 December 2026 · Publishing the recap branch

After `git diff --cached --check` and `git diff --check`, committed and ran `git push origin HEAD:refs/heads/feature/midnight-fortune-recap`. `git ls-remote --heads origin main feature/midnight-fortune-recap` confirmed [e88bc3e](https://github.com/HHristov22/fortune-bite/commit/e88bc3eec55c042d98ef0228077854fabd841cbf) and unchanged `main` at `417ebba`. Kept prior local deployment notes separate. Release required approval, Actions, verified backup and 0028 before the new API started.

## 30 December 2026 · Production preparation for 0028

- After owner approval and Git checks opened [PR #3](https://github.com/HHristov22/fortune-bite/pull/3) from `e88bc3e` to `417ebba`. Excluded existing local documentation changes.
- Vercel CLI verified live version, domain, three schedules and fra1 with no custom firewall rules or drafts. Production route and mail configuration checks passed. Direct TLS confirmed Neon identity and `alembic current` at 0027. `uv run --locked alembic heads` showed only 0028.
- Encrypted backup with separate key matched all 24 tables after `pg_restore` in isolated PostgreSQL 18. Rehearsed 0027 → 0028 → 0027 → 0028. Confirmed empty queue, relationships, indexes, event flags, triggers and 17 SQL indicators. All prior non-version data matched. Removed temporary container.
- Production remained live on 0027 pending [required verification](https://github.com/HHristov22/fortune-bite/actions/runs/52812726703/job/163478345208), backup comparison, brief traffic and worker pause, migration and merge.

## 30 December 2026 · Merge and deployment of 0028

- [Verify](https://github.com/HHristov22/fortune-bite/actions/runs/52812726703/job/163478345208) passed on `e88bc3e`. Rechecked Git and live deployment. Only `maintenance_runs` had changed. Made a fresh encrypted backup with separate key, restored 24 matching tables in isolated PostgreSQL 18 and repeated migration, rollback to 0027 and reapplication.
- Paused traffic with one Vercel rule. Waited for home, health, ready and status to return 403. Confirmed 0027, idle workers and connections and backup parity via direct TLS. Ran `alembic upgrade 0028` and `alembic current`. Verified 25 tables, unchanged data in 23 existing non-version tables and an empty new queue.
- Merged [PR #3](https://github.com/HHristov22/fortune-bite/pull/3) as [7446f54](https://github.com/HHristov22/fortune-bite/commit/7446f5489b7ecda9257d70d074910592bd56d024) matching `e88bc3e`. Confirmed Vercel's automatic `main` build was `READY` in `fra1` with matching public domain and three schedules. Removed only the temporary rule. No custom rules or drafts remained. Updated local `main` via `git fetch origin refs/heads/main:refs/heads/main` and `git switch main` preserving local notes.
- `python3 -B scripts/verify_routes.py https://fortune-bite.vercel.app` verified pages, API and JSON 404. All 27 public JS/CSS files matched the local build and had `immutable`. Verified headers, readiness, mail configuration and 17 indicators. No queued historical deliveries or missed upcoming served banitsas. No Production test email.
- At 20:50:22 Sofia time on 30 December automatic `audio-tick` returned 200. Neon reported no errors. Only revision and maintenance report differed among old tables. All 17 checks passed again. Mail queue empty. `python3 -B scripts/check_kit.py` and `git diff --check` passed. Notes stayed local.

## 31 December 2026 · Linking catalog fortunes to Lora and Yavor

- Checked Git, API instructions, catalog loading, MP3 keys and job processing. Preserved prior local deployment notes. `git switch -c feature/database-fortune-recordings` isolated work from `main`. Reimports overwrote edits in PostgreSQL and shared MP3s depended on computed keys. Docker, PostgreSQL 17 and 40 local files were available for isolated checks.
- Added 0029, empty-only catalog seeding, refresh of both links on reading changes and direct use of ready files. Legacy jobs only checked existing files. Scheduled new readings shared GlasLab limits.
- `scripts/qa.sh -q tests/test_schema.py --tb=short` passed. After refining `catalog_reference` types, Ruff and mypy passed. `QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q tests/test_audio.py tests/test_events.py tests/test_schema.py --tb=short` passed 113 tests with three live skips.
- Versioned each selection. Opening the catalog fetched current records. Changes between selection and submission returned 409. [Audio guide](docs/AUDIO.md#check-both-voices) added SQL for checking both voices, replacement and insertion. Existing slices kept their original text and recording.
- `TEST_S3_DOCKER=1 QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q --tb=short -rs` passed 470 tests and 19 subtests with three live synthesis skips. Restore and Ruff/mypy passed. Isolated PostgreSQL 18 verified 0028 → 0029 → 0028 → 0029. Replacing one text left only its two links pending and 38 ready.
- Ran `npm ci` in both packages, `scripts/client.sh` and `scripts/check_sdk.sh`. Reviewed generated contract and types. Passed web checks, 70 tests, build, bundle and nine Chromium scenarios via `scripts/qa.sh browser tests/table-fortunes.spec.ts tests/writers.spec.ts --project=chromium`.
- Restored the local temporary 0025 database in Compose with `pg_dump -Fc` and `pg_restore --single-transaction`. All 24 tables matched. Corrected comparison quoting and checked the empty 0028 queue separately. Stopped old local processes and ran `uv run --locked alembic upgrade 0029` and `uv run --locked alembic current`. Existing data stayed intact. With synthesis and file writes disabled, linked 20 Lora and 20 Yavor recordings. Restarted API and worker, confirmed readiness directly and via Vite with `curl`, and home returned 200. Removed the temporary copy and comparison files from container memory.
- Kit and diff passed. No real email or GlasLab requests. Neon 0029 and rollout through `main` still required approval and a verified backup.

## 31 December 2026 · Ten fortunes and contributor attribution

- Checked branch, remote, schema and catalog. No local events, proposals for older fortunes or queued mail. Preserved IDs for 4, 5, 7 and 14. Added six texts with new codes to both seed catalogs. Used `uv run --locked python` and `catalog_recording` to reuse eight MP3s, generate 12 via GlasLab and verify format and duration of all 20.
- `fortune_origin` had disallowed retaining both catalog and contributor links. Migration 0030 enabled attribution. Protected built-ins against personal edits and decoupled shared recording selection from authorship. The common archive/email query sorted draws by time, hid recipients before the deadline and kept undrawn fortunes visible on the site. Updated both email layouts and plain text. `scripts/client.sh` added archive `recipient_name`.
- First full local S3 and real MP3 run passed 465 tests. Updated five stale contract and count expectations. `TEST_S3_DOCKER=1 QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q --tb=short -rs` then passed 470 tests and 19 subtests with three live skips. `scripts/qa.sh restore` passed.
- Rehearsed 0029 → 0030 → 0029 → 0030 and catalog replacement on a local `pg_dump -Fc` copy verified with `pg_restore` and 26-table comparison. Paused local API and worker, checked the database, ran `uv run --locked alembic upgrade 0030` and replaced 16 texts with six in a transaction. Preserved four selected IDs and the other 23 tables. `/api/v1/ready` also passed through Vite. Prepared a private HTML player, ZIP of 20 verified files and sample mail with fictional names.
- Passed `scripts/check_sdk.sh`, npm checks, 70 tests, build, bundle and 36 Chromium scenarios. Screenshots exposed a dark background behind the name and an unreadable menu button before feedback dialog loading. Scoped recipient row styles and moved button styling into menu styles. Updated product rules and pre-draw explanation.
- Two further Chromium runs passed nine and ten checks. Reviewed phone and wide layouts. Removed 32 unreferenced local MP3s and kept the earlier ZIP. `QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q tests/test_audio.py::test_full_catalog_playback_without_synthesis tests/test_recaps.py` passed 11 checks. `scripts/restore_check.sh` restored 0030 with ten fortunes. Compared results and removed the temporary copy. Kit and diff passed. No real emails. Production needed separate approval for both migrations, recording transfer and an explicit catalog update.

## 31 December 2026 · New two-line fortune 9

Confirmed the player number and both seed codes. Updated only `bg-235` in both JSON files and via guarded `UPDATE` using `docker compose exec` on local 0030. Kept its ID and split the text across two lines. Kit and diff passed.

The local worker regenerated only those two readings. Verified them with FFmpeg and compared all 20 recordings with the database, HTML player and new ZIP. The other 18 matched the previous archive. Updated sample email. With `QA_CATALOG_DIR` set, both synthesis-free playback and concurrent catalog edit tests in `tests/test_audio.py` passed. Local change only. No migration needed.

## 31 December 2026 · Production preparation for 0029 and 0030

- After approval, `git status`, `git remote`, `git fetch` and `git diff` confirmed `d2d4579` three commits ahead of `main`. Opened [PR #4](https://github.com/HHristov22/fortune-bite/pull/4) excluding prior local rollout notes.
- Verified Alembic revisions, direct TLS target, Neon identity, live `main` at `7446f54`, domain, fra1, three Vercel schedules, unchanged firewall and public routes via `scripts/verify_routes.py`. All 17 data checks passed on 0028. Initial pronunciation comparison detected the stored spoken form of the Bulgarian railway abbreviation. Compared every text and reading with the prior catalog. No slice or proposal referenced the 16 texts slated for removal. Eight private recordings matched.
- Created an encrypted 0028 backup with a separate key via Vercel CLI and PostgreSQL 18. All 25 tables matched after `pg_restore`. Rehearsed 0028 → 0029 → 0030, rollback to 0028, reapplication and the ten-fortune catalog with 20 links. All data outside version and catalog stayed intact. Removed temporary container. Uploaded only the missing 12 MP3s without overwriting. Checked all 20 against originals, ZIP and range reads. No new synthesis. Kit and diff passed.
- [PR #4](https://github.com/HHristov22/fortune-bite/pull/4) had no objections or conflicts. Traffic stayed live on 0028 pending required verification of `d2d4579`.
- Around 01:55 on 31 December Vercel still served `7446f54` on Neon 0028. Site and mail configuration checks passed. GitHub verify was still pending without a published job log. Only `maintenance_runs` had changed. Made a fresh encrypted backup, verified restore of 25 tables and rehearsed both migrations and the catalog again. Kept traffic active until verification passed.

## 31 December 2026 · Merge and deployment of 0029 and 0030

- [Verify](https://github.com/HHristov22/fortune-bite/actions/runs/52863511047/job/163650761187) passed on `d2d4579`. Git, Vercel and Neon comparisons confirmed only `maintenance_runs` had changed. Made a fresh encrypted 0028 backup with separate key. Restored all 25 matching tables in isolated PostgreSQL 18 and rehearsed upgrade to 0030, rollback to 0028, reapplication and catalog update.
- Waited for the temporary Vercel rule to propagate and for home, health, ready and status to return 403. Confirmed no active operations, all 20 MP3s present and database parity with the backup. Ran `alembic upgrade 0030` and `alembic current` over direct TLS. Applied 0029 and 0030. Replaced only the 16 unused catalog texts with six new ones including the final revision of 9. Linked Lora and Yavor for all ten fortunes. All 26 tables matched rehearsal and 17 integrity checks passed.
- Merged [PR #4](https://github.com/HHristov22/fortune-bite/pull/4) as [bb1436f](https://github.com/HHristov22/fortune-bite/commit/bb1436ffb570e49ceaed12d0b4fc374c2565fb3d). The `main` tree matched `d2d4579`. Updated local `main` via `git fetch` and `git switch` preserving unpublished notes.
- Vercel automatically built `main`. Confirmed `READY`, public domain and three schedules on the same deployment in fra1 before removing the temporary rule. No custom rules or drafts remained. After resuming traffic, route, header, mail configuration and all 27 JS/CSS comparisons passed.
- Read-only checks confirmed active 0030 with no differences from rehearsal. Verified 20 links for ten fortunes, exact texts and readings, MP3 content and range playback. No Production test mail.
- Matched ten more fonts, icon and sharing image to the local build. The GitHub audio schedule was active but had no automatic run on the new commit by 02:08 Sofia time. Triggered [the same job from main](https://github.com/HHristov22/fortune-bite/actions/runs/52867793820) once without changing the schedule. Vercel logged HTTP 200 at 02:08:18 and Neon recorded completion at 02:08:24 without errors. Only `maintenance_runs` differed from rehearsal. No active audio jobs or failed recaps. `scripts/check_kit.py` and `git diff --check` passed. Rollout notes remained local.

## 1 January 2027 · English documentation and Bulgarian project overview

- Checked `git status --short --branch`, `git remote -v` and `git log -2 --oneline`. The working tree was clean. Created `docs/english-docs-bg-readme` from local `main` at `6a745a1`, including the unpublished production notes. The sandbox initially blocked the ref write. Retrying `git switch -c docs/english-docs-bg-readme` with permission succeeded.
- Counted 37 Markdown files with `git ls-files`. Read the project and app instructions, recent deployment history, README and documentation checker. Next, separate local setup from the project overview, rewrite the other guides in English and check all cross-references.
- Rewrote the Bulgarian README around the people, purpose and steps of a shared celebration. Moved setup, demo restore and developer links to [local development](docs/DEVELOPMENT.md). Rewrote the root and app instructions, nested READMEs and SDK guide in English. Compared examples with the web routes, table form and catalog request. The first `python3 -B scripts/check_kit.py` run found two links to headings still awaiting translation in the product and deployment guides. Recheck after the guide updates.
- Rewrote product, interface, architecture, data and API guides. The second `python3 -B scripts/check_kit.py` run passed for 38 documents, six registered voices and ten seed fortunes. Checked the account, invitation, history and audio routes against the FastAPI routers and the generated OpenAPI schema. Next, complete the voice guide, plan, source index, UI terminology and historical material.
- Merged the English history, preserving all 96 original headings in order and the local rollout record. Rewrote the architecture and audit reports, deployment, testing, audio, infrastructure and feedback guides. Marked earlier pilot prompts as historical. Cross-checked the 75 documented method and path pairs with `packages/api-client/openapi.json`. All matched. Linked the English UI wording guide to the Bulgarian components and checked the current theme and home page. Next, finish the changelog and run repository-wide link and language checks.
- Completed the English changelog, restored the exact historical test commands and refined the Bulgarian README example. All 37 original Markdown files were rewritten and one developer guide was added. Only the root README contains Cyrillic. All 96 historical work log headings remain, followed by this entry.
- Final local checks passed. `python3 -B scripts/check_kit.py` covered 38 guides, six voices and ten seed texts. `python3 -B -m unittest discover -s scripts -p 'test_*.py'` passed ten tests. `git diff --check` reported no whitespace errors. An offline Python scan checked 609 local links including 53 heading references, table layout, inline code, language and all 75 OpenAPI operations. No application, schema or generated files changed. No live services were contacted. The next step is a local documentation commit and a clean-tree check on this branch.

## 2 January 2027 · English README

- Checked `git status --short --branch` and `git remote -v`. The branch was clean at `454a25a`. At the owner's request, rewrote the root README in English, explained the Bulgarian banitsa tradition and preserved the app link, illustration and developer references. Updated the language rule and changelog. The interface and work reports remain in Bulgarian.
- `python3 -B scripts/check_kit.py` and `git diff --check` passed. A Python scan of `git ls-files -- '*.md'` found no Cyrillic in the 38 Markdown files and confirmed the README links and image match the previous revision. No blockers. Next, commit locally and verify the working tree.

## 2 January 2027 · Illustrated README walkthrough

- Checked `git status --short --branch`, `git remote -v`, the current README, app instructions and the Playwright helpers. The working tree was clean at `d2c9a0f`. `docker compose ps` confirmed local PostgreSQL and Mailpit were running. Next, capture the four walkthrough steps in Chromium using disposable accounts, an isolated database and text-only fortunes.
- Ran a temporary Playwright walkthrough with `scripts/qa.sh browser` on Chromium, saving documentation captures separately from test results. The scenario passed with two disposable accounts, a real local invitation, a custom fortune and a confirmed draw by the guest. The test database was removed by the QA script. No invitation code, email address or account handle appears in the selected images. No external mail or synthesis was used.
- Inspected the captures and removed the temporary test file. Added five high-resolution PNGs to `docs/screenshots/` and placed them under four numbered README headings. The last step pairs the banitsa with the opened scroll. Next, check the rendered layout, image references and local documentation tests.
- The first offline preview showed small form labels on phones. A second isolated Chromium run passed and captured the single-column form and a clearer view of the scroll. The README now uses a mobile image for the first step up to 560 px, with the desktop form as fallback. Removed the temporary capture script. The walkthrough displays five screenshots from six PNG files.
- Rendered the Markdown locally with markdown-it and loaded it in Chromium at 320, 390, 768 and 1000 px. Verified image decoding, alternative text, the narrow and wide variants, and no horizontal overflow. All six file paths resolved. Both isolated Playwright runs passed, as did `python3 -B scripts/check_kit.py`, all ten tests in `python3 -B -m unittest discover -s scripts -p 'test_*.py'` and `git diff --check`. No app files changed. Next, commit the README, images and log on the local documentation branch and verify a clean tree.

## 2 January 2027 · Sharing a banitsa across distances

- Checked `git status --short --branch` and `git remote -v` on a clean tree at `ecd19a3`. Reworked [Why share a banitsa?](README.md#why-share-a-banitsa) to lead with families and friends celebrating far apart. The Sofia and London example connects the shared draw to the wish shown in the screenshots.
- `python3 -B scripts/check_kit.py` and `git diff --check` passed. The walkthrough, images and application are unchanged. No blockers. Next, save the README and log in a local commit and verify the working tree.

## 2 January 2027 · README copy edit

- Checked `git status --short --branch` and `git remote -v` on a clean tree at `03f279d`. Edited the English introduction, audience description, four steps and image descriptions. Moved the midnight recap and audio details into the walkthrough so the section on celebrating across distances ends with the family joke.
- `python3 -B scripts/check_kit.py` and `git diff --check` passed. A Python comparison with `git show HEAD:README.md` confirmed that all link and image targets stayed the same. All four steps have screenshots and all six screenshot files exist. No blockers. Next, commit the README and log locally and check the working tree.

## 2 January 2027 · Documentation pull request

- Checked `git status --short --branch`, `git remote -v` and `git fetch origin main`. The branch was clean at `2859ec6`, six commits ahead of the base. Only Markdown and screenshots changed. `git diff --check origin/main...HEAD`, `python3 -B scripts/check_kit.py` and all ten tests in `python3 -B -m unittest discover -s scripts -p 'test_*.py'` passed.
- At the owner's request, checked for an existing PR with `gh pr list`, pushed with `git push --set-upstream origin docs/english-docs-bg-readme` and opened [PR #5](https://github.com/HHristov22/fortune-bite/pull/5) against `main` with `gh pr create`. No blockers. Next, push this log entry and verify the PR head against the local commit.
