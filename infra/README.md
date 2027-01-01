# Local infrastructure on macOS and Linux

Run these commands from the `fortune-bite` root with Python 3 and Docker Compose v2. See [local development](../docs/DEVELOPMENT.md) to start FastAPI and React.

```bash
python3 scripts/check_kit.py
python3 scripts/init_env.py
docker compose config --quiet
docker compose up -d --wait
docker compose ps
docker compose exec -T db psql -U fortune_bite -d fortune_bite -v ON_ERROR_STOP=1 -f /reference/check.sql
```

The setup script preserves any existing `.env`. The last command assumes the default local database and user. It runs `schema.sql` in a fresh schema inside a transaction, checks constraints and rolls back. It applies no migrations. Never run this check in Production.

| Component | Development address |
|---|---|
| PostgreSQL | `127.0.0.1:5432`. Configure it in the root `.env`. |
| Mail | SMTP on `127.0.0.1:1025`. Read messages in the [local inbox](http://127.0.0.1:8025/). Mailpit keeps messages local. |
| Browser | [localhost:5189](http://localhost:5189/). Vite proxies `/api/*` to `http://127.0.0.1:8000`. Use the same origin in configuration and the browser. |
| GlasLab | [Public voice catalog](https://glaslab-840583036406.europe-west1.run.app/v1/voices) · [Setup](../docs/AUDIO.md) |

**Stopping the PostgreSQL container discards local data.** [Compose](../compose.yaml) uses tmpfs. Run `docker compose --profile voice down` only when you have a backup or no longer need the data. See [demo restoration](../docs/DEVELOPMENT.md#local-demo).

## Connections and routing

In development, Python reads the root `.env` and builds the SQLAlchemy URL with `URL.create`. Cloud environments use the Neon URLs. Keep the [example](vercel.example.json) identical to the [active configuration](../vercel.json). Follow the [routing checks](../docs/DEPLOYMENT.md#before-deployment) for relative paths, static assets and direct navigation to `/login` and `/groups`.
