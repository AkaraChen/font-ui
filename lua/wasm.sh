#!/usr/bin/env bash
# Optional in-page compiler. Use the same verified source tree as production.
set -euo pipefail
cd "$(dirname "$0")/.."
src=dist/complete/src
sources=()
for file in "$src"/*.c; do
  case ${file##*/} in lua.c|luac.c) continue;; esac
  sources+=("$file")
done
emcc -Oz -flto -I"$src" "${sources[@]}" lua/handler.c lua/render.c lua/web.c \
  -sMODULARIZE -sEXPORT_ES6 -sENVIRONMENT=worker -sFILESYSTEM=0 \
  -sSTACK_SIZE=1048576 -sINITIAL_MEMORY=16777216 -sABORTING_MALLOC=0 \
  -sEXPORTED_RUNTIME_METHODS=ccall --no-entry -o web/lua/core.js
chmod 644 web/lua/core.wasm
