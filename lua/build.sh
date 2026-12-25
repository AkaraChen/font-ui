#!/usr/bin/env bash
# Build the actual component compiler runtime. Linux, GCC and GNU Make.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
cd dist
fetch() {
  local name=${1##*/}
  if [[ ! -f $name ]]; then
    curl -fsSL "https://www.lua.org/$1" -o "$name.tmp"
    mv "$name.tmp" "$name"
  fi
  echo "$2  $name" | sha256sum --check
}
fetch ftp/lua-5.5.1.tar.gz 1c4b4068d67061f2a2231ad2b5422e77acea1487ea9890f6320af614f4373dce
if [[ ${1:-} == --test ]]; then
  fetch tests/lua-5.5.1-tests.tar.gz da07b543872dc0bb2ff12aabd0c248578d78df3eb6b67efdc537a46d455c7f31
fi

build() {
  local mode=$1 dir=$PWD/$1
  rm -rf "$dir"
  mkdir -p "$dir"
  tar xf lua-5.5.1.tar.gz --strip-components=1 -C "$dir"
  local flags=()
  if [[ ${2:-} == --test ]]; then
    mkdir -p "$dir/suite"
    tar xf lua-5.5.1-tests.tar.gz --strip-components=1 -C "$dir/suite"
    if [[ $mode != complete ]]; then
      cp "$dir"/suite/ltests/ltests.{c,h} "$dir/src/"
      flags=('MYCFLAGS=-DLUA_USER_H=\"ltests.h\"' MYOBJS=ltests.o)
      if [[ $mode == internal-c99 ]]; then
        cp ../lua/ltests-c99.h "$dir/src/"
        flags=('MYCFLAGS=-DLUA_USER_H=\"ltests-c99.h\"' MYOBJS=ltests.o)
      fi
    fi
    make -C "$dir/suite/libs" LUA_DIR="$dir/src" all
  fi
  make -C "$dir/src" -j4 linux "${flags[@]}"
  gcc -O2 -Wall -fPIC -shared -I"$dir/src" ../lua/handler.c ../lua/render.c -o "$dir/handler.so"
  "$dir/src/lua" -v
  sha256sum "$dir/src/lua"
}

build complete "${1:-}"
if [[ ${1:-} == --test ]]; then
  build internal --test
  build internal-c99 --test
fi
