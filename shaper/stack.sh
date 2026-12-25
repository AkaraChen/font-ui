#!/usr/bin/env bash
# Second diagnostic build, only the Wasm operand stack size differs.
set -euo pipefail
cd "$(dirname "$0")/../dist/shaper"
grep -Fx '  constexpr uint32_t stack_size = 32 * 1024;' hb/src/hb-wasm-shape.cc
sed 's/stack_size = 32 \* 1024;/stack_size = 512 * 1024;/' hb/src/hb-wasm-shape.cc > large-stack.cc
sed 's/"hb-wasm-shape.cc"/"large-stack.cc"/' hb/src/harfbuzz.cc > large-hb.cc
g++ -std=c++17 -O1 -DHAVE_WASM -DHAVE_WASM_RUNTIME_SET_INSTRUCTION_COUNT_LIMIT \
  -DHB_DEBUG_WASM=1 -Iwamr/core/iwasm/include -Ihb/src -c large-hb.cc -o large-hb.o
g++ -std=c++17 -O1 -Ihb/src ../../shaper/host.cc large-hb.o runtime/libiwasm.a \
  -lm -pthread -ldl -o shape-large
