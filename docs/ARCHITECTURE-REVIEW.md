# FortuneBite architecture review

26 December 2026 · PostgreSQL revision 0006 · Local code and test database

> Historical assessment before M7. The proposal for a separate draw roster was withdrawn. See the [revision 0012 review](DATA-REVIEW.md) for the next design and the [data model](04-DATA.md) for current rules.

**Status at review.** All three names remained required. The new username rule applied to new registrations. The rest of this review proposed changes. Personal history still expired 90 days after event closure. The review authorized neither deletion nor a retention change.

## 1. Product guarantees

People organize an occasion with friends or family, draw a unique piece and have a reason to return next year. Five concepts follow. A user has an identity. A group determines community and permissions. An event has participants and a deadline. A fortune has specific text and a source. Personal history preserves the result.

Evaluate each field or service against five questions.

1. Which user action would become impossible without it?
2. Can other data reconstruct it, even after edits, departure or deletion?
3. Who may read it and when does access end?
4. What happens after a retry, temporary provider outage or backup restore?
5. Does measured value justify the extra dependencies and maintenance?

Keep modular FastAPI, PostgreSQL, one worker, private MP3s and the public GlasLab API. With 200 fortunes per event, measurements do not justify a distributed queue, another database technology or one service per table.

## 2. Losing history is the largest risk

The [history query](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/draws.py) reads current group and event names and requires active membership in an unarchived group. Access expires after 2,160 hours. [Cleanup](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/audio_worker.py) deletes objects and then the event, cascading to draws. The [UI](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/web/src/Draw.tsx) promises only 90 days. A single database setting cannot solve this.

Imagine Maria draws “A journey awaits you” on 24 December. In January the owner removes her. The result disappears from history immediately and could be physically gone by April. A group rename before then changes the name displayed in history.

**Proposal for new draws.** After a committed allocation, let the recipient keep the text until they delete it or close their account. Leaving ends access to other texts, new members, counters and group activities. Changes in administrator rights cannot alter received text.

### Two options

| Approach | Benefit | Cost and risk |
|---|---|---|
| Keep minimal `events`, `fortunes` and `draws` rows and remove the active membership requirement for history | Fewer copies in the short term | Retains group, participant and author links. Complicates independent group or account deletion |
| Separate personal history in the same database | Simple recipient checks and independent group, text and MP3 lifetimes | One extra row per draw and coordinated deletion |

The second option protects a result that must outlive removal of its source.

| Proposed `personal_fortunes` field | Purpose |
|---|---|
| `draw_id` | Primary key matching the draw UUID. No cascading deletion from `draws` |
| `recipient_id` | Owner, verified against the session. Permanent recipient deletion removes their entries |
| `display_text`, `drawn_at`, `source` | Exact text, moment and origin at allocation |
| `event_title`, `group_name` | Names at draw time without dependency on an active group |
| `author_ref` | Temporary or erasable author reference. Look up a stable username on the profile. Use “From a participant” for a deleted author and “From FortuneBite” for built-ins |

Exclude email, middle name, roster, extra spoken text, S3 keys and duplicate audio. Retaining a historical pseudonym would need an erasure policy. Removing a signature leaves any personal details embedded in the text.

**Deletion.** Removing a result from personal history would delete that row. The operational row would keep the piece allocated and prevent duplicate execution while the event remained active. Hide the text and audio on every personal screen. Replaying a previous `request_id` should report completion without restoring the text. Explain why the group may still need the original. Transfer or archive owned groups on account closure. Setting `disabled_at` alone leaves personal data unresolved.

**Existing data.** Offer to save results still accessible within their original lifetime. Never revive hidden texts or expired access automatically. Explain the new lifetimes to authors and recipients before publishing new events. Report affected rows before any approval to change promised retention.

## 3. User identity

Validate first, middle and last names separately at registration request and confirmation. Store all three. Keep middle name and email private. For new registrations, Hristo Kirilov Hristov produces `hrh` and four random digits. Each selected letter contributes one Latin character. Skip separators in compound names, duplicate a one-letter first name and preserve historical usernames.

The [generator](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/username.py) allows 10,000 suffixes per prefix and tries 16 distinct values. PostgreSQL uniqueness is the final safeguard. Monitor exhausted attempts per prefix without logging full names. Defer widening the format until needed. A fifth digit would require coordinated changes to invitation and authorship validation.

[Sessions](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/auth.py) are device-specific. Account activity determines whether the next login requires an email code. Session activity determines which browser stays signed in. Phone use must never prolong a forgotten computer's session. Test exactly 168 hours. Review old sessions and every deadline check before removing `expires_at`. Fail closed on inconsistent timestamps.

## 4. Group permissions and privacy

| Proposed action | Owner | Administrator | Member |
|---|---|---|---|
| Invite by exact @username | Yes | Yes | Yes |
| Manage codes and settings | Yes | Yes | No |
| Appoint or dismiss administrators | Yes | No | No |
| Add fortunes before and after publication | Yes | Yes | No |
| Edit own text before lock | Yes | Yes | No |
| Rewrite another author's text | No | No | No |
| Draw | If participating | If participating | If participating |
| Match someone else's text to its recipient | No | No | No |

This was a proposed matrix. Pre-publication moderation could remove contributions while preserving authorship. Allocated texts would be immutable. Abuse reports would need a separate, auditable restriction process.

**Withdrawn roster proposal.** Keep `event_participants` to distinguish active membership from event eligibility. Suggest all current members by default, allow exceptions and freeze the list on publication. Joining later would grant no automatic access to last year's gathering. Removal would block further draws. On readmission, explicitly decide whether to restore old participation if the product calls for it.

**Counter privacy.** The [query at review](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/groups.py) sums draws over all remaining group events without checking the viewer's invitation to each. Changes can reveal participation in restricted events. Count each visible event separately and total only events the viewer can access. A host who knows every text and has one participant can still infer the outcome. State the privacy guarantee precisely.

## 5. Events and banitsa

The [implementation](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/events.py) requires preset capacity, an exact fortune count and room for all participants. Once published, capacity grows with new texts. An original entry can change a published `builtin` event to `mixed`, yet `manual` events still reject catalog additions.

**One Add fortunes action.** Offer writing an original or adding from the catalog. For the catalog, let hosts specify a number of random entries. Choosing specific entries would be a separate feature because the query selects randomly.

| Stage | Proposed actions |
|---|---|
| Preparation | Set name, participants, deadline, voice and texts. Edit own texts and remove as permitted |
| Ready or scheduled | Use the same add action. Prepare new recordings independently |
| Open | Add up to 200 total. Never edit drawn pieces |
| Closed | No further additions or draws. History rules govern access |

Simplify the interface first. Keep technical preparation and retry states. Adding to `ready` needs an API change because only `collecting`, `scheduled` and `open` allow additions. Recheck readiness after each one.

First make the count an optional host goal such as one per participant. Suggest filling the gap with confirmation. Remove exact matching only once publication, editing, preparation, tests and UI all use actual counts. Avoid dropping `target_count` in isolation. Derive modes from authorship if they describe origin. If they restrict the host, apply them consistently before and after publication and require explicit mode changes.

**Availability.** [stock.py](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/stock.py) excludes pending pieces from remaining stock but includes them in the total. Ten ready, seven drawn and five preparing can appear as 3 of 15, implying 12 draws. Show “3 of 10 left · 5 preparing”, then “8 of 15 left”. Keep a drawn piece counted during file repair. When none are ready but jobs remain, explain that more are coming. Offer hosts a recovery action on error.

**Fairness.** One person can draw all three pieces in a group of three. Matching capacity to the participant count cannot guarantee a turn. Keep unrestricted repeat draws. If hosts request first-draw protection, a separate mode could permit repeats only when available pieces exceed eligible people still waiting for a first draw. Check under the same lock, exclude removed participants and require a product decision first.

## 6. Reliable draws

Keep the PostgreSQL transaction, server-side random selection, uniqueness by event and fortune, and uniqueness by event, user and `request_id`. A stable request ID distinguishes a retry from an intentional extra draw.

- The [client](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/web/src/Draw.tsx) stores unconfirmed requests in `useRef`, which can be lost on reload. Store only the outstanding ID in `sessionStorage`, keyed by account and event. Exclude texts and tokens. Check the result on recovery and clear on completion or logout. Require a UUID from new clients before removing the legacy zero UUID fallback.
- Personal reads currently take an event `FOR UPDATE` lock and draws load all the user's previous results. Separate reads from writes. For a draw, fetch just permissions, deadline, existing request and available IDs. Keep write locking. Measure before adding complexity at a 200-text cap.
- Write `draws` and `personal_fortunes` atomically. Roll back both on a personal row failure and avoid duplicate history on retry. Return current counters from the server and refresh on focus. A local decrement can drift under concurrent draws.
- Paginate long-term history on `drawn_at` and `draw_id` with an index on recipient and both fields. Filter by event and year in the API. Personal text should open independently of the group screen.

## 7. GlasLab and service limits

Keep the public [GlasLab API](https://github.com/HHristov22/glaslab/blob/main/docs/api.md) as the sole synthesis provider. Tell users that spoken text and settings go to the provider, including any names in original texts. An HTTP `no-store` header alone says little about provider logs or retention.

**Publication depends on audio.** A single failure could stall a whole event when audio is required. At the stated shared limit of 20 syntheses per minute per instance, 200 unique texts need at least ten allowances of 20 on one instance. This gives no completion guarantee. Measure oldest job age, time to event readiness, 429 rate and terminal failures.

1. Prepare in advance, show progress and distinguish invalid text from temporary failure.
2. Keep the required-recording mode. Offer explicit text-only publication on failure with confirmation and safe cancellation of stale jobs. Never silently change what users were promised.
3. After publication, keep ready entries available through GlasLab outages. A new batch must never block existing pieces.
4. Keep `voices` as the last valid catalog and allowlist. Refresh names and samples regularly. Validate IDs on the server before removing fixed constants on either side. New voices may await approval. If one disappears, preserve ready files, warn the host before new synthesis and require explicit replacement.
5. `glaslab-v1` identifies the integration version. Provider model weights may change. Regenerating a deleted file may change its sound and bytes.

**Cache.** In local tests, 48 ready built-in recordings had 46 distinct combinations of spoken text, voice, speed and revision. Sharing would save two calls. Wait for real repetition or quota pressure. Generating every combination at defaults would produce 210 × 6 = 1,260 files. If needed, cache catalog audio on first use. Never share personal texts. Group deletion must preserve objects used elsewhere.

## 8. Proposed retention periods

These were starting points for testing. The review applied no changes.

| Table | Proposal |
|---|---|
| `users` | Keep all three names until account closure. Plan group transfers separately |
| `sessions` | End access after 168 idle hours. Periodically remove expired and revoked rows |
| `otp_challenges` | Invalidate used or canceled codes immediately. Keep up to 24 hours after expiry for diagnosis. Prevent replay |
| `groups` | Retain until archived. Distinguish archiving from permanent deletion |
| `memberships` | Keep roles and former links while needed for attribution or action history. Enforce one owner during transfer |
| `invites` | Separate codes, limit and expiry. Retain up to seven days after final invalidation if required aggregates survive |
| `personal_invites` | Same period after resolution. Expire pending invitations. Avoid duplicating notifications |
| `events` | Keep operational data up to 90 days after closure. Offer reminders for unpublished drafts before deciding a deletion deadline |
| `event_participants` | Preserve individual access until group operations finish. This proposal was withdrawn |
| `builtin_fortunes` | One catalog. Disable outdated entries. Allow null `spoken_text` when identical to `display_text` |
| `fortunes` | Keep exact text, origin and version. Removing undrawn pieces early requires readiness and counter changes |
| `draws` | Until event cleanup. Personal deletion never releases a piece |
| `personal_fortunes` | Proposed separate history with independent retention and deletion rights |
| `voices` | Last valid catalog, allowed voices and stable historical IDs |
| `audio_assets` | Personal MP3s up to 90 days after closure with continued access rights. Retire obsolete versions after 72 hours only once unused |
| `jobs` | Separate retry queue. Keep successes and cancellations up to 24 hours after completion once recreation is verified. Show failures until resolved or expired |
| `audit_log` | Rights, invitations, moderation and publication actions for 90 days if needed for diagnosis. Exclude texts and recipient-result links |
| `rate_limits` | Purge expired entries hourly. OTP deletion leaves active limits intact |
| `alembic_version` | Permanent migration metadata |

**Correction to the earlier jobs proposal.** One job corresponds to one asset, yet their lifetimes differ. Merging them would burden every ready recording with lock and retry fields. Keep the queue separate until a measured issue justifies change. Verify that reset can recreate a job for a missing MP3 after removal of its successful job row.

**Duplicate text.** Spoken and display text matched for 210 of 210 catalog entries and 152 of 187 event entries locally. Null for identical speech saves little. First unify effective spoken text across import, validation, versioning, synthesis and recovery. Fingerprint the effective text to avoid regenerating every file. Keep the normalized unique key and per-event catalog snapshot.

**Safe cleanup.** [housekeeping.py](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/housekeeping.py) contains retention rules and [audio_worker.py](https://github.com/HHristov22/fortune-bite/blob/3522d529e645d0cb7133842c8cc2a9d8699e2b78/apps/api/audio_worker.py) provides `purge` and `cleanup`. The reviewed Compose and CI files showed no regular invocation. Resolve personal history before enabling unconditional purge. Cleanup skips old MP3s still referenced by rows. The sample contained 128 obsolete files totaling 6.10 MB. Preparation can reuse the same fingerprint, so an `obsolete` status alone cannot authorize deletion.

Provide a dry run, small batches and a single worker. Mark for deletion under lock, recheck the key and prevent reuse. Remove the reference after confirmed storage deletion. A retry must safely finish after a crash between those steps. Start retention when a file becomes obsolete, which needs a separate timestamp. Track last successful cycle and outstanding rows. After a restore, check that previously erased personal entries stay gone.

## 9. Proposed sequence and acceptance checks

| Step | Work | Evidence |
|---|---|---|
| 1 | Decide history and counter access. Report expiring entries | A hidden event leaves an uninvited viewer's count unchanged. Identify at-risk entries without personal text |
| 2 | Add `personal_fortunes` through a compatible new migration | Start with new draws, write both records and compare. A failure between writes leaves neither half |
| 3 | Personal results UI, API, erasure and account handling | Test day 91, departure, archive, renaming, author deletion, unauthorized access and backup restore |
| 4 | Automate technical and audio cleanup separately | Safe reruns, simulated storage failure and no missing active files |
| 5 | One add action, accurate availability and durable retries | Ten ready, seven drawn, five new. Recover a lost response. 100 identical requests yield one result. 100 distinct participants receive 100 distinct texts |
| 6 | Refreshable catalog and outage handling before measured optimizations | Test 429 and 503, invalid text, missing voice and replay during provider outage |

Before changing retention, back up data and files and verify isolated recovery. The [restore test](../scripts/restore_check.sh) covers PostgreSQL, revision, catalog, avatars and unique allocations. MP3 recovery and personal history after membership removal still need evidence. On problems, disable new writes through configuration and retain accumulated data. A rollback must preserve new draws and keep hidden texts hidden.

## 10. Deferred work

Defer extra tables for avatars, settings without user controls, categories, synchronization history and notifications duplicating invitations. Avoid automatic voice replacement, a global private-text cache and a separate analytics database. First measure successful events, preparation failures, time to first ready piece, draw conflicts, overdue tasks and personal history recoverability.
