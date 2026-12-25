#!/usr/bin/env bash
# Run from a non-interactive Linux builder. No suite files or globals patched.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p test-results dist/locale dist/lib
out=$PWD/test-results
bash lua/build.sh --test 2>&1 | tee "$out/lua-build.log"
export LOCPATH=$PWD/dist/locale
localedef --no-archive -i pt_BR -f UTF-8 "$LOCPATH/pt_BR"
localedef --no-archive -i pt_BR -f ISO-8859-1 "$LOCPATH/pt_BR.iso88591"
# Lua opens the unversioned readline library. Accommodate runtime-only images.
rl=$(gcc -print-file-name=libreadline.so.8)
if [[ -f $rl ]]; then ln -sfn "$rl" dist/lib/libreadline.so; fi
export LD_LIBRARY_PATH=$PWD/dist/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
unset LUA_INIT LUA_INIT_5_5 LUA_PATH LUA_PATH_5_5 LUA_CPATH LUA_CPATH_5_5 LUA_READLINELIB
for mode in complete internal internal-c99; do
  dir=$PWD/dist/$mode
  "$dir/src/lua" lua/compile.lua web/lua/components.lua "$dir/handler.so" > "$out/$mode.json"
  cmp web/lua/program.json "$out/$mode.json"
  "$dir/src/lua" tests/components.lua "$dir/handler.so" | tee "$out/$mode-component.log"
  "$dir/src/lua" tests/dependencies.lua "$dir/handler.so" | tee "$out/$mode-dependencies.log"
  (
    cd "$dir/suite"
    # files.lua requires a non-seekable stdin and launches a bare 'lua' subprocess.
    export PATH=$dir/src:$PATH
    test "$(command -v lua)" = "$dir/src/lua"
    ../src/lua -e 'assert(os.setlocale("pt_BR")); print(_VERSION, "testC", type(T and T.testC), "pt_BR", os.setlocale())'
    : | ../src/lua all.lua
  ) 2>&1 | tee "$out/$mode.log"
  # heavy.lua is not invoked by all.lua. Limit just this standalone OOM probe.
  (cd "$dir/suite"; ulimit -v 262144; ../src/lua heavy.lua) 2>&1 | tee "$out/$mode-heavy.log"
done
python3 tests/audit.py
