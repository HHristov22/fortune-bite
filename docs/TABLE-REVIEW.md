# FortuneBite tables at schema 0023

At the time of this review the local schema had 23 tables including `alembic_version`. The last confirmed Neon revision was 0015 with 22 tables. See the [deployment guide](DEPLOYMENT.md) for subsequent migrations.

| Table | Purpose at revision 0023 |
|---|---|
| `users` | First, middle and last names, private email and verification status, gender, @username, avatar number and password hash. Legacy accounts supply missing fields after sign-in. |
| `sessions` | One session per device, with token digests, last activity, expiration and revocation. |
| `otp_challenges` | Signed one-time codes to verify an email from the profile, release an unverified address or recover an account. Release also requires a browser-bound digest. Rows reference an account by ID without copying the address. |
| `rate_limits` | Hashed key, attempt count and start of the next window. Sending invitations and generating codes share 15 attempts per user per 60 seconds. Each sender also gets six attempts per recipient in 10 minutes. |
| `groups` | A shared table, its name, type and initial voice. Owners can edit the name and type. `archived_at` identifies legacy archived tables the owner can delete. |
| `memberships` | Table and user IDs, status and role. Read gender from `users` for display. Each active table has exactly one owner. Ownership can pass to an active guest. |
| `invites` | HMAC of a shared code, creator ID and table ID. New codes allow unlimited guests for 24 hours. Older codes retain their original terms. |
| `personal_invites` | Table, sender and recipient IDs, expiration and response. Changes trigger a notification after commit. |
| `events` | One primary banitsa per table, with a deadline, state, contribution rules and voice settings. A partial unique index excludes [legacy events](04-DATA.md#one-table-per-event) marked `legacy_extra = true`. |
| `fortune_proposals` | Guest proposals replace the `event_writers` list. Original texts keep their author. For catalog suggestions, `builtin_id` identifies the entry and `user_id` the guest. Rejection or withdrawal deletes the proposal. |
| `builtin_fortunes` | Shared catalog of 20 active texts. Existing fortunes keep their references to older entries. |
| `fortunes` | A piece with an author or catalog ID and text specific to that event. A drawn piece's text is immutable. |
| `draws` | Maps a piece to its recipient. Repeating a request returns the same result. A new request may allocate another available piece. |
| `personal_fortunes` | History links to each piece by `event_id` and `fortune_id`. It keeps the text after event cleanup. Deleting a history item never returns the piece to the pool. |
| `archived_occasions` | One title and table reference per removed event with remaining personal texts. A legacy table name survives only for previously deleted events without a reliable table ID. |
| `voices` | Supported voices and their GlasLab IDs. |
| `audio_assets` | Metadata and private object keys for MP3 versions. Closing an event removes these rows and the synthesis jobs. |
| `jobs` | Synthesis queue, attempts and status for accepted fortunes only. |
| `retired_objects` | File keys awaiting confirmed deletion. Failed attempts retain the count and next retry time. |
| `worker_leases` | Temporary leases that keep workers from running the same job twice. |
| `maintenance_runs` | Latest maintenance report, including partial failures and progress through the file scan. |
| `audit_log` | Access, moderation and closure actions for 90 days. Deleting a table removes its audit entries. |
| `alembic_version` | Applied schema revision. |

## Access and retention

Each personal fortune URL uses the draw UUID. Every request checks the recipient against the session. Public labels are resolved at read time. Names, addresses and text needed for display remain readable in their primary tables. A hash of normalized text detects duplicates. Foreign keys enforce relationships and permissions govern each action.

Active members can read the shared text archive until cleanup 90 days after closure. Permanent deletion by the owner removes that archive immediately. Personal texts survive leaving or deleting a table. Audio stops at closure, including when a draft expires. The [aggregate review](../scripts/data_review.sql) covers 17 indicators.

### Measure drafts without deleting them

Run `uv run python -m housekeeping --measure-drafts` from `apps/api`. It reports banitsa and text counts, bytes of display text and additional spoken text, and the size of available recordings including older versions with keys. The estimate excludes indexes and PostgreSQL overhead.

The command makes one metadata request per file after the transaction ends. A positive `missing` or `unavailable` count means the size is partial. S3 requests may incur charges. Daily maintenance skips this measurement.
