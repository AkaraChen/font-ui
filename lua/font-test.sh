#!/usr/bin/env bash
# The mandatory all.lua run keeps its own exit code.
set -euo pipefail
cd "$(dirname "$0")/.."
bash lua/font-regressions.sh
python3 tests/font_entry.py
