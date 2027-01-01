# Original kickoff prompt · M1

> Historical brief. Some requirements have changed since the pilot. Follow the [current instructions](../AGENTS.md) and [product guide](../docs/01-PRODUCT.md) for new work.

Work in Bulgarian on FortuneBite, with the slogan “One bite. One fortune.” The existing `HHristov22/fortune-bite` repository is open. Review `AGENTS.md`, `README.md`, `PROGRESS.md`, all documents under `docs/`, the [username generator](../apps/api/domain/username.py), [username tests](../apps/api/tests/test_username.py), `reference/schema.sql`, `compose.yaml` and `infra/vercel.example.json`.

Implement M1 from [the plan](../docs/08-PLAN.md). Start with a brief plan and proceed directly to code.

Set up React, TypeScript and Vite in `apps/web` and Python FastAPI in `apps/api` with `main.py` exporting `app`. Prepare root `vercel.json` for both services. Use SQLAlchemy, psycopg, Alembic and PostgreSQL. The cloud database is Neon through Vercel Marketplace. Support local startup without cloud keys using PostgreSQL, Mailpit and the existing `compose.yaml`. Generate OpenAPI client types.

The first page has exactly two actions, Sign in and Create account. Require three names, email, password and avatar for registration. Use password sign-in. Under the original M1 rules, require a code at registration, when setting a legacy profile's first password and after 168 hours of inactivity. On initial verification, create a unique short username from the first two letters of the first name, the first letter of the surname and four random digits, for example `@hrh2212`. Keep existing names at sign-in.

Implement secure sessions, CSRF, rate limits and sign-out. After sign-in, display My groups with the user's handle and an empty state. Omit placeholders for unimplemented M2 controls.

Check end-to-end registration through Mailpit, repeat sign-in, a taken username, duplicate email, wrong and expired codes and access without a session. Test phone and desktop sizes. Leave GlasLab unchanged and keep the model optional for M1.

Use the existing repository. Do not push, deploy or send real email. Give exact clean-start commands and URLs for the app and test mailbox. Update `PROGRESS.md` and distinguish verified results from work left for M2.
