# Web app

## Modules and data

- Only [main.tsx](src/main.tsx) creates a `QueryClient`. [App.tsx](src/app/App.tsx) maps routes to pages. Keep components, logic and tests together in [features](src/features/). Neither `features` nor [shared](src/shared/) may import `app` or `main`. Keep `shared` independent of `features`. The [architecture test](src/app/architecture.test.ts) also checks for cycles.
- In each feature's `api.ts` use [read, write and streamUrl](src/shared/api/endpoints.ts). Use URLs for MP3 and SSE. Only [http.ts](src/shared/api/http.ts) calls `fetch` and attaches CSRF and `If-Match` headers. Import types and limits from the [generated contract](src/api/generated/).
- For writes that affect cached data, describe the change in [changes.ts](src/features/changes.ts). Each feature's `queries.ts` defines which queries to refresh. [updates.ts](src/app/updates.ts) combines these rules. Test [refresh on success and 409 conflicts](src/app/updates.test.ts).

## Interface

- Follow the [copy guide](../../docs/UI-COPY.md) and [phone and desktop flows](../../docs/02-WEB-UX.md). Keep Sign in and Create account separate. Show a recovery key only for accounts without email. Omit recovery warnings and standalone change-email buttons.
- Create tables without an editor or `fortunes` payload. Only the name is editable in table details. Authors supply only `display_text` for custom fortunes. For selections from `GET /events/{e}/catalog`, send `builtin_ids`, `builtin_versions`, `expected_approval` and `expected_version` to `fill-builtin`. Omit quantity inputs and publishing steps. Offer [Lora and Yavor](src/features/audio/VoicePicker.tsx).
- Show avatar, @username and role alongside first and last names. Include roles in the slice counts. Guests can manage only their own texts and proposals. Credit `author_name` even for catalog selections. After midnight show `recipient_name` above the text and the signature at bottom right. Offer a new draw only when a slice is ready. Center the result and keep individual history entries intact.
- Notify the user of new invitations and request a short vibration where supported. [Page analytics](src/app/PageAnalytics.tsx) allows only approved route patterns without parameters or invitation codes.
- Require confirmation for permanent table deletion. Use `GET /groups/archived` solely to let owners delete their own legacy tables. Offer no archive or restore actions.

## Checks

From this directory, run `npm run check` (Prettier), `npm test` (Vitest) and `npm run build` (TypeScript and Vite). After building, run `python3 scripts/check_bundle.py` from the root. Run the [isolated Playwright commands](README.md#checks) sequentially so each browser has a fresh database.
