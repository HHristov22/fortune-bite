# FortuneBite project review

## Follow-up at revision 0021

The local build now picks a random active guest when ownership changes, lets users inspect and delete drafts, releases unverified addresses and groups new invite notifications. The audit log records closure and transfer. Archive pages hold ten entries. Activity refreshes the session at most once every 30 seconds, so the server timestamp can lag browser activity by up to 30 seconds.

We verified both backup restores, an isolated upgrade to 0021, protection on `main` and disabled S3 versioning. [Benchmarks](BENCHMARKS.md) cover archive queries, 200 texts and concurrent changes. Deployment approval, actual scheduler delay, Neon costs and physical device checks were still outstanding. See the [work log](../PROGRESS.md) for later results.

## Original assessment before the changes

27 December 2026 · Local code · schema 0019 · temporary PostgreSQL 17 and Mailpit

The latest recorded Production confirmation was `57c2786` at revision 0015. This review excluded cloud settings and Production data.

**Suitable for a local pilot.** Before release, demonstrate recovery of 0015, verify the exact commit and show that queues run with every page closed. Otherwise recordings could wait hours while the app appears healthy.

## Fixes verified during the review

- Both illustrated cards stay above the list even when tables exist. The leave dialog title wraps independently and the close button has a 44 px column. The red delete-account button opens a separate confirmation requiring the current password.
- The [counter](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/groups.py) checks membership and verifies that the banitsa belongs to the table. The UI sends one banitsa UUID. With two identically named tables, the same members and three identically named events, the test returned separate counts of 2, 1 and 3. A mismatched event returned 404 even for a member of both tables.
- The table card, event list and counter share ordering. The most recently served open banitsa comes first even if it started as the oldest draft.
- [Personal history](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/draws.py) had exposed subsequent renames of tables and former guests. Leaving or removal now hides the current name and preserves personal text. Rejoining restores visibility.
- The [confirmation dialog](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/web/src/Events.tsx) warns that closing a voiced banitsa early deletes recordings. Closure permissions stayed the same.

## Release priorities at revision 0019

| Priority | Risk | Recommended verification |
|---|---|---|
| 1. Schema | [0018](../apps/api/migrations/versions/moderation.py) drops author lists and moves restricted modes to approval. [0019](../apps/api/migrations/versions/references.py) changes personal history and revokes access to closed recordings. The [API](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/main.py) expects 0019. Rolling back code alone leaves an incompatible database. | Follow the [deployment plan](DEPLOYMENT.md). Rehearse on a protected copy of 0015. Compare personal fortune counts and contents, verify legacy modes, reconcile the file backup and time recovery. Stop writes and workers and confirm the recovery point before migration. |
| 2. Release controls | [CI](../.github/workflows/ci.yml) runs on push and pull request. [Vercel](../vercel.json) allows Git deployment from `main`. These files alone cannot prove a failing commit will be blocked. | Require a successful check of the exact revision before merge. Verify branch protection and matching GitHub and Vercel SHAs. Keep deployments exclusive to `main` and test data out of real accounts. |
| 3. Pending recordings | [Processing](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/audio_worker.py) stops when GlasLab throttles it. A [retry](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/housekeeping.py) has a due time but may have to wait for daily maintenance with browsers closed. The persistent local worker masks this risk. | Schedule bounded work independently. Simulate a temporary failure with no open pages or local worker. Report the oldest overdue job and time to playable audio. |
| 4. File deletion | [One batch](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/audio_lifecycle.py) handles 500 keys. Successful deletion of 500 of 600 can hide a backlog. Repeated failures near the front can delay other keys. API access and physical deletion require separate checks. | Bound batches by time, defer retries for failing keys and report count and age of remaining objects. Test 600 objects with partial failure, check storage versioning, both midnight schedules and daylight saving transitions. |

## Product decisions proposed at the time

1. **Identity and recovery.** [Registration](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/auth.py) reserved a unique email without proof of control. A typo could block the rightful owner. Keep password sign-in, offer verification after registration and show recovery readiness. Allow the rightful owner to release an unverified address without gaining account access. Test old and new accounts, typos and concurrent requests.
2. **Shared rights and irreversible actions.** Any member could [archive the table](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/groups.py), revoke codes and [close the banitsa](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/events.py). Restoring a table left invitations revoked. The proposal retained equal rights while showing the name, remaining pieces and impact on everyone at confirmation. Record the actor in `audit_log` without texts or allocations.
3. **Ownership transfer.** Creators had to archive their tables before account deletion, risking the group's access. Consider transfer with acceptance by an active guest. Change both roles in one transaction and enforce exactly one active owner.
4. **Counters.** Only active members appear. Departing members' pieces stay allocated, so visible counts can total less than all draws. Never release a piece after departure or history deletion. Use date and status for identical names. Add a short identifier if users struggle with names and times matching to the minute.
5. **Invitations.** A code admitted unlimited people for 24 hours. Sending and generating shared 15 actions per minute. The [stream](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/inbox_stream.py) signaled a refresh and the [client](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/web/src/InvitationNotice.tsx) checked the list after disconnects. Only the first simultaneous invite appeared. Summarize them and test network changes, two tabs, sign-out and resuming from the background. Avoid promising vibration with the app closed.

## Data and access

- **Keep the [23 tables](TABLE-REVIEW.md).** The table sets membership, the banitsa sets rules and each piece preserves origin. Operational draws prevent duplicate allocation. Separate personal history lets saved texts survive cleanup.
- **References and privacy.** UUIDs link rows. Check authorization on every action. Text fingerprints detect duplicates. Display and synthesis require readable text. Restrict backup and log access, test leaving and rejoining after cleanup and exclude names, codes, content and dynamic IDs from analytics.
- **Retention.** [Expired drafts](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/housekeeping.py) stay locked. Text measurements miss pending proposals and undated drafts never expire. Report their age and size separately. First let creators review, copy or remove them. Deadline changes and automatic deletion need a separate decision.
- **Sessions.** Keep server checks, per-device sessions, write protections and rate limits. The [activity hook](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/web/src/useActivity.ts) also sends a request 750 ms after a burst. Pauses while typing may cause many writes. Measure before optimizing. Test the 168-hour boundary in two tabs and on two devices. Background refresh must never extend a session.
- **Public page.** The [HTML](../apps/web/index.html) sets a title and icon. Add a short description and sharing image to the home page only. Check framing and content policies on the real host, starting with reports of blocked audio, fonts and analytics. This review did not measure cloud headers.

## Quality, performance and cost recommendations

| Area | Proposed work |
|---|---|
| Draws | Keep server selection, per-banitsa locking and retries by `request_id`. [Tests](../apps/api/tests/test_draws.py) cover 100 retries and 100 users. Measure p95 with realistic latency and concurrent additions, draws and closure. |
| PostgreSQL | The [list](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/events.py) recalculates [availability](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/stock.py) for every event including past ones. Limit the first archive page and load more on demand. Check plans and query counts at 1, 10 and 100 events before adding indexes. |
| Synthesis | [Preparation](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/audio.py) can make three writes per piece under lock, about 600 operations for 200 pieces. Batch and compare the same 200 texts. The [file check](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/api/audio_worker.py) also queries each candidate separately. Save progress across interruptions. |
| React and API | [Broad refreshes](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/web/src/api.ts) touch nearly every active query. Use precise table, event and history keys. Stop polling immutable archives and keep shared counters current across devices. Generated types cover data shapes while route strings are manual. |
| First load | The local [logo](https://github.com/HHristov22/fortune-bite/blob/d4765a8fea3b808f400b7ea611dfc6153f0f87c9/apps/web/src/Logo.tsx) was about 1.2 MB and main JavaScript about 124 kB gzipped. Prepare a smaller navigation asset, check legibility at double pixel density and measure first paint on slow mobile connections. |
| Accessibility | Test dialog focus restoration, counter announcements, controls at 200% zoom and reduced motion with keyboard and screen reader. Keep both cards and add a shortcut to My tables for long lists. Verify on physical phones too. |
| Maintenance | Keep one API and external GlasLab. Split large modules by action as they change. Add temporary S3 to CI and run a separate controlled GlasLab test. Track the TestClient warning and verify compatibility at the next upgrade. |
| Monitoring and cost | Track audio readiness, failures, oldest queued deletion, daily maintenance, active LISTEN connections and requests per open table. Use bills to measure cost per voiced banitsa and active evening. No billing data was available for an estimate. |

## Scope

Local checks covered code, migrations through 0019, an isolated temporary restore, SQL indicators, browsers and remote GlasLab synthesis with test texts. The [work log](../PROGRESS.md) documents runs. Physical devices, real cloud limits, deployment settings and coordinated recovery of Neon and private files remained open. Recommendations outside the verified fixes were proposals.
