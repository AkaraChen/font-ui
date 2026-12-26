"""Independent ot shaping and deletion controls for the static bundle."""

import json
from io import BytesIO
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
    "COLR CPAL GDEF GSUB OS/2 cmap glyf head hhea hmtx loca maxp name post".split()
)
assert b"\x00asm" not in FONT
del tt["GSUB"]
buf = BytesIO()
tt.save(buf)
removed = buf.getvalue()
(dest / "control.ttf").write_bytes(removed)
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
    if name.startswith(("cards/", "graph/w+")) or name.endswith("+docs/row"):
        verify(name, source, "Y", sample)
    if name == "events/router+events/home":
        verify(name, source, "2", True)
    if name == "events/period":
        verify(name, source, "A", True)
verify("loading", (site / "loading.lua").read_bytes())
verify("counter", Path("standard/app.lua").read_bytes(), "ABA", True)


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

for w, u in [(3654, 7), (162900, 3654), (45724, 90), (9999, 1), (102312, 100), (0, 1)]:
    pairs = "".join(
        chr(0xE830 + int(b)) + chr(0xE820 + int(a))
        for a, b in zip(str(w).zfill(10)[::-1], (str(u) + "000").zfill(10)[::-1])
    )
    line = "\ue800" + pairs + "\ue812\ue801"
    result = shape(line.encode())
    assert result["complete"] and int(bytes(reversed(result["output"]))) == w // u
    examples[line] = result

summary = dict(
    harfbuzz=hb.version_string(),
    tables=tables,
    bytes=len(FONT),
    sha256=sha(FONT),
    modules=len(records),
    streams=len(streams),
    controls=len(examples),
)
for name, data in [("font", summary), ("glyphs", examples), ("streams", streams)]:
    (dest / f"{name}.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    )
print(json.dumps(summary))
