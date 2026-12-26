#!/usr/bin/env bash
# Focused differential checks only. Run font-test.sh for the official entry.
set -euo pipefail
cd "$(dirname "$0")/.."
suite=dist/complete/suite
[[ -f $suite/all.lua && -x dist/complete/src/lua ]] || bash lua/build.sh --test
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
python3 tests/font_symbols.py
python3 tests/font_nullary.py
python3 tests/font_procedures.py
python3 tests/font_parallel.py
python3 tests/font_functions.py
python3 tests/font_fraction.py
python3 tests/font_branch.py
python3 tests/font_division.py
python3 tests/precedence.py
python3 tests/font_seed.py
