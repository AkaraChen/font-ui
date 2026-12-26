#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 font/standard/build.py
cp standard/{index.html,*.mjs,app.lua} web/fonts/OFL.txt dist/standard/
