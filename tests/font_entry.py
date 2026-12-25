"""Run the pinned file in both shipped font containers. No native execution."""

import hashlib
import json
from pathlib import Path

from font_suite import EXIT, shape

SOURCE = Path("dist/complete/suite/all.lua")
EXPECTED = "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309"
OUT = Path("test-results/suite")
ENTROPY = (3212510771, 4294967295)
CLOCKS = (0, 1798214400)

# Static audit inventory only. None of these names are sent to the font.
FILES = [
    "main",
    "gc",
    "db",
    "calls",
    "strings",
    "literals",
    "tpack",
    "attrib",
    "gengc",
    "locals",
    "constructs",
    "code",
    "big",
    "cstack",
    "nextvar",
    "pm",
    "utf8",
    "api",
    "memerr",
    "events",
    "vararg",
    "closure",
    "coroutine",
    "goto",
    "errors",
    "math",
    "sort",
    "bitwise",
    "verybig",
    "files",
]


def main():
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != EXPECTED:
        raise SystemExit("all.lua differs from the original 5.5.1 suite")
    records = []
    for ext, filename in [("ttf", "all.json"), ("woff2", "all-woff2.json")]:
        out = OUT / filename
        shape(SOURCE, Path("web/fonts/LuaUI." + ext), out, ENTROPY, CLOCKS)
        records.append(json.loads(out.read_text()))
    a, b = records
    for field in ("input_sha256", "glyphs", "stdout", "assertions_passed", "status"):
        if a[field] != b[field]:
            raise SystemExit(f"font containers differ in {field}")
    print("TTF and WOFF2 agree on", len(a["glyphs"]), "glyphs")
    # The first file invocation in this pinned version is line 158.
    # Never infer coverage from the number of source bytes or the fact
    # that the entire buffer was shaped.
    early = a.get("line", 158) < 158
    audit = {
        "entry": a["status"],
        "exit": a["exit"],
        "assertions_passed": a["assertions_passed"],
        "not_executed": [f"{s}.lua" for s in FILES] if early else [],
        "unverified": [] if early else [f"{s}.lua" for s in FILES],
        "C_libraries": "not executed",
        "internal_testC": "not implemented",
        "standalone_heavy": "not executed",
    }
    (OUT / "inventory.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(json.dumps(audit))
    # Even reaching the end of the chunk cannot certify the child files
    # without a file loader and per-file evidence.
    if a["status"] == "completed" and audit["unverified"]:
        print("Entry ended with unverified child files")
        return EXIT["incomplete"]
    return EXIT[a["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
