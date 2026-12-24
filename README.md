# FortuneBite
**One bite. One fortune.** · Хапка с късмет

## Вход и сесии

Въведи имейл или потребителско име със или без @ и парола от поне 8 знака. При регистрация и след 168 часа без активност потвърди кода по имейл. Ако профилът е създаден преди миграция 0002, при първи вход въведи избрана от теб парола и я потвърди с кода. Ръчният изход отменя текущата сесия веднага. Входът до седем дни след последната активност не изисква нов код.

## Групи и теглене

От менюто вдясно отвори „Моите групи“. Собственикът и администраторите могат да допълват планирана или отворена баница през „Управление“ до общо 200 късмета. При задължителен звук новите късмети се появяват за теглене след озвучаване. Гостите могат да теглят, когато са включени в списъка за празника. Всеки може да тегли отново до изчерпване, без запазено парче за другите. Групата вижда брой тегления по @име, личните резултати и техните записи са в „Моите късмети“.

## Локален старт
Използвай Python 3.12, uv, Node 24 или 26, npm и Docker Compose. За тестовете на звука е нужен FFmpeg. В корена изпълни

```bash
python3 scripts/init_env.py
docker compose up -d --wait db mailpit
(cd packages/api-client && npm ci)
(cd apps/web && npm ci)
cd apps/api
uv sync --locked
uv run alembic upgrade head
uv run python -m catalog
uv run uvicorn main:app --no-access-log --port 8000
```

В нов терминал от корена изпълни `cd apps/web && npm run dev`. Отвори [FortuneBite](http://localhost:5189), регистрирай адрес от example.test и вземи кода от [Mailpit](http://127.0.0.1:8025). [OpenAPI](http://127.0.0.1:8000/api/docs) е достъпен локално. За проверка изпълни от корена

```bash
scripts/client.sh
(cd apps/api && uv run pytest)
(cd apps/web && npm test && npm run build && npx playwright install && npm run e2e)
```

Без подготвен звук избери „Само текст“ в черновата. За реалните гласове следвай [старта на worker и TTS](docs/AUDIO.md).

## Карта на проекта

- [Архитектура и БД](docs/ARCHITECTURE.md) · [API](docs/05-API.md) · [среда](docs/ENVIRONMENT.md)
- [Тестове](docs/TESTING.md) · [внедряване и архиви](docs/DEPLOYMENT.md) · [ръчни действия](docs/MANUAL-ACTIONS.md)
- [Напредък](PROGRESS.md) · [ограничения](docs/KNOWN-ISSUES.md) · [промени](CHANGELOG.md)

За спиране прекрати процесите с Ctrl+C и изпълни `docker compose -f compose.yaml -f services/tts/worker.compose.yaml --profile voice down`. Данните в именувания том на PostgreSQL остават.
