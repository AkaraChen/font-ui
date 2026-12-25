#!/usr/bin/env bash
# Run after shaper/runtime.sh. Nothing in this step reads the Lua application.
set -euo pipefail
cd "$(dirname "$0")/.."
out=dist/shaper
[[ -f $out/hb.o ]] || bash shaper/runtime.sh
[[ -f dist/internal/src/ltests.c ]] || bash lua/build.sh --test
g++ -std=c++17 -O1 -I$out/hb/src shaper/host.cc "$out/hb.o" "$out/runtime/libiwasm.a" \
  -lm -pthread -ldl -o "$out/shape"
emcc --version
build() {
  local mode=$1 dir=$out/$1 src=dist/$1/src
  local files=() extra=()
  mkdir -p "$dir"
  for f in "$src"/*.c; do
    case ${f##*/} in lua.c|luac.c) continue;; esac
    files+=("$f")
  done
  if [[ $mode == internal ]]; then extra+=(-DFONTUI_INTERNAL); fi
  emcc -Oz -Ishaper -DLUA_USER_H='"fixture.h"' -Wl,--wrap=fopen,--wrap=system \
    -I"$src" -I"$out/hb/src" "${extra[@]}" "${files[@]}" shaper/shape.c \
    -sWASM_LEGACY_EXCEPTIONS -sSUPPORT_LONGJMP=wasm -sERROR_ON_UNDEFINED_SYMBOLS=0 \
    -sFILESYSTEM=0 -sSTACK_SIZE=524288 -sINITIAL_MEMORY=16777216 -sABORTING_MALLOC=0 \
    --no-entry -o "$dir/main.wasm"
  wasm-dis "$dir/main.wasm" -o "$dir/main.wat"
  python3 shaper/adapt.py "$dir/main.wat" "$dir/linked.wat" > "$dir/adapter.log"
  wasm-as --all-features --disable-compact-imports "$dir/linked.wat" -o "$dir/linked.wasm"
  wasm-dis "$dir/linked.wasm" -o "$dir/final.wat"
  grep -E '^ \((import|export)' "$dir/final.wat" > "$dir/imports.log"
  python3 shaper/pack.py "$dir/linked.wasm" "$dir/experiment.ttf" "$dir/without.ttf"
  sha256sum "$dir"/{experiment.ttf,without.ttf,linked.wasm}
}
build complete
build internal
python3 shaper/files.py > "$out/files.log"
