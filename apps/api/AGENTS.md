# Backend

[main.py](main.py) registers routes under `/api/v1`. [bootstrap.py](bootstrap.py) connects services to adapters. The [architecture test](tests/test_architecture.py) enforces boundaries.

## Trace an operation

- [Presentation](presentation/) validates HTTP input with Pydantic and passes domain models onward. Keep SQL and Data imports out of this layer. [authenticate](presentation/dependencies.py) resolves the session. Require a `User` on protected routes. Preserve Origin checks on writes and CSRF checks for active sessions. [Operations routes](presentation/routers/operations.py) protect scheduled jobs separately.
- [Domain](domain/) depends only on its own modules and the standard library. Separate rules from operations in [services](domain/services/). Declare dependencies in [interfaces](domain/interfaces/) and test the [adapter contracts](tests/test_adapter_contracts.py).
- [Data](data/) implements contracts without importing Presentation or `domain.services`. Map SQL results in [repositories](data/repositories/) through [projections.py](data/projections.py). Return concrete types. Test for missing, extra and private fields against PostgreSQL.
- Never call `begin`, `commit` or `rollback` in a repository. Follow the [session lifecycle](data/database/runtime.py) and the explicit `UnitOfWork` for [draws](domain/services/draws.py). Event mutations must preserve [locking, membership, deadline and version checks](domain/services/event_access.py).

## Critical cases

- [Registration](domain/services/auth_registration.py) starts at `/auth/register/start`. Codes last ten minutes. Generate the [username](domain/username.py) from the first two letters of the first name and the first letter of the surname, each mapped to one Latin letter, plus four random digits. Send password reset codes even to unverified addresses.
- `POST /groups` writes a table, membership, code and banitsa in one transaction (`collecting`, version 1). [Invitations](domain/policies/invitations.py) last 24 hours. Code generation and direct invitations share a limit of 15 attempts per person per 60 seconds. A code can admit unlimited guests.
- If the owner leaves or closes their account, [transfer ownership](data/repositories/ownership.py) to a random active guest. A sole owner at an active table must invite a guest or delete the table first.
- Only a legacy draft with no deadline can receive its first date later. Closing early sets `closed_at`. Preserve the [guard on ends_at](migrations/versions/immutable_deadline.py). On closure or deletion, block playback and [queue personal recordings for deletion](data/audio/lifecycle.py). Keep shared catalog recordings.

## Schema and checks

- Add [migrations](migrations/versions/) without editing applied revisions. The [schema test](tests/test_schema.py) compares the single Alembic head with API `SUPPORTED_REVISIONS`. See the [local commands](README.md) and [confirmed production schema](../../docs/DEPLOYMENT.md#production).
- Vercel packages the API independently. Avoid runtime file dependencies outside the service. Keep the ten texts in the [seed catalog](builtin.bg.json) and [reference copy](../../reference/builtin.bg.json) in sync. On Vercel, [background jobs](data/jobs/) process the GlasLab and feedback queues in bounded batches.
- Run `uv run --locked ruff check .`, `uv run --locked ruff format --check .` and `uv run --locked mypy` here. For schema changes, also run `scripts/qa.sh restore` from the root.
