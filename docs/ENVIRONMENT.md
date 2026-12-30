# Настройки на средата

Локалният файл се генерира с `python3 scripts/init_env.py` в корена с права 0600. Повторното изпълнение го запазва. Никоя тайна няма префикс VITE_. При работа през Vercel използвай отделни стойности и отделни права за Preview и Production.

| Компонент | Имена | Настройка |
|---|---|---|
| API | APP_ENV, APP_ORIGIN | development, preview или production и точен origin без завършваща наклонена черта. В облака само HTTPS. |
| Локална БД | POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, POSTGRES_DB, POSTGRES_PASSWORD | От коренния .env за API и Compose |
| Neon | DATABASE_URL, DATABASE_URL_UNPOOLED | TLS с sslmode=require или verify-full. Pooled адрес за API, директен за Alembic и LISTEN за поканите. |
| Защита | OTP_PEPPER, INVITE_PEPPER | Два независими случайни ключа от поне 32 байта за всяка среда |
| Локална поща | MAIL_BACKEND, SMTP_HOST, SMTP_PORT, SMTP_FROM | mailpit, локален SMTP на 1025 |
| Resend | MAIL_BACKEND, MAIL_FROM, RESEND_API_KEY, PREVIEW_RECIPIENTS | resend, проверен подател, ограничен ключ за изпращане. За Preview добави само разрешени адреси с малки букви, разделени със запетая без интервали. |
| Gmail за пилота | MAIL_BACKEND, GMAIL_USER, GMAIL_APP_PASSWORD, PREVIEW_RECIPIENTS | gmail, отделен адрес @gmail.com и защитена парола за приложение. Само за разрешените адреси в Preview. |
| Аудио | STORAGE_BACKEND, AUDIO_DIR | local и частна директория от apps/api в разработка. В облака s3. |
| Фонова обработка | AUDIO_TICK_SECRET | Отделен случаен ключ от 32 байта или повече. Същата стойност се задава в Vercel Production и GitHub Actions Secrets. |
| Поддръжка | CRON_SECRET | Самостоятелна тайна от поне 32 случайни байта за Production. |
| Частни обекти | AWS_ENDPOINT_URL_S3 или S3_ENDPOINT_URL, AWS_REGION, S3_BUCKET, AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY | HTTPS, различни роли за четене и запис. При временни ключове добави AWS_SESSION_TOKEN. |
| GlasLab | GLASLAB_URL | За worker и Compose. По подразбиране се използва публичният API. Виж [настройките](AUDIO.md). |

Vercel задава VERCEL и VERCEL_ENV. Не ги подменяй при публикуване. Локалните тестове с модел се включват чрез REAL_GLASLAB=1, TEST_S3_DOCKER=1 и E2E_VOICE=1 само по описания в [тестовете](TESTING.md) начин.

В Production е включен Gmail през SMTP с TLS. Защитените стойности са зададени само във Vercel. Виж [проверката на доставката](MANUAL-ACTIONS.md).

## Настройки от схема 0013 насам

INVITE_PEPPER остава задължителен. OTP_PEPPER и пощенският доставчик са нужни за [регистрацията с код](05-API.md), потвърждаване на адрес и възстановяване на парола по имейл. Входът с парола работи и при недостъпна поща. В интерфейса ключ за възстановяване се предлага само при стар профил без имейл.
