# FortuneBite API

Python 3.12 и FastAPI. Изпълнявай командите от тази директория след [локалната настройка](../../README.md). За миграции използвай `uv run alembic upgrade head`, за каталог `uv run python -m catalog`, за HTTP `uv run uvicorn main:app --no-access-log`. При промяна на API регенерирай клиента от корена с `scripts/client.sh`.

- [Транзакции и достъп](../../docs/ARCHITECTURE.md)
- [Фонови задачи и записи](../../docs/AUDIO.md)
- [Проверки](../../docs/TESTING.md)
