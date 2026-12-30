# FortuneBite API

Python 3.12 и FastAPI. Изпълнявай командите от тази директория след [локалната настройка](../../README.md). За миграции използвай `uv run alembic upgrade head`, за каталог `uv run python -m catalog`, за HTTP `uv run uvicorn main:app --no-access-log`. При промяна на API регенерирай клиента от корена с `scripts/client.sh`.

При промяна на бизнес правило започни от [domain](domain/). HTTP договорът е в [presentation](presentation/), а заявките към PostgreSQL и външните услуги са в [data](data/). [bootstrap.py](bootstrap.py) свързва реализациите с услугите. Виж [пример с добавяне на късмет](../../docs/ARCHITECTURE.md#три-слоя-в-бекенда).

- [Транзакции и достъп](../../docs/ARCHITECTURE.md)
- [Фонови задачи и записи](../../docs/AUDIO.md)
- [Проверки](../../docs/TESTING.md)
