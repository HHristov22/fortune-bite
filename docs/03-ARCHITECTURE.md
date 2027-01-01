# One repository, one domain and one database

[HHristov22/fortune-bite](https://github.com/HHristov22/fortune-bite) contains both Vercel services. The React frontend and Python API share a domain and ship together with their HTTP contract and tests. Neon PostgreSQL holds shared state for all instances, including the fortune catalog.

```mermaid
flowchart TD
  B["Browser"] --> V["Vercel"]
  V -->|"Pages"| W["React and Vite"]
  V -->|"/api/v1"| A["Python FastAPI"]
  A --> P["Email delivery"]
  A <--> N[("Neon PostgreSQL")]
  A -->|"Read MP3"| F["Private S3"]
  N <--> J["Python worker"]
  J --> T["GlasLab FastAPI"]
  T -->|"MP3"| J
  J -->|"Upload MP3"| F
```

See the [three backend layers and React modules](ARCHITECTURE.md#three-backend-layers) for code ownership and checks.

| Component | Responsibility |
|---|---|
| `apps/web` | React, TypeScript, Vite and React Router. Renders authorized pages and sends same-origin requests. The server selects each fortune. |
| `apps/api` | FastAPI, Pydantic, SQLAlchemy 2, psycopg 3 and Alembic. Verifies identity, membership, limits, preparation and draws. `main.py` exports `app`. |
| `packages/api-client` | OpenAPI-generated types and standalone HTTP client. Regenerate on contract changes. The generator copies types into `apps/web` for the independent Vercel build. |
| Background work in `apps/api` | During development, `python -m audio_worker run` claims jobs from the temporary database. On Vercel, the [audio worker](../apps/api/data/jobs/audio.py) processes bounded batches after writes and on a schedule. |
| GlasLab FastAPI | Separate Bulgarian speech service without database access |
| `reference` | Pilot SQL, tests, username generator and reference catalog |
| `infra` | Vercel configuration example and local setup notes |

## Data flow

1. **Account.** New profiles require email and gender along with the other [registration fields](01-PRODUCT.md#accounts). Verify the six-digit email code within ten minutes before creating the account and first session. Subsequent sign-ins use an email or username with or without `@` and a password of at least eight characters. The API checks passwords with Argon2id and tracks server-side sessions with a 168-hour inactivity limit.
2. **Membership.** Creating a table writes its owner membership, code and empty banitsa in one transaction. Use the returned `event_id` for contributions. Code entry and acceptance of a direct invitation both produce one unique `memberships` row. Direct acceptance verifies the recipient in the same transaction.
3. **Contributions.** On additions, moderation or catalog selection, the API briefly locks the event and checks permission and capacity. The session identifies the contributor. Catalog selections copy the text into the event.
4. **Opening.** The first accepted fortune opens the banitsa in the same transaction. When audio is enabled, each new slice needs a recording. After commit the worker uses a [shared recording](AUDIO.md) or requests synthesis from GlasLab. Only ready slices enter the draw.
5. **Drawing.** Any active member can draw. Only a POST can allocate a fortune. A new `request_id` permits a new draw. Repeating the same request returns the same result. GET reads personal history. Playback uses a separate protected request.

## Hosting boundaries

The initial M1–M4 cloud setup required Vercel, Neon and a mail provider. Local substitutes support development without Redis, a persistent VPS, a GPU or a model download. Keep production sessions, scheduling and cross-request locks independent of instance memory. Store files in private object storage. The original pilot called for testing routing in Preview. Follow the [current deployment rules](DEPLOYMENT.md) for the approved GitHub workflow.

Android and iOS are future work. Create `apps/mobile` only on explicit request. A mobile client would reuse the API, data, handles, roles, catalogs and draws with its own sign-in flow, audio and screens. Local audio or video transcription is a separate future project.
