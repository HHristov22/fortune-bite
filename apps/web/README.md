# FortuneBite web app

Start PostgreSQL, Mailpit and the API using the [local setup](../../docs/DEVELOPMENT.md). Run these commands in this directory.

```sh
npm ci
npm run dev
```

Open [FortuneBite](http://localhost:5189). Vite proxies API requests to `127.0.0.1:8000`. After API changes, run `scripts/client.sh` from the repository root. Do not manually edit or format `src/api/generated`.

[App.tsx](src/app/App.tsx) maps routes to pages. Keep components, requests and tests together under [features](src/features/). Put common components and HTTP transport in [shared](src/shared/). See the [module map](../../docs/ARCHITECTURE.md#react-feature-modules).

## Checks

```sh
npm run check
npm test
npm run build
npx playwright install chromium firefox webkit
../../scripts/qa.sh browser --project=chromium
../../scripts/qa.sh browser --project=webkit
../../scripts/qa.sh browser --project=firefox
```

Run browsers sequentially. Each gets a temporary database with independent registration limits and a seeded catalog. Tests register disposable `example.test` accounts and read verification codes from Mailpit. The API suite tests recovery for legacy accounts with verified email separately using Mailpit. Keep local screenshots under `test-results` private.

The default scenario uses text only. To test synthesis, playback and replay, prefix the relevant command with `E2E_VOICE=1`, for example `E2E_VOICE=1 ../../scripts/qa.sh browser --project=chromium`.

If Firefox cannot create a test profile on macOS 27, use Docker Desktop and replace only the Firefox command with the Linux check.

```sh
../../scripts/qa.sh firefox
```

The Linux container uses a local Vite preview of the compiled client. With `E2E_DOCKER=1`, Vite forwards API requests to `host.docker.internal:8019`. The preview stays local. The container uses PulseAudio for playback when voice tests are enabled.
