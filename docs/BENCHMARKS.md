# PostgreSQL benchmarks

27 December 2026 · PostgreSQL 17.11 in local Docker Compose · Alembic 0021

The [benchmark](../scripts/benchmark.py) reproduces the all-events query and successful audio job creation path from `3df37f4` and compares them with the updated implementation in the same database. Timings cover Python and PostgreSQL. They exclude HTTP, authentication, GlasLab synthesis and file transfers.

## Archive for one table

Every table contains only closed events with 20 undrawn pieces each. We added three tables in sequence, running `ANALYZE` after each addition and measuring the latest table. Each median covers nine runs after one warm-up. The last two columns come from a separate `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` run, summed across both SQL statements for each route, including the membership check.

| Events | Query | Events returned | SQL statements | Scans of `fortunes` | Median, ms | PostgreSQL, ms | Buffer hits |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Original | 1 | 2 | 1 | 0.99 | 0.08 | 10 |
| 1 | Current events | 0 | 2 | 0 | 0.94 | 0.05 | 8 |
| 1 | Archive, page 1 | 1 | 2 | 1 | 0.92 | 0.09 | 10 |
| 10 | Original | 10 | 2 | 10 | 1.04 | 0.23 | 69 |
| 10 | Current events | 0 | 2 | 0 | 0.86 | 0.02 | 8 |
| 10 | Archive, page 1 | 10 | 2 | 10 | 1.02 | 0.21 | 69 |
| 100 | Original | 100 | 2 | 100 | 2.09 | 1.34 | 353 |
| 100 | Current events | 0 | 2 | 0 | 0.84 | 0.05 | 10 |
| 100 | Archive, page 1 | 10 | 2 | 10 | 1.05 | 0.25 | 45 |

At one and ten events, the planner chose a `Seq Scan` on fortunes. At 100 it used a `Bitmap Heap Scan`. Limiting an archive page to ten events cut scans on the first page from 100 to ten. Refreshing current banitsas skips archived pieces entirely.

Fetching both lists together doubles the SQL statement count from two to four. These results show no clear initial load benefit for small tables. The improvement applies to repeated refreshes and large archives. These measurements alone do not justify another index.

## Preparing 200 recordings

Both methods used the same locked banitsa, 200 texts and an empty queue. We alternated method order, checked for exactly 200 pending jobs with matching records and rolled changes back to a savepoint after each run. Timings exclude warm-up, validation and rollback.

| Method | SQL statements | Median of 9 runs, ms |
|---|---:|---:|
| Loop over pieces | 607 | 175.86 |
| Batch | 7 | 10.75 |

Batching saved 600 statements and made queue insertion about 16 times faster for this dataset. Time to playable audio also depends on the schedule, load and GlasLab response.

## Concurrent draws, additions and closure

Each of 30 rounds used a fresh open, text-only banitsa with 20 pieces and one test account. Six operations started concurrently in separate sessions. We added a simulated 5 ms delay after each SQL statement to model a remote database. Actual Neon latency was not measured.

| Operation | Attempts | Successes | Expected 409 conflicts | p95, ms |
|---|---:|---:|---:|---:|
| Draw | 120 | 25 | 95 | 310.79 |
| Add | 30 | 4 | 26 | 279.08 |
| Close | 30 | 26 | 4 | 254.66 |
| Total | 180 | 55 | 125 | 306.81 |

Timings include conflicts. The p95 is the value at position ⌈0.95 × attempts⌉ in ascending order. If closure wins the lock, subsequent operations find a closed banitsa. If addition wins, the close request carries a stale version. Conflict counts depend on lock order. The script compares successful draws, added pieces and closed banitsas with PostgreSQL. On a stale version, the UI should show the updated piece count before requesting confirmation again.

## Reproducing the benchmark

Run this from the repository root.

```sh
scripts/qa.sh benchmark
```

The [test harness](../scripts/qa.sh) creates an isolated temporary database in local Compose, migrates it to the current head and removes it on exit. Before inserting data, the benchmark verifies the local connection, database name and a marker created through Compose. Extra events at a table carry `legacy_extra`. The benchmark uses synthetic data and makes no requests to Neon or GlasLab. The earlier command `uv run --offline python ../../scripts/benchmark.py` from `apps/api` ran the same check.

The tables above report the 27 December run on 0021. On 29 December, a run on 0025 confirmed event counts for archives of 1, 10 and 100 events, preparation of 200 recordings and agreement between successful operations and database changes across 180 concurrent operations.

## Home screen

A single local comparison used Vite preview in Chromium with a cold cache, a 390 × 844 CSS pixel viewport, 2× pixel density, reduced motion, 150 ms latency and a download rate of 200,000 bytes per second. Time from navigation to completion of the large logo request fell from 7,395 to 2,258 ms. Transfer size including HTTP headers fell from 1,198,542 to 172,299 bytes. First contentful paint stayed similar at 1,044 and 1,052 ms. The menu logo uses a separate 73,102-byte file. These local measurements cannot predict CDN or physical phone performance.
