# GlasLab and private recordings

Since schema 0019, MP3 access ends when the owner closes a banitsa or PostgreSQL reaches its deadline. A trigger removes metadata and jobs and puts the keys into `retired_objects` in the same transaction. After COMMIT, deletion is confirmed separately for each object. Failures remain queued for retry. Use a private S3 bucket that discards old object versions.

The schedules in [vercel.json](../vercel.json) run at 21:00 and 22:00 UTC to cover daylight saving and standard time. Each processes only expired recordings. Daily maintenance repeats cleanup in case cron runs late. The standalone worker checks every 30 seconds between jobs. Shared voice samples and built-in fortune recordings remain available.

## Recording versions

On first preparation or automatic opening of a banitsa with audio, the [repository](../apps/api/data/repositories/events.py) replaces `unprepared` in `events.model_revision` with the current version. Retries and added pieces retain that version. Removing the last piece or switching to text only resets it to `unprepared`.

The [format registry](../apps/api/data/audio/formats.py) defines how each version identifies a recording, prepares the reading, synthesizes audio, validates the file and determines its content type. Workers claim only jobs for supported versions. A version, fingerprint or extension mismatch never triggers substitution with the current format. Ready recordings remain accessible until the event ends even if their voice leaves the active catalog. New banitsas with audio require an active voice.

Only [GlasLab v1 with MP3](../apps/api/data/audio/glaslab.py) is enabled in the app. The [v1 key algorithm](../apps/api/data/audio/glaslab_v1.py) recognizes both the original reading and the later variant that spells out numbers. [Migration 0006](../apps/api/migrations/versions/glaslab.py) always uses the original algorithm. Any change in reading rules that affects stored keys requires a separate version.

For a new format, add an adapter with its own version. Retain old adapters while recordings or jobs depend on them. Before making a version the default, [deploy support](DEPLOYMENT.md) in the API and every worker. The active voice catalog and samples are shared. Check voice compatibility for banitsas awaiting their first recording. [Format tests](../apps/api/tests/test_audio_formats.py) use a second adapter solely for verification. [PostgreSQL tests](../apps/api/tests/test_audio.py) exercise the shared queue, draws and playback for both versions.

[Counts and draws](../apps/api/data/repositories/stock.py) check the same version, extension and fingerprint as playback. An unsupported recording cannot make a piece available. Preparation reports an incompatible recording as `missing` and counts it among failures. With mixed worker versions, pending jobs wait for a worker that supports the format.

The event lock protects the database checks. Playback reads the file itself. If the file is absent, the first request returns 503 and schedules recovery. The recipient keeps the same text and author in history. During repair, `audio_url` is empty and the piece stays out of the available pool. The link reappears after repair if access remains active.

## Recordings for built-in fortunes

Since [migration 0029](../apps/api/migrations/versions/builtin_recordings.py), edit the catalog directly in PostgreSQL. Normally, change only `display_text` in `builtin_fortunes`. The database computes the duplicate key, updates the version and clears any old pronunciation override on a text change. Set `spoken_text` when pronunciation needs an override. Set `active = false` to hide the fortune from future selections. Existing pieces retain their text and recording.

### Check both voices

Run this read-only query in the Neon SQL Editor. It returns one row per fortune, including hidden ones.

```sql
SELECT b.id, b.display_text, b.active,
       l.status AS "Lora", y.status AS "Yavor"
FROM builtin_fortunes b
LEFT JOIN builtin_recordings l ON l.builtin_id = b.id AND l.voice_id = 'lora'
LEFT JOIN builtin_recordings y ON y.builtin_id = b.id AND y.voice_id = 'yavor'
ORDER BY b.active DESC, b.display_text;
```

`pending` means the recording awaits processing. `ready` means the file has been verified and linked. For `failed`, inspect `last_error_code` for the relevant voice. The private file key is in `builtin_recordings.object_key`. No manual URL copying or file upload is needed.

### Replace a text

Verify the target and obtain approval before modifying Production. Substitute the UUID from the query and the new Bulgarian fortune for the example values. Check the returned row.

```sql
UPDATE builtin_fortunes
SET display_text = 'Travel and plenty of smiles await you!'
WHERE id = '00000000-0000-0000-0000-000000000000'
RETURNING id, display_text, content_version;
```

For a new fortune, use `INSERT INTO builtin_fortunes (display_text) VALUES ('Your new fortune!') RETURNING id;` with the intended Bulgarian text. A new identifier allows selection even at a table that already used the old fortune.

The site loads active texts each time the catalog opens. For a new or changed reading, the [background job](../apps/api/data/jobs/audio.py) checks storage and generates recordings for Lora and Yavor as needed. This can consume GlasLab quota. The [Production schedule](../.github/workflows/audio.yml) calls for checks every five minutes. Delays or pending table jobs can extend preparation time. Locally, run `uv run python -m audio_worker run` from `apps/api`. Adding a fortune to a banitsa immediately links any ready recording for the selected voice.

During migration and initial JSON seeding, the worker only checks existing files. It flags absent files as `missing_audio`. When a fortune is added to a banitsa with audio, the worker can create a missing recording for the selected voice. To prepare both voices for the first ten texts in UUID order, verify the database, storage and quota, then run `uv run python -m audio_worker prewarm --limit 10` from `apps/api`. Valid files are reused. Ten missing pairs require up to 20 new requests.

A shared MP3 depends on the built-in fortune ID, text for speech, prepared reading, voice, model version, profile and audio settings. If a variant is missing or fails decoding, the worker creates it while processing the banitsa job. A short lock in `worker_leases` limits concurrent requests for the same variant. Handwritten fortunes always get separate private recordings.

Each event stores its own unique reference to the shared file in `audio_assets.object_key`. Only the [storage adapter](../apps/api/data/audio/storage.py) resolves it to a physical filename on read. Access uses the same protected routes for previews and personal fortunes. Closing or deleting an event removes only its references. Automatic cleanup preserves shared recordings and their older versions. Check active references before manually deleting an old version.

For an isolated integration check from the root, run `REAL_CATALOG_AUDIO=1 scripts/qa.sh -s -q tests/test_audio.py -k real_catalog`. This sends one built-in text to GlasLab for Lora and Yavor, then repeats processing with synthesis disabled. Files are temporary by default. To keep them, set `QA_CATALOG_DIR` to a separate private folder for test recordings.

## Public GlasLab API

FortuneBite uses [GlasLab FastAPI](https://github.com/HHristov22/glaslab/blob/main/docs/api.md) directly on Cloud Run. Check the catalog with `curl -fsS https://glaslab-840583036406.europe-west1.run.app/v1/voices`. Synthesis sends the prepared reading off the machine. Text-only mode sends no synthesis requests. Proposals await approval before synthesis. Testing requires PostgreSQL, uv and FFmpeg for MP3 validation.

In Production, FastAPI starts bounded batches after writes and while clients track preparation. Vercel Cron schedules `/api/v1/maintenance` daily at 03:00 UTC to check the catalog, refresh samples, resume queue processing and clean up. If the screen closes during a large event, remaining jobs may wait for the next run. See [banitsa preparation](../apps/api/domain/services/audio.py).

Versions sharing a quota use the same `BACKOFF_KEY`. On HTTP 429 the worker records a pause even if the event has closed or the job has changed hands. The pause applies to new synthesis, voice samples and voice synchronization. Existing shared catalog files remain usable. A missing file waits without consuming a synthesis attempt. Other quotas can still proceed and report overdue work.

## Standalone check outside Production

Before upgrading, stop the old worker and back up the database and private objects. From the repository root, run the following commands.

```bash
cd apps/api
uv sync --locked
uv run alembic upgrade head
uv run python -m catalog
uv run python -m audio_worker sync
uv run python -m audio_worker samples
uv run python -m audio_worker run
```

`samples` caches all six prepared samples. Test sample playback in group settings. `run` stays active. Docker Compose uses the same `GLASLAB_URL`. Give UID 1000 access to `apps/api/private/audio`. From the root, run `docker compose --profile voice run --build --rm worker samples` and `docker compose --profile voice up -d --build worker`.

## Deployment

For a standalone worker, build `apps/api/Dockerfile.worker` with `apps/api` as the build context. By default, the worker uses `https://glaslab-840583036406.europe-west1.run.app` without an API key. `GLASLAB_URL` is a server setting. There is no local fallback URL. Use separate databases and private S3 buckets for Preview and Production as described in [environment settings](ENVIRONMENT.md).

The public service has a shared limit of 20 synthesis requests per minute per instance. On 429, the worker honors `Retry-After`. [Automatic reading preparation](06-VOICE.md) runs in the audio job. During collection the author can correct a fortune through the single visible text field. Draws use ready, protected recordings without contacting GlasLab. Configure the API and worker with the same profile and storage. Local storage uses `apps/api/private/audio`.

## Maintenance

From `apps/api`, pass these subcommands to `uv run python -m audio_worker`. Use `metrics` to inspect the queue and `once` to process one job. Schedule `purge` for expired events and `cleanup` for orphaned files older than 24 hours. See [voices and migration](06-VOICE.md) and [testing](TESTING.md).

## Scheduled processing since 0021

The [workflow](../.github/workflows/audio.yml) calls only the protected processing endpoint. [GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) schedules it every five minutes and may run late. It needs no open browser. Keep `AUDIO_TICK_SECRET` separate from `CRON_SECRET`. HTTP 429 triggers shared backoff before the next attempt. Deletion works in batches of 500 files, deferring problematic keys. Interrupted storage scans resume at the last saved page.

Inspect `audio-tick` in `maintenance_runs`. For synthesis, monitor `failed_jobs`, `overdue_seconds`, `mean_ready_seconds` and `backoff_seconds`. For deletion, check `retired_objects`, `deletion_retries` and `oldest_deletion_seconds`. The endpoint returns HTTP 503 for work overdue by more than 15 minutes without active backoff or a deletion waiting longer than 24 hours. Compare `inbox_connections`, the count of direct notification connections to the current database, with Neon's connection allowance.

For a real voice check after the workflow is published, manually run [GlasLab integration](../.github/workflows/glaslab.yml). Tests use only synthetic text and a temporary PostgreSQL database.
