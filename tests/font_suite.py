"""Feed a file verbatim to the component font, with no host Lua or parser."""

import argparse
import hashlib
import json
import time
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb

EXIT = {"completed": 0, "assertion failed": 1, "incomplete": 2}


def sfnt(data):
    if data[:4] != b"wOF2":
        return data
    from fontTools.ttLib import TTFont

    font = TTFont(BytesIO(data), recalcTimestamp=False)
    font.flavor = None
    buf = BytesIO()
    font.save(buf)
    return buf.getvalue()


def shape(path, face, output, entropy=None, clocks=None):
    program = path.read_bytes()
    data = face.read_bytes()
    font = hb.Font(hb.Face(sfnt(data)))
    b = hb.Buffer()
    b.add_utf8(program)
    b.guess_segment_properties()
    start = time.perf_counter()
    features = {}
    if entropy:
        first, second = entropy
        assert all(0 <= word < 2**32 for word in entropy)
        features["cv01"] = [
            (i, i + 1, 1 + ((first >> (2 * i)) & 3) + (((second >> (2 * i)) & 3) << 2))
            for i in range(16)
        ]
    if clocks is not None:
        assert all(0 <= word < 2**32 for word in clocks)
        features["cv02"] = [
            (i, i + 1, 1 + ((clocks[i // 8] >> (4 * (i % 8))) & 15)) for i in range(16)
        ]
    hb.shape(font, b, features)
    elapsed = (time.perf_counter() - start) * 1000
    glyphs = [
        [info.cluster, font.glyph_to_string(info.codepoint), pos.x_advance]
        for info, pos in zip(b.glyph_infos, b.glyph_positions)
    ]
    markers = [name for _, name, _ in glyphs]
    stdout = ""
    chunk = ""
    for name in markers:
        if name in ("assertionFailed", "unsupported"):
            break
        if name.startswith("execOut"):
            chunk += chr(int(name[7:]))
        if name == "execPrint":
            stdout += chunk + "\n"
            chunk = ""
    state = [int(g[7:]) for g in markers if g.startswith("execBit")]
    words = (
        [sum(((v >> k) & 1) << i for i, v in enumerate(state)) for k in range(6)]
        if len(state) == 64
        else []
    )
    cursor = next(
        (pos for pos, name, _ in glyphs if name in ("unsupported", "assertionFailed")), None
    )
    result = "incomplete"
    if markers[:6] == [f"u{ord(c):04X}" for c in "ASSERT"] and "assertionFailed" in markers:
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
        "exit": EXIT[result],
        "stdout": stdout,
        "entropy": entropy,
        "clocks": clocks,
        "state_and_seeds": words,
        "assertions_passed": markers.count("execAssert") + markers.count("execArmAssert"),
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
    p.add_argument("--entropy", type=int, nargs=2)
    p.add_argument("--clocks", type=int, nargs=2, metavar=("CPU_SECONDS", "EPOCH_SECONDS"))
    args = p.parse_args()
    result = shape(args.source, args.font, args.out, args.entropy, args.clocks)
    raise SystemExit(EXIT[result])
