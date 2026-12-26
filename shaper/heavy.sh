#!/usr/bin/env bash
# Independent official default OOM probe. Not part of all.lua.
set -euo pipefail
cd "$(dirname "$0")/.."
input=dist/complete/suite/heavy.lua
echo "fe806b885b962d67a1856d65c2d5cc0d0c2aa7c105b8321ced41498bdb1e2f8d  $input" | sha256sum --check
for mode in complete internal internal-c99; do
  dir=test-results/shaper/wide/heavy/$mode
  mkdir -p "$dir"
  font=dist/shaper/wide/$mode/experiment.ttf
  sha256sum "$font" "$input" > "$dir/checksums"
  timeout 240 dist/shaper/shape-deep-16384 --slice 262144 "$font" wasm dist/shaper/wide/files.bin \
    < "$input" > "$dir/heavy.glyphs" 2> "$dir/heavy.log"
  sed -Ei 's/0x[[:xdigit:]]+\)/module)/g' "$dir/heavy.log"
  grep -F 'not enough memory' "$dir/heavy.log"
  grep -F 'print size:' "$dir/heavy.log"
  grep -F 'print OK' "$dir/heavy.log"
  grep -F 'root return @stdin' "$dir/heavy.log"
  grep -F 'lua status: 0' "$dir/heavy.log"
  test "$(cut -d' ' -f1 "$dir/heavy.glyphs" | paste -sd ' ')" = "u004C u0055 u0041 space u004F u004B"
done
