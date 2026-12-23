# FortuneBite · 23.12.2026

## M1 · Проверено локално
PostgreSQL 17 и Mailpit работят в Docker. Alembic upgrade head два пъти, current 0001, reference/check.sql OK. Една начална миграция включва и зависимите таблици за целия пилот. Повторно pytest за auth и username 12/12, 11 подпроверки. Проверени са OTP през Mailpit, конкуренция, лимит, CSRF, отмяна, вход и симулирана недостъпност на БД. Vitest, build и Playwright Chromium за регистрация, изход, вход и пет ширини минаха. Порт 5189, тъй като 5173 е зает. Следва M2. Няма известен оставащ провал на тези тестове. Push изисква разрешение. Preview, Neon, Resend и Production са непроверени.
