# Настройки на средата

Локалният файл се генерира с `python3 scripts/init_env.py` в корена с права 0600. Повторното изпълнение го запазва. Никоя тайна няма префикс VITE_. При работа през Vercel използвай отделни стойности и отделни права за Preview и Production.

| Компонент | Имена | Настройка |
|---|---|---|
| API | APP_ENV, APP_ORIGIN | development, preview или production и точен origin без завършваща наклонена черта. В облака само HTTPS. |
| Локална БД | POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_DB, POSTGRES_PASSWORD | От коренния .env за API и Compose |
| Neon | DATABASE_URL, DATABASE_URL_UNPOOLED | TLS с sslmode=require или verify-full. Pooled адрес за API, директен само за Alembic. |
| Защита | OTP_PEPPER, INVITE_PEPPER | Два независими случайни ключа от поне 32 байта за всяка среда |
| Локална поща | MAIL_BACKEND, SMTP_HOST, SMTP_PORT, SMTP_FROM | mailpit, локален SMTP на 1025 |
| Облачна поща | MAIL_BACKEND, MAIL_FROM, RESEND_API_KEY, PREVIEW_RECIPIENTS | resend, проверен подател, ограничен ключ за изпращане. За Preview добави само разрешени адреси с малки букви, разделени със запетая без интервали. |
| Аудио | STORAGE_BACKEND, AUDIO_DIR, SMALL | local и частна директория от apps/api в разработка. В облака s3. Използвай SMALL=0 за пълния модел в API, worker и TTS. |
| Частни обекти | S3_ENDPOINT_URL, AWS_REGION, S3_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY | HTTPS, различни роли за четене и запис. При временни ключове добави AWS_SESSION_TOKEN. |
| Частен CPU хост | TTS_BASE_URL, TTS_API_KEY | Само за worker и TTS. Compose задава адреса на вътрешната услуга. |

Vercel задава VERCEL и VERCEL_ENV. Не ги подменяй при публикуване. Локалните тестове с модел се включват чрез REAL_TTS=1, TEST_S3_DOCKER=1 и E2E_VOICE=1 само по описания в [тестовете](TESTING.md) начин.
