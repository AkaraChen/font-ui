#!/usr/bin/env bash
# Run shaper/runtime.sh, shaper/stack.sh 8192 and shaper/build.sh --wide first.
set -euo pipefail
cd "$(dirname "$0")/../../dist/shaper"
src=../../shaper/browser
out=../browser
rm -f "$out"/{viewer,typeset,style}.css
mkdir -p engine/src "$out"/licenses
# Same source and memory/stack settings as the native comparison. Select
# WAMR's portable 32-bit C path and use Emscripten's own WASI declarations.
cp -R wamr/{core,build-scripts,CMakeLists.txt} engine/src/
cp "$src/dispatch.h" engine/src/core/iwasm/common/
python3 "$src/port.py" engine/src
emcmake cmake -S engine/src -B engine/build -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS="-DBLOCK_ADDR_CACHE_SIZE=16384 -D_PLATFORM_WASI_TYPES_H -include wasi/api.h -DWASM_DISABLE_WRITE_GS_BASE=1" \
  -DWAMR_BUILD_PLATFORM=linux -DWAMR_BUILD_TARGET=X86_32 -DWAMR_DISABLE_HW_BOUND_CHECK=1 \
  -DWAMR_BUILD_INVOKE_NATIVE_GENERAL=1 -DWAMR_BUILD_AOT=0 -DWAMR_BUILD_INSTRUCTION_METERING=1 \
  -DWAMR_BUILD_LIBC_BUILTIN=0 -DWAMR_BUILD_LIBC_WASI=0 -DWAMR_BUILD_SIMD=0 \
  -DWAMR_BUILD_FAST_INTERP=0 -DWAMR_BUILD_EXCE_HANDLING=1
cmake --build engine/build -j4
em++ -std=c++17 -O2 -DHAVE_WASM -DHAVE_WASM_RUNTIME_SET_INSTRUCTION_COUNT_LIMIT \
  -DHB_WASM_MAX_MEMORY_MIN=268435456u -Iwamr/core/iwasm/include -Ihb/src \
  -c deep-hb.cc -o engine/hb.o
em++ -std=c++17 -O2 -Ihb/src "$src/display.cc" engine/hb.o engine/build/libiwasm.a \
  -Iwamr/core/iwasm/include "$src"/meter.cc "$src"/native.cc \
  -Wl,--wrap=wasm_runtime_load,--wrap=wasm_runtime_call_wasm_a \
  -sMODULARIZE -sEXPORT_ES6 -sENVIRONMENT=worker -sFILESYSTEM=0 \
  -sALLOW_MEMORY_GROWTH -sINITIAL_MEMORY=201326592 -sMAXIMUM_MEMORY=402653184 \
  -sSTACK_SIZE=16777216 -sEXPORTED_FUNCTIONS=_malloc,_free \
  -sEXPORTED_RUNTIME_METHODS=HEAPU8,UTF8ToString -o "$out/engine.mjs"
cp "$src"/site/* ../../shaper/double.lua wide/complete/experiment.ttf "$out/"
cmp wide/complete/experiment.ttf "$out/experiment.ttf"
sha256sum "$out/experiment.ttf"
em=$(dirname "$(command -v emcc)")
cp ../../web/fonts/OFL.txt ../../web/lua/LICENSE.txt "$out/licenses/"
cp hb/COPYING "$out/licenses/harfbuzz.txt"
cp wamr/LICENSE "$out/licenses/wamr.txt"
cp "$em/LICENSE" "$out/licenses/emscripten.txt"
cp "$em/system/lib/libc/musl/COPYRIGHT" "$out/licenses/musl.txt"
cp "$em/system/lib/compiler-rt/LICENSE.TXT" "$out/licenses/compiler-rt.txt"
