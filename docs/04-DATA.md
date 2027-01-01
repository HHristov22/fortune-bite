# Data, attribution and transactions

The [Alembic migrations](../apps/api/migrations/versions/) define the runtime schema. Check the API's [supported revisions](../apps/api/presentation/routers/operations.py) before starting a service. Revision numbers below mark when each feature was introduced.

## Midnight email

[Revision 0028](../apps/api/migrations/versions/fortune_recaps.py) excluded events that had already closed or expired. When automatic closure records `closed_at = ends_at`, the [recap worker](../apps/api/data/jobs/recaps.py) processes up to 100 events per transaction. It clears `events.recap_pending` and creates a `recap_outbox` row per recipient. For a returning guest, `memberships.rejoined_at` marks the start of the latest membership. A role change leaves it intact.

The key is `(event_id, user_id)`. Two foreign keys require the event and membership to belong to the same table. The queue contains no addresses, names or fortune texts. Before every send, the worker rechecks membership, account and verified email. It orders draws by `drawn_at, id` and reuses one message body per event within a batch. Deleting the event removes its queue.

Workers claim rows with `FOR UPDATE SKIP LOCKED` and a three-minute lease per delivery. They send outside the transaction. Temporary failures allow up to five attempts within 20 hours of row creation. An ambiguous SMTP outcome sets `unknown` and stops retries. Daily maintenance removes terminal rows 48 hours after creation. Finish pending deliveries before downgrading to 0027.

## Notifications

[Revision 0027](../apps/api/migrations/versions/table_notifications.py) added six triggers to the existing invitation channel without changing stored data. A downgrade removes only those triggers and their function. Verify the revision, backup and restore using the [deployment procedure](DEPLOYMENT.md).

Text and proposal changes must increment the event version in the same transaction. The `events` trigger watches that version. Draws and recording readiness can change without a version increment, so they have separate signals. Membership, table names and visible participant details also trigger notifications.

## Fixed deadline

[Revision 0026](../apps/api/migrations/versions/immutable_deadline.py) left existing values intact. The first value of `events.ends_at` lasts for the event's lifetime. The `event_deadline_fixed` trigger rejects changes and resets to `NULL`. The API accepts a date only on creation or for a legacy draft with no date. The selected day runs until the next midnight in `Europe/Sofia`. On early closure, `closed_at` records the actual close time and starts the cleanup period.

## Tables and relationships

The [reference schema](../reference/schema.sql) describes the original 16 tables. Since M1 the migrations define the actual indexes, foreign keys and attribution functions. The [psql check](../reference/check.sql) is for test databases only and ends with `ROLLBACK`. Never apply the reference SQL alongside production migrations.

| Area | Tables and purpose |
|---|---|
| Authentication | `users`, `otp_challenges`, `sessions` hold personal details, handles, one-time challenges and revocable sessions. |
| Membership | `groups`, `memberships`, `invites`, `personal_invites` represent unique group and account pairs, codes and recipient-specific invitations. |
| Events | `events` and `fortune_proposals` track the occasion and pending contributions. |
| Texts | `builtin_fortunes` is the central catalog. `fortunes` holds event copies that become immutable on draw. |
| Allocation | `draws` enforces one allocation per event and fortune, and one result per event, user and request. `personal_fortunes` preserves personal history. `archived_occasions` retains titles after cleanup. |
| Audio | `voices`, `builtin_recordings`, `audio_assets` and `jobs` store voices, shared recordings, event-specific references and work items. |
| Mail | `recap_outbox` queues results. `feedback_outbox` queues feedback. |
| Audit | `audit_log` records actions on codes, invitations, membership and writing rights, event closure and fortune removal. Exclude texts, actual codes and recipients. |

## One table per event

In [schema 0023](TABLE-REVIEW.md), `POST /groups` writes a table, owner membership, empty banitsa and code atomically. The banitsa inherits the table name, chosen voice, deadline and modes. It starts in `collecting` at version 1 with no `fortunes` rows. The technical minimum `target_count` of 1 still means zero slices in the UI.

Each later contribution has its own transaction for the selected `event_id`. Invalid text leaves the table and previously accepted fortunes intact. With audio enabled, a worker [prepares the reading](06-VOICE.md#automatic-reading) without changing the displayed text.

The partial unique index `events_one_primary` permits at most one row with `legacy_extra = false` per `group_id`. [Migration 0022](../apps/api/migrations/versions/one_table.py) selected the primary event for older tables in priority order.

1. An open or scheduled banitsa with time remaining.
2. Another unfinished event that has not expired.
3. A closed or expired event.

Within each category, the latest `created_at` wins, breaking ties by descending `id`. Other rows get `legacy_extra = true` and keep their IDs, texts and draws. The migration aligned titles only for tables with a single unfinished event and no others. An empty active table with an active owner received a banitsa only if it had no previous event in `archived_occasions`.

When renaming a table later, update only the unfinished primary banitsa's title. Bump its version if the title changes. Preserve titles of completed and extra events.

## Registration and sign-in

New active accounts require email and gender. Allow `NULL` for incomplete legacy profiles, email release and anonymization. Store only a fingerprint of a recovery key. Send reset codes to the linked address even if unverified. On success, verify the email, change the password, invalidate the key, remaining codes and old sessions, and issue a new session in one transaction.

Before signup verification, `otp_challenges` holds only technical metadata, an email HMAC and a code signature. Revision 0025 requires exactly one binding per code, `signup_binding` for registration or `reset_user_id` for an existing profile. Submit the password at registration completion.

After a correct code, mark it used, create a verified profile and issue the first session atomically. Call [reserve_username](../apps/api/domain/username.py) with a callback that performs `INSERT INTO users (...) VALUES (...) ON CONFLICT (username) DO NOTHING RETURNING id`. Try up to 16 distinct suffixes. Store `hrh2212` without `@`. Pilot usernames are immutable.

## Membership and invitations

**Table deletion.** Lock every event in UUID order, then lock the table. Recheck that the caller is its active owner. Delete the table's audit records, events, invitations, codes, memberships and the table itself in the same transaction. Triggers retain received texts in `personal_fortunes` and titles in `archived_occasions`. The title's link to the deleted table becomes `NULL`. Private recording keys remain in `retired_objects` until storage deletion is confirmed.

**Membership changes.** Lock the group first, then the invitation and affected memberships in a stable order. New table codes have an HMAC, a 24-hour lifetime and unlimited guest capacity. Validate under lock. Increment the counter only for new or restored memberships. Concurrent requests for one person must produce a single membership.

**Direct invitations.** Strip one leading `@` and lowercase the username. Require an exact match and reject the sender and existing members. The route offers no prefix search or profile lookup. Store recipient and sender UUIDs. Before checking uniqueness on another attempt, mark overdue pending invitations `expired`. Suppress duplicates.

On acceptance, lock the invitation and verify recipient `user_id`, sender, expiry, status and group. Activate membership without elevating the role. Joining by code settles any redundant pending invitation to that group. Declining creates no membership.

## The last free slot

Lock the event row with `FOR UPDATE` in PostgreSQL, then check active membership and permissions in a separate query. Use `content_version` for texts and `expected_version` for administrative edits. Keep external calls outside the lock.

1. Check `writer_mode` and membership. Reject edits to drawn fortunes.
2. Enforce the 200-fortune limit under lock. Editing an existing text consumes no additional slot.
3. Validate 1–400 characters. For duplicate detection, normalize to NFC, collapse whitespace, trim, apply `casefold()` and compute SHA-256. Treat manual and catalog texts identically. Since 0030, both derive `author_id` from the session or original proposal. Join the profile for the first and last names in `author_name`. For catalog entries also set `builtin_id`. Legacy catalog slices of unknown authorship retain `author_id=NULL`. Never accept these fields from a form.
4. For catalog additions, check the version and every submitted UUID. Commit the entire selection atomically. [Revision 0023](../apps/api/migrations/versions/catalog_proposals.py) lets `fortune_proposals.builtin_id` reference the original entry when approval is required. Recheck text and reading on approval. Reject the entire request for inactive, repeated or taken items, including a match with a pending proposal.
5. Only the active owner of this table can remove an accepted, undrawn fortune. Cancel obsolete jobs. Mutations increment the event version and return updated counts. Independent ordinary additions under the shared limit do not require a global version from the author.

Since 0029, PostgreSQL controls the active catalog. `uv run python -m catalog` inserts the [ten seed fortunes](../apps/api/builtin.bg.json) only into an empty table, deriving stable UUIDs from `code`. Later runs report the active row count. Each `builtin_fortunes.id` has two `builtin_recordings` references, one for `lora` and one for `yavor`. A reading change updates only that pair. Use `display_text` when there is no separate reading. See [checking and replacing recordings](AUDIO.md#check-both-voices).

## Automatic opening

Open the banitsa in the transaction that accepts its first fortune. A pending proposal alone leaves it closed to draws. Queue recording work for new voiced slices. Draw only free slices with ready audio or no audio requirement. Removing the last text restores `collecting`. Convert `ends_on` to the next day's midnight in `Europe/Sofia` and store timestamps in UTC.

## Repeat draws

1. Take the UUID from the session. Lock the event with `FOR UPDATE`. Recheck membership, group and profile under `FOR SHARE`. On insertion, a trigger verifies the same group and active membership. See [data and personal history](DATA-REVIEW.md).
2. Read `clock_timestamp()` after waiting. Include the start and exclude the end. Compute and persist transitions from `scheduled` to `open` or from either state to `closed` as needed, even without a running worker. The 90-day retention period starts at `ends_at` for automatic closure and at the actual closing time for early closure.
3. Withhold results if access has ended. Otherwise return an existing `draws` result for the same event, account and `request_id` with 200, even after closure. A fresh allocation requires an open event. Commit state transitions before reporting an expired window.
4. Select a free ID from the following query with `secrets.choice`. Insert into `draws`. Keep the candidate list on the server. Commit before returning 201. When no slices remain, return `409 no_fortunes`.

```sql
SELECT f.id FROM fortunes f JOIN events e ON e.id=f.event_id
WHERE f.event_id = :event_id
  AND (e.audio_mode='text_only' OR EXISTS (SELECT FROM audio_assets a WHERE a.event_id=f.event_id AND a.fortune_id=f.id AND a.status='ready'))
  AND NOT EXISTS (
    SELECT 1 FROM draws d
    WHERE d.event_id = f.event_id AND d.fortune_id = f.id
  );
```

`UNIQUE (event_id,user_id,request_id)` and `UNIQUE (event_id,fortune_id)` are the final safeguards. Preserve the original contributor. Retry a lost response with the same `request_id`. Revoking membership never reallocates a claimed fortune. Neither writing nor drawing requires a cloud audio call inside the transaction.
