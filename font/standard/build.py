"""Build only from the instruction set and the shared Geist outlines."""

from pathlib import Path

from display import display
from fontTools.colorLib.builder import populateCOLRv0
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables.otTables import PaintFormat
from lex import lex
from machine import Machine
from packing import PackedAssembler
from runtime import runtime


def build(*, passes=320, out=Path("dist/standard")):
    a = PackedAssembler()
    a.gid(".notdef")
    lex(a)
    m = Machine(a)
    text_output = runtime(m)
    a.change({"init": m.start}, repeat=1)
    m.run(passes=passes)
    a.change(text_output, repeat=1)
    display(a)
    for g in a.cmap.values():
        a.gid(g)
    fb = FontBuilder(1024, isTTF=True)
    fb.setupGlyphOrder(list(a.ids))
    fb.setupCharacterMap(a.cmap)
    empty = TTGlyphPen(None).glyph()
    fb.setupGlyf({g: a.ink.get(g, empty) for g in a.ids})
    fb.setupHorizontalMetrics(
        {g: (a.metrics.get(g, 0), getattr(fb.font["glyf"][g], "xMin", 0)) for g in a.ids}
    )
    fb.setupHorizontalHeader(ascent=800, descent=-224)
    fb.setupNameTable(
        {
            "familyName": "Standard Lua UI",
            "styleName": "Regular",
            "psName": "StandardLuaUI",
            "fullName": "Standard Lua UI",
            "licenseDescription": "SIL Open Font License 1.1",
        }
    )
    fb.setupOS2(sTypoAscender=800, sTypoDescender=-224, usWinAscent=800, usWinDescent=224)
    fb.setupPost()
    palette = list(dict.fromkeys(a.colors.values()))
    fb.setupCPAL([[tuple(v / 255 for v in bytes.fromhex(c[1:].ljust(8, "f"))) for c in palette]])
    # Firefox can exhaust memory painting thousands of v0 layers. Provide
    # native v1 solid paints and keep identical v0 layers for older engines.
    layers = {g: [(g, palette.index(c))] for g, c in a.colors.items()}
    paints = {
        g: {
            "Format": PaintFormat.PaintGlyph,
            "Glyph": g,
            "Paint": {
                "Format": PaintFormat.PaintSolid,
                "PaletteIndex": i,
                "Alpha": 1.0,
            },
        }
        for g, [(_, i)] in layers.items()
    }
    fb.setupCOLR(paints, version=1)
    populateCOLRv0(fb.font["COLR"].table, layers, fb.font.getReverseGlyphMap())
    a.install(fb.font)
    fb.font["GPOS"] = a.gpos
    fb.font["head"].created = fb.font["head"].modified = 3800000000
    fb.font.recalcTimestamp = False
    out.mkdir(parents=True, exist_ok=True)
    fb.save(out / "Standard.ttf")


if __name__ == "__main__":
    build()
