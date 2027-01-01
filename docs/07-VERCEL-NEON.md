# Connecting GitHub, Vercel and Neon

## Start locally

This setup targets the existing `HHristov22/fortune-bite` repository. Run M1 with the [local infrastructure](../infra/README.md). The original M1 task for T3 Code was to copy the [example configuration](../infra/vercel.example.json) to [vercel.json](../vercel.json) in the root and check the build. Keep the two files in sync. Use Python 3.12, a compatible pinned Node LTS release and lockfiles.

Vercel Services runs two services. `web` builds `apps/web/` with Vite. `api` runs `main:app` from `apps/api/`. Route `/api/(.*)` to Python first, then send all remaining requests to the web service. Paths retain their prefix, so FastAPI must define the full `/api/v1` prefix. Keep the `index.html` SPA rewrite in the web service only. An unknown API route returning HTML is a routing error.

For normal development, use `http://localhost:5189` in the browser. Vite proxies to `127.0.0.1:8000`. To check routing across both services separately, run `vercel dev --local` from the root with a compatible Vercel CLI. Set `APP_ORIGIN` to the actual local origin shown by the CLI. Local sign-in uses a SQLAlchemy URL built from the `POSTGRES` fields and needs no Neon access.

## Existing project settings

Only GitHub pushes to `main` trigger automatic deployments. Other branches run CI without automatic Preview deployments. See the [deployment rules](DEPLOYMENT.md). The initial connection steps below are for reference.

1. In [Vercel](https://vercel.com/new), select **Import Git Repository** and `HHristov22/fortune-bite`. Grant access to this repository if needed. Name the project `fortune-bite`. Keep Root Directory at the repository root. Selecting `apps/web` alone or a single framework preset would omit one of the two services.
2. Use the native [Neon integration in Vercel Marketplace](https://vercel.com/marketplace/neon) for a new database or connect an existing Neon account. Choose an EU region close to the functions. Name the resource `fortune-bite-db`. The original setup targeted PostgreSQL 17 when available. Verify migrations on the chosen version. Keep Python sessions as the sole authentication mechanism.
3. In Storage, select the resource and **Connect to Project → fortune-bite**. Keep the original variable names without a prefix and select Production. If setting up Preview, use a separate database or Preview Branching with safe test data. Never connect Preview to live tables. Branches may inherit real data, so provide a clean, independent test source before creating real accounts.
4. If project creation starts a deployment before the database is ready, keep the app unavailable and `/ready` at 503 until setup finishes. Never fall back silently to a local database. Apply configuration changes at the next approved release from `main`.
5. For real mail, use a transactional provider such as [Resend](https://vercel.com/marketplace/resend) with a verified sender. Only the API sends one-time codes. Use Mailpit locally. In Preview, use approved test addresses and an isolated provider or protected test inbox.
6. On a clean, temporary database, run `uv run alembic upgrade head`. Follow the [staged transition](DEPLOYMENT.md) in Production. Never run migrations during HTTP requests.
7. Locally and after release, check `/`, `/register`, `/login`, a reload of `/groups`, a real JS/CSS asset, JSON from `/api/v1/health` and `/api/v1/ready`, and a 404 for an unknown API route. Verify `Set-Cookie`, sign-in and sign-out. Inspect network requests and the static client bundle for exposed secrets. Report a Production domain only after a real deployment.

The original plan included a fallback for incompatibilities with the Services beta. Keep one GitHub repository and use two Vercel projects rooted at `apps/web` and `apps/api`. Proxy `/api/*` from the web domain to the corresponding API, preserving path, cookies and Origin. Connect Neon only to the API project. Verify Preview protection and keep test traffic away from the live database.

## Environment variables

| Name | Use |
|---|---|
| `DATABASE_URL` | Pooled Neon PostgreSQL for Python. Verify the pooler address, TLS and target environment. |
| `DATABASE_URL_UNPOOLED` | Direct Neon address for Alembic against the verified target and the dedicated `LISTEN` connection. |
| `APP_ENV`, `APP_ORIGIN` | Environment and exact public HTTPS origin. Use the actual deployment URL for any Preview. |
| `OTP_PEPPER`, `INVITE_PEPPER` | Distinct server secrets for each environment, separate from local values. |
| `MAIL_BACKEND`, `RESEND_API_KEY`, `MAIL_FROM` | Resend with `MAIL_BACKEND=resend`. |
| `GMAIL_USER`, `GMAIL_APP_PASSWORD` | Gmail with `MAIL_BACKEND=gmail`. Use protected server settings only. |
| `STORAGE_BACKEND`, `S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET` | The M5 plan used these names for private recordings with separate, limited read and write credentials. See [current settings](ENVIRONMENT.md) for active variable names. |
| `GLASLAB_URL` | The worker and Compose default to the public API. See [audio setup](AUDIO.md). |

Convert the Neon URL with `make_url(...).set(drivername="postgresql+psycopg")`, preserving SSL parameters. Functions target `fra1` near Neon in Frankfurt. Each API process retains up to four TLS connections to the Neon pooler and allows four more during peaks. It checks connections on checkout, recycling them at the next checkout after 300 seconds. A four-second wait for a free connection returns 503. Use a separate direct connection for `LISTEN`. Avoid relying on state between transactions.

Keep URLs with passwords out of logs, Git and chat. Both Vercel services may see project settings at build time. Never inject the environment into client code. Keep keys, sessions and database URLs out of `VITE_*`.

## Security and operations

- For email recovery, use a cryptographically secure six-digit code with a ten-minute lifetime, a 60-second resend delay and up to five incorrect attempts. Store HMAC-SHA-256 of the request identifier, purpose and code using `OTP_PEPPER`. Invalidate the previous challenge for the same address and purpose when issuing a replacement. Persist the failure count before responding. Compare using `secrets.compare_digest`. Share email and IP limits across processes, for example in an Alembic-managed table.
- Generate session tokens with at least 32 random bytes and use a separate CSRF token. Store only digests. In Production, set `__Host-session` with Secure, HttpOnly, SameSite=Lax, Path=/ and no Domain. Use a readable `__Host-csrf` with the same scope. Require a matching `X-CSRF-Token` and server record. Check Origin on every mutation, including sign-in. Use separate development cookie names for local HTTP. Sessions are per device and expire after 168 hours of inactivity. Background refresh never extends them. Sign in again with a password and username or verified email.
- Generate ten-character group codes from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`. Use a dedicated HMAC key, show each code once to its issuer and support expiry and revocation. The pilot proposed 48 hours for codes and seven days for personal invitations. [Current rules](01-PRODUCT.md) give both 24 hours. Restrict invitation requests by account, group and recipient. Prevent public account enumeration. Keep emails and codes out of URLs.
- Check access on every read and write. Keep full names, addresses, codes, tokens and fortunes out of logs. Return private JSON and MP3 responses with `Cache-Control: private, no-store`. Render fortunes as plain text.
- The pilot proposed cutting off personal history at expiry, cancelling jobs and deleting private recordings before removing an event. Follow [current retention rules](04-DATA.md) for personal texts. Enforce audio expiry even if the worker lags. Confirm backup retention and account deletion policies before the pilot.
- Protect Production and test recovery on a separate Neon branch with separate storage and test files. Verify the actual recovery window for the Neon plan. Check migration compatibility before rolling back code. Never automatically undo confirmed draws. Monitor mail failures, 5xx responses, draw latency, audio queues and failed backups.
