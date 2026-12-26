#!/usr/bin/env bash
# Build the upstream shaper unchanged. No WASI or built-in host libc.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist/shaper
cd dist/shaper
checkout() {
  local dir=$1 repo=$2 ref=$3
  if [[ ! -d $dir/.git ]]; then
    git init -q "$dir"
    git -C "$dir" fetch -q --depth=1 "https://github.com/$repo.git" "$ref"
    git -C "$dir" checkout -q --detach FETCH_HEAD
  fi
  test "$(git -C "$dir" rev-parse HEAD)" = "$ref"
  git -C "$dir" diff --exit-code HEAD
  echo "$dir $ref"
}
checkout hb harfbuzz/harfbuzz e8f33a5e13a1e06f540a8a1087ae3a8ea7ce7968
checkout wamr bytecodealliance/wasm-micro-runtime e2666d712d07d3a156f040659eb1751d7f3f0ba6
cmake -S wamr -B runtime -DCMAKE_BUILD_TYPE=Release \
  -DWAMR_BUILD_AOT=0 -DWAMR_BUILD_INSTRUCTION_METERING=1 \
  -DWAMR_BUILD_LIBC_BUILTIN=0 -DWAMR_BUILD_LIBC_WASI=0 \
  -DWAMR_BUILD_SIMD=0 -DWAMR_BUILD_FAST_INTERP=0 -DWAMR_BUILD_EXCE_HANDLING=1
cmake --build runtime -j4
g++ -std=c++17 -O1 -DHAVE_WASM -DHAVE_WASM_RUNTIME_SET_INSTRUCTION_COUNT_LIMIT \
  -DHB_DEBUG_WASM=1 -Iwamr/core/iwasm/include -c hb/src/harfbuzz.cc -o hb.o
