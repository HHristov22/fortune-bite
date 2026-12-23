# FortuneBite
**One bite. One fortune.** · Хапка с късмет

## Локален старт
Използвай Python 3.12, uv, Node 24 или 26, npm и Docker Compose. В корена изпълни

```bash
python3 scripts/init_env.py
docker compose up -d --wait db mailpit
(cd packages/api-client && npm ci)
(cd apps/web && npm ci)
cd apps/api
uv sync --locked
uv run alembic upgrade head
uv run uvicorn main:app --no-access-log --port 8000
```

В нов терминал от корена изпълни `cd apps/web && npm run dev`. Отвори [FortuneBite](http://localhost:5189), регистрирай адрес от example.test и вземи кода от [Mailpit](http://127.0.0.1:8025). [OpenAPI](http://127.0.0.1:8000/api/docs) е достъпен локално. За проверка изпълни от корена

```bash
scripts/client.sh
(cd apps/api && uv run pytest)
(cd apps/web && npm test && npm run build && npx playwright install && npm run e2e)
```
