#!/bin/sh
# macOS fallback when the headless Firefox profile is blocked by system privacy settings.
set -eu
cd "$(dirname "$0")/.."
docker run -i --rm --init --shm-size=1g \
  -e FB_ISOLATED_BROWSER="${FB_ISOLATED_BROWSER:-0}" -v "$PWD:/source:ro" -w /web -e E2E_VOICE="${E2E_VOICE:-0}" \
  mcr.microsoft.com/playwright:v1.66.1-noble bash -se -- "$@" <<'CONTAINER'
cp -R /source/{src,public,tests,package.json,package-lock.json,index.html,*.ts,tsconfig.json} .
if [[ "$E2E_VOICE" = "1" ]]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends pulseaudio >/dev/null
  pulseaudio --start --exit-idle-time=-1
fi
npm ci --no-audit --no-fund
# Vite proxies directly to the host API. The browser still uses localhost.
export E2E_DOCKER=1
npm run e2e -- --project=firefox "$@"
CONTAINER
