"""Non-browser check. Use the Swift --dump output or the JS fixture as input."""

from io import BytesIO
import json
from pathlib import Path
import sys
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont, features

DIR = Path("test-results")
DATA = json.loads(
    Path(sys.argv[1] if len(sys.argv) > 1 else DIR / "initial.json").read_text()
)
TTF = Path("web/fonts/PortableUI.ttf")
FACE = hb.Face(TTF.read_bytes())
web = TTFont(TTF.with_suffix(".woff2"))
web.flavor = None
buf = BytesIO()
web.save(buf)
WEB = hb.Face(buf.getvalue())
assert FACE.upem == WEB.upem == 1000


def shape(text, pad=0, face=FACE, calt=True):
    font = hb.Font(face)
    font.set_variations({"PADX": pad})
    b = hb.Buffer()
    b.add_str(text)
    b.guess_segment_properties()
    hb.shape(font, b, {"calt": calt})
    return [
        (g.cluster, font.glyph_to_string(g.codepoint), p.x_advance)
        for g, p in zip(b.glyph_infos, b.glyph_positions)
    ]


def width(run):
    return sum(g[2] for g in run)


print(
    "HarfBuzz",
    hb.version_string(),
    "RAQM",
    features.version("raqm"),
    "FreeType",
    features.version("freetype2"),
)
lines = []
offset = 0
for row, line in enumerate(DATA["text"].split("\n")):
    # The checked profile uses BMP characters. hb.add_str returns scalar offsets.
    assert len(line) == len(line.encode("utf-16-le")) // 2
    run = shape(line, DATA["pad"])
    assert run == shape(line, DATA["pad"], WEB)
    assert [g[0] for g in run] == list(range(len(line)))
    assert not any(name == ".notdef" for _, name, _ in run)
    lines.append(dict(row=row, start=offset, text=line, glyphs=run))
    for f in DATA["fields"]:
        if not offset <= f["start"] < offset + len(line):
            continue
        left = width(run[: f["start"] - offset])
        right = width(run[: f["end"] - offset])
        # Hit the middle of the field using only shaped cluster advances.
        x = (left + right) // 2
        cursor = 0
        for cluster, name, advance in run:
            if cursor <= x < cursor + advance:
                break
            cursor += advance
        index = offset + cluster
        assert f["start"] <= index < f["end"]
        print(
            f"{f['id']:<10} [{f['start']},{f['end']}) row={row} x=[{left},{right}) hit={index} {name}"
        )
    offset += len(line) + 1
assert all(g[1].startswith("action") for g in lines[-1]["glyphs"])
assert all(g[1].startswith("entry") for g in lines[1]["glyphs"])
assert all(g[1].startswith("hint") for g in lines[3]["glyphs"])
assert lines[4]["glyphs"][0][1] == "choice5" and lines[5]["glyphs"][0][1] == "choice1"
for body in ["OK", "Save─changes", "Create─workspace"]:
    text = "┚" + body + "┛"
    assert shape(text)[1][1].startswith("action.")
    assert shape(text, calt=False)[1][1].startswith("u")
    assert width(shape(text, 100)) - width(shape(text)) == 1000
for n in [2, 12, 24, 32, 96]:
    for i, group in enumerate(["entry", "hint", "active", "invalid", "invalidFocus"]):
        start = 0x2510 + i * 2
        run = shape(chr(start) + "ab" + "━" * (n - 2) + chr(start + 1), 20)
        assert all(g[1].startswith(group) for g in run)
        assert width(run) == 1900 + n * 600
(DIR / "shaping.json").write_text(json.dumps(lines, ensure_ascii=False, indent=2))

# Single text call for evidence. Pillow normally spaces lines by the ink
# bounds of "A", so request the face's own line height for the paragraph.
f = ImageFont.truetype(str(TTF), 24, layout_engine=ImageFont.Layout.RAQM)
f.set_variation_by_axes([DATA["pad"]])
image = Image.new("RGBA", (440, f.font.height * len(lines) + 40), "white")
ImageDraw.Draw(image).multiline_text(
    (20, 20),
    DATA["text"],
    font=f,
    features=["calt"],
    fill="#192335",
    embedded_color=True,
    spacing=f.font.height - f.getbbox("A")[3],
)
assert sum(1 for p in image.get_flattened_data() if p[:3] == (32, 100, 239)) > 7000
image.save(DIR / "independent.png")
