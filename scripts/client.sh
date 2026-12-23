#!/bin/sh
set -eu
cd "$(dirname "$0")/../apps/api"
uv run python -c 'import json,main;print(json.dumps(main.app.openapi()))' > ../../packages/api-client/openapi.json
cd ../../packages/api-client
npm run generate
mkdir -p ../../apps/web/src/api/generated
cp types.ts ../../apps/web/src/api/generated/
