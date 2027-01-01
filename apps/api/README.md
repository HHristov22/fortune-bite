# FortuneBite API

This FastAPI service uses Python 3.12. Follow the [local setup](../../docs/DEVELOPMENT.md) to start PostgreSQL and Mailpit and install dependencies. From this directory, migrate the local database, seed an empty catalog and start HTTP.

```sh
uv run alembic upgrade head
uv run python -m catalog
uv run uvicorn main:app --no-access-log
```

Start business rule changes in [domain](domain/). The HTTP contract lives in [presentation](presentation/). PostgreSQL queries and external integrations live in [data](data/). [bootstrap.py](bootstrap.py) connects services to their implementations. When the API changes, regenerate the client with `scripts/client.sh` from the repository root.

See [adding a fortune and transaction boundaries](../../docs/ARCHITECTURE.md#three-backend-layers), [background jobs and recordings](../../docs/AUDIO.md) and [testing](../../docs/TESTING.md).
