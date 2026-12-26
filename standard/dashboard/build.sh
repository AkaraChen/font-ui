#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${SKIP_FONT:-} != 1 ]]; then bash standard/build.sh; fi
out=dist/standard-dashboard
mkdir -p "$out"
rm -f "$out"/{layout,worker}.mjs
cp dist/standard/{OFL.txt,Standard.ttf} standard/decode.mjs standard/dashboard/{index.html,loading.lua,*.mjs} "$out"
# One plain Lua source buffer per record. Prefixes are shared verbatim.
# US separates a transport name from the payload, RS separates records.
python3 - <<'PY'
from pathlib import Path
src = Path('standard/dashboard/lua')
parts = []
for line in (src / 'modules.txt').read_text().splitlines():
    paths = line.split()
    if not paths or line.startswith('#'):
        continue
    body = b'\n'.join((src / (p + '.lua')).read_bytes() for p in paths)
    assert b'\x1e' not in body and b'\x1f' not in body
    parts.append("+".join(paths).encode() + b'\x1f' + body)
Path('dist/standard-dashboard/app.txt').write_bytes(b'\x1e'.join(parts))
PY
