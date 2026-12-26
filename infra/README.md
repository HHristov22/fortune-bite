# Локална инфраструктура за Mac и Linux

Изпълнявай командите в корена на `fortune-bite` с Python 3 и Docker Compose v2. Compose в началния пакет стартира помощните услуги. Основният FastAPI, worker и React се добавят по етапите и се стартират от хоста в разработка.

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
| Браузър след M1 | [localhost:5189](http://localhost:5189/). Vite предава `/api/*` към `http://127.0.0.1:8000`. Използвай един адрес за origin и за браузъра. |
| GlasLab | [Публичен каталог](https://glaslab-840583036406.europe-west1.run.app/v1/voices) · [Настройка](../docs/AUDIO.md) |

За спиране със запазване на данните използвай `docker compose --profile voice down`. Смяната на `POSTGRES_PASSWORD` в `.env` след първоначалното създаване на тома не сменя автоматично паролата в базата. Пази локалната конфигурация.

## Свързване

В M1 Python чете полетата от коренния `.env` и създава SQLAlchemy URL с `URL.create` за локалната среда. В облачна среда използва адресите от Neon. Копирай [vercel.example.json](vercel.example.json) като `vercel.json` в корена при готови web и api приложения. Виж [настройките](../docs/07-VERCEL-NEON.md). Провери относителни пътища, статични ресурси и директно отваряне на `/login` и `/groups`.
