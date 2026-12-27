"""Replay the captured DOM runs with stock HarfBuzz, with no builder imports."""

import json
from pathlib import Path

import uharfbuzz as hb

from standard import FONT, sha
from dashboard_positions import positions

dest = Path("test-results/standard-dashboard")
actual = json.loads((dest / "native.json").read_text())
font = hb.Font(hb.Face(FONT))


def run(text, face=font):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(face, buf, shapers=["ot"])
    return list(zip(buf.glyph_infos, buf.glyph_positions))


summary = {"harfbuzz": hb.version_string(), "sha256": sha(FONT)}
seen = set()
evidence = []
latin = 0
for r in actual["probes"] + actual["queries"]:
    cell, fuel = ("\u01b2", "\u01b0") if "source" in r else ("\ue811", "\ue813")
    text = r["prefix"] + r["input"] + fuel * r["fuel"]
    if text in seen:
        continue
    seen.add(text)
    shaped = run(text)
    result = [(g.cluster, p.x_advance / 16) for g, p in shaped if p.x_advance]
    if "end" not in r:
        # The deliberately malformed paste must not produce a valid frame.
        assert r["input"].startswith("return function() return Row {")
        assert not result or result[0][1] != 129
        continue
    assert r["start"] == 129 and r["end"] == 130
    widths = [129, *(1 + v for v in r["marks"]), 130]
    packed = [(i, w if r["prefix"][i] == cell else 128 * w + 2) for i, w in enumerate(widths)]
    assert result == packed, r["input"]
    # Also verify the legacy single-byte readout with identical payload.
    plain = cell * r["cells"] + r["input"] + fuel * r["fuel"]
    result = [(g.cluster, p.x_advance / 16) for g, p in run(plain) if p.x_advance]
    assert result == list(enumerate(widths)), r["input"]
    evidence.append({"input": sha(text.encode()), "clusters": result})
    if "source" in r:
        # A word-segmenting engine needs the alternate cmap and a shorter
        # run. Verify each partial read, including the growth boundaries.
        sep = "\u01b4" if "args" in r else "\u0100"
        source, events = r["input"].split(sep)
        encoded = "".join(chr(ord(c) + 512) if " " <= c <= "~" else c for c in source)
        size = 64
        while True:
            partial = cell * size + encoded + sep + events + fuel * (r["fuel"] if "args" in r else 256)
            actual_cells = [
                (g.cluster, p.x_advance / 16) for g, p in run(partial) if p.x_advance
            ]
            assert actual_cells == result[:size], (size, source)
            if size >= len(result):
                break
            size *= 2
        latin += 1
summary["latinRuns"] = latin
summary["completeRuns"] = len(evidence)
summary["rejectedRuns"] = len(seen) - len(evidence)
assert summary["rejectedRuns"] == 1
(dest / "clusters.json").write_text(json.dumps(evidence))
for text, width in actual["advances"].items():
    assert sum(p.x_advance for g, p in run(text)) / 16 == width, (text, width)
summary["advances"] = len(actual["advances"])

# All visible glyphs must be placed by GPOS at the marked coordinates.
display = (dest / "display.txt").read_text()
placed = [
    [g.cluster, font.glyph_to_string(g.codepoint), x, y]
    for g, _, x, y in positions(font, display, run(display))
]
assert len(placed) > 1000
control = hb.Font(hb.Face((dest / "no-GPOS.ttf").read_bytes()))
assert all(not p.x_offset and not p.y_offset for _, p in run(display, control))
summary.update(
    placements=len(placed),
    codepoints=len(display),
    utf16=len(display.encode("utf-16-le")) // 2,
    withoutGPOS=0,
)
(dest / "placements.json").write_text(json.dumps(placed))
(dest / "replay.json").write_text(json.dumps(summary, indent=2))
print(summary)
