# FortuneBite architecture and SOLID reviews

## Latest audit after typing SQL results · 29 December 2026

**The last known architectural limitation was resolved.** In `d775133` the Domain–Data contracts specify SQL result fields. We reviewed the three API layers and React features and found no outstanding SOLID violation in the contracts and scenarios examined. Commit `acbf645` also tightened type checking in the standalone TypeScript client.

### Risks and verification

1. **Unexpected SQL columns.** A generic dictionary had accepted arbitrary fields. [Contracts](../apps/api/domain/interfaces/) now specify concrete results. The [Data validator](../apps/api/data/projections.py) checks missing and extra fields, nested values and scalar types. Tests mutate SQL results and confirm errors reveal no row values.
2. **Different audiences receiving the same fields.** We split [draw results, personal history and shared archive](../apps/api/domain/entities/draw_views.py). The contribution list had exposed the IDs of authors with closed accounts. The [management query](../apps/api/data/repositories/events.py) now hides those IDs while preserving internal authorship.
3. **Corrupt feedback blocking other jobs.** The [worker](../apps/api/data/jobs/feedback.py) validates the owner's message and sender confirmation independently. It delays only the affected job, preserves the deadline and attempt count and continues processing. [Tests](../apps/api/tests/test_feedback.py) cover a legacy empty confirmation, a score above five and privacy in logs.
4. **JSON reads of audio and streams in the standalone SDK.** The [client](../packages/api-client/index.ts) derives these routes from OpenAPI types and requires an explicit non-JSON reader. The [test](../packages/api-client/index.test.ts) covers both GET forms and CSRF transmission. React keeps its own [typed HTTP client](../apps/web/src/shared/api/endpoints.ts).

### SOLID assessment

| Principle | Scope | Result |
|---|---|---|
| **S · Single responsibility** | [Presentation](../apps/api/presentation/) handles HTTP, [Domain](../apps/api/domain/) decides access and mutations, [Data](../apps/api/data/) runs queries and checks results. React features share HTTP transport. | SQL stays out of Domain and Presentation. Repositories leave transaction completion to the caller. Data owns SQL row processing. |
| **O · Open/closed** | [Audio format selection](../apps/api/data/audio/formats.py), existing recordings and switching mail providers | A test format preserved older recordings. Pending mail for another provider left new jobs unblocked. Extra SQL result fields require an explicit model update. |
| **L · Liskov substitution** | [Adapter checks](../apps/api/tests/test_adapter_contracts.py) cover 41 contracts and 156 distinct implementation-method pairs, positional and keyword arguments, defaults, types and PostgreSQL behavior. | All registered implementations meet their contracts. Tests distinguish a missing row from a missing field, zero from an empty value and a boolean from an integer. |
| **I · Interface segregation** | Read, management, personal contribution, catalog, draw and delivery dependencies, including nested parameter and result types | Services receive operation-specific interfaces. No reviewed contract uses `Any`, raw SQL rows or a generic dictionary in place of a model. |
| **D · Dependency inversion** | The [composition root](../apps/api/bootstrap.py) connects services and adapters. Tests cover standalone Domain imports, allowed dependencies and cycles in [Python](../apps/api/tests/test_architecture.py) and [React](../apps/web/src/app/architecture.test.ts). | All 51 Domain modules load with `python -I -S`. There are no cycles among API modules, React files or features. |

### Evidence

- **Backend.** 128 Python modules and 390 edges, comprising 51 Domain modules, 45 Data, 23 Presentation, two configuration and seven application root modules. Standard mypy covered 129 files including the contract test. An additional `--strict --follow-imports=silent` pass covered 72 files including all Domain and repository modules. A separate probe rejected six deliberate errors, including member email access, reading session data through a profile and reading feedback text through the confirmation.
- **Frontend.** 98 application files and 305 edges, with nine dependencies across 11 features. All 60 operations directly requested by features matched OpenAPI. The public contract contained 67 paths and 74 operations. After `scripts/client.sh`, OpenAPI, generated types and React limits matched `ecaced2`.
- **Tests.** Temporary PostgreSQL, Mailpit and local S3-compatible storage supported 444 API tests and 19 subchecks. Also passed were 67 React tests, nine username checks, one offline TypeScript client test and 31 Playwright scenarios in each of Chromium, WebKit and Firefox, totaling 93 runs without live synthesis. Ruff, TypeScript, Vite build, bundle and documentation checks passed.
- **Data and behavior.** Migrations and a temporary restore passed with sole head `0026`. The [deadline](../apps/api/tests/test_events.py) remained immutable after the first write, including early closure and direct database updates. The [local load test](../scripts/benchmark.py) queued 200 audio jobs with seven SQL statements. Among 180 concurrent operations, 106 returned expected HTTP 409 conflicts. No new migration was needed.

### Limits

mypy checks field usage without executing SQL strings. Query changes therefore require [read-time validation](../apps/api/tests/test_projections.py) and PostgreSQL tests. FastAPI wiring through `app.state` is checked at runtime. Three live GlasLab tests were skipped. We neither inspected Production nor sent real email. The verdict applies to the dependencies and behavior examined. No test can certify every possible scenario.

## Earlier audit after nine fixes · 29 December 2026

**Commit `040637c` on `refactor/architecture` addressed all nine findings from `b51c7c0`.** The review followed React and HTTP requests through business rules, PostgreSQL, background jobs and responses. No defect remained in the nine scenarios. Some cross-layer data still used dictionaries with dynamic fields at this stage.

### Fixes and checks

| # | Problem | Resolution and evidence |
|---|---|---|
| 1 | Unsupported recordings could be drawn. History exposed a broken link during recovery. | [Counting and selection](../apps/api/data/repositories/stock.py) now check version, key and fingerprint like playback. [Tests](../apps/api/tests/test_recording_availability.py) cover unknown version, wrong extension, stale fingerprint, missing file, recovery and replay of the same draw. |
| 2 | Mail attempts ran out without sending. | The [worker](../apps/api/data/jobs/feedback.py) selects compatible jobs before incrementing attempts. [After six passes](../apps/api/tests/test_feedback.py), jobs for a different provider still had zero attempts. Restoring settings allowed delivery within the original 20 hours. Ambiguous SMTP outcomes never triggered a second send. |
| 3 | Closing an undated legacy event returned 500. Lists and management hid the action. | Owners can close it from management. The [service](../apps/api/domain/services/events.py) sets `closed_at` and leaves `ends_at` null. [Tests](../apps/api/tests/test_events.py) cover `open`, `scheduled`, role, version and cleanup deadline. Existing deadlines remain immutable. |
| 4 | A second ready recording lacked a play button. | [React](../apps/web/src/features/audio/usePreparation.ts) tracks visible entries, versions, role and counts. A [browser test](../apps/web/tests/table-fortunes.spec.ts) adds and removes a ready recording between refreshes. The button count goes from one to two and back. |
| 5 | Profile writes depended on SQLAlchemy implicitly tracking one object. | The [contract](../apps/api/domain/interfaces/auth.py) provides read-only access. Explicit account operations write within the current transaction. A [detached-copy double](../apps/api/tests/test_auth_domain.py) and [PostgreSQL](../apps/api/tests/test_auth.py) confirm persistence on reread. |
| 6 | One event interface required 21 methods and catalog reads loaded proposals. | [Four read and eight write contracts](../apps/api/domain/interfaces/events.py) complement seven fortune contracts. The catalog requires four methods and draft deletion five. [Tests](../apps/api/tests/test_event_domain.py) provide only permitted methods. Locked events have type `EventState` and deadlines allow null. |
| 7 | A GlasLab pause blocked cached catalog files. | The [worker](../apps/api/data/jobs/audio.py) checks cache before synthesis. Backoff only affects the relevant quota. [Tests](../apps/api/tests/test_audio.py) cover a separate provider, voice samples, present and absent files, and a 429 after event closure or lease expiry. Waiting preserves exact attempt counts. |
| 8 | JSON clients could request audio and continuous streams. | The [HTTP client](../apps/web/src/shared/api/endpoints.ts) restricts `load()` to JSON. [Type checks](../apps/web/src/shared/api/endpoints.test.ts) exclude audio and the invitation stream. The [contract](../apps/api/tests/test_http_contracts.py) describes MP3 responses 200 and 206 and range headers for 206 and 416. |
| 9 | Registration allowed 80 characters in the browser and 100 in the API. | Keep 100 characters for each of the three names. The [generator](../scripts/client.sh) shares the API limit with React. [Client](../apps/web/src/features/authentication/schema.test.ts) and [server](../apps/api/tests/test_http_contracts.py) tests cover 80, 81, 100 and 101 characters. |

### Assessment by principle

| Principle | Result |
|---|---|
| **S** | Presentation handles HTTP models. Domain decides authorization. Data handles persistence and external operations. Recording version checks are shared and catalog reads skip other people's proposal texts. |
| **O** | A second test format preserved existing recordings and isolated quotas. Switching mail providers preserved earlier jobs. A new public format would require both adapter and OpenAPI updates. |
| **L** | [41 contracts](../apps/api/tests/test_adapter_contracts.py) covered 156 distinct implementation-method pairs with typed parameters and returns. Besides mypy and argument checks, behavior tests covered detached profiles, two audio formats, competing workers and interrupted deliveries. |
| **I** | Events and fortunes have distinct dependencies per operation. Profile, password and code contracts are separate. Audio and invitation streams exclude JSON loading. |
| **D** | All 46 Domain modules loaded via `python -I -S` without third-party packages. [Application setup](../apps/api/bootstrap.py) injects adapters. [Python](../apps/api/tests/test_architecture.py) and [React](../apps/web/src/app/architecture.test.ts) tests found no forbidden dependencies or cycles. |

### Scope and limits

The dependency check covered 46 Domain, 23 Presentation, 42 Data and two configuration files. React coverage included 98 TypeScript and TSX files across 11 features, excluding generated types and tests. The review also covered service wiring, migrations, workers, shared API client and verification scripts. Alembic still had one head, 0026, with no new migration. Against `b51c7c0`, all 67 paths and 74 operations remained. Only the response descriptions of three audio routes changed. Among 26 GET operations, 22 return JSON, three audio and one a continuous event stream.

Passing checks included 425 API tests and 19 subchecks, 67 React tests, nine username checks and 31 Playwright scenarios per browser in Chromium, WebKit and Firefox, totaling 93. Each used a separate temporary database with registration limits enabled. Ruff, mypy over 121 files, Prettier, TypeScript, build, client package checks and restore passed. Fixtures used PostgreSQL, Mailpit, local S3 and ready catalog recordings. Three live GlasLab tests were skipped.

A temporary local probe used 200 pieces, one pending and two with incompatible recordings. Counters, preparation and selection agreed on 197 ready. Replaying a single `request_id` left 196 available and one history row. This probe was outside the permanent test totals. The separate [load test](../scripts/benchmark.py) exercised 180 concurrent operations with 99 expected conflicts and queued 200 jobs in seven SQL statements.

**Limitation at `040637c`, fixed in `d775133`.** Neither `Mapping[str, Any]` nor `Mapping[str, object]` specified the required keys for each SQL projection. The next stage introduced concrete models and read-time validation. The second audio format is a test double. Metadata alone cannot establish file existence. First playback of a missing file schedules recovery and returns 503 while preserving the text.

## Earlier audit of b51c7c0 · 29 December 2026

Most of the code followed SOLID. All three previous changes were present. Domain ran without third-party packages, fortunes had seven interfaces and recordings retained format versions. The earlier compatibility conclusion was too broad. It checked the worker and playback but missed how the piece list and draw operation judged readiness.

### Assessment by principle

| Principle | Working | Gap |
|---|---|---|
| S | Presentation validates HTTP. Domain owns commands and rules. | Modules disagree about audio availability. Catalog reads fetch proposals. |
| O | A registry selects adapters by stored version. | Global GlasLab backoff blocks local cache. Mail changes interfere with old jobs. |
| L | 30 signatures verified including seven fortune operations. | Profile writes depend on undocumented change tracking, yielding different results on reread. |
| I | Addition, moderation and editing have separate dependencies. | Event lifecycle and HTTP readers expose excess operations. |
| D | Domain imports only the standard library. Composition injects implementations. | Profile saving assumes SQLAlchemy-like shared sessions. The locked event loses its type before reaching the service. |

### Priority findings

1. **Draw without playable audio.** [Counting](../apps/api/data/repositories/stock.py) and [draws](../apps/api/data/repositories/draws.py) accepted `status='ready'`. [Playback](../apps/api/domain/services/audio.py) also checked [version, extension and fingerprint](../apps/api/data/audio/formats.py). An unknown version at revision 0026 yielded zero ready in preparation, true `can_draw`, draw 201 and audio 404. First playback of a missing file returned 503 and started recovery. A stale history link to the pending recording returned 404. Share metadata eligibility across counting, selection, history and playback. Keep network checks outside the lock. Test exclusion of unsupported recordings and preservation of drawn text during repair.
2. **Mail attempts consumed without delivery.** The [worker](../apps/api/data/jobs/feedback.py) counted attempts before checking provider compatibility. With Mailpit active, two Gmail jobs in a temporary database and accelerated retries, five passes made zero transport calls yet both jobs became `failed` and lost their recipient and body. Claim compatible jobs only. Separate configuration waits from attempts. Keep the 20-hour deadline and avoid resending after ambiguous SMTP results.
3. **Closing undated legacy events returned 500.** [Event state](../apps/api/domain/entities/events.py) permits `ends_at=None`. [Closure](../apps/api/domain/services/events.py) raised `TypeError` on `min(event.ends_at, repo.now())` for two test rows with `legacy_extra=true` on revision 0026, one `open` and one `scheduled`. Production prevalence was unknown. Use manual closure time for `closed_at` or return an explicit business error. Type the [lock result](../apps/api/domain/services/event_access.py) and preserve existing deadline immutability.
4. **A second ready recording lacked a play button.** Chromium received one and then two ready pieces with no intervening `pending`. The [table](../apps/web/src/features/events/TableBanitsa.tsx) read the list three times. The [audio module](../apps/web/src/features/audio/usePreparation.ts) fetched preparation once. Two texts shared a single play button. The [list](../apps/web/src/features/fortunes/Writings.tsx) passed only event ID and two unchanged flags. Refresh preparation when pieces or versions change, including in another tab. Test removal too.

### Contracts and extensibility

5. **Implicit profile tracking.** The [service](../apps/api/domain/services/auth_profiles.py) mutated an object from a different dependency and called [`save()`](../apps/api/domain/interfaces/auth.py) without arguments. The [adapter](../apps/api/data/repositories/accounts.py) called `flush()` on a shared session. A detached-copy double returned the edit in the response but the old value on reread. This showed a substitution risk, with no demonstrated loss in PostgreSQL. Pass changes explicitly or document tracking. Verify from a separate session.
6. **Broad event interface.** [`EventLifecycle`](../apps/api/domain/interfaces/events.py) had 21 methods including inherited ones. [Draft deletion](../apps/api/domain/services/events.py) used five. Reading 20 catalog texts issued an extra [query for proposal texts and authors](../apps/api/data/repositories/events.py) and discarded the result. Split access checks from management details and expose only required operations for drafts, settings and closure.
7. **Global GlasLab backoff blocked a cached file.** [Job claim](../apps/api/data/repositories/recordings.py) tested `glaslab-backoff` before [shared file lookup](../apps/api/data/jobs/audio.py). The worker skipped the test job until backoff ended and then used cache with zero synthesis requests. Scope pauses by provider quota and check immediately before an external call.
8. **JSON helpers exposed incompatible operations.** [`read().load()`](../apps/web/src/shared/api/endpoints.ts) accepted all three audio routes and the invitation stream. The [transport](../apps/web/src/shared/api/http.ts) parsed every nonempty success as JSON. A simulated `audio/mpeg` 200 yielded `ApiError` with status 0. The UI used a player and `EventSource` separately. Split URL construction from JSON reads, document binary 200 and 206 responses in OpenAPI and restrict `load()` to JSON.

### Separate consistency issue

9. **Name lengths differed.** [React](../apps/web/src/features/authentication/schema.ts) allowed 80 characters and the [API](../apps/api/presentation/schemas/auth.py) allowed 100. Checks at 80, 81, 100 and 101 letters disagreed at 81 and 100. Generate a shared limit and test all three names. This mismatch alone cannot establish a SOLID violation.

### Evidence

The review covered all API layers, wiring, SQL, migrations, workers, 11 React features, shared transport, generated client, tests, scripts and CI. [Layer checks](../apps/api/tests/test_architecture.py) and [React boundaries](../apps/web/src/app/architecture.test.ts) passed. Saved deadlines remained immutable.

Passing results included 362 API tests and 19 subchecks, 60 React tests, 29 Chromium scenarios, nine username tests, a revision 0026 restore, Ruff, mypy, TypeScript, Prettier and web build. OpenAPI matched the repository. Three live GlasLab tests were skipped. Production, real email and external storage were outside scope.

The [adapter test](../apps/api/tests/test_adapter_contracts.py) checked whether signatures accepted corresponding arguments. Of 151 distinct implementation-method pairs, 79 lacked an explicit return annotation. mypy inferred `Any` for `locked()` and its deadline. Additional substitution and boundary probes were temporary and excluded from permanent test counts.

## Earlier audit of three limitations · 29 December 2026

**Commit `6d6ebed` on `refactor/architecture` addressed all three limitations from the previous audit.** Regenerated OpenAPI, React types and shared limits matched their previous versions. The schema remained at 0026 and the saved deadline stayed immutable.

| # | Problem | Change and verification |
|---|---|---|
| 1 | Domain depended on Pydantic and the email library. | Presentation converts [event requests](../apps/api/presentation/schemas/event_commands.py) and [feedback](../apps/api/presentation/schemas/feedback.py) into immutable commands. Sign-in receives an email normalization function. The [dependency test](../apps/api/tests/test_architecture.py) loads all 46 Domain modules without third-party packages. [Command tests](../apps/api/tests/test_event_commands.py) also call them without HTTP. |
| 2 | One interface exposed every fortune method to every operation. | [Seven interfaces](../apps/api/domain/interfaces/events.py) cover original text, catalog, approval, rejection, withdrawal, editing and removal. [Tests](../apps/api/tests/test_event_domain.py) use doubles exposing just the relevant methods. [Adapter checks](../apps/api/tests/test_adapter_contracts.py) cover 30 contracts and 151 distinct implementation-method pairs. |
| 3 | New formats could change recognition of existing recordings. | The [registry](../apps/api/data/audio/formats.py) selects by stored version. [Original key checks](../apps/api/tests/test_audio_formats.py) cover migration 0006 and both v1 readings. The [integration test](../apps/api/tests/test_audio.py) processes two versions in one queue, draws from each banitsa and plays each result. |

### Assessment by principle

- **S** — Presentation validates HTTP, Domain owns rules and Data manages storage and formats.
- **O** — A new audio format needs an adapter and registration. Format selection is separate from authorization and retries.
- **L** — Checks covered signatures and behavior after substitution, missing recordings, unknown versions and feedback resubmission.
- **I** — Withdrawing a proposal needs no approval, fortune creation or recording methods.
- **D** — Domain uses its contracts and the standard library. [API setup](../apps/api/bootstrap.py) injects implementations.

### Verification

Temporary PostgreSQL, Mailpit and RustFS supported 362 tests and 19 subchecks. Also passing were 60 React tests, 29 Chromium scenarios without external synthesis, nine reference username tests, Ruff, mypy over 121 files, web checks and build. The standalone worker loaded its CLI using only Docker package files. Of 180 concurrent operations, 108 yielded expected conflicts. Preparing 200 recordings took seven SQL statements.

The application still used GlasLab MP3. The second format was a test double. Three live GlasLab tests were skipped. A new public provider, deployment and Production were outside scope. Follow the [compatibility rules](AUDIO.md#recording-versions) when changing formats. This verdict covers the tested dependencies and behavior, with no universal guarantee for future changes.

## Earlier audit after twelve changes · 29 December 2026

We reviewed `refactor/architecture` after API commit `af6d093` and React commit `92db36b`. **All twelve agreed changes were implemented.** The owner's decision to save a deadline only once superseded the earlier recommendation to allow edits.

### Results

| # | Change | Evidence |
|---|---|---|
| 1 | [Settings](../apps/web/src/features/events/EventSettings.tsx) show a read-only date. [Domain](../apps/api/domain/services/events.py) rejects replacement and [PostgreSQL](../apps/api/migrations/versions/immutable_deadline.py) also rejects clearing it with `NULL`. | [Integration tests](../apps/api/tests/test_events.py) cover creation, racing first writes, earlier and later dates, direct SQL, old drafts and early closure. The [browser](../apps/web/tests/table-fortunes.spec.ts) also verifies voice changes without resending the deadline. |
| 2 | The [approval editor](../apps/web/src/features/events/Writers.tsx) keeps its opening version. Changes reveal the current choice and block writes pending acknowledgment. | [Two tabs](../apps/web/tests/writers.spec.ts) for one owner. The first reflects the second after refresh. Acknowledgment makes the next write use the confirmed version. |
| 3 | [Storage](../apps/api/data/audio/storage.py) treats missing objects identically during size checks and reads. | [Simulated and RustFS tests](../apps/api/tests/test_audio_s3.py) trigger recovery only for missing objects. Explicit missing bucket errors and temporary failures skip it. |
| 4 | [Code delivery](../apps/api/domain/services/auth_codes.py) owns invalidation. The [mail adapter](../apps/api/data/auth_mail.py) contains no SQL. | [Failed delivery](../apps/api/tests/test_auth_domain.py), [blocked address](../apps/api/tests/test_mail_delivery.py) and [separate transaction](../apps/api/tests/test_auth.py). |
| 5 | Adapters report mail retry safety and whether every synthesis job should wait. Domain decides when to retry. | [Interrupted delivery](../apps/api/tests/test_feedback_contract.py) and [queue backoff](../apps/api/tests/test_recording_policy.py). Old recording keys survived. |
| 6 | The [feedback repository](../apps/api/data/repositories/feedback.py) accepts the `reference` keyword. | A [permanent check](../apps/api/tests/test_adapter_contracts.py) compares 24 contracts against 150 distinct implementation methods including keyword and positional calls and omitted defaults. |
| 7 | Draws, tables, invitations and memberships have separate read interfaces. Events keep their existing split. | [Read-only doubles](../apps/api/tests/test_table_services.py) and [event reads](../apps/api/tests/test_event_domain.py). An expired event on GET no longer triggers `commit`. |
| 8 | The [transaction boundary](../apps/api/data/database/runtime.py) releases the session after reading. Services receive [UnitOfWork](../apps/api/domain/interfaces/transactions.py) for necessary early commits. | [100 simultaneous requests](../apps/api/tests/test_draws.py), [HTTP 503 recovery](../apps/api/tests/test_http_contract.py), standalone username lookup and preservation of an active transaction. |
| 9 | Reads and writes share the context's `QueryClient`. | A [two-client test](../apps/web/src/app/queryClient.test.tsx) shows that only the intended cache updates. |
| 10 | The [application](../apps/web/src/app/updates.ts) combines refresh rules defined by individual features. | [Tests](../apps/web/src/app/updates.test.ts) check dependent queries on success and conflict. |
| 11 | [Request types](../apps/web/src/shared/api/endpoints.ts) require versions for both `If-Match` operations. The client permits an optional code-issuance body and forbids clearing the date. | [Compilation and header checks](../apps/web/src/shared/api/endpoints.test.ts). All paths and operations remain. Only `Edit.ends_on` was clarified in OpenAPI. |
| 12 | Shared rules for [200 fortunes](../apps/api/domain/policies/contributions.py), [168-hour sessions](../apps/api/domain/policies/sessions.py) and [24-hour invitations with 15 attempts per 60 seconds](../apps/api/domain/policies/invitations.py). The [generator](../scripts/client.sh) exposes required limits to React. | [CI](../.github/workflows/ci.yml) runs mypy, architecture tests and generated-file comparisons. [PostgreSQL tests](../apps/api/tests/test_groups.py) cover both invitation channels. |

### Assessment by principle

- **S** — Code invalidation is separate from sending. Repositories never commit a caller's transaction on their own. As [AudioService](../apps/api/domain/services/audio.py) grows, watch for playback and scheduling changing independently.
- **O** — A provider with equivalent capabilities can reuse retries. A new provider still needs an adapter and a check of permitted feedback schema values. At this stage no separate mechanism preserved [v1 identifiers](../apps/api/data/audio/glaslab_v1.py) when introducing a new format.
- **L** — Implementations accepted the contracted calls. Behavior tests covered missing objects, conflicts and failed delivery. Matching signatures alone cannot prove equivalence for every input.
- **I** — Result and list readers worked without write methods. At this stage `FortuneRepository` still combined additions and moderation.
- **D** — [API setup](../apps/api/bootstrap.py) selected implementations and React obtained its cache from context. Some Domain input models still used Pydantic.

### Scope and limits

The review covered all API layers, background jobs and workers, schema and migrations, 11 React features, shared code and generated client, scripts, CI and documentation. Three separate reviews of frontend, transactions and providers identified gaps involving dated drafts, unavailable voices, blocked addresses, request contracts and recovery transactions. These were fixed.

The final run passed 281 API tests and 19 subchecks with temporary PostgreSQL, Mailpit and RustFS, skipping three external GlasLab tests. React passed 60 tests in 13 files. Chromium, Firefox and WebKit passed 29 scenarios each, including immutable dates and two tabs. Also passing were nine reference username tests, Ruff, TypeScript, Prettier, Vite, bundle checks and mypy over 116 files. Two Pydantic computed properties have local exceptions limited to `prop-decorator`, with unused exceptions checked. Checks ran locally without starting GitHub Actions.

Load checks yielded 103 expected conflicts among 180 operations. Preparing 200 recordings took seven SQL statements. The restore rehearsal confirmed revision 0026, 20 active entries and deadline protection. A populated migration test verified preservation of deadlines across upgrade, rollback of 0026 and reapplication.

The demo database and Production remained unchanged. No physical devices, live mail, cloud storage or new synthesis through public GlasLab were tested. The verdict applies to the reviewed code and scenarios.

## Historical findings

The following sections cover earlier versions. Line numbers refer to the indicated commits. The latest audit appears at the top.

## Post-refactor review · 29 December 2026

Revision `4b1f886` on `refactor/architecture`. **SOLID compliance was incomplete.** The backend had three layers and React had 11 features. [Python](../apps/api/tests/test_architecture.py) and [React](../apps/web/src/app/architecture.test.ts) checks found no forbidden dependencies or cycles within scope. Substituting implementations still changed some behavior.

### Immediate fixes proposed at the time

Two owner-facing defects were reproduced in Chromium with temporary PostgreSQL. These were distinct from the SOLID findings below.

1. **A text-only deadline edit failed after the first accepted fortune.** Changing only the date in management sent `audio_mode: "required"` even though the [form](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/features/events/EventSettings.tsx#L24) hid the voice control. The [server](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/services/events.py#L99) correctly returned `409 invalid_state`. Commit `18cd1a8` introduced this behavior. At `a7b314e` the form omitted the absent field. The initial recommendation was to omit it again and verify the new date and unchanged text-only mode after reload. The later immutable-date decision superseded that recommendation.
2. **An older tab could overwrite a newer approval choice.** Tab one opened in approval mode. Tab two saved free contributions at version 2. After [automatic refresh](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/features/events/EventPage.tsx#L14), tab one still showed approval. Saving unchanged made the [editor](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/features/events/Writers.tsx#L47) send the old mode with version 2. The server returned 200 and restored approval as version 3. This predated the refactor. Capture choice and version together when opening the form. On conflict, show the current mode and require renewed confirmation.

### Assessment at 4b1f886

| Principle | Finding | Check for the fix |
|---|---|---|
| S | The [mail adapter](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/auth_mail.py#L20) sends email and invalidates codes via SQL on failure. The [service](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/services/auth_codes.py#L43) expects only a `bool`. Changing senders could lose invalidation. | Let the service invalidate through the repository. A test sender returning `False` must invalidate even during background delivery. |
| O | Domain retries depend on [`resend`](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/policies/delivery.py#L7) and [`glaslab_429`](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/policies/recordings.py#L75). | A second provider with equivalent capabilities should work without extra Domain branching. Adapters should signal retry safety and global delays. |
| L | [RecordingReader](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/interfaces/audio.py#L9) requires `FileNotFoundError`. [S3](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/audio/storage.py#L143) recognizes 404 on size check but [reading](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/audio/playback.py#L27) converts it to `OSError`. | A 404 on HEAD triggered [recovery](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/presentation/routers/audio.py#L68) once. A 404 on GET after successful HEAD triggered none. Expect one in both cases and none on temporary failure. |
| I | Despite [DrawReader](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/interfaces/draws.py#L29), [personal results](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/services/draws.py#L68) require writes. On expiry the trace was `event → now → commit → expired` without changes. | Reads should need only `DrawReader`. If a draw detects expiry, persist the state change even when rejecting the action. |
| D | [React reads](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/shared/api/client.ts#L15) use context. [Refreshes](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/shared/api/endpoints.ts#L51) and [some components](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/features/profile/Details.tsx#L30) write through a global client. Both currently point to one instance. | Swap `QueryClientProvider`. Check reads and writes share the replacement and leave the original cache untouched. |

### Additional maintenance risks

- Of 148 unique methods across 17 interfaces, one rejected keyword arguments. [FeedbackOutbox](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/interfaces/feedback.py#L13) specifies `reference` while [PostgresFeedbackOutbox](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/repositories/feedback.py#L31) accepts `ref`. The current positional call works. Signature checks alone say little about behavior.
- [Username lookup](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/repositories/accounts.py#L49) starts a transaction. An active transaction on the same session reproduced `InvalidRequestError`. This [interface](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/interfaces/auth.py#L31) hides the constraint, limiting reuse. Ordinary sign-in showed no failure.
- The [shared request client](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/shared/api/endpoints.ts#L23) made the version optional even where OpenAPI requires `If-Match`. TypeScript compiled probes without a version for [fortune deletion](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/api/generated/types.ts#L5046) and [draft removal](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/web/src/api/generated/types.ts#L5475). Neither request was executed. Make versions mandatory in these types.
- The 168-hour limit appears in [Domain](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/services/auth_sessions.py#L12), [session queries](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/repositories/auth_sessions.py#L24), [session checks](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/database/runtime.py#L117) and [cleanup](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/data/jobs/maintenance.py#L18). The [200-fortune limit](https://github.com/HHristov22/fortune-bite/blob/4b1f886a75a829cc614ede68e91a36c9ec82c4aa/apps/api/domain/policies/contributions.py#L6) also appears in three React components. Values agreed. Use one source or verify consistency when changing them.

### Scope and results

The review covered API and React dependencies, services, repositories, jobs, email, audio and client contract. All 74 operations on 67 paths matched stored OpenAPI. Both generated type copies matched.

Passing checks included 224 API tests and 19 subchecks with PostgreSQL, Mailpit and RustFS, 57 React tests and nine reference username tests. Three external GlasLab tests were skipped. Additional mypy checks outside CI produced 11 diagnostics in seven files, partly due to decorator analysis limitations. These counts cannot establish a runtime defect count.

Both Chromium reproductions were temporary and excluded from permanent tests. This review changed documentation only. Production remained untouched.

## Earlier review and follow-up

29 December 2026 · `main` at `908df02` · local schema `0025` · branch `refactor/architecture`

**After the review**, all 12 cases below were fixed on `refactor/architecture`. See [module boundaries](ARCHITECTURE.md#module-boundaries), the [submission contract](05-API.md#add-fortunes-after-creation) and the [verification log](../PROGRESS.md). Schema 0025 remained. Older clients without `expected_approval` still followed current permissions. Personal history used “Table” for both titles when membership could not be confirmed.

After those fixes, we split the [backend into three layers](ARCHITECTURE.md#three-backend-layers) and [web app into features](ARCHITECTURE.md#react-feature-modules). Registration and session services have independent checks. Feedback retry policy is separate from message delivery. The pre-fix state and old code links below refer to `908df02`. Reducing background requests on open tables remained separate work.

## After separating the layers

| Principle | Implementation and checks |
|---|---|
| S | [Registration](../apps/api/domain/services/auth_registration.py), [sessions](../apps/api/domain/services/auth_sessions.py) and [code delivery](../apps/api/data/auth_mail.py) change independently. React forms and requests live with their features. |
| O | A different recording store implements [RecordingReader](../apps/api/domain/interfaces/audio.py) and connects through [bootstrap.py](../apps/api/bootstrap.py). Playback rights remain in [AudioService](../apps/api/domain/services/audio.py). |
| L | [Banitsa tests](../apps/api/tests/test_event_domain.py) use plain values and repository doubles. [PostgreSQL tests](../apps/api/tests/test_events.py) run the same operations with real transactions. New implementations must preserve conflict and expiry behavior. |
| I | [EventReader](../apps/api/domain/interfaces/events.py) reads without change or delete methods. Banitsa management and guest contributions use separate interfaces. |
| D | Domain defines required operations and Data implements them. [Automated checks](../apps/api/tests/test_architecture.py) detect direct Domain dependencies on FastAPI, SQLAlchemy or adapters. |

The checks cover specific dependencies and scenarios. When adding features, also review whether each module retains one clear responsibility.

## What the new tests cover

The links in this table point to the regression tests at `a7b314e`.

| # | Expected behavior | Regression tests |
|---|---|---|
| 1 | Former guests see “Table” after renaming or deletion. Rejoining reveals the current name. | [Departure and removal](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_events.py#L110) · [Rejoining](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_groups.py#L507) |
| 2 | Guests reconfirm a changed action even after inheriting ownership. Conflicts preserve text. | [Original text](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_events.py#L269) · [Catalog](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_events.py#L301) · [Two profiles](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/web/tests/resilience.spec.ts#L28) |
| 3 | A lost or late response opens exactly one fortune for the same request. | [One and two pieces](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/web/tests/resilience.spec.ts#L160) |
| 4 | Drafts survive 503. Revocation hides content. Editing resumes after the response. | [Refresh](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/web/tests/resilience.spec.ts#L99) · [Delayed write](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/web/tests/resilience.spec.ts#L130) |
| 5 | An inactive voice still permits text-only mode and, under the then-current rules, a deadline change. New audio needs an active voice. | [API rules](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_events.py#L998) · [Deadline form](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/web/tests/table-fortunes.spec.ts#L169) |
| 6 | Closure returns 200 despite queue failure. The next successful attempt deletes the file. | [Closure and retry](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_http_contract.py#L60) |
| 7 | Two simultaneous feedback requests use two connections total. A failed write preserves the quota. | [Limited pool](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_feedback.py#L264) · [Rollback](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_feedback.py#L294) |
| 8 | Interrupted SMTP delivery stays unknown after the last attempt or expiry. | [Last attempt and expiry](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_feedback.py#L315) |
| 9 | Giving an old draft a valid deadline enables immediate additions. | [Text and catalog](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_events.py#L135) |
| 10 | Returning to edit retains ready recordings and resumes pending work. | [Audio job recovery](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_audio.py#L463) |
| 11 | OpenAPI describes actual JSON responses including conflict versions. | [HTTP 422 and 409](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_http_contract.py#L102) · [Response schemas](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_http_contract.py#L123) |
| 12 | Preparation counts track actual entries on creation, addition and removal. | [Empty banitsa](https://github.com/HHristov22/fortune-bite/blob/a7b314e3e3b7880ca2369790c8026d28d0189af7/apps/api/tests/test_audio.py#L438) |

## State before the fixes

**FortuneBite partially followed SOLID.** The most visible weaknesses were mixed responsibilities and direct infrastructure dependencies. For example, closing a banitsa recorded the owner's decision, began project-wide file cleanup and could report failure for an action that had already succeeded.

Keep React, FastAPI and one PostgreSQL database. First protect personal history, guest intent at submission and draw results. These three defects directly affect participants. Separate responsibilities around each fix through small changes with dedicated tests.

## SOLID assessment at 908df02

| Principle | Assessment | Proposed change |
|---|---|---|
| **S** | Partial. [auth.py](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/auth.py) combines 18 routes, input models, registration, codes, sessions and account closure with ownership transfer. [events.py](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py) mixes 19 routes, SQL, acceptance rules, legacy compatibility and audio. | First separate accepting a fortune, closing a banitsa and closing an account. Each owns its transaction. HTTP validates input and maps outcomes to responses. Preserve common lock order. |
| **O** | Partial. [Middleware](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/main.py#L76) infers audio work from HTTP methods and URL fragments. The [client](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/api.ts#L84) parses URLs to select refreshes. Each new operation could affect both lists. | Explicitly signal work after committed job creation. Keep periodic queue checks. Define affected React cache keys beside the operation. |
| **L** | No direct violation established. Inheritance mostly serves data models. Local files and S3 share [one module](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio_store.py). | Run the same tests for missing objects, range reads, repeated deletion and shared catalog preservation against both. |
| **I** | Partial. [Writers.tsx](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Writers.tsx#L7) narrows types with `Pick`. The [table view](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L215) reloads the full management model. The [personal view](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/draws.py#L211) returns every drawn piece during availability checks. | Separate a short status response from full management and history data. Preserve recovery of pending draws by `request_id`. |
| **D** | Weak. The [worker](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio_worker.py#L21) imports logic from HTTP routes. [Events](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L12) import SQL helpers and permissions from the group router. [Feedback delivery](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/feedback.py#L188) decides retries from SMTP and HTTP exceptions. | Move shared rules and queries outside FastAPI. Inject storage and synthesis into the worker. Let mail adapters translate failures to common queue outcomes. Use functions or a small `Protocol` where substitution matters. |

Useful examples include [username selection](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/username.py#L71) with injected reservation and randomness functions, [shared stock calculations](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/stock.py), [speech preparation](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/speech_text.py) and [ownership succession](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/ownership.py). Preserve server-side piece selection, PostgreSQL uniqueness constraints, membership checks and atomic draw and history writes.

## Local reproductions

P1 marks the first fixes. P2 covers specific failures, draft loss and contract discrepancies. P3 affects a counter hidden on the current screen. Line numbers below refer to the reviewed commit.

### 1. P1 · Former guests learned a renamed table's new name

A guest drew a piece, then left or was removed. The owner renamed the table via `PATCH /groups/{g}`. In both scenarios `GET /history` returned `accessible=false` and a neutral `group_name`, yet `title` exposed the new name even after `DELETE /groups/{g}`.

[Renaming](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/groups.py#L409) updates the active primary banitsa title too. [History](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/draws.py#L127) restricts only `group_name`. A [trigger](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/migrations/versions/references.py#L81) preserves the latest title and the [screen](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Draw.tsx#L260) displays it after access ends. The [existing test](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/tests/test_groups.py#L564) changed only `groups.name` in SQL, missing route behavior.

Apply the [former-member rule](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/ARCHITECTURE.md#L116) to both fields on the server. Use a neutral name if no reliable historical title exists. If the exact title at draw time matters, add a migration to store it with the personal result. Test departure, removal, rejoining and deletion. Preserve received text and authorship.

### 2. P1 · Submitting for approval could add text directly

A guest opened the editor under `review`. Before the next refresh, the owner changed to `all`. Submitting the [original editor request](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L367) yielded HTTP 201, one accepted fortune and no proposals. The [API](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L516) applied current rights without knowing what the guest confirmed. With voice enabled, acceptance also started [audio preparation](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L494).

Capture the intended action on opening the editor. Under the banitsa lock, compare proposal or direct addition against the member's current rights. On mismatch, return 409, preserve text and request a new choice. Test the reverse switch and ownership transfer. A conflict must create neither a piece nor an audio job. The [catalog](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/FortuneCatalog.tsx#L39) already sends `expected_version`.

### 3. P1 · A committed draw could leave its result unseen

In Chromium, the server handled a draw of the last piece and its retry. Both responses were interrupted before reaching the browser. The [server](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/draws.py#L245) returned 201 and 200 with the same `draw_id`. History contained one row. After automatic refresh the button disappeared and the result dialog never opened.

The [client](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Draw.tsx#L139) finds `request_id` in `GET /events/{e}/me` and clears it. The [dialog](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Draw.tsx#L206) relies solely on POST. With pieces left, another click starts a different draw.

Accept a matching GET or POST result once per account, event and request. Clear the error and pending ID after recovery. Test one and two available pieces, a late POST and a refresh after dismissal. One action should create one row and open one dialog.

### Other confirmed problems

| # | Priority | Reproduction | Proposed fix and acceptance check |
|---|---|---|---|
| 4 | P2 | One background [refresh](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L215) returning 503 closed the dialog and lost the draft. With a delayed POST the [editor](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L379) allowed more typing, enabled the button and cleared the second draft when the first response arrived. | Keep the editor on temporary failure. Revoke access on lost permissions. Lock until response or clear only the submitted version. Test both in Playwright. |
| 5 | P2 | With Lora inactive, text-only creation and date-only edits to a voiced event returned 422 `invalid_voice`. [Sync](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio_worker.py#L258) can disable voices. The [form](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Groups.tsx#L246) defaults to `lora`. [Creation](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/groups.py#L364) and [editing](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L384) checked activity without a new voice choice. | Keep a valid database reference and require activity on selection for new audio. Test text-only mode, date changes under the old rules and rejection of an inactive voice for new synthesis. |
| 6 | P2 | A simulated PostgreSQL failure reading only the deletion queue made [closure](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L829) return 503. Immediately afterwards `/manage` showed `closed` and a retry returned 409, even in text-only mode. | Keep revocation and enqueueing atomic. Separate [physical deletion](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio_lifecycle.py#L34) from HTTP success. Report failures through background work. |
| 7 | P2 | Two synchronized feedback requests with a two-connection pool, no overflow and 250 ms timeout both returned 503. [Each submission](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/feedback.py#L108) held a connection while [rate limiting](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/core.py#L95) requested another. This was controlled exhaustion. Cloud code uses `NullPool`. | Count new feedback inside the transaction for both messages after duplicate detection. Keep independent counters for operations where failures count. Test two requests, a repeated key and the sixth new submission. |
| 8 | P2 | An interrupted `sending` SMTP job with five attempts reached six on [next claim](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/feedback.py#L166). The [check](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/feedback.py#L188) returned `failed` before recognizing uncertainty. | Classify [uncertain delivery](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/FEEDBACK.md) before checking exhaustion. Expect `unknown`, no resend and removal of address and body. |
| 9 | P2 | Giving a legacy draft a date yielded `draft` and `can_write=true` from `/manage`. The [UI](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L312) offered additions but the [API](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L501) returned 409. A [test helper](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/tests/test_events.py#L84) called `/collect`, which the UI skipped. | Centralize allowed actions. Move a dated legacy draft into collection. Test both original and catalog text without another publishing step. |
| 10 | P2 | Returning an old `preparing` event to editing and adding a fortune left two pending pieces with one active job. The [old recording](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio.py#L95) was `obsolete`. [New additions](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio.py#L126) skipped it because of a unique fingerprint. | Reactivate the matching obsolete asset or create work following [full preparation](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio.py#L155). Ensure each pending piece has a runnable job and ready files survive. |
| 11 | P2 | 62 of 74 OpenAPI operations described 422 using [`HTTPValidationError.detail`](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/packages/api-client/types.ts#L1652). Invalid registration in the [real application](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/main.py#L133) returned `error.code`, `error.message` and `error.request_id`. The [web client](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/api.ts#L57) reads that actual format. | Describe the shared FastAPI error model including extra conflict fields. Run `scripts/client.sh` and validate actual 422 and 409 responses against the schema. Generation reproduces the supplied contract. |
| 12 | P3 | An empty banitsa returned zero fortunes in `/manage` and `total=1` with an empty list in [`/preparation`](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio.py#L332). The [internal minimum](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/events.py#L469) for `target_count` is one. | Count actual pieces for public responses. Test creation, first addition and removal of the last undrawn piece. |

## Other proposed improvements

### Refreshing an open table

In 60 seconds one visible Chromium tab made **43 GET requests** for the table and banitsa alone. The text-only event had one member and one ready piece. Measurement started after initial load and involved no user actions. It excluded invitations and other routes.

| Request | Count in 60 seconds | Cause |
|---|---:|---|
| [Management](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Events.tsx#L215) | 15 | Visible texts and proposals reload every four seconds |
| [Personal results](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Draw.tsx#L126) | 12 | Readiness check every five seconds |
| [Counters](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/GroupSummary.tsx#L185) | 12 | Members and counts reload every five seconds |
| [Table](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Groups.tsx#L518) | 4 | Table details refresh every 15 seconds |

Start with one small change query every four to five seconds and refresh only affected data. `events.version` alone misses [draws](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/draws.py#L273), [recording completion on open events](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/audio_worker.py#L404) and [departures](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/groups.py#L517). Track membership, roles, proposals, pieces, personal results and deadline separately. Preserve authorization and guest visibility limits.

Target at most 15 idle requests per minute and visible changes within five seconds of another account's action. Compare transferred bytes, SQL statements and latency at 1, 50 and 200 pieces. Test Sofia midnight, reconnects and revocation.

### Contracts and tests

- A [typed client](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/packages/api-client/index.ts) exists. React uses its schemas, yet [`api<T>`](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/api.ts#L22) allows arbitrary combinations of route, method, body and caller-selected response type. Bind these with generated `paths` inside the web package. Keep CSRF, cancellation, `If-Match` and Bulgarian messages. Fill the five empty success JSON schemas for `health`, `ready`, `status`, `process` and `retry`.
- [Some audio tests](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/tests/test_audio.py#L110) manually assemble selected migrations through 0021. [Benchmarks](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/scripts/benchmark.py#L63) also use 0021. Separate historical cases. Use the current Alembic revision for routine tests and verify 0023 → 0025 with data. Explicitly mark extra legacy banitsas with `legacy_extra`.
- [Group tests](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/tests/test_groups.py#L56) use a separate FastAPI app with controlled identity. Add `main.app` checks for error responses, transaction boundaries and background jobs. Keep [concurrency tests](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/tests/test_draws.py#L148) on every draw change.

### Background jobs and operations

The [scheduled route](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/main.py#L209) retries feedback after audio. A failure in the [shared query](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/housekeeping.py#L185) could skip mail for that cycle. The [time limit](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/housekeeping.py#L136) is checked before starting each new job, so ongoing synthesis can exceed it. This was a code-level risk. Cloud duration was unmeasured.

Keep the scheduler with separate reports and budgets per queue. Use a slow GlasLab double and a failing query to confirm mail gets a turn in the same cycle. Track the oldest overdue job and count of ambiguous deliveries without addresses, texts or codes.

### Documentation discrepancies at the reviewed commit

- The [API](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/main.py#L36) accepted only 0025 for readiness and the [work log](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/PROGRESS.md) recorded 0024 and 0025 applied. The [README](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/README.md#L42), [instructions](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/AGENTS.md#L30) and [deployment guide](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/DEPLOYMENT.md#L5) said 0023. [Known issues](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/KNOWN-ISSUES.md#L3) also mentioned 0015. Distinguish the code requirement, latest verified migration and confirmed running deployment. Verify cloud state separately before operations.
- [Registration guidance](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/AGENTS.md#L21) omitted the code required by the [API](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/api/auth.py#L401), tests and [API documentation](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/05-API.md#L10). Sign-in used a password. Align registration instructions and tests.
- The [catalog description](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/docs/05-API.md#L89) said ten texts while import and tests used 20. The [voice picker](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/apps/web/src/Voice.tsx#L82) offered Lora and Yavor while the README promised six voices. [Local instructions](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/infra/README.md) promised persistence on stop despite temporary [Compose](https://github.com/HHristov22/fortune-bite/blob/908df027e496c98ec246495d8e3a93b1323c19f6/compose.yaml#L13) storage. The latter especially affected the demo.

## Proposed order of work

1. **Personal history.** Replace direct SQL test renaming with a real API rename. Protect the title before and after archive. Isolate this fix from the refactor.
2. **Submission and draws.** Test two accounts, interrupted responses and delayed writes. Separate draft and pending draw management from visual components.
3. **Banitsa rules.** Unify checks for allowed actions, deadlines, mode, capacity and voice requirements. Isolate legacy compatibility. Test old records and an empty new banitsa on one schema.
4. **Transactions and jobs.** Separate closure from physical deletion. Test recording recovery, feedback quotas and interrupted delivery outcomes.
5. **Contracts and performance.** Model real errors, type changed requests first and measure traffic again. Regenerate and review the client after each API change.

## Scope of the original review

The review covered API, web client, generated contract, migrations through 0025, tests, helper scripts, Compose, Vercel settings, GitHub Actions and documentation. Fixtures used temporary PostgreSQL, Mailpit, local RustFS and existing Lora and Yavor recordings.

Passing checks included 169 API tests and 19 subchecks, 35 Vitest tests and 22 scenarios each in Chromium, WebKit and Firefox. Firefox ran in Docker. Ruff, Prettier, TypeScript, Vite, unchanged client regeneration, documentation and bundle checks also passed. Three public GlasLab tests were skipped.

Separate temporary probes included 11 API checks and four Chromium checks, including the 60-second measurement. They established behavior at `908df02`. Review commit `d1feac9` changed documentation only. Subsequent fixes added permanent regression tests. Physical phones, external mail delivery, live deployment, Neon and cloud storage were outside scope.
