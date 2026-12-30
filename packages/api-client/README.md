# FortuneBite TypeScript SDK

От корена изпълни `npm ci --prefix packages/api-client` и `scripts/client.sh`. Генераторът използва FastAPI OpenAPI, без отворен HTTP порт, и копира types.ts в самостоятелния Vite проект. Не редактирай ръчно генерираните файлове. index.ts предлага типизиран openapi-fetch клиент с cookie и CSRF. Приложението използва същите генерирани модели със собствен транспорт за съобщения на български и TanStack Query.

При `GET` и `request("get", ...)` TypeScript изисква изричен избор на `parseAs` за аудиозаписите и потока от покани. За MP3 използвай `parseAs: "blob"` или `parseAs: "arrayBuffer"`, а за потока от покани използвай `parseAs: "stream"`. За JSON можеш да пропуснеш `parseAs`.

След инсталиране на зависимостите в `apps/web` и `packages/api-client` изпълни `scripts/check_sdk.sh` от корена. Скриптът проверява типовете и обработката на HTTP отговорите локално, без мрежови заявки. Същата проверка се изпълнява в CI.
