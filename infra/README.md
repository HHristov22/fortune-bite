# Локална инфраструктура за Mac и Linux

Изпълнявай командите в корена на `fortune-bite` с Python 3 и Docker Compose v2. За стартиране на FastAPI и React виж [локалната настройка](../README.md#изолиран-тестов-старт).

```bash
python3 scripts/check_kit.py
python3 scripts/init_env.py
docker compose config --quiet
docker compose up -d --wait
docker compose ps
docker compose exec -T db psql -U fortune_bite -d fortune_bite -v ON_ERROR_STOP=1 -f /reference/check.sql
```

Скриптът за средата не променя съществуващ `.env`. Последната команда е за локалната тестова база със стандартните име и потребител. Изпълнява `schema.sql` в нова схема в рамките на транзакция, проверява ограниченията и отменя транзакцията. Тя не прилага миграции. Не я изпълнявай на продукция.

| Компонент | Адрес в разработка |
|---|---|
| PostgreSQL | `127.0.0.1:5432`. Конфигурацията е в коренния `.env`. |
| Поща | `127.0.0.1:1025` за SMTP и [локална кутия](http://127.0.0.1:8025/) за четене. Писмата не се изпращат навън. |
| Браузър | [localhost:5189](http://localhost:5189/). Vite предава `/api/*` към `http://127.0.0.1:8000`. Използвай един адрес за origin и за браузъра. |
| GlasLab | [Публичен каталог](https://glaslab-840583036406.europe-west1.run.app/v1/voices) · [Настройка](../docs/AUDIO.md) |

**При спиране на контейнера с PostgreSQL локалните данни се губят.** [Compose](../compose.yaml) използва tmpfs. Изпълни `docker compose --profile voice down` само ако данните вече не са ти нужни или имаш архив. Виж [възстановяването на демото](../README.md#локално-демо).

## Свързване

При локална разработка Python чете полетата от коренния `.env` и създава адрес за SQLAlchemy с `URL.create`. В облачна среда използва адресите от Neon. Поддържай [примера](vercel.example.json) еднакъв с [работната конфигурация](../vercel.json). Виж [проверката на маршрутите](../docs/DEPLOYMENT.md#преди-публикация). Провери относителни пътища, статични ресурси и директно отваряне на `/login` и `/groups`.
