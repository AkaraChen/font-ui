#!/usr/bin/env bash
# Temporary integration with the language line. Export only font sources
# from an immutable commit. Never read or change another checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
language=eaa51f9b216e47265cbc2bcb72cabe20bf1489c6
if ! git cat-file -e "$language^{commit}" 2>/dev/null; then
  git fetch --no-tags --depth=1 origin "$language"
fi
tree=$(mktemp -d)
trap 'rm -rf "$tree"' EXIT
git archive "$language" font/standard | tar -xf - -C "$tree"
ln -s "$PWD/shaper" "$tree/shaper"
# The two lines share these primitives. A changed language-side version
# needs reconciliation instead of silent replacement.
while read -r blob path; do
  test "$(git hash-object "$tree/$path")" = "$blob" || { echo "Reconcile $path first" >&2; exit 1; }
  cp "$path" "$tree/$path"
done <<'BASE'
729aac2b1e7678e1212e65c9887a0e33819de077 font/standard/compositor.py
c20c5e7b3b8782a1f98d88f7093d3410929ff862 font/standard/layout.py
9195d3b054fb8dc016287e02d134617257d0fe2a font/standard/native.py
6f4f310ae4a27b2bf8a9923a9fd14a121e031d17 font/standard/typeset.py
BASE
python3 "$tree/font/standard/build.py"
cp standard/{index.html,*.mjs,app.lua} web/fonts/OFL.txt dist/standard/
