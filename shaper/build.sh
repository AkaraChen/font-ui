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
  local mode=$1 dir=$out/$1 src=dist/$1/src memory=16777216
  local files=() extra=()
  if [[ $jobs ]]; then
    dir=$out/$variant/$mode
    memory=31457280
    if [[ $variant == wide ]]; then
      memory=125829120
      if [[ $mode != complete ]]; then memory=260046848; fi
    fi
    extra+=(-DFONTUI_JOBS -DLUA_USE_JUMPTABLE=0)
    files+=(shaper/jobs.c shaper/radix.c shaper/provenance.c -Wl,--wrap=signal,--wrap=setlocale,--wrap=strcoll,--wrap=snprintf)
  fi
  mkdir -p "$dir"
  python3 shaper/observe.py "$src" "$dir" $jobs
  for f in "$src"/*.c; do
    case ${f##*/} in
      lua.c|luac.c) continue;;
      ltests.c) if [[ $jobs ]]; then continue; fi;;
      lstrlib.c|lauxlib.c|lgc.c|llex.c|ltablib.c) if [[ $jobs ]]; then f="$dir/${f##*/}"; fi;;
      lvm.c|lbaselib.c) f="$dir/${f##*/}";;
    esac
    files+=("$f")
  done
  if [[ $mode != complete ]]; then extra+=(-DFONTUI_INTERNAL); fi
  if [[ $mode == internal-c99 ]]; then extra+=(-DFONTUI_C99); fi
  local libs=dist/$mode/suite/libs
  local flags=(-Oz -DFONTUI_MEMORY="$memory" -Ishaper -I"$src" -DLUA_USER_H='"fixture.h"' "${extra[@]}")
  if [[ $jobs && $mode != complete ]]; then
    # Only the test library needs POSIX file flags. Leave the Lua core's
    # non-POSIX C library configuration unchanged.
    emcc "${flags[@]}" -sWASM_LEGACY_EXCEPTIONS -sSUPPORT_LONGJMP=wasm -DLUA_USE_POSIX -Dfileno=pipe_fileno -Dfcntl=pipe_fcntl \
      -c "$src/ltests.c" -o "$dir/testlib.o"
    files+=("$dir/testlib.o")
  fi
  emcc "${flags[@]}" -Dluaopen_lib2=luaopen_version2 -c "$libs/lib22.c" -o "$dir/version2.o"
  emcc "${flags[@]}" -DLUA_USE_DLOPEN -DLUA_READLINELIB='"stdio-readline"' \
    -Wl,--wrap=dlopen,--wrap=dlclose,--wrap=dlsym,--wrap=dlerror \
    -Wl,--wrap=fopen,--wrap=freopen,--wrap=tmpnam,--wrap=tmpfile,--wrap=remove,--wrap=rename \
    -Wl,--wrap=system,--wrap=getenv,--wrap=exit \
    -I"$out/hb/src" "${files[@]}" shaper/{shape,virtual,command,cli,modules,heap}.c \
    "$libs"/lib{1,11,2,21}.c "$dir/version2.o" \
    -sWASM_LEGACY_EXCEPTIONS -sSUPPORT_LONGJMP=wasm -sERROR_ON_UNDEFINED_SYMBOLS=0 \
    -sFILESYSTEM=0 -sSTACK_SIZE=524288 -sINITIAL_MEMORY="$memory" -sABORTING_MALLOC=0 \
    --no-entry -o "$dir/main.wasm"
  wasm-dis "$dir/main.wasm" -o "$dir/main.wat"
  python3 shaper/adapt.py "$dir/main.wat" "$dir/linked.wat" > "$dir/adapter.log"
  wasm-as --all-features --disable-compact-imports "$dir/linked.wat" -o "$dir/linked.wasm"
  if [[ $jobs ]]; then
    wasm-opt "$dir/linked.wasm" --enable-exception-handling --enable-sign-ext \
      --enable-bulk-memory --enable-nontrapping-float-to-int --asyncify \
      --pass-arg=asyncify-imports@env.pause_child -Oz -o "$dir/fiber.wasm"
    wasm-dis "$dir/fiber.wasm" -o "$dir/fiber.wat"
    python3 shaper/fiber.py "$dir/fiber.wat" "$dir/jobs.wat"
    wasm-as --all-features --disable-compact-imports "$dir/jobs.wat" -o "$dir/linked.wasm"
  fi
  wasm-dis "$dir/linked.wasm" -o "$dir/final.wat"
  if grep -Eq '\(memory\.(size|grow)' "$dir/final.wat"; then
    echo "expected fixed, private libc heap extent" >&2
    exit 1
  fi
  grep -E '^ \((import|export)' "$dir/final.wat" > "$dir/imports.log"
  python3 shaper/pack.py "$dir/linked.wasm" "$dir/experiment.ttf" "$dir/without.ttf"
  sha256sum "$dir"/{experiment.ttf,without.ttf,linked.wasm}
}
jobs=
case ${1:-} in
  --jobs) jobs=--jobs; variant=jobs;;
  --wide) jobs=--jobs; variant=wide;;
  --internal-c99)
    jobs=--jobs
    variant=wide
    [[ -f $out/wide/files.bin ]] || { echo "run --wide first" >&2; exit 64; }
    build internal-c99
    exit 0;;
  "") ;;
  *) exit 64;;
esac
build complete
build internal
if [[ $jobs ]]; then
  mkdir -p "$out/locale"
  localedef --no-archive -i pt_BR -f ISO-8859-1 "$out/locale/pt_BR.iso88591"
  gcc -O2 shaper/locale-data.c -o "$out/locale-data"
  LOCPATH="$PWD/$out/locale" "$out/locale-data" > "$out/pt.bin"
fi
if [[ $jobs ]]; then out=$out/$variant; fi
python3 shaper/files.py "$out" > "$out/files.log"
