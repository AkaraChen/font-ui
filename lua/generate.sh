#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -x dist/complete/src/lua && -f dist/complete/handler.so ]] || bash lua/build.sh
dist/complete/src/lua lua/compile.lua web/lua/components.lua dist/complete/handler.so > dist/program.json
mv dist/program.json web/lua/program.json
