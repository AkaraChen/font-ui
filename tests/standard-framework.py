"""Replay the framework calls from standard-framework.mjs with the ordinary ot shaper."""

import json
from pathlib import Path

import uharfbuzz as hb

from standard import FONT, direct, sha

dest = Path("test-results/standard-dashboard")
report = json.loads((dest / "framework.json").read_bytes())
# Hash the entire output, including component ordering and row selection.
# Recorded with the merged #19 font, independently of these GSUB changes.
expected = [
    "6db16b7206a75543171fa77bf93644c3ce3da4ab352cdb831f954c653e9f2760",
    "86a52cdb352f26f80301f23a70082c0ccb2ab0507a8f5e823a08419aea4c2ec2",
    "422f121647dd8c7d0b17dac42e2ce675edcf2157174c32947c7b47a10eca8154",
    "71cda9dd19b8c496550dfe0700469741b0e25fdae3aed65916291c63f030e3b3",
    "c2c3f29115fa5f2c3438adac93379b16d86619b5b8b8d320d4f2d476bbcaaeb2",
]
assert Path("dist/standard-dashboard/Standard.ttf").read_bytes() == FONT
assert report["requests"] == 0 and report["audit"]["wasm"] == "undefined"
font = hb.Font(hb.Face(FONT))
records = []
for case, digest in zip(report["cases"], expected, strict=True):
    q = case["probe"]
    src = q["source"].encode()
    args = [s.encode() for s in q["args"]]
    wire = (
        direct(src, args)
        .decode()
        .translate(str.maketrans("\n\r\t\v\f", "\u01a0\u01a1\u01a2\u01a3\u01a4"))
    )
    assert q["input"] == wire and q["fuel"] == 27648 and len(q["prefix"]) == 320
    text = q["prefix"] + wire + "\u01b0" * q["fuel"]
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, shapers=["ot"])
    glyphs = [
        (g.cluster, font.glyph_to_string(g.codepoint), p.x_advance)
        for g, p in zip(buf.glyph_infos, buf.glyph_positions, strict=True)
    ]
    cells = [(i, w / 16) for i, _, w in glyphs if w]
    widths = [129, *(1 + b for b in q["marks"]), 130]
    assert cells == [
        (i, w if q["prefix"][i] == "\u01b2" else 128 * w + 2) for i, w in enumerate(widths)
    ]
    assert sha(bytes(q["marks"])) == digest
    records.append(
        {
            "commit": case["rev"],
            "source_sha256": sha(src),
            "input_sha256": sha(text.encode()),
            "output_sha256": digest,
            "glyphs": glyphs,
        }
    )
(dest / "framework-ot.json").write_text(
    json.dumps({"font": sha(FONT), "harfbuzz": hb.version_string(), "records": records})
)
print(sha(FONT), len(records), "framework inputs matched")
