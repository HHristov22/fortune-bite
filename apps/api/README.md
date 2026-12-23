# FortuneBite • Python API

В M1 създай `main.py`, който експортира FastAPI `app`, `pyproject.toml`, lock файл, `alembic.ini`, `migrations/`, `fortune_bite/` и `tests/`. Раздели кода по области auth, groups, events, draws, audio и operations. Използвай SQLAlchemy 2, psycopg 3 и синхронни handlers за блокиращи заявки. Отваряй отделна сесия за всяка заявка. Не разчитай на споделено състояние в процеса.

Приеми `/api/v1` без да режеш пътя. В облака провери входните настройки за Neon и TLS. Локално чети коренния `.env` само от сървърния процес. В M5 пускай worker с отделна команда и отделни права извън Vercel. Следвай [HTTP договора](../../docs/05-API.md).
