# FortuneBite · One bite. One fortune.

FortuneBite is a Bulgarian web app for sharing a virtual table and drawing fortunes as text or with audio. **Report your work to the user in Bulgarian.** Write all project documentation in English, including the root [README](README.md).

## Start here

1. At the root of `HHristov22/fortune-bite`, run `git status --short --branch` and `git remote -v`. Preserve history and other people's changes. Do not create another repository, run `git init`, add a remote or force-push.
2. Read the end of [PROGRESS.md](PROGRESS.md), the [README](README.md) and the local instructions for your task. Follow the project owner's latest explicit decision. The [original prompts](prompts/) and [pilot schema](reference/schema.sql) include superseded rules.
3. After each stage, log changes, commands, results, blockers and the next step. If Docker or access is unavailable, run independent checks and record what you skipped.

## Where to work

| Area | Stack and responsibilities |
|---|---|
| [API](apps/api/AGENTS.md) | Python 3.12, FastAPI, SQLAlchemy 2, psycopg 3, PostgreSQL and Alembic. Presentation → Domain ← Data. Run `uv` from `apps/api`. |
| [Web](apps/web/AGENTS.md) | React, TypeScript, Vite and TanStack Query. Organize modules by feature. |
| [API client](packages/api-client/README.md) | Standalone TypeScript SDK. React shares its models and has its own HTTP transport. |
| [Architecture](docs/ARCHITECTURE.md) | Boundaries, flows and tables. See [data](docs/04-DATA.md), [HTTP contract](docs/05-API.md), [audio](docs/AUDIO.md) or [feedback](docs/FEEDBACK.md) for details. |

Run `npm` from the relevant package. Keep lockfiles up to date. Only introduce Next.js, a Node backend, SQLite, a separately installable app, transcription, fine-tuning or AI-generated fortunes when explicitly requested.

## Workflow

- Follow the [local setup](docs/DEVELOPMENT.md) for Compose, Mailpit, FastAPI on port 8000 and Vite on port 5189. Use the temporary database on tmpfs. Never create a persistent database or use either demo account in tests.
- From the root, run `scripts/qa.sh -q` for a fresh PostgreSQL database or `scripts/qa.sh -q tests/test_draws.py` for a single file. Use `.test` email addresses. Run load, backup and audio tests locally only. See [testing](docs/TESTING.md) and [CI](.github/workflows/ci.yml).
- After API or shared limit changes, run [scripts/client.sh](scripts/client.sh) from the root. Review generated files in the [SDK](packages/api-client/) and [React app](apps/web/src/api/generated/). Never edit them by hand. Run [scripts/check_sdk.sh](scripts/check_sdk.sh) after `npm ci` in both packages.
- Run `python3 scripts/check_kit.py` to check documentation including nested AGENTS.md files, both catalogs and parity between [vercel.json](vercel.json) and its [example](infra/vercel.example.json).

## Critical [product rules](docs/01-PRODUCT.md)

- [Registration](docs/01-PRODUCT.md#accounts) requires first, middle and last names, gender, email, password and one of 20 avatars. Create the profile and session only after verifying a six-digit email code. Sign in with an email or username (with or without @) and a password of at least eight characters. Sessions expire after 168 hours of inactivity. Keep middle names and email addresses private.
- A new table has one event and one empty banitsa with the same name. Use the returned `event_id`. Preserve existing `legacy_extra` events and count slices per event.
- Roles are specific to a table. Any active member can invite an exact @username or generate a code. The recipient accepts or declines a direct invitation. A code grants immediate membership and never creates an account. Only the owner can change settings, remove guests or undrawn fortunes, list and revoke active codes, decide on proposals, close the banitsa or delete the table.
- Guests submit individual proposals for approval or add fortunes directly. Each banitsa holds up to 200 accepted fortunes. The first opens it automatically. A text-only slice is available immediately. A voiced slice requires a ready recording.
- **Never change or clear a saved end date.** Include the entire selected day in `Europe/Sofia`. Lock the event at the following midnight or on early closure. Active members can then read the served banitsa's fortunes without audio. Credit the contributor even for catalog selections. Reveal recipients in draw order only at midnight after the selected day.
- The server determines the participant, author and slice. Every active member may draw repeatedly. Each fortune has at most one recipient per banitsa. Use a fresh `request_id` for each new draw. Repeating the same participant, event and `request_id` returns the same text and author. Preserve personal texts and attribution through departure, deletion and cleanup.

## Safety and deployment

Keep secrets out of Git, client code, responses and logs. Exclude codes and personal data from logs and reports. Never ask for passwords in chat. Publishing, purchases, real email and changes to Neon Production require explicit approval.

[Deploy](docs/DEPLOYMENT.md) only after approval, via GitHub from `main` to Vercel Services. Do not deploy manually or enable automatic previews from other branches. Verify the target and backup before migrating. Stop the old API and workers. Never roll back to incompatible code on a newer schema.
