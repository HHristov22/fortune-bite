#!/bin/sh
# Use the web project's compiler and the SDK's own runtime dependency.
set -eu
cd "$(dirname "$0")/../apps/web"
sdk=../../packages/api-client
out=$(mktemp -d "$sdk/.test.XXXXXXXX")
trap 'rm -rf "$out"' EXIT
./node_modules/.bin/tsc --ignoreConfig --strict --skipLibCheck --noEmitOnError \
  --target es2022 --module node16 --typeRoots ./node_modules/@types --types node \
  --noUnusedParameters --noUnusedLocals --outDir "$out" "$sdk/index.test.ts"
node --test "$out/index.test.js"
