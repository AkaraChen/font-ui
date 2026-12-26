"""Black-box standard OpenType controls. No imports from the font builder.
With --input, shape a user-supplied chunk verbatim. Without it run the matrix.
"""

import argparse
import hashlib
import json
import time
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path("test-results/standard")
FONT = Path("dist/standard/Standard.ttf").read_bytes()
ALL = Path("dist/complete/suite/all.lua")
HASH = "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shape(data, features=None, font=FONT):
    face = hb.Font(hb.Face(font))
    b = hb.Buffer()
    b.add_utf8(data)
    b.guess_segment_properties()
    t = time.perf_counter()
    hb.shape(face, b, features or {}, shapers=["ot"])
    ms = round(1000 * (time.perf_counter() - t), 3)
    glyphs = [
        [g.cluster, face.glyph_to_string(g.codepoint), p.x_advance]
        for g, p in zip(b.glyph_infos, b.glyph_positions)
    ]
    names = [row[1] for row in glyphs]
    result = {
        "input_sha256": sha(data),
        "font_sha256": sha(font),
        "ms": ms,
        "complete": names[:1] == ["complete"] and "halt" in names,
        "output": [int(g[3:]) for g in names if g.startswith("out")],
        "glyphs": glyphs,
    }
    if "cursor" in names:
        # A cursor's own cluster belongs to the preceding substitution.
        # The next *source token* still has the original byte offset.
        token = next(
            (
                i
                for i in range(names.index("cursor") + 1, len(names))
                if names[i].startswith("src.")
            ),
            None,
        )
        if token is not None:
            pos = glyphs[token][0]
            result["next"] = [names[token], pos, 1 + data[:pos].count(b"\n")]
    return result


def dump(name, record):
    (ROOT / name).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def wire(src, events, pad=0):
    return src + ("\u0100" + events + "\u01b0" * pad).encode()


def matrix():
    tt = TTFont(BytesIO(FONT))
    tables = sorted(tt.reader.keys())
    assert set(tables) == {
        "COLR",
        "CPAL",
        "GDEF",
        "GPOS",
        "GSUB",
        "OS/2",
        "cmap",
        "glyf",
        "head",
        "hhea",
        "hmtx",
        "loca",
        "maxp",
        "name",
        "post",
    }
    assert b"\0asm" not in FONT
    app = Path("standard/app.lua").read_bytes()
    text = app.decode()
    assert sha(app) == "fcc532c4546b1bd6ba4733b351e3a5ec396dcb5af6d9c05eb85832b400f8e70a"
    raw = wire(app, "ABA")
    default = shape(raw)
    assert default["complete"]
    dump("ABA.json", default)
    controls = {"calt-off": shape(raw, {"calt": False})}
    for table in ["GSUB", "GDEF"]:
        stripped = TTFont(BytesIO(FONT), recalcTimestamp=False)
        del stripped[table]
        f = BytesIO()
        stripped.save(f)
        controls["no-" + table] = shape(raw, font=f.getvalue())
        if table == "GSUB":
            (ROOT / "no-GSUB.ttf").write_bytes(f.getvalue())
    for name, value in controls.items():
        assert not value["complete"] and not value["output"]
        dump(name + ".json", value)

    # Byte-for-byte order of the layout marks, including separate labels,
    # visible text, spacing, dimensions and keys. No Lua evaluation.
    def row(key, name, count):
        return [
            1,
            1,
            0,
            10,
            ord(key),
            11,
            *f"{name} {count}".encode(),
            12,
            6,
            16,
            8,
            10,
            9,
            1,
            3,
            1,
            20,
            15,
            *name.encode(),
            12,
            4,
            0,
            3,
            2,
            38,
            30,
            *str(count).encode(),
            12,
            5,
        ]

    cases = []

    def case(name, source, events, expected=None):
        value = shape(wire(source.encode(), events, 8192))
        if expected is not None:
            assert value["complete"] and value["output"] == expected, (
                name,
                value["next"],
                value["output"],
            )
        else:
            assert not value["complete"], name
        cases.append(
            {
                "name": name,
                "source": source,
                "events": events,
                "expected": expected,
                "shape_ms": value["ms"],
                "next_token": value.get("next"),
            }
        )

    def pair(name, source, left, right, events="ABA", swap=False):
        rows = [row(*left), row(*right)]
        if swap:
            rows.reverse()
        case(name, source, events, [1, 2, 1, 6, 20, 7, 12, *rows[0], *rows[1], 5, 0])

    a = ("A", "Stars", 2)
    b = ("B", "Votes", 5)
    pair("original", text, a, b)
    assert cases[-1]["expected"] == default["output"]
    pair(
        "rename",
        text.replace("Counter", "MakeScore")
        .replace("name", "caption")
        .replace("step", "stride_1")
        .replace("Stars", "Points")
        .replace("Votes", "Books"),
        ("A", "Points", 2),
        ("B", "Books", 5),
    )
    pair(
        "stride",
        text.replace('"Stars", 1', '"Stars", 7').replace('"Votes", 5', '"Votes", 12'),
        ("A", "Stars", 14),
        ("B", "Votes", 12),
    )
    pair("swap", text.replace("a(), b()", "b(), a()"), a, b, swap=True)
    pair("same", text.replace("Votes", "Stars"), a, ("B", "Stars", 5))
    pair("callback", text.replace("n + step", "n * 2 + step"), ("A", "Stars", 3), b)
    pair(
        "parallel",
        text.replace(
            'a = Counter("A", "Stars", 1)\nlocal b = ', 'a, b = Counter("A", "Stars", 1), '
        )
        .replace("local function Counter", "local Counter = function")
        .replace('"', "'"),
        a,
        b,
    )
    pair(
        "equivalent",
        ("-- comment\n" + text)
        .replace("return Row {", "return Row({")
        .replace("    }", "    })")
        .replace("n + step", "(step + n)")
        .replace("local n = 0", "local n=0;"),
        a,
        b,
    )
    pair(
        "keys",
        text.replace('"A"', '"7"').replace('"B"', '"q"'),
        ("7", "Stars", 2),
        ("q", "Votes", 5),
        "77q",
    )
    pair("long", text.replace("Stars", "Constellations"), ("A", "Constellations", 2), b)
    pair(
        "local",
        text.replace("n = n + step", "local d = step + 1; n = n + d"),
        ("A", "Stars", 4),
        ("B", "Votes", 6),
    )
    pair("burst", text, ("A", "Stars", 8), ("B", "Votes", 20), "ABA" * 4)
    for name, pad, radius, fill, space in [
        ("padding", 8, 10, 1, 0),
        ("radius", 16, 2, 1, 0),
        ("fill", 16, 10, 2, 0),
        ("fixed", 16, 10, 1, 15),
    ]:
        source = (
            text.replace("padding = 16", f"padding = {pad}")
            .replace("radius = 10", f"radius = {radius}")
            .replace('"tint"', '"panel"' if fill == 2 else '"tint"')
        )
        if space:
            source = source.replace("Space()", f"Space({space})")
        expected = [1, 2, 1, 6, 20, 7, 12]
        for data in [a, b]:
            marks = row(*data)
            j = marks.index(6)
            marks[j + 1 : j + 6] = [pad, 8, radius, 9, fill]
            if space:
                marks[marks.index(4) + 1] = space + 1
            expected.extend(marks)
        case(name, source, "ABA", [*expected, 5, 0])
    ports = {}
    for brush, modifier in [(1, 10), (1, 2), (2, 10)]:
        records = []
        for i in range(10):
            data = "".join(map(chr, [0xE500 + i, 0xE600 + modifier, 0xE700 + brush])).encode()
            glyphs = shape(data)["glyphs"]
            records.append(glyphs)
            assert sum(g[2] for g in glyphs) > 0 if i < 9 else sum(g[2] for g in glyphs) == 0
        ports[f"{brush}-{modifier}"] = records
    dump("placements.json", ports)
    case(
        "capture",
        """local function make(x)
  return function(y) return x + y end
end
local f = make(7)
return function() return Text(tostring(f(2))) end""",
        "",
        [3, 0, 20, 15, 57, 12, 0],
    )
    case(
        "nested",
        """local function scale(n) return n*2 end
local function sum(x) return scale(x)+x end
return function()
  local t = {Text(tostring(sum(4))), Space(6)}
  return Row(t)
end""",
        "",
        [1, 1, 0, 3, 0, 20, 15, 49, 50, 12, 4, 7, 5, 0],
    )
    case(
        "order",
        """local n = 1
local add = Action("X", function() n = n + 4 end)
local mul = Action("Y", function() n = n * 3 end)
return function() return Text(tostring(n)) end""",
        "XYX",
        [3, 0, 20, 15, 49, 57, 12, 0],
    )
    case("duplicate", text.replace('"B"', '"A"'), "")
    case("undefined", text.replace("n + step", "n + missing"), "A")
    case("unbound", text, "Z")
    case("bad-call", text.replace("a(), b()", "a(), Counter(2)"), "")
    case("truncated", text.rstrip()[:-3], "")
    case("overflow", text.replace("n + step", "n + 127"), "AA")
    case("wrong-handler", text.replace("function() n = n + step end", "Text(name)"), "")
    dump("cases.json", cases)

    # No separator, fuel, flags, source changes or prior tokenization here.
    suite = ALL.read_bytes()
    assert sha(suite) == HASH
    entry = shape(suite)
    assert entry["next"] == ["src.if", 155, 11] and not entry["complete"]
    assert ["constGlobals", "statement", "if"] == [
        name for _, name, _ in entry["glyphs"] if name in ("constGlobals", "statement", "if")
    ]
    dump("all.json", entry)
    repro = b"if 1 then return 2 end"
    failure = shape(repro)
    assert failure["next"] == ["src.if", 0, 1] and not failure["complete"]
    dump("if.json", failure)
    summary = {
        "harfbuzz": hb.version_string(),
        "tables": tables,
        "bytes": len(FONT),
        "sha256": sha(FONT),
        "cases": len(cases),
        "controls": list(controls),
        "entry": entry["next"],
        "all_sha256": sha(suite),
        "entry_ms": entry["ms"],
        "children_returned": 0,
    }
    dump("font.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--events", default=None)
    parser.add_argument("--pad", type=int, default=0)
    opts = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    if opts.input:
        program = opts.input.read_bytes()
        if opts.events is not None:
            program = wire(program, opts.events, opts.pad)
        result = shape(program)
        print(json.dumps(result))
        raise SystemExit(0 if result["complete"] else 2)
    matrix()
