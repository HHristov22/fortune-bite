# Local development

FortuneBite runs a React client and a FastAPI service against a temporary PostgreSQL database. The default local mail service is Mailpit. You can try the entire text-only flow without cloud credentials or a speech service.

## Start the stack

Install Python 3.12, uv, Node.js 24 or 26, npm and Docker Compose. Audio tests also require FFmpeg. Use a clean checkout and run these commands from the repository root.

```bash
python3 scripts/init_env.py
docker compose up -d --wait db mailpit
(cd packages/api-client && npm ci)
(cd apps/web && npm ci)
cd apps/api
uv sync --locked
uv run alembic upgrade head
uv run python -m catalog
uv run uvicorn main:app --no-access-log --port 8000
```

In a second terminal, start Vite from the repository root.

```bash
cd apps/web
npm run dev
```

1. Open [FortuneBite](http://localhost:5189). Register with an address under `example.test` and enter the six-digit code from [Mailpit](http://127.0.0.1:8025) within ten minutes. Password reset messages also go to Mailpit. [Real Gmail delivery](FEEDBACK.md#local-delivery-through-gmail) requires explicit configuration and approval.
2. Create a table, select text only and save it. Add a fortune to the empty banitsa. The first accepted fortune opens it for drawing.
3. To try invitations, register another test account in a separate browser profile and join with a table code. Draw a fortune and check the recipient's personal history. See the [product example](01-PRODUCT.md#example) for a three-person test.
4. Browse the local [OpenAPI documentation](http://127.0.0.1:8000/api/docs). The [environment guide](ENVIRONMENT.md) covers configuration and [infrastructure notes](../infra/README.md) cover the temporary services.

For voice playback, follow the [worker and GlasLab setup](AUDIO.md). Select Lora or Yavor and use the preview button for that voice. The worker reuses a catalog recording where available or sends the prepared reading to [GlasLab FastAPI](06-VOICE.md). Since revision 0029, `python -m catalog` seeds only an empty catalog. See the [recording maintenance guide](AUDIO.md#check-both-voices) for changing a text in PostgreSQL and checking both voices.

## Run checks

Run these commands from the root with dependencies installed. Regenerate the SDK and web types when changing the API or shared limits.

```bash
python3 scripts/check_kit.py
scripts/client.sh
scripts/check_sdk.sh
scripts/qa.sh -q
(cd apps/web && npm test && npm run build && npx playwright install)
scripts/qa.sh browser --project=chromium
```

The [QA script](../scripts/qa.sh) creates an isolated database for each run. Use test accounts only. See [testing](TESTING.md), [API instructions](../apps/api/README.md), [web checks](../apps/web/README.md#checks) and the [TypeScript SDK](../packages/api-client/README.md) for more options.

## Local demo

The private `private/local-accounts.dump` snapshot contains two demo profiles and the catalogs at revision 0023, including the 20 fortunes available at the time. Keep the local password file private. Never use these accounts in tests.

1. From the root, run `scripts/local_demo.sh check` to rehearse the restore in a separate temporary database.
2. For an empty local database, run `scripts/local_demo.sh restore`. The script refuses to overwrite existing tables.
3. In `apps/api`, run `uv run alembic upgrade head` and `uv run alembic current`. Start the API only when the schema matches `head` and the [compatibility test](../apps/api/tests/test_schema.py) passes.
4. Recordings live outside the snapshot in the private directory set by `AUDIO_DIR`. The demo uses `../../private/audio21` relative to `apps/api`. To test catalog playback without synthesis, run this from the root.

```bash
QA_CATALOG_DIR="$PWD/private/audio21" scripts/qa.sh -q tests/test_audio.py::test_full_catalog_playback_without_synthesis
```

## Stop the stack

Stop the foreground processes with Ctrl+C. From the root, run `docker compose --profile voice down`. **Stopping the database container discards all local changes in tmpfs.** Keep these commands away from production.

## Project references

- [Data and retention](04-DATA.md) · [HTTP contract](05-API.md) · [Database review](DATA-REVIEW.md) · [23-table snapshot](TABLE-REVIEW.md)
- [Architecture](ARCHITECTURE.md) · [Architecture review](ARCHITECTURE-REVIEW.md) · [SOLID review at 0026](SOLID-REVIEW.md) · [Project review at 0019](PROJECT-REVIEW.md)
- [Deployment and backups](DEPLOYMENT.md) · [Manual setup](MANUAL-ACTIONS.md) · [Feedback](FEEDBACK.md) · [Email preview](email/preview.html)
- [Work log](../PROGRESS.md) · [Known issues](KNOWN-ISSUES.md) · [Changelog](../CHANGELOG.md)

For a schema check in `apps/api`, compare `uv run --locked alembic heads` with `uv run --locked alembic current` for the intended database and the API's [supported revisions](../apps/api/presentation/routers/operations.py). Production uses Vercel Services, Neon, private S3 and one mail provider, Resend or Gmail. Only approved commits on `main` can deploy through GitHub. See [production status](DEPLOYMENT.md#production) and [schema compatibility](DEPLOYMENT.md#schema-compatibility) before any migration.
