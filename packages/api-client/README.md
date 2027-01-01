# FortuneBite TypeScript SDK

Run `npm ci` in this directory, then run `scripts/client.sh` from the repository root. The generator reads FastAPI's OpenAPI schema without opening an HTTP port and copies `types.ts` into the standalone Vite project. Do not edit generated files by hand.

`index.ts` provides a typed `openapi-fetch` client with cookie and CSRF support. The web app shares the generated models and uses its own transport for Bulgarian messages and TanStack Query.

Both `GET` and `request("get", ...)` require an explicit `parseAs` for recordings and the invitation stream.

| Response | Parsing option |
|---|---|
| MP3 | `parseAs: "blob"` or `parseAs: "arrayBuffer"` |
| Invitation stream | `parseAs: "stream"` |
| JSON | Optional |

After installing dependencies in both `apps/web` and `packages/api-client`, run `scripts/check_sdk.sh` from the root. This checks types and HTTP response handling locally without network requests. CI runs the same check.
