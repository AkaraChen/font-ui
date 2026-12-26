"""Reproduce the source length/lookup budget experiments.

Only build-time lookup counts differ between configurations. The other
axis adds inert transport code points. Never infer success from a larger
allocation cursor, and never count these probes as official tests.
"""

import argparse
import json
import time
from pathlib import Path

import uharfbuzz as hb
from standard_chunks import excerpt

from standard import ALL, ROOT, dump, sha, shape, wire


def measure(font, output):
    script = Path("shaper/browser/site/dashboard.lua").read_bytes()
    record = {
        "harfbuzz": hb.version_string(),
        "font_sha256": sha(font),
        "trials": [],
    }
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, src, pads in [
        ("strings:404-409", excerpt("strings", 404, 409), [0, 8192, 16384, 32768, 65536]),
        ("strings:404", excerpt("strings", 404, 404), [0, 65536]),
        ("nextvar", ALL.with_name("nextvar.lua").read_bytes(), [0, 16384]),
        ("utf8", ALL.with_name("utf8.lua").read_bytes(), [0, 262144]),
        ("dashboard-data", b"".join(script.splitlines(keepends=True)[:50]), [0, 8192]),
        ("dashboard", script, [0, 8192, 16384, 32768]),
    ]:
        for n in pads:
            data = wire(src, "" if name == "dashboard" else None, n) if n else src
            start = time.monotonic()
            try:
                trial = shape(data, font=font, lua_bytes=len(src))
            except MemoryError:
                trial = {"status": "budget-or-memory", "input_sha256": sha(data)}
            else:
                glyphs = [
                    x
                    for _, x, _ in trial.pop("glyphs")
                    if not x.startswith(
                        (
                            "char",
                            "src.",
                            "cell",
                            "heap.",
                            "env.",
                            "retired",
                            "out",
                            "close",
                            "threadNumber",
                        )
                    )
                ]
                trial["stack"] = glyphs[:36]
                trial["allocations"] = [x for x in glyphs if x.startswith("free")]
                trial.pop("output")
            trial.update(
                source_sha256=sha(src),
                source_bytes=len(src),
                fuel=n,
                name=name,
                seconds=round(time.monotonic() - start, 3),
            )
            record["trials"].append(trial)
            dump(output, record)
            print(name, n, trial["status"], trial.get("allocations"), flush=True)
    print(json.dumps({k: v for k, v in record.items() if k != "trials"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--font", type=Path, default=Path("dist/standard/Standard.ttf"))
    parser.add_argument("--output", default="limits.json")
    args = parser.parse_args()
    measure(args.font.read_bytes(), args.output)
