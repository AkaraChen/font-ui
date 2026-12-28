#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ ${SKIP_FONT:-} != 1 ]]; then bash standard/dashboard/shared-font.sh; fi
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
    name = paths.pop(0)[:-1] if paths[0].endswith(':') else "+".join(paths)
    body = b'\n'.join((src / (p + '.lua')).read_bytes() for p in paths)
    assert b'\x1e' not in body and b'\x1f' not in body
    parts.append(name.encode() + b'\x1f' + body)
Path('dist/standard-dashboard/app.txt').write_bytes(b'\x1e'.join(parts))

# Independent, directly callable Lua continuations, including for pasted
# programs that do not supply a scheduler. Never splice arguments into Lua.
library = [p.stem.encode() + b'\x1f' + p.read_bytes() for p in sorted((src/'schedule').glob('*.lua'))]
Path('dist/standard-dashboard/schedule.txt').write_bytes(b'\x1e'.join(library))

# One content version covers the complete module graph, Lua and font.
# A revalidated document cannot silently import an older transitive module.
import base64, hashlib, re
site = Path("dist/standard-dashboard")
files = sorted(p for p in site.iterdir() if p.suffix in {".html",".mjs",".ttf",".txt",".lua"})
version = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()[:16]
for path in files:
    if path.suffix in {".html", ".mjs"}:
        path.write_text(re.sub(r"(\./[\w.-]+\.(?:mjs|lua|txt|ttf))", r"\1?v=" + version, path.read_text()))
index = site / "index.html"
page = index.read_text()
boot = page.split("<script>")[1].split("</script>")[0]
digest = base64.b64encode(hashlib.sha256(boot.encode()).digest()).decode()
index.write_text(page.replace("BOOT_HASH", digest))
PY
