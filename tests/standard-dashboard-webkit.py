"""Replay the captured native card, including physical line and column offsets."""
import json
import os
from pathlib import Path
import uharfbuzz as hb
from dashboard_positions import positions

dest = Path(os.environ.get("SHOTS", "test-results/paint"))
font = hb.Font(hb.Face(Path("dist/standard-dashboard/Standard.ttf").read_bytes()))
checks = {}
for name in ("revenue", "revenue-clicked"):
    info = json.loads((dest / (name + ".json")).read_text())
    text = (dest / (name + ".txt")).read_text()
    frame = info["frame"]
    glyphs, hits = [], []
    lines = "\n" in text
    if lines:
        assert info["pitch"] == 0.25
        assert info["height"] == frame["height"] - 2*info["top"]
    for i, line in enumerate(text.split("\n")):
        if not line:
            continue
        buf = hb.Buffer()
        buf.add_str(line)
        buf.guess_segment_properties()
        hb.shape(font, buf, shapers=["ot"])
        pairs = zip(buf.glyph_infos, buf.glyph_positions)
        for g, char, x, y in positions(font, line, pairs, spacing=lines):
            if lines:
                assert y == 50  # neutral GPOS Y
                col, row = divmod(i, info["height"]/info["pitch"])
                x += info["indent"] + col
                y = info["top"] + row*info["pitch"]
            glyphs.append((char, x, y))
            if 0xF9200 < char < 0xF9280:
                marker = (chr(char-0xF9200), x, y)
            if char == 0xF9200:
                hits.append((*marker, x, y))
    assert hits == [(t["key"],t["x"],t["y"],t["x"]+t["w"],t["y"]+t["h"]) for t in frame["targets"]]
    assert hits == [("A",12,12,381,189)]
    # For every run, check the text at a common baseline within its own box.
    for run in frame["runs"]:
        left, top = run["x"], run["y"]
        chars = [(chr(c % 128),x,y) for c,x,y in glyphs if 0xE000 <= c < 0xE480
                 and left <= x < left+run["w"] and top <= y < top+run["h"]]
        assert "".join(c for c,_,_ in chars) == run["text"], (run, chars)
        assert len({y for _,_,y in chars}) == 1
    checks[name] = dict(glyphs=glyphs, hits=hits, lines=lines)
    print(name,len(glyphs),hits)
(dest / "card-replay.json").write_text(json.dumps(checks))
