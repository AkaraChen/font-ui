#!/usr/bin/env bash
# Diagnostic builds. The deep test build also permits up to 128 MiB of linear memory.
set -euo pipefail
cd "$(dirname "$0")/../dist/shaper"
stack=${1:-512}
extra=()
case $stack in
  512) name=large;;
  8192) name=deep; extra+=(-DHB_WASM_MAX_MEMORY_MIN=134217728u);;
  *) echo 'expected 512 or 8192 KiB' >&2; exit 64;;
esac
grep -Fx '  constexpr uint32_t stack_size = 32 * 1024;' hb/src/hb-wasm-shape.cc
sed "s/stack_size = 32 \\* 1024;/stack_size = $stack * 1024;/" hb/src/hb-wasm-shape.cc > "$name-stack.cc"
sed "s/\"hb-wasm-shape.cc\"/\"$name-stack.cc\"/" hb/src/harfbuzz.cc > "$name-hb.cc"
g++ -std=c++17 -O1 "${extra[@]}" -DHAVE_WASM -DHAVE_WASM_RUNTIME_SET_INSTRUCTION_COUNT_LIMIT \
  -DHB_DEBUG_WASM=1 -Iwamr/core/iwasm/include -Ihb/src -c "$name-hb.cc" -o "$name-hb.o"
g++ -std=c++17 -O1 -Ihb/src ../../shaper/host.cc "$name-hb.o" runtime/libiwasm.a \
  -lm -pthread -ldl -o "shape-$name"
