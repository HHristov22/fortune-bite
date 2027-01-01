# FortuneBite architecture

```mermaid
flowchart LR
 Browser[Browser] --> Gateway[Vercel Services]
 Gateway -->|Pages| Web[React + Vite]
 Gateway -->|/api/v1| API[FastAPI]
 API --> Mail[Email verification and recovery]
 API <--> DB[(PostgreSQL 17 / Neon)]
 API --> Worker[Python worker on Vercel]
 Cron[Vercel Cron] --> API
 Actions[GitHub Actions] -->|audio-tick| API
 DB <--> Worker
 Worker --> TTS[GlasLab FastAPI]
 TTS -->|MP3| Worker
 Worker -->|Verified MP3| Storage[Private files / S3]
 Storage -->|Range| API
```

See [architecture decisions](03-ARCHITECTURE.md) and [transactions](04-DATA.md) for the main flows.

## Three backend layers

Code dependencies follow `Presentation → Domain ← Data`. The [FastAPI entry point](../apps/api/main.py) creates the app. [bootstrap.py](../apps/api/bootstrap.py) supplies concrete adapters to each service per request. Configuration and startup commands live outside the three layers.

| Layer | Responsibility | Adding a fortune |
|---|---|---|
| [Presentation](../apps/api/presentation/) | Handles HTTP, session and CSRF checks, public response models and error codes. | The [route](../apps/api/presentation/routers/events.py) takes the author from the session and passes the text and expected contribution mode. |
| [Domain](../apps/api/domain/) | Defines access rules, state transitions and required [interfaces](../apps/api/domain/interfaces/). | The [service](../apps/api/domain/services/fortunes.py) checks deadline, role and piece count, then decides whether to save a proposal or add a piece. |
| [Data](../apps/api/data/) | Handles PostgreSQL queries, email, S3, GlasLab and queues. | The [repository](../apps/api/data/repositories/events.py) locks the banitsa, saves the text and queues any required audio job in the same transaction. |

Each request gets its own [database session](../apps/api/data/database/runtime.py). The transaction ends before the response leaves the server. A lock wait may cross midnight, so the [final check](../apps/api/domain/services/event_access.py) requires a successful version change before the deadline. If the deadline passes, the operation rolls back in full.

Accounts have separate services for [registration](../apps/api/domain/services/auth_registration.py), [sessions](../apps/api/domain/services/auth_sessions.py) and [codes](../apps/api/domain/services/auth_codes.py). For feedback, the [retry policy](../apps/api/domain/policies/delivery.py) receives the [delivery result](../apps/api/data/mail/feedback.py). The scheduled [worker](../apps/api/data/jobs/maintenance.py) checks both queues even if one fails.

[Table](../apps/api/domain/interfaces/groups.py), [event](../apps/api/domain/interfaces/events.py) and [draw](../apps/api/domain/interfaces/draws.py) reads have separate interfaces. Repositories leave transaction completion to the caller. Closing the session releases the connection after an ordinary read. A service uses [UnitOfWork](../apps/api/domain/interfaces/transactions.py) when writes must survive an HTTP error, such as scheduling repair of missing audio on 503 or persisting event closure after a rejected draw. A repeated draw POST releases the lock before validating the response. After delivery failure, [code invalidation](../apps/api/data/database/auth.py) uses a separate transaction because the request may already have ended.

[Migration 0026](../apps/api/migrations/versions/immutable_deadline.py) protects a saved `ends_at` even against direct database changes. On undated drafts, a row lock and version check serialize the first deadline write. Early closure sets `closed_at` and determines the cleanup date.

Owners can close legacy `open` or `scheduled` events with no deadline from **Manage**. The server records the action time in `closed_at` and calculates cleanup from it. `ends_at` stays empty. Listing such an event grants no permission to add or draw pieces.

### From HTTP request to database write

Presentation uses Pydantic [event](../apps/api/presentation/schemas/event_commands.py) and [feedback](../apps/api/presentation/schemas/feedback.py) schemas to validate HTTP fields. `to_domain()` creates immutable values. For example, an omitted setting retains its value, while explicit `null` for a voice or audio mode raises an error after access and version checks. [Commands](../apps/api/domain/entities/events.py) enforce these rules even outside HTTP. Domain uses only the Python standard library. The [dependency check](../apps/api/tests/test_architecture.py) loads every Domain module in a separate process without third-party packages.

Listing, management, personal contributions and the catalog have four separate [read interfaces](../apps/api/domain/interfaces/events.py). Eight interfaces cover event changes. Opening the catalog, for example, checks membership and deadline, then marks used entries without loading proposal text. A write lock returns `EventState`, which allows a missing deadline for legacy events.

Services read the [account profile](../apps/api/domain/interfaces/auth.py) through properties and pass the account ID and new values to the [repository](../apps/api/data/repositories/accounts.py). It writes within the current transaction and returns the updated profile after edits and verification. This also supports implementations that return a fresh copy on every read.

Seven [fortune interfaces](../apps/api/domain/interfaces/events.py) cover custom text, catalog selection, approval, rejection, withdrawal, editing and removal. For example, rejection allows the service to delete a proposal and log the decision without exposing piece creation or audio scheduling. [One PostgreSQL adapter](../apps/api/data/repositories/events.py) implements all seven contracts using the request session.

On first audio preparation, Data selects the current version from the [audio format registry](../apps/api/data/audio/formats.py). Later operations use the banitsa's version. [Recording compatibility](AUDIO.md#recording-versions) covers shared file keys and regeneration jobs.

### From PostgreSQL to Domain

[Interfaces](../apps/api/domain/interfaces/) describe each operation's result with named types. For example, a [draw result](../apps/api/domain/entities/draw_views.py) includes `request_id`, while personal history and the shared archive have distinct fields. Public participant lists omit email and middle name. Session access data appears only in [SessionUser](../apps/api/domain/identity.py).

[Repositories](../apps/api/data/repositories/) read SQLAlchemy rows and explicitly convert JSON values PostgreSQL returns as text, such as IDs and timestamps. [Data validation](../apps/api/data/projections.py) rejects missing required columns, unexpected fields and incompatible types, including in nested results. It distinguishes an absent row from a row missing a column. A `UUID | None` field must be present even when null. Only `NotRequired` permits an omitted key. For single values from textual SQL, `scalar` and `optional_scalar` check exact types.

On a name or type mismatch, `ProjectionError` identifies the expected model and error category without revealing row contents. Pydantic and SQLAlchemy stay outside Domain. When changing a query, update its model and check the result against PostgreSQL. [Contract tests](../apps/api/tests/test_adapter_contracts.py) check interface and implementation signatures. [Validator tests](../apps/api/tests/test_projections.py) also exercise invalid input.

## React feature modules

The [app](../apps/web/src/app/App.tsx) maps pages to routes. Each module in [features](../apps/web/src/features/) groups related components, React hooks and requests. For example, [draws](../apps/web/src/features/draws/) keeps its own `request_id` and [invitations](../apps/web/src/features/invitations/) handles notifications and the inbox stream.

| Area | Modules |
|---|---|
| Home and account | `home`, `authentication`, `profile` |
| Tables and invitations | `groups`, `invitations` |
| Banitsa and personal fortunes | `events`, `fortunes`, `draws`, `history`, `audio` |
| Feedback | `feedback` |

[Shared](../apps/web/src/shared/) contains common components and transport. Only the [app entry point](../apps/web/src/main.tsx) creates a `QueryClient`. Components use the client from context for reads and writes. Each feature defines its own refresh rules in `queries.ts`. The [app](../apps/web/src/app/updates.ts) combines them. TypeScript requires `version` wherever OpenAPI requires `If-Match`. Add operations to the feature's `api.ts` through [typed requests](../apps/web/src/shared/api/endpoints.ts). Update [generated types](../apps/web/src/api/generated/types.ts) with `scripts/client.sh`.

[Python checks](../apps/api/tests/test_architecture.py) detect forbidden dependencies, SQL in Domain or Presentation and import cycles. [React checks](../apps/web/src/app/architecture.test.ts) enforce feature dependencies, dependency direction toward `shared` and placement of HTTP calls. [Business rule tests](../apps/api/tests/test_event_domain.py) use repository doubles. Integration tests exercise actual PostgreSQL locks and transactions.

The [audio feature](../apps/web/src/features/audio/usePreparation.ts) tracks the event ID, role, counts and versions of visible texts. When a recording becomes ready between refreshes, the client requests preparation status again. Editing a piece replaces its player. [History](../apps/web/src/features/history/queries.ts) checks for repaired audio until access expires.

## Data and public contract

The [typed client](../apps/web/src/shared/api/endpoints.ts) derives supported operations from OpenAPI media types. `read().load()` reads JSON. Audio routes and the invitation stream get URLs via `streamUrl()`. `scripts/client.sh` also generates the shared 100-character limit for each of the three name fields at registration.

The [initial migration](../apps/api/migrations/versions/initial.sql) contains 17 tables, including `rate_limits` for shared limits alongside the tables in 04-DATA. Rows in `events` serialize edits, opening and draws. Migration 0003 adds a draw UUID and request uniqueness per participant and event, retaining uniqueness of each allocated fortune per event. The [availability query](../apps/api/data/repositories/stock.py) determines ready, undrawn fortunes for all screens. The interval includes the start and excludes the end. The server checks expiry on access independently of the browser clock. The worker holds a short-lived attempt token and keeps no transaction open during synthesis.

For the [standalone TypeScript client](../packages/api-client/README.md), OpenAPI response types determine which GET requests require an explicit `parseAs`. This prevents default JSON parsing of the three audio routes and the invitation stream. The [SDK check](../scripts/check_sdk.sh) runs offline.

The full contract lives in [generated OpenAPI](../packages/api-client/openapi.json). The [API guide](05-API.md) includes `GET /history` for personal history and `GET /groups/{g}/invitations` for sent invitations. Only the authenticated recipient gets a personal recording link. S3 keys stay on the server. The archive reveals recipients only after the deadline. In review mode guests propose custom texts or catalog fortunes. The owner decides on each individually.

## Module boundaries

- [Table access](../apps/api/data/repositories/group_access.py) centralizes active membership checks, locking, event visibility and auditing for group and event routes. [Contribution rules](../apps/api/domain/policies/contributions.py) determine permitted states, limits and approval requirements. [Voice selection](../apps/api/domain/voice_selection.py) distinguishes a valid ID from an active synthesis voice.
- The API and worker share the [audio queue](../apps/api/data/audio/queue.py). In the cloud, a committed job signals processing. Rollback discards the signal. This also applies to repair jobs when playback returns 503. On closure a trigger records deletion keys. A [background task](../apps/api/data/audio/lifecycle.py) makes the first attempt after the request finishes. The scheduled worker handles outstanding keys after failures.
- One [error model](../apps/api/presentation/errors.py) serves live responses and OpenAPI. In the web app, the [HTTP client](../apps/web/src/shared/api/http.ts) handles headers and responses. [Fortune operations](../apps/web/src/features/fortunes/api.ts) bind requests and results to generated types. [Cache refresh](../apps/web/src/features/changes.ts) follows changes or conflicts.
- The [editor](../apps/web/src/features/fortunes/FortuneEditor.tsx) preserves text on temporary failure and [retains the chosen action](../apps/web/src/features/fortunes/useFortuneIntent.tsx) until the user confirms a change. The [draw hook](../apps/web/src/features/draws/useDraw.ts) keeps an unconfirmed request ID per account and event. The first matching result from POST or personal history opens the fortune once.

## Database tables

`users`, `otp_challenges`, `sessions`, `voices`, `groups`, `memberships`, `invites`, `personal_invites`, `events`, `builtin_fortunes`, `builtin_recordings`, `fortunes`, `draws`, `audio_assets`, `jobs`, `audit_log`, `rate_limits`, `fortune_proposals`, `archived_occasions`, `personal_fortunes`, `maintenance_runs`, `worker_leases`, `retired_objects`, `feedback_outbox`, `recap_outbox`. Alembic tracks the schema in `alembic_version`.

In [schema 0023](TABLE-REVIEW.md), composite foreign keys link proposal authors to membership at the same table and personal fortunes to pieces in the same banitsa. Writes check membership. Names resolve by ID. A hash of normalized text detects duplicates while preserving the original content for reading.

[Creating a table](05-API.md#create-a-table-with-a-banitsa) returns two identifiers. `id` scopes membership and invitations. `event_id` scopes fortunes, recordings and draws. Each new table starts with one empty banitsa of the same name. The client then submits custom text through `POST /events/{e}/fortunes` or selected catalog UUIDs through `POST /events/{e}/fill-builtin`. The first accepted piece opens the banitsa in the same transaction. With audio enabled, a piece with a [ready recording](AUDIO.md#recordings-for-built-in-fortunes) is immediately available. Each remaining piece waits for its own recording. The [migration](04-DATA.md#one-table-per-event) preserves legacy extra events separately.

## HTTP operations

All paths use the `/api/v1` prefix.

| Path | Methods |
|---|---|
| `/health` | GET |
| `/ready` | GET |
| `/status` | GET |
| `/events/{e}/process` | POST |
| `/auth/reset/start` | POST |
| `/auth/reset/verify` | POST |
| `/me/email/start` | POST |
| `/me/email/verify` | POST |
| `/auth/email-release/start` | POST |
| `/auth/email-release/verify` | POST |
| `/auth/register/start` | POST |
| `/auth/register` | POST |
| `/feedback` | POST |
| `/auth/login` | POST |
| `/me/profile` | PATCH |
| `/me/recovery-key` | POST |
| `/auth/recover` | POST |
| `/auth/activity` | POST |
| `/me` | GET, DELETE |
| `/me/avatar` | PATCH |
| `/auth/logout` | POST |
| `/auth/logout-all` | POST |
| `/groups` | GET, POST |
| `/groups/archived` | GET |
| `/groups/{g}` | GET, PATCH, DELETE |
| `/groups/{g}/overview` | GET |
| `/groups/{g}/counts` | GET |
| `/groups/{g}/codes` | POST, GET |
| `/groups/{g}/codes/{i}` | DELETE |
| `/groups/join` | POST |
| `/groups/{g}/members` | GET |
| `/groups/{g}/membership` | DELETE |
| `/groups/{g}/members/{u}` | PATCH |
| `/groups/{g}/invitations` | POST, GET |
| `/invitations` | GET |
| `/invitations/stream` | GET |
| `/groups/{g}/invitations/{i}` | DELETE |
| `/invitations/{i}/accept` | POST |
| `/invitations/{i}/decline` | POST |
| `/groups/{g}/audio-status` | GET |
| `/groups/{g}/events` | GET |
| `/events/{e}/manage` | GET |
| `/events/{e}/writers` | PUT |
| `/events/{e}` | PATCH |
| `/events/{e}/collect` | POST |
| `/events/{e}/contributions/me` | GET |
| `/events/{e}/fortunes` | POST |
| `/events/{e}/proposals/{p}/approve` | POST |
| `/events/{e}/proposals/{p}/reject` | POST |
| `/events/{e}/proposals/{p}` | DELETE |
| `/events/{e}/fortunes/{f}` | PATCH, DELETE |
| `/events/{e}/catalog` | GET |
| `/events/{e}/fill-builtin` | POST |
| `/events/{e}/prepare` | POST |
| `/events/{e}/text-only` | POST |
| `/events/{e}/publish` | POST |
| `/events/{e}/close` | POST |
| `/events/{e}/draft` | DELETE |
| `/events/{e}/archive` | GET |
| `/history` | GET |
| `/events/{e}/me` | GET |
| `/events/{e}/draw` | POST |
| `/voices` | GET |
| `/voices/{v}/sample` | GET |
| `/events/{e}/preparation` | GET |
| `/events/{e}/fortunes/{f}/retry` | POST |
| `/events/{e}/fortunes/{f}/preview` | GET |
| `/events/{e}/me/audio` | GET |

For [midnight emails](04-DATA.md#midnight-email), the 21:00 and 22:00 UTC seasonal jobs check the same stored deadline as the periodic job. The earlier winter run leaves the event open. After a delayed or interrupted run, `audio-tick` handles outstanding deliveries. The local [worker](../apps/api/data/jobs/audio.py) sends these emails only through Mailpit. The [template](../apps/api/mail_assets/recap.html) includes inline images and a plain text version. More than 40 draws use compact rows without avatars.

Since 0023, GitHub Actions calls `GET /maintenance/audio-tick` with a dedicated secret. Vercel Cron calls the protected GET endpoints `/maintenance`, `/maintenance/audio-summer` and `/maintenance/audio-winter`. Closure ends audio access and queues personal files for deletion. [Shared catalog recordings](AUDIO.md) remain. A draw trigger records a fortune reference within the same transaction. Legacy hidden entries respect `draws.hidden_at`. Personal history is read-only. When an event is cleaned up after 90 days, a trigger preserves the personal text and a shared title for the event.

## Avatars and names

Migration 0004 adds `users.avatar_id` with values 1–20. Existing accounts receive an initial value based on UUID. IDs map to stable positions in the local PNG portraits in `apps/web/src/avatars`, ordered in `Avatar.tsx`. Registration requires an explicit selection. `GroupIdentity` includes first and last names, @handle and avatar. Only the account holder can see contact details and middle name through their profile. Mouse movement and device tilt data stay in the browser.

## Tables and counts

For counts, the client sends a table and a specific banitsa. The server checks membership and the ID pair. Counts use `user_id` in `draws` even for legacy hidden history. Active members with no pieces have zero. Former members disappear from the list and their pieces stay allocated. Leaving, removal and table deletion preserve personal text and authorship. The server returns the generic Bulgarian label for “Table” for both table name and event title. The shared title in the database may have changed since departure. Rejoining restores name visibility.

Roles belong to each table membership. The Bulgarian owner and guest labels reflect profile gender. Every active member can invite guests and generate a code. Only the owner changes settings, lists and revokes active codes, removes guests, decides on proposals, closes the banitsa or deletes the table. When an owner leaves or closes their account, a random active guest takes over. A sole owner of an active table must first invite a guest or delete the table. Leaving cancels the guest's pending proposals and invitations. Personal history remains. The shared archive shows each text and its contributor. At midnight after the selected day, it reveals recipients in draw order.

Permanently [deleting a table](04-DATA.md#membership-and-invitations) ends access for everyone, including access to earlier events. Personal texts remain available. File deletion continues through the queue. `GET /groups/archived` lets owners find legacy tables to delete. There are no archive or restore actions.

## Live updates

The [overview](../apps/api/data/repositories/groups.py) checks membership and returns the primary banitsa, permitted texts and counts in a single SQL query. Session validation is separate. The browser fetches the overview alongside the profile and waits for session confirmation before displaying it. Personal draw queries support legacy events and recovery of a missing result with the same `request_id`. Normally the draw result arrives in the POST response.

[PostgreSQL](04-DATA.md#notifications) signals after COMMIT. One direct [LISTEN](../apps/api/data/inbox_stream.py) connection serves all subscribers on an event loop. Recipient UUIDs stay on the server. Every HTTP read still passes standard authorization checks.

The [client](../apps/web/src/app/LiveUpdates.tsx) maintains one SSE connection in the visible tab. `sync` refreshes personal invitations. `ready` indicates the subscription is active and missed changes should be fetched. `tables` refreshes open views and marks other data for reload. `access` also clears inactive cache entries. Signals within 100 ms are combined. The server closes the connection after 50 seconds to revalidate the session. On disconnection, the browser polls the open table every four seconds, the list every ten and invitations every twenty. The server always checks the authoritative deadline and piece availability.

## Page analytics

`PageAnalytics` uses Vercel Web Analytics only on the public domain. It accepts known routes, generalizes dynamic segments and removes parameters and fragments. It skips visits with detailed external referrer URLs. The app never calls `identify`, `group` or `track`. When changing domains, review the allowed origin in `PageAnalytics` and its tests.
