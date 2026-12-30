# FortuneBite • Уеб приложение

От корена стартирай PostgreSQL, Mailpit и API по [основната инструкция](../../README.md). За уеб клиента изпълни следното в тази директория.

```sh
npm ci
npm run dev
```

Отвори [приложението](http://localhost:5189). Vite препраща заявките към API на 127.0.0.1:8000. При промяна на API регенерирай типовете чрез `scripts/client.sh` от корена. Папката `src/api/generated` е генерирана и не се форматира на ръка.

[Маршрутите](src/app/App.tsx) свързват страниците. Добавяй компонентите, заявките и тестовете за една функционалност в съответната папка под [features](src/features/). Използвай [shared](src/shared/) за общи компоненти и транспорт. Виж [картата на модулите](../../docs/ARCHITECTURE.md#модули-в-уеб-приложението).

## Проверки

```sh
npm run check
npm test
npm run build
npx playwright install chromium firefox webkit
../../scripts/qa.sh browser --project=chromium
../../scripts/qa.sh browser --project=webkit
../../scripts/qa.sh browser --project=firefox
```

Изпълнявай командите за браузърите последователно. Така всеки браузър получава отделна временна база със собствен лимит за регистрация. Браузърните тестове регистрират временни профили с адреси от `example.test` и четат кода за регистрация от Mailpit. Възстановяването на стари профили с потвърден имейл се тества отделно с Mailpit в API. Изискват импортиран каталог. Пусни `E2E_VOICE=1 ../../scripts/qa.sh browser --project=chromium` за синтез, слушане и повторение. По подразбиране тестът използва режима само с текст. Не публикувай локалните снимки от `test-results`.

Ако Firefox не успее да създаде тестов профил на macOS 27, използвай Docker Desktop и замени само командата за Firefox с проверката в Linux.

```sh
../../scripts/qa.sh firefox
```

Linux контейнерът използва локален Vite preview на компилирания клиент. При E2E_DOCKER=1 Vite препраща API заявките директно към host.docker.internal:8019. Това не публикува версия във Vercel.

При изрична проверка на звука задай `E2E_VOICE=1` пред съответната команда. Контейнерът използва PulseAudio за възпроизвеждането.
