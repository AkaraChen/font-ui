#!/usr/bin/env bash
# Build a second metered WAMR with a larger control-flow address cache.
# Run stack.sh first. No change to instruction budget or interpreter.
set -euo pipefail
cd "$(dirname "$0")/../dist/shaper"
size=${1:-16384}
case $size in 4096|16384) ;; *) echo 'expected 4096 or 16384' >&2; exit 64;; esac
dir=runtime-$size
hb=large
suffix=$size
if [[ ${2:-} == 8192 ]]; then hb=deep; suffix=deep-$size; fi
cmake -S wamr -B "$dir" -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="-DBLOCK_ADDR_CACHE_SIZE=$size" \
  -DWAMR_BUILD_AOT=0 -DWAMR_BUILD_INSTRUCTION_METERING=1 \
  -DWAMR_BUILD_LIBC_BUILTIN=0 -DWAMR_BUILD_LIBC_WASI=0 \
  -DWAMR_BUILD_SIMD=0 -DWAMR_BUILD_FAST_INTERP=0 -DWAMR_BUILD_EXCE_HANDLING=1
cmake --build "$dir" -j4
g++ -std=c++17 -O1 -Ihb/src ../../shaper/host.cc "$hb-hb.o" "$dir/libiwasm.a" \
  -lm -pthread -ldl -o "shape-$suffix"
