# HTTP contract

All paths below use the same origin and the `/api/v1` prefix. Send UTF-8 JSON, UUID resource IDs and ISO 8601 timestamps with an explicit time zone. Responses use UTC with `Z`. FastAPI rejects unknown input fields. Separate public member, private profile, author, participant and owner models. Only the private `/me` area may return all three names and the user's email.

The [OpenAPI schema](../packages/api-client/openapi.json) defines the wire formats. Human-readable messages, role labels and fallback names are in Bulgarian in the app. Examples below show their English meanings.

## M1 · Authentication and service health

| Method and path | Request and result |
|---|---|
| `GET /health` and `GET /ready` | Process liveness and separate database connectivity and schema checks. Readiness returns 503 on failure. |
| `GET /status` | Database and mail configuration status |
| `POST /auth/register/start` | Send `first_name`, `middle_name`, `last_name`, `avatar_id` (1–20), `email` and `gender` (`male` or `female`). Sends a code and returns 202 with `challenge_id`, `expires_in`, `retry_after` and `test_mail`. With `test_mail=true` the code goes only to local Mailpit. No profile or session exists yet. |
| `POST /auth/register` | Same fields plus `password`, `challenge_id` and six-digit `code`. Verification returns 201 with username and session. Allow five attempts within ten minutes. A new code requested after 60 seconds invalidates the previous one. |
| `POST /feedback` | [Feedback](FEEDBACK.md) from a verified address. For `kind=problem` require `area` and a nonempty `message`. Omit `area` for opinions or ideas. Returns 202 with a reference shared by both emails. |
| `POST /auth/login` | Send `identifier` (username with or without @, or email) and `password`. Both methods share one account limit. Returns 200 with username and session, 401 on failure or 429 at the limit. |
| `POST /me/recovery-key` | Requires the current password. The UI offers this only to legacy accounts without email. Reveal the key only on issuance. |
| `POST /auth/recover` | Send `identifier`, `recovery_key` and a new `password`. Revokes the key and previous sessions. |
| `POST /auth/reset/start` and `POST /auth/reset/verify` | Send a code to the active account's address, even if unverified. Success verifies the address, changes the password and revokes older codes, the recovery key and sessions. |
| `POST /auth/email-release/start` and `POST /auth/email-release/verify` | The mailbox owner verifies a code in the same browser to release an unverified address without gaining account access. |
| `GET /me` | Private profile including `has_recovery_key`, or 401 |
| `PATCH /me/profile` | Gender and email with current password. A verified email stays fixed. |
| `POST /me/email/start` and `POST /me/email/verify` | Verify an address from the profile. |
| `PATCH /me/avatar` | Send `avatar_id` from 1 to 20 with session and CSRF. Returns the updated profile. |
| `POST /auth/activity` | UI activity extends the session and cookies to 168 hours. Requires CSRF and returns 204. |
| `POST /auth/logout` and `POST /auth/logout-all` | Revoke the current session or all sessions, clear cookies and return 204. |
| `DELETE /me` | Close the account with the current password, clear cookies and return 204. |

Never return a one-time code through the API. Require a valid Origin on every write and a CSRF header for established sessions.

## M2 · Tables and membership

A group is a table. `{g}` identifies the group, `{u}` a user and `{i}` a code or invitation.

| Method and path | Contract |
|---|---|
| `GET /groups` | My active tables with role, role label, primary banitsa and nearest published event |
| `GET /groups/archived` | Only legacy archived tables the caller owns. Returns `id`, `name` and `archived_at` for selection before deletion. |
| `DELETE /groups/{g}` | Only the current owner can permanently delete an active or archived table. Returns 204 without a body. Personal texts remain and recordings enter the deletion queue. Guests receive 403 and outsiders 404. |
| `POST /groups` | Atomically create a table, `owner` membership, empty banitsa and code. Returns 201 with table data, `event_id` and the `code` shown once. |
| `POST /groups/join` | A valid `code` returns 200 with `group_id` and `status=active`. Repeating the request creates no additional membership. |
| `GET /groups/{g}/overview` | Active members get `group`, role-specific `event`, `counts` and `can_draw` in one read. Excludes personal results and audio URLs. For legacy multi-event tables or a cleaned-up banitsa, `event` is null and counts are empty. |
| `GET /groups/{g}` | Table settings and the caller's role, members only |
| `PATCH /groups/{g}` | Owner only. Require `name` and reject any other field, including `kind`, with 422. Also rename the unfinished primary banitsa. |
| `POST /groups/{g}/codes` | No parameters. The response is the only place to see the new code. It admits unlimited guests for 24 hours. |
| `GET /groups/{g}/codes` and `DELETE /groups/{g}/codes/{i}` | Only the owner can list and revoke codes. Never reveal the original value here. |
| `DELETE /groups/{g}/membership` | Leave the table. If the owner leaves, transfer ownership to a random active guest in the same transaction. An active table without a successor returns 409. |
| `GET /groups/{g}/members` | Members see IDs, first and last names, avatars, handles, roles and role labels. |
| `PATCH /groups/{g}/members/{u}` | Only the current owner can apply `remove` to an ordinary member. |
| `POST /groups/{g}/invitations` | An active member submits `{"username":"@hrh2212"}`. Require an exact match and rate-limit attempts. Returns 201 on success. |
| `GET /groups/{g}/invitations` | The member's outgoing invitations to this table |
| `GET /invitations` | My valid incoming invitations. `invited_by` contains the sender's first and last names. |
| `GET /invitations/stream` | One protected SSE stream for invitations and tables. See [signals and recovery](ARCHITECTURE.md#live-updates). |
| `POST /invitations/{i}/accept` and `POST /invitations/{i}/decline` | Recipient only. Acceptance returns the group ID. Declining returns 204. |
| `DELETE /groups/{g}/invitations/{i}` | The sender withdraws an unaccepted invitation. |
| `GET /groups/{g}/audio-status` | Table audio overview for the owner |
| `GET /voices` | List of `id`, `label` and nullable `sample_url` |

The retired `default_target_count` and `default_source_mode` fields cause 422 on creation or update. Use `can_write` for the caller. Management responses omit `writing_host_id`. Event responses derive `source_mode` from the texts, using `mixed` for an empty banitsa for compatibility.

### Create a table with a banitsa

The minimal `POST /groups` request is `{"name":"Christmas at home"}`.

| Field | Accepted values | Default |
|---|---|---|
| `name` | Table name and banitsa title, 1–100 characters | Required |
| `kind` | `family`, `friends`, `community` | `family` |
| `default_voice_id` | Active voice ID from `GET /voices` | `lora` |
| `ends_on` | Today or a future date as `YYYY-MM-DD` | Today in `Europe/Sofia` plus seven calendar days |
| `audio_mode` | `required` for audio or `text_only` | `required` |
| `writer_mode` | `review` for approval or `all` for direct contributions | `review` |

Omit `fortunes`. Even an empty list returns 422. Use the returned `id` for table invitations and `event_id` to add fortunes immediately to the empty banitsa in `collecting` at version 1.

When reading an existing table, `event_id` and `occasion_status` may be `null` if the primary banitsa is unavailable. `has_legacy` flags extra historical events. Management and personal contribution views also expose this flag so the client can open a specific old event by URL. The `nearest_event` may be a different banitsa. Use the selected banitsa's UUID for all actions.

## M3 · Events and contributions

`{e}` identifies the event, `{f}` a fortune and `{p}` a proposal. Follow the [product permissions](01-PRODUCT.md). Administrative changes accept `expected_version`. A concurrent edit returns 409 with the current version.

| Method and path | Contract |
|---|---|
| `GET /groups/{g}/counts?event_id={e}` | Members see each active member's slice count, `role` and `role_label` for this event. An empty banitsa gives everyone zero. An unrelated or inaccessible event returns 404. Without a parameter use the first accessible event in table order, or zeros if none exists. |
| `GET /groups/{g}/events` | Returns a list by default. `view=current` selects active events. `view=past` returns up to ten `items` and `next_before`. Pass that UUID as `before` for the next page. |
| `DELETE /events/{e}/draft` | The owner can discard an expired unpublished banitsa or an undated draft with the current version in `If-Match`. |
| `GET /events/{e}/manage` | Returns version, status and counts. Guests see their own texts and proposals. Owners see all. `author_name` gives first and last names. |
| `PATCH /events/{e}` | Owner supplies `expected_version`. Set `ends_on` only once on an undated legacy draft to enter `collecting`. Omit an existing date. Resubmitting it on an active event returns `409 deadline_fixed` and `null` returns 422. Owners may change `writers` and, on an empty banitsa, `voice_id` and `audio_mode`. Pending text submitted without audio prevents enabling audio. A newly selected voice must be active. |
| `PUT /events/{e}/writers` | Owner supplies `writer_mode` (`review` or `all`) and `expected_version`. |
| `POST /events/{e}/collect` | Legacy owner action to resume editing before opening. Repeating `collecting` with the current version preserves state and version. |
| `GET /events/{e}/contributions/me` | Active members see their own fortunes with IDs and versions, total filled, limit, mode and contribution rights. |
| `POST /events/{e}/fortunes` | Guest submissions become proposals in `review` and direct additions in `all`. |
| `POST /events/{e}/proposals/{p}/approve` and `POST /events/{e}/proposals/{p}/reject` | Only the current owner decides. |
| `DELETE /events/{e}/proposals/{p}` | The author withdraws a pending proposal. |
| `PATCH /events/{e}/fortunes/{f}` | Only the author with direct contribution rights can edit an undrawn custom fortune. Send `display_text` and `content_version`. |
| `DELETE /events/{e}/fortunes/{f}` | Only the owner can remove an undrawn text. Send the current row version in `If-Match`. |
| `GET /events/{e}/catalog` | Active members until closure. Returns active entries with `id`, `display_text`, `content_version` and `added`. The latter includes pending proposals visible to the caller. |
| `POST /events/{e}/fill-builtin` | Same access. Require `expected_version` and `builtin_ids` containing distinct active UUIDs. The web client sends `builtin_versions` mapping each UUID to the displayed `content_version`. A changed selection returns `409 catalog_changed`. Older clients may omit the map. A guest in approval mode creates proposals. Other selections are added immediately. The request is atomic and returns `added` and `proposed` counts. |
| `POST /events/{e}/prepare` | Legacy owner check for texts, audio and deadline |
| `POST /events/{e}/text-only` | The owner can switch an event in `preparing`, `ready` or `open` to text only. |
| `POST /events/{e}/publish` | Legacy owner action in `ready`. The current UI opens the banitsa automatically. |
| `POST /events/{e}/close` | Only the owner can stop draws early. The transaction blocks playback and queues personal recordings for deletion. After commit the API returns 200 even if background deletion temporarily fails. |
| `GET /events/{e}/archive` | Active members after closure. Returns text, source and signature without audio. Recipients become visible at the scheduled deadline. |
| `GET /history?draw={id}` | Personal result by draw UUID, recipient only. Without active membership, including after table deletion, `title` and `group_name` use the generic Bulgarian label for a table. Text and credit remain. `GET /history` also accepts `event`, `before` and `limit` (1–100, default 40). |

The first accepted fortune opens the banitsa automatically. Voiced slices enter the draw once their recordings are ready. The deadline is midnight after the selected day in Bulgaria. The archive and [midnight email](01-PRODUCT.md#midnight-email) share draw order. In the archive, `recipient_name` contains first and last names or the former-guest label. It is `null` before the deadline or without a visible draw. Texts without a visible draw appear last and stay out of email. There is no public route to read or resend the mailing list.

### Add fortunes after creation

When the editor or catalog opens, remember whether the displayed action requires approval. Send `expected_approval=true` for a proposal or `false` for direct addition. The server checks mode and membership under lock. A mismatch returns `409 approval_changed` without creating text, proposals or audio jobs. A stale event version on a catalog request yields `version_conflict` first. Refresh settings, preserve input and ask for confirmation if the action changed.

Older clients may omit `expected_approval` and rely on current permissions. The web client always sends it for new text and catalog selections.

Choose entries with `added=false` from `GET /events/{e}/catalog`. Send the selected IDs and current event version to `POST /events/{e}/fill-builtin`. This example selects one item at event version 1.

```json
{"expected_version":1,"expected_approval":false,"builtin_ids":["5d32f406-ddc0-4696-83ac-e12fec9fa588"],"builtin_versions":{"5d32f406-ddc0-4696-83ac-e12fec9fa588":1}}
```

For one custom fortune, send `POST /events/{e}/fortunes` with the text to display. Include `expected_audio_mode` to detect a setting change during composition. The API neither accepts nor returns separate `spoken_text`. A worker prepares pronunciation automatically when audio is enabled.

```json
{"display_text":"You will have 12 reasons to celebrate!","expected_approval":true,"expected_audio_mode":"text_only"}
```

## M4 and M5 · Personal results and audio

| Method and path | Contract |
|---|---|
| `GET /events/{e}/me` | Active members outside draft state. Returns status, times, `can_draw`, `total`, `remaining`, personal `results`, latest `result` or null and `available_until`. After a lost draw response, find the same `request_id` in `results`. Show the fortune once. Never draw automatically. |
| `POST /events/{e}/draw` | Use a fresh UUID in `request_id` for every new click. Returns 201 for a new allocation and 200 on replay. An empty object uses the all-zero UUID for compatibility. |
| `GET /events/{e}/me/audio` | Personal MP3 by `draw_id`, defaulting to the latest. Check access before streaming. Supports `Range` and 206. |
| `GET /voices/{v}/sample` | Prepared voice sample after sign-in |
| `GET /events/{e}/preparation` | Active members see version, progress and errors without external service text. `total` counts actual slices in `items`, including zero for an empty banitsa. |
| `POST /events/{e}/process` | Request audio processing. Returns 202 with `scheduled`. |
| `POST /events/{e}/fortunes/{f}/retry` | An active member retries only a current failed job. |
| `GET /events/{e}/fortunes/{f}/preview` | The table owner or author can preview a current recording. |

A personal result with playback available looks like this.

```json
{
  "draw_id": "52cc34b7-e6cc-400e-bf6b-bba4d7a185ff",
  "event_id": "13654c68-c5ef-4e27-9657-7dbb2b844f7c",
  "display_text": "You will have 12 reasons to celebrate!",
  "source": "manual",
  "author_name": "Hristo Hristov",
  "drawn_at": "2026-12-31T22:07:18Z",
  "audio_url": "/api/v1/events/13654c68-c5ef-4e27-9657-7dbb2b844f7c/me/audio?draw_id=52cc34b7-e6cc-400e-bf6b-bba4d7a185ff"
}
```

`author_name` credits the contributor even for `source=builtin`. Fall back to the guest attribution when the name is absent. For `text_only` return `audio_url=null`. Exclude author emails, file names, object keys, candidate lists and other people's personal results.

## Errors

[OpenAPI](../packages/api-client/openapi.json) describes JSON errors as `ErrorResponse`. Invalid input returns 422 with `error.code`, `error.message` and `error.request_id`. A 409 `version_conflict` also includes the current `error.version`.

```json
{"error":{"code":"capacity_full","message":"All slots are taken.","request_id":"r_example"}}
```

Use 401 for a missing session, 403 for CSRF or a forbidden role in the caller's group, 404 for another group's resources, 409 for conflicting versions, capacity, duplicates or closure, 422 for invalid input, 429 with `Retry-After` for rate limits and 503 for temporary failure. Limit field errors to field names and safe messages. Never echo input values in validation errors.
