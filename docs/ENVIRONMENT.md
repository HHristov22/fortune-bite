# Environment variables

Run `python3 scripts/init_env.py` from the repository root to create a local `.env` with mode `0600`. Running the command again preserves the file. Never prefix a secret with `VITE_`. Use separate values and permissions for Vercel Preview and Production.

| Component | Variables | Configuration |
|---|---|---|
| API | `APP_ENV`, `APP_ORIGIN` | Use `development`, `preview` or `production` and an exact origin without a trailing slash. Cloud environments require HTTPS. |
| Local database | `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_DB`, `POSTGRES_PASSWORD` | The API and Compose read the root `.env`. |
| Neon | `DATABASE_URL`, `DATABASE_URL_UNPOOLED` | Use TLS with `sslmode=require` or `verify-full`. Use the pooled URL for API requests and the direct URL for Alembic and invitation notifications via `LISTEN`. |
| Security | `OTP_PEPPER`, `INVITE_PEPPER` | Generate two independent keys of at least 32 random bytes each per environment. |
| Local mail | `MAIL_BACKEND`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM` | Use `mailpit` and local SMTP on port 1025. |
| Resend | `MAIL_BACKEND`, `MAIL_FROM`, `RESEND_API_KEY`, `PREVIEW_RECIPIENTS` | Use `resend`, a verified sender and a send-only key. List approved Preview addresses in lowercase, separated by commas without spaces. |
| Pilot Gmail | `MAIL_BACKEND`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `PREVIEW_RECIPIENTS` | Use `gmail`, a dedicated `@gmail.com` account and a protected app password. Restrict Preview to approved recipients. |
| Audio | `STORAGE_BACKEND`, `AUDIO_DIR` | Use `local` and a private directory relative to `apps/api` in development. Use `s3` in the cloud. |
| Background jobs | `AUDIO_TICK_SECRET` | Generate a distinct key of at least 32 random bytes. Set the same value in Vercel Production and GitHub Actions Secrets. |
| Maintenance | `CRON_SECRET` | Use a separate Production secret of at least 32 random bytes. |
| Private objects | `AWS_ENDPOINT_URL_S3` or `S3_ENDPOINT_URL`, `AWS_REGION`, `S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | Use HTTPS and separate read and write roles. Add `AWS_SESSION_TOKEN` for temporary credentials. |
| GlasLab | `GLASLAB_URL` | The worker and Compose default to the public API. See [audio setup](AUDIO.md). |

Vercel supplies `VERCEL` and `VERCEL_ENV`. Leave both intact when deploying. Enable `REAL_GLASLAB=1`, `TEST_S3_DOCKER=1` and `E2E_VOICE=1` only as described in the [local test guide](TESTING.md).

Production uses Gmail over SMTP with TLS. Protected Production values live only in Vercel. See [delivery verification](MANUAL-ACTIONS.md).

## Requirements since schema 0013

`INVITE_PEPPER` remains mandatory. [Registration by email code](05-API.md), address verification and password resets require `OTP_PEPPER` and a mail provider. Password sign-in still works during mail outages. Only legacy accounts without email see a recovery key.
