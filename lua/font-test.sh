#!/usr/bin/env bash
# Keep the assertion reproducer separate from the unchanged, mandatory entry.
set -euo pipefail
cd "$(dirname "$0")/.."
suite=dist/complete/suite
[[ -f $suite/all.lua ]] || bash lua/build.sh --test
out=test-results/suite
mkdir -p "$out"
run() { python3 tests/font_suite.py "$1" --out "$out/$2.json"; }
sed -n '404,408p' "$suite/attrib.lua" > "$out/primitive.lua"
printf 'assert(false == nil)\n' > "$out/negative.lua"
run "$out/primitive.lua" primitive
status=0
run "$out/negative.lua" negative || status=$?
test "$status" = 1
python3 tests/font_statements.py
run "$suite/all.lua" all
