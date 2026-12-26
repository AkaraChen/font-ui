"""A read-only fixture with verbatim test sources, excluding the entry."""

import hashlib
import struct
import sys
import tarfile
from pathlib import Path

archive = Path("dist/lua-5.5.1-tests.tar.gz")
digest = "da07b543872dc0bb2ff12aabd0c248578d78df3eb6b67efdc537a46d455c7f31"
if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
    raise SystemExit("test archive checksum mismatch")
output = Path(sys.argv[1] if len(sys.argv) > 1 else "dist/shaper")
with tarfile.open(archive) as src, (output / "files.bin").open("wb") as out:
    for member in src:
        if not member.isfile():
            continue
        name = member.name.split("/", 1)[1]
        if name == "all.lua" or not name.endswith(".lua"):
            continue
        path = name.encode()
        data = src.extractfile(member).read()
        print(hashlib.sha256(data).hexdigest(), len(data), name)
        out.write(struct.pack("<II", len(path), len(data)) + path + data)
    if output.name in ("jobs", "wide"):
        path = b"locale/pt_BR.iso88591"
        data = Path("dist/shaper/pt.bin").read_bytes()
        assert len(data) == 1 + 256 * 35
        print(hashlib.sha256(data).hexdigest(), len(data), path.decode())
        out.write(struct.pack("<II", len(path), len(data)) + path + data)
