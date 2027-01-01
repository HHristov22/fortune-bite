# FortuneBite data and retention review

26 December 2026 · Neon Production · schema 0012

This historical review covers revisions 0012–0013. See the [later table inventory](TABLE-REVIEW.md) and [current data model](04-DATA.md) for subsequent changes.

## Changes in revision 0013

The assessment below describes 0012. After [migration 0013](../apps/api/migrations/versions/table_access.py), new accounts had a null email and an optional one-time recovery key. Only the key digest persisted until replacement, use or account deletion. Older accounts still used email for sign-in and recovery. The roles were `owner` and `member`. Both could invite others. Once a served banitsa closed, all active members could read the texts and play ready recordings for up to 90 days. The shared archive omitted recipients. Personal history kept its own retention rules.

## Membership and draws

**Membership alone qualified a person to draw.** Every active member of an unarchived group could draw from any open event with ready pieces, even after joining late. There was no separate enrollment or guaranteed share. With two pieces for five people, one person could draw both. The UI showed actual availability.

Only contribution rights were configurable. “Only me” covered the host who chose it while still a host. “Everyone in the group” followed active membership. “Selected people” included only explicitly named active members. If the last selected author left or the sole writing host lost the role, another host had to change the setting. Permissions never expanded automatically. Rejoining restored ordinary access without any earlier individual writing grant.

## Changes in revision 0012

- [Migration 0012](../apps/api/migrations/versions/membership.sql) dropped `event_participants` after checking legacy lists. Production had no entries. Other installations needed a backup because membership could not reconstruct the lists. Rolling back only the deployment to a client or API requiring that table was unsafe.
- Two composite foreign keys tied each draw, event and membership to the same group. A trigger checked active membership on write. The session identified the user. The [API](https://github.com/HHristov22/fortune-bite/blob/28c7b7c7d528a8511ee9f50f9aaea0e0d455a1a4/apps/api/draws.py) checked time, status, availability and retries under lock. Future clients had to respect the same rules.
- A removed member kept the personal text but lost group and audio access. Their piece stayed allocated. On rejoining, previous draws on accessible events counted again. The people counter included current active members who had drawn. The piece counter included draws by former members too.
- [Account closure](https://github.com/HHristov22/fortune-bite/blob/28c7b7c7d528a8511ee9f50f9aaea0e0d455a1a4/apps/api/auth.py) required transferring even archived groups with other active members. It removed explicit writing rights and omitted the link to the closed author in future personal copies.
- [Audio processing](https://github.com/HHristov22/fortune-bite/blob/28c7b7c7d528a8511ee9f50f9aaea0e0d455a1a4/apps/api/audio_worker.py) checked the group on claim and completion. Archiving stopped new processing. Text already sent could not be recalled. [Settings](https://github.com/HHristov22/fortune-bite/blob/28c7b7c7d528a8511ee9f50f9aaea0e0d455a1a4/apps/api/events.py) blocked enabling audio once a text-only event contained original contributions. Hosts had to choose audio before collecting texts or start a new event.

## Visibility at the time of review

| Viewer | Visible data | Limits |
|---|---|---|
| Visitor | Home, sign-in and registration | No group list or address book |
| Active member | Other members’ first and last names, avatar, @username and total pieces drawn | No middle name, email or mapping between another result and its recipient |
| Author | Own texts and event state | The session supplies authorship. FortuneBite signs catalog entries |
| Host | Texts and authors for moderation, active member and participant counts | Advance access to content without a recipient breakdown |
| Recipient | Personal text copy, source, group, event and date | Playback requires continued event access |
| Database operator | Can match recipient and text in SQL | Restrict administrative and backup access outside the app too |

With one fortune, a small group or close observation of counters, someone could infer results. The app made no anonymity guarantee. People could put names and other personal details in titles or free text. Closing the author's account left that content in other people's saved fortunes.

## Inventory of 21 application tables and the schema version

Access expires at request time. Physical deletion may wait for the next successful [maintenance run](https://github.com/HHristov22/fortune-bite/blob/28c7b7c7d528a8511ee9f50f9aaea0e0d455a1a4/apps/api/housekeeping.py). Batches are bounded and failed storage deletions retry. Backups and external providers can retain copies longer.

| Table | Purpose | Retention and concerns at revision 0012 |
|---|---|---|
| `users` | Three required names, email, unique @username, avatar number, Argon2id hash and activity | Until closure. Names and email are replaced and the password removed. A technical UUID still links older rows, so anonymity is incomplete |
| `sessions` | Per-device token and CSRF digests, account and activity | 168 hours idle. Cleanup removes expired and revoked sessions. Signing out revokes access immediately |
| `otp_challenges` | Email, purpose, code HMAC, attempts, expiry and recovery link | Valid for 10 minutes. Cleanup 24 hours after expiry. Consider removing email immediately after use |
| `rate_limits` | Opaque key, count and window end | Clean up after the window. No need for long-term IP history |
| `groups` | Name, category, voice and archive status | No automatic end. The new UI no longer needs legacy count and mode settings |
| `memberships` | One group and account pair with role and status | Mark removed on departure. Keep historical links while dependent rows exist. No general cleanup policy afterwards |
| `invites` | Shared code digest, limit, usage and expiry | Clean up seven days after closure or expiry. Keep codes and QR images out of logs |
| `personal_invites` | Recipient, sender, group and response | One pending per pair. Same seven days. Remove on either account's closure |
| `events` | Group, title, state, version, timestamps, audio and writing policy | 90 days after closure. Unpublished events can persist indefinitely. `target_count` and `source_mode` duplicate derived values |
| `event_writers` | Explicitly selected authors | Until policy change, member removal or event cleanup. Irrelevant to draw access |
| `builtin_fortunes` | Stable catalog, text and optional distinct pronunciation | 210 active entries. Deactivate to preserve previously drawn texts |
| `fortunes` | Event copy, author or catalog source, duplicate key and version | Until event cleanup. Maximum 200. Avoid storing identical spoken and display text twice |
| `draws` | Piece, recipient, event, group, request, time and visibility | Until event cleanup. Unique fortune per event and request per recipient per event. Hiding preserves allocation |
| `personal_fortunes` | Independent copy of text, date, title, group name and source | Until recipient deletion or account closure, independent of event existence. No email, full identity, MP3 or URL copies |
| `voices` | ID, name, active status and last appearance in GlasLab | Last valid catalog. A missing voice must never silently change a selection |
| `audio_assets` | State, version, duration and private MP3 key | Superseded versions expire in 72 hours. Active files last until event cleanup. Personal playback goes through the API |
| `jobs` | Attempts, short lease, status and error code | Clean successful and canceled jobs after 24 hours. Keep failures for retry or until asset removal |
| `retired_objects` | Detached file keys for safe deletion retries | Until successful deletion. Verify the object before purging an old key |
| `audit_log` | Actor, group, event, action and time | 90 days. Exclude fortune text, passwords and codes. IDs remain sensitive |
| `maintenance_runs` | Latest job result, time and aggregate counts | Replace on next run. Monitor gaps externally as history is bounded |
| `worker_leases` | Prevent concurrent execution | Release on completion. Reclaim after five minutes |
| `alembic_version` | Schema revision | Technical only. Revision 0012 |

## Data outside the application

- Neon PostgreSQL stores operational rows and personal copies. Private S3 holds MP3s and samples. Database access alone cannot verify file existence or recoverability.
- With audio enabled, GlasLab receives the spoken text and synthesis settings. Authors may include personal data. Text-only mode suits sensitive wishes. External log retention was unverified.
- With Gmail enabled, Google processes the destination and code email. Check retention in the dedicated account's sent folder. Deleting challenges in Neon leaves provider copies intact.
- Resend likewise receives the address and one-time code message. The database keeps a code digest. A protected Vercel variable alone cannot confirm key validity or delivery. The [test sender](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain) limits recipients to the account owner.
- Check Vercel, backups and provider logs separately for addresses, URL parameters, invite codes and retention. Exclude request bodies, cookies, authorization headers and audio from diagnostics. The pre-GlasLab local backup is outside Git, separate from the live database, and needs its own retention and disposal decision.

## Follow-up priorities at the time

1. **Before opening access**, verify the sender and delivery, restrict operator access, document backup retention and rehearse isolated recovery including S3. Plan how to reapply deletion requests made since the backup. Exclude stale sessions and valid codes from recovery.
2. **Before content accumulates**, flag abandoned collections, ownerless archives and processing failures. Consider review after 90 idle days with 30 days to respond. This needs a last-modified timestamp. No automatic deletion was introduced. A sole owner could archive a group with no other members and close the account, leaving no active owner.
3. **Local checks for revision 0015** covered removal of legacy table settings, duplicate activity and redundant author, source and code-purpose fields. Production was still on 0013 at that follow-up. See the [later inventory](TABLE-REVIEW.md).
4. **As usage grows**, monitor queue size and age, cleanup errors and last success. Measure group, counter and history queries with representative data before adding indexes. Avoid persistent per-member counters and MP3 copies in history.

## Evidence and limits

The [read-only SQL review](../scripts/data_review.sql) used one query with a restricted role and short timeout. Its then-current version returned 15 aggregates including expired drafts and partial maintenance failures without names, keys, emails or texts. The consolidated report was verified locally. See the [table review](TABLE-REVIEW.md) for related measurements. Investigate stale collections, unfinished tasks and delayed Cron runs before taking any action.

Production held 210 active catalog fortunes, six active voices and one latest maintenance report. There were no accounts, groups, events, draws, codes or personal copies. Those counts establish the initial state only. Checks with related records used a [populated migration](../apps/api/tests/test_data.py), [concurrent requests](../apps/api/tests/test_draws.py), [browser scenarios](../apps/web/tests/writers.spec.ts) and a temporary database restore with 15 draws. No test used Production user records.

## Personalized email

The mail provider receives the address, code, first name and selected avatar as an embedded image. The message omits middle and last names and tracking links. No extra database row records the email. Both provider and recipient may keep copies beyond code expiry.
