# /// script
# requires-python = ">=3.10"
# dependencies = ["fonttools==4.64.0", "brotli==1.2.0", "uharfbuzz==0.57.0"]
# ///
"""Verify the shipped files after WOFF2 decompression, including real shaping."""

from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.recordingPen import RecordingPen
from fontTools.ttLib import TTFont


def load(name):
    path = Path(__file__).resolve().parents[1] / "src/fonts" / name
    tt = TTFont(path)
    print(name, tt["name"].getDebugName(5), "UPM", tt["head"].unitsPerEm)
    for axis in tt["fvar"].axes:
        print(axis.axisTag, axis.minValue, axis.defaultValue, axis.maxValue)
    for tag in ("GSUB", "GPOS"):
        print(tag, sorted({f.FeatureTag for f in tt[tag].table.FeatureList.FeatureRecord}))
    sfnt = BytesIO()
    tt.flavor = None
    tt.save(sfnt)
    return hb.Font(hb.Face(sfnt.getvalue()))


def shape(font, text, **features):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, features)
    result = [
        (i.codepoint, font.get_glyph_name(i.codepoint), p.x_offset, p.x_advance)
        for i, p in zip(buf.glyph_infos, buf.glyph_positions)
    ]
    print(ascii(text), features, result)
    return result


print("HarfBuzz", hb.version_string(), "· columns: GID, name, x offset, advance")
controls = load("controls.woff2")
for char, name in (("\ue000", "box"), ("\ue001", "radio")):
    (off,) = shape(controls, char, ss01=0)
    (on,) = shape(controls, char, ss01=1)
    assert off[1] == name and on[1] == name + ".on"
    assert off[2:] == on[2:] == (0, 1000)
    for gid in [off[0], on[0]]:
        points = []
        for weight in [400, 550, 700]:
            controls.set_variations({"wght": weight})
            pen = RecordingPen()
            controls.draw_glyph_with_pen(gid, pen)
            points.append(pen.value)
        assert points[0] != points[1] != points[2] and points[0] != points[2]
        print(controls.get_glyph_name(gid), "distinct outlines at wght 400/550/700")
assert shape(controls, "\ue002", palt=0)[0][2:] == (0, 1000)
assert shape(controls, "\ue002", palt=1)[0][2:] == (-60, 880)
text = load("inter.woff2")
for sample, feature in [("AV", "kern"), ("1/2", "frac"), ("111", "tnum"), ("->", "calt")]:
    assert shape(text, sample, **{feature: 0}) != shape(text, sample, **{feature: 1})
