"""Independent ot shaping and deletion controls for the static bundle."""

import json
import re
from io import BytesIO
from itertools import zip_longest
from pathlib import Path
from string import ascii_letters, digits

import uharfbuzz as hb
from fontTools.ttLib import TTFont

from standard import FONT, sha, shape, wire

dest = Path("test-results/standard-dashboard")
dest.mkdir(parents=True, exist_ok=True)
site = Path("dist/standard-dashboard")
assert (site / "Standard.ttf").read_bytes() == FONT
tt = TTFont(BytesIO(FONT), recalcTimestamp=False)
tables = sorted(tt.reader.keys())
assert tables == sorted(
    [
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
    ]
)
assert b"\x00asm" not in FONT
for table in ("GPOS", "COLR"):
    control = TTFont(BytesIO(FONT), recalcTimestamp=False)
    del control[table]
    control.save(dest / f"no-{table}.ttf")
del tt["GSUB"]
buf = BytesIO()
tt.save(buf)
removed = buf.getvalue()
(dest / "no-GSUB.ttf").write_bytes(removed)
records = dict(
    row.split(b"\x1f", 1) for row in (site / "app.txt").read_bytes().split(b"\x1e")
)
streams = {}
examples = {}


def verify(name, source, events="", sample=False):
    data = wire(source, events, 16384)
    result = shape(data)
    assert result["complete"], (name, events, result.get("next"))
    assert result["output"][-1] == 0
    streams[name + ":" + events] = result["output"]
    if sample:
        # Keep the byte clusters, glyph names, advances and unmodified input.
        negative = shape(data, font=removed)
        assert not negative["complete"] and not negative["output"]
        marked = shape(wire(source, events + "\u01b1", 16384))
        glyphs = [g for _, g, width in marked["glyphs"] if width]
        assert glyphs == [
            "beginStrip",
            *["stem" + str(b) for b in result["output"]],
            "endStrip",
        ]
        examples[name + ":" + events] = {
            "source": source.decode(),
            "events": events,
            "fuel": 16384,
            "ot": result,
            "withoutGSUB": negative,
        }


for module, source in records.items():
    name = module.decode()
    sample = name.startswith(
        ("cards/a+", "graph/samples16", "docs/c+", "events/router+events/home")
    )
    verify(name, source, sample=sample)
    if name.startswith(("cards/", "graph/w+", "graph/n+", "nav/dashboard+")) or name.endswith("+docs/row"):
        verify(name, source, "Y", sample)
    if name == "events/router+events/home":
        verify(name, source, "2", True)
    if name == "events/period":
        verify(name, source, "A", True)
verify("loading", (site / "loading.lua").read_bytes())
counter = Path("standard/app.lua").read_bytes()
changed = counter.replace(b"n == step", b"n == step * 2")
assert counter != changed
for name, source, events in [
    ("original", Path("tests/standard-1337.lua").read_bytes(), "ABA"),
    ("counter", counter, "ABAB"),
    ("changed", changed, "ABAB"),
]:
    for i in range(1, len(events) + 1):
        verify(name, source, events[:i], True)


def state(op, candidate, prior, expected):
    def codes(value, base):
        return "".join(chr(base + (ascii_letters + digits).index(k)) for k in value)

    line = (
        "\ue800"
        + chr(0xE802 + op)
        + codes(candidate, 0xE840)
        + codes(prior, 0xE880)
        + "\ue801"
    )
    result = shape(line.encode())
    assert result["complete"] and bytes(result["output"]).decode() == expected
    assert not shape(line.encode(), font=removed)["output"]
    examples[line] = result


state(0, "4", "20", "420")
state(0, "2", "20", "20")
state(1, "", "420", "20")
state(1, "", "0", "0")
state(2, "w", "n", "w")
state(3, "c", "ic", "i")
state(4, "AB", "BA", "")
state(4, "AB", "A", "AB")
state(4, "AB", "AC", "AB")

for w, u in [
    (3654, 7),
    (162900, 3654),
    (45724, 90),
    (9999, 1),
    (102312, 100),
    (0, 1),
    (0, 0),
]:
    pairs = "".join(
        chr(0xE830 + int(b)) + chr(0xE820 + int(a))
        for a, b in zip(str(w).zfill(10)[::-1], (str(u) + "000").zfill(10)[::-1])
    )
    line = "\ue800" + pairs + "\ue812\ue801"
    result = shape(line.encode())
    assert result["complete"] and int(bytes(reversed(result["output"]))) == (
        w // u if u else 0
    )
    examples[line] = result

# Follow actual output from the chunk shaper into each independent ot
# request. The browser test checks its native inputs and measured outputs
# against this file, including the altered sources, with the same TTF.
operations = {}
advances = {}


def project(name, body, expected=None, pad=0, browser=True):
    line = "\ue800" + body + "\ue801"
    data = (line + "\u01b0" * pad).encode()
    result = shape(data)
    negative = shape(data, font=removed)
    assert result["complete"] and not negative["complete"] and not negative["output"]
    if expected is not None:
        assert result["output"] == list(expected), (name, result["output"])
    operations[name] = {
        "input": line,
        "pad": pad,
        "ot": result,
        "withoutGSUB": negative,
        "browser": browser,
    }
    return result["output"]


def verb(s):
    return "".join(chr(0xEE00 + ord(c)) for c in s)


def relation(name, op, operands, expected, browser=True):
    body = "".join(verb(op) + chr(0xEE80 + i) + arg for i, arg in enumerate(operands))
    return project(name, body, expected, browser=browser)


def advance(values):
    run = "".join(chr(0xEA00 + int(v)) for v in values)
    if run not in advances:
        shaped = shape(run.encode())
        width = sum(g[2] for g in shaped["glyphs"]) / 16
        assert width.is_integer()
        advances[run] = {"width": int(width), "glyphs": shaped["glyphs"]}
    return advances[run]["width"]


def formatted(name, width, expected):
    body = verb("number") + "".join(chr(0xF200 + int(c)) for c in str(width))
    project(name, body, expected.encode())


def cells(stream):
    # Text records have a style index, line height, baseline and a
    # terminator. This reads the shaped display list, never the source.
    return [
        s.decode()
        for s in re.findall(rb"\x03[\x00-\x08]..([ -~]*)\x0c", bytes(stream), re.DOTALL)
    ]


def score(v):
    return chr(0xF100 + v // 64) + chr(0xF100 + v % 64)


def peak(samples, name, index, date, total):
    scores = [advance(pair[1:]) for pair in samples]
    (winner,) = relation(name, "highest", map(score, scores), [index])
    assert samples[winner][0] == date and scores[winner] == total
    operations[name]["result"] = [date, total]


def changed(path, old, new):
    src = records[path.encode()]
    assert old in src
    verify("changed/" + path, src.replace(old, new), sample=True)
    return streams["changed/" + path + ":"]


samples = [
    t for k, v in streams.items() if k.startswith("graph/samples") for t in cells(v)
]
traffic = list(zip(*[iter(samples)] * 3, strict=True))
assert len(traffic) == 92
for days in (90, 30, 7):
    n = len(traffic)
    positions = relation(
        "tail" + str(days),
        "tail",
        (chr(0xF000 + j) + chr(0xF080 + days) for j in reversed(range(n))),
        range(n - days, n),
    )
    selected = [traffic[i] for i in positions]
    if days == 90:
        peak(selected, "original90", 40, "Nov 12", 896)
    if days == 7:
        peak(selected, "original7", 0, "Dec 25", 751)
        formatted("weekDesktop", advance([r[1] for r in selected]), "2,025")
        relation("first7", "first", [""] * days, [0])
        relation("last7", "last", [""] * days, [6])
    if days == 30:
        peak(selected, "original30", 15, "Dec 17", 821)
        tail = cells(changed("graph/samples16", b'Text("355")', b'Text("755")'))
        selected[-2:] = list(zip(*[iter(tail)] * 3, strict=True))
        peak(selected, "changed30", 29, "Dec 31", 1016)
        formatted("changedDesktop", advance([r[1] for r in selected]), "8,592")
        formatted("changedPeak", advance(selected[-1][1:]), "1,016")
relation("tied", "highest", map(score, [10, 1000, 998, 1000]), [1], False)
relation("zeros", "highest", map(score, [0] * 6), [0], False)

docs = [
    (name[5], cells(s)) for name, s in streams.items() if name.endswith("+docs/row:")
]
assert len(docs) == 10
members = relation(
    "selection",
    "member",
    (
        "".join(chr(0xF180 + ord(k)) + chr(0xEF80 + ord(c)) for c in "eic")
        for k, _ in docs
    ),
    [0, 1, 2],
)
chosen = [docs[i] for i in members]
formatted("selectedTarget", advance([v[3] for _, v in chosen]), "38")
formatted("selectedLimit", advance([v[4] for _, v in chosen]), "51")


def compare(name, mode, rows, tag, expected):
    def pairs(v):
        return "".join(
            chr(0xEF00 + ord(x)) + chr(0xEF80 + ord(y))
            for x, y in zip_longest(v, tag, fillvalue="\x00")
        )

    indices = relation(name, mode, [pairs(v[2]) for _, v in rows], expected)
    operations[name]["titles"] = [rows[i][1][0] for i in indices]


compare("selectedDone", "equal", chosen, "Done", [1, 2])
compare("hideDone", "except", docs, "Done", [0, 3, 4, 6, 7, 9])
# Keep the original attribute-based selector as a separate compatibility
# control. The application now tests the status in the Lua callback.
legacy = b'return function() return Column { port="projects", source="entries", visible="filterx", selectBy="except", tag="In progress" } end'
verify("legacy-filter", legacy, sample=True)
condition = streams["legacy-filter:"]
assert b"except\x0c" in bytes(condition) and b"In progress\x0c" in bytes(condition)
condition = changed("docs/filter", b'Keep(status ~= "Done")', b'Keep(status ~= "In progress")')
assert b"each\x0c" in bytes(condition) and b"except\x0c" in bytes(condition)
compare("hideProgress", "except", docs, "In progress", [1, 2, 4, 5, 6, 8, 9])

curve = project("curve", "\uf301", pad=4096, browser=False)
straight = project("straight", "\uf302", pad=4096)
assert len(straight) == len(curve) == 2574 and curve != straight
assert len(project("chords", "\uf327", pad=4096, browser=False)) == 2051
assert len(project("wash", "\uf310", pad=4096, browser=False)) == 150
(dest / "operations.json").write_text(json.dumps(operations, ensure_ascii=False))
(dest / "advances.json").write_text(json.dumps(advances, ensure_ascii=False))

summary = {
    "operations": len(operations),
    "harfbuzz": hb.version_string(),
    "tables": tables,
    "bytes": len(FONT),
    "sha256": sha(FONT),
    "modules": len(records),
    "streams": len(streams),
    "controls": len(examples),
}
for name, data in [("font", summary), ("glyphs", examples), ("streams", streams)]:
    (dest / f"{name}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    )
print(json.dumps(summary))
