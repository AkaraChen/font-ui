# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools==4.64.0", "brotli==1.2.0"]
# ///
"""uv run font/build.py — no system fonts or external artwork."""

from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeatures
from fontTools.fontBuilder import FontBuilder
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from glyphs import CMAP, draw

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent / "src/fonts/controls.woff2"
ORDER = [".notdef", *CMAP.values(), "box.on", "radio.on"]


def build():
    regular = {name: draw(name, False) for name in ORDER}
    variations = {}
    for name, glyph in regular.items():
        bold = draw(name, True)
        assert glyph.endPtsOfContours == bold.endPtsOfContours and glyph.flags == bold.flags
        deltas = bold.coordinates - glyph.coordinates
        # Keep the four phantom points fixed: layout is stable across weights.
        variations[name] = [TupleVariation({"wght": (0, 1, 1)}, list(deltas) + [(0, 0)] * 4)]

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(ORDER)
    fb.setupCharacterMap(CMAP)
    fb.setupGlyf(regular)
    fb.setupHorizontalMetrics({name: (1000, glyph.xMin) for name, glyph in regular.items()})
    fb.setupHorizontalHeader(ascent=850, descent=-150)
    fb.setupOS2(sTypoAscender=850, sTypoDescender=-150, usWinAscent=850, usWinDescent=150)
    fb.setupNameTable(
        {
            "familyName": "Font UI Controls",
            "styleName": "Regular",
            "fullName": "Font UI Controls Regular",
            "psName": "FontUIControls-Regular",
            "version": "Version 0.100",
            "uniqueFontIdentifier": "font-ui:Controls:0.100",
            "copyright": "Copyright 2026 font-ui contributors",
            "licenseDescription": "Original artwork for font-ui. No separate distribution license.",
        }
    )
    fb.setupPost()
    fb.setupFvar([("wght", 400, 400, 700, "Weight")], [])
    fb.setupGvar(variations)
    fb.setupStat([{"tag": "wght", "name": "Weight"}])
    addOpenTypeFeatures(fb.font, HERE / "features.fea")
    fb.font.recalcTimestamp = False
    fb.font["head"].created = fb.font["head"].modified = 3850070400
    fb.font["head"].fontRevision = 0.1
    fb.font.flavor = "woff2"
    fb.save(OUTPUT)
    print(f"{OUTPUT.name}: {OUTPUT.stat().st_size} bytes")


if __name__ == "__main__":
    build()
