"""Feed a file verbatim to the component font, with no host Lua or parser."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import uharfbuzz as hb


def shape(path, face, output):
    program = path.read_bytes()
    data = face.read_bytes()
    font = hb.Font(hb.Face(data))
    b = hb.Buffer()
    b.add_utf8(program)
    b.guess_segment_properties()
    start = time.perf_counter()
    hb.shape(font, b)
    elapsed = (time.perf_counter() - start) * 1000
    glyphs = [
        [info.cluster, font.glyph_to_string(info.codepoint), pos.x_advance]
        for info, pos in zip(b.glyph_infos, b.glyph_positions)
    ]
    markers = [name for _, name, _ in glyphs]
    stdout = ""
    chunk = ""
    for name in markers:
        if name.startswith("execOut"):
            chunk += chr(int(name[7:]))
        if name == "execPrint":
            stdout += chunk + "\n"
            chunk = ""
    cursor = next(
        (pos for pos, name, _ in glyphs if name in ("unsupported", "assertionFailed")), None
    )
    result = "incomplete"
    if "assertionFailed" in markers:
        result = "assertion failed"
    elif markers and markers[0] == "complete" and markers[-1] == "execDone":
        result = "completed"
    summary = {
        "harfbuzz": hb.version_string(),
        "bytes": len(program),
        "input_sha256": hashlib.sha256(program).hexdigest(),
        "font_sha256": hashlib.sha256(data).hexdigest(),
        "ms": round(elapsed, 3),
        "status": result,
        "stdout": stdout,
        "assertions_passed": markers.count("execAssert"),
        "missing": markers.count(".notdef"),
        "stop_byte": cursor,
    }
    if cursor is not None:
        summary["line"] = program.count(b"\n", 0, cursor) + 1
        summary["context"] = program[cursor : cursor + 60].decode("utf-8", "replace")
    print(path, json.dumps(summary))
    output.parent.mkdir(exist_ok=True, parents=True)
    output.write_text(json.dumps({**summary, "glyphs": glyphs}))
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("--font", type=Path, default=Path("web/fonts/LuaUI.ttf"))
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    result = shape(args.source, args.font, args.out)
    raise SystemExit({"completed": 0, "assertion failed": 1, "incomplete": 2}[result])
