# FortuneBite TypeScript SDK

От корена изпълни `npm ci --prefix packages/api-client` и `scripts/client.sh`. Генераторът използва FastAPI OpenAPI, без отворен HTTP порт, и копира types.ts в самостоятелния Vite проект. Не редактирай ръчно генерираните файлове. index.ts предлага типизиран openapi-fetch клиент с cookie и CSRF. Приложението използва същите генерирани модели със собствен транспорт за съобщения на български и TanStack Query.
