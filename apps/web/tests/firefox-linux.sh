#!/bin/sh
# macOS fallback when the headless Firefox profile is blocked by system privacy settings.
set -eu
cd "$(dirname "$0")/.."
docker run -i --rm --init --shm-size=1g \
  -v "$PWD:/source:ro" -w /web -e E2E_VOICE="${E2E_VOICE:-0}" \
  mcr.microsoft.com/playwright:v1.66.1-noble bash -se <<'CONTAINER'
cp -R /source/{src,tests,package.json,package-lock.json,index.html,*.ts,tsconfig.json} .
if [[ "$E2E_VOICE" = "1" ]]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends pulseaudio >/dev/null
  pulseaudio --start --exit-idle-time=-1
fi
npm ci --no-audit --no-fund
# Keep Vite and the browser on localhost. Forward only API and Mailpit inside this container.
node - <<'NODE' &
const http = require("node:http");
for (const port of [8000,8025]) {
  http.createServer((req,res) => {
    const target = http.request({
      hostname: "host.docker.internal", port, method: req.method,
      path: req.url, headers: {...req.headers, connection: "close"}, agent: false,
    }, upstream => {
      res.writeHead(upstream.statusCode, upstream.headers);
      upstream.pipe(res);
    });
    target.setTimeout(15000, () => target.destroy());
    target.on("error", () => res.destroy());
    res.on("close", () => target.destroy());
    req.pipe(target);
  }).listen(port, "127.0.0.1");
}
NODE
npm run e2e -- --project=firefox
CONTAINER
