# FortuneBite • Уеб приложение

От корена стартирай PostgreSQL, Mailpit и API по [основната инструкция](../../README.md). За уеб клиента изпълни следното в тази директория.

```sh
npm ci
npm run dev
```

Отвори [приложението](http://localhost:5189). Vite препраща заявките към API на 127.0.0.1:8000. При промяна на API регенерирай типовете чрез `scripts/client.sh` от корена. Папката `src/api/generated` е генерирана и не се форматира на ръка.

## Проверки

```sh
npm run check
npm test
npm run build
npx playwright install chromium firefox webkit
npm run e2e
```

Браузърните тестове регистрират временни профили без имейл и код. Възстановяването на стари профили с потвърден имейл се тества отделно с Mailpit в API. Изискват импортиран каталог. При работещ частен worker и готови мостри пусни `E2E_VOICE=1 npm run e2e` за синтез, слушане и повторение. По подразбиране тестът използва режима само с текст. Не публикувай локалните снимки от `test-results`.

Ако Firefox не успее да създаде тестов профил на macOS 27, използвай Docker Desktop и следните команди за същите тестове на изолиран Linux Firefox и на локалните Chromium и WebKit.

```sh
npm run e2e -- --project=chromium --project=webkit
sh tests/firefox-linux.sh
```

Linux контейнерът използва локален Vite preview на компилирания клиент. При E2E_DOCKER=1 Vite препраща API заявките директно към host.docker.internal:8000. Това не публикува версия във Vercel.

При изрична проверка на звука задай `E2E_VOICE=1` пред всяка от двете команди. Контейнерът използва PulseAudio за възпроизвеждането.
