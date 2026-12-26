# GlasLab и частни записи

## Публичен GlasLab API

FortuneBite използва директно [GlasLab FastAPI](https://github.com/HHristov22/glaslab/blob/main/docs/api.md) в Cloud Run. Провери каталога с `curl -fsS https://glaslab-840583036406.europe-west1.run.app/v1/voices`. За озвучаване текстът за прочит се изпраща извън машината. При „Само текст“ няма заявка за синтез. Съществуващите готови записи се запазват. Нужни са PostgreSQL, uv и FFmpeg за проверка на MP3.

В Production FastAPI стартира ограничени порции след запис и при проследяване на подготовката. Vercel Cron изпълнява /api/v1/maintenance всеки ден по график 03:00 UTC. Проверява каталога, обновява мострите, подновява опашката и почиства. При затворен екран и голям повод останалите задачи може да изчакат следващото изпълнение. В настройките на групата домакините виждат броя готови, чакащи и неуспешни записи.

## Самостоятелна проверка извън Production

Преди обновяване спри стария worker и архивирай базата и частните обекти. От корена изпълни следното.

```bash
cd apps/api
uv sync --locked
uv run alembic upgrade head
uv run python -m audio_worker sync
uv run python -m audio_worker samples
uv run python -m audio_worker run
```

Командата samples кешира шестте готови мостри. Провери „Чуй пример“ в настройките на група. Процесът run работи постоянно. Docker Compose използва същия GLASLAB_URL. Осигури достъп за UID 1000 до apps/api/private/audio. Изпълни от корена `docker compose --profile voice run --build --rm worker samples` и `docker compose --profile voice up -d --build worker`.

## Публикуване

За самостоятелен worker изгради apps/api/Dockerfile.worker с контекст apps/api. По подразбиране работникът използва `https://glaslab-840583036406.europe-west1.run.app` без API ключ. GLASLAB_URL е сървърна настройка. Няма локален резервен адрес. Използвай отделни бази и частни S3 хранилища за Preview и Production според [настройките](ENVIRONMENT.md).

Публичната услуга има споделен лимит от 20 синтеза в минута на инстанция. При 429 работникът изчаква Retry-After. При некоректен текст поправи прочита преди нов опит. Изтеглянето използва готовите защитени записи, без заявка към GlasLab. В API и worker използвай еднакъв профил и хранилище. При локално съхранение директорията е apps/api/private/audio.

## Поддръжка

Командите са аргументи на `uv run python -m audio_worker` от apps/api. С metrics провери опашката, с once обработи една задача. Планирай purge за изтеклите поводи и cleanup за осиротелите файлове над 24 часа. Подробности за [гласовете и миграцията](06-VOICE.md) и [тестовете](TESTING.md).
