"""Verify the stored whole-page browser outputs and the input to each click.
Read only evidence from a real run of standard-dashboard-full.mjs. Never use
the stored text as browser input.
"""
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from PIL import Image, ImageChops
import uharfbuzz as hb

from dashboard_positions import positions

dest = Path(os.environ.get("SHOTS", "test-results/full-webkit"))
site = Path("dist/standard-dashboard")
log = json.loads((dest / "report.json").read_text())
assert log["complete"] and not log["errors"] and not log["offline"]
assert log["modules"] == 98
blob = (site / "Standard.ttf").read_bytes()
assert sha256(blob).hexdigest() == log["ttf"]
font = hb.Font(hb.Face(blob))
source = (site / "app.txt").read_bytes()
assert sha256(source).hexdigest() == log["source"]
records = [row.split(b"\x1f",1)[1].decode() for row in source.split(b"\x1e")]
frames = {item["name"]: item for item in log["frames"]}
assert list(frames) == ["home", "month", "week", "table", "first", "second", "saved",
                        "analytics", "team", "back", "restored", "selected"]
summary = {"harfbuzz":hb.version_string(), "engine":log["engine"], "font":log["ttf"], "frames":{}}


def shape(s):
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(font, buf, shapers=["ot"])
    return zip(buf.glyph_infos, buf.glyph_positions)


@lru_cache(maxsize=16384)
def line_glyphs(line, lines):
    return [(g.codepoint, c, x, y) for g, c, x, y in positions(font, line, shape(line), spacing=lines)]


def replay(text, item):
    lines = "\n" in text
    if lines:
        assert item["pitch"] == 0.25
        top = item["top"] + item["scroll"]
        assert item["height"] == item["f"]["height"] - 2*top
    line = offset = 0
    for run in re.finditer(r"[^\n]+", text):
        line += run.start() - offset
        offset = run.end()
        for gid, code, x, y in line_glyphs(run[0], lines):
            if lines:
                assert y == 50
                col, row = divmod(line, item["height"]/item["pitch"])
                x += item["indent"] + col
                y = top + row*item["pitch"]
            yield gid, code, x, y


def image(name):
    data = (dest / (name+".png")).read_bytes()
    assert sha256(data).hexdigest() == frames[name]["sha256"]
    return Image.open(dest / (name+".png")).convert("RGB").getchannel(0)


def pixels(area):
    return sum(area.histogram()[:140])


def delta(a,b,rect):
    diff = ImageChops.difference(image(a).crop(rect), image(b).crop(rect))
    return sum(diff.histogram()[32:])


for name,item in frames.items():
    text = gzip.decompress((dest/(name+".txt.gz")).read_bytes())
    assert sha256(text).hexdigest() == item["display"]
    audit = item["audit"]
    assert audit["wasm"] == "undefined" and not audit["calls"]
    assert audit["elements"] == ["MAIN"] and audit["nodes"] == [3]
    glyphs = list(replay(text.decode(), item))
    frame = item["f"]
    hits = []
    for _, code, x, y in glyphs:
        if 0xF9200 < code < 0xF9280:
            marker = (chr(code-0xF9200), x, y)
        if code == 0xF9200:
            hits.append((*marker, x, y))
    assert hits == [(t["key"],t["x"],t["y"],t["x"]+t["w"],t["y"]+t["h"]) for t in frame["targets"]]
    im = image(name)
    values = []
    for r in frame["runs"]:
        y = r["y"] - item["scroll"]
        x = r["x"]
        if not (0 <= y and y+r["h"] <= im.height and r["w"] and r["text"].strip()):
            continue
        low, high = im.crop((x,y,x+r["w"],y+r["h"])).getextrema()
        values.append(high-low)
        assert high-low >= 20, (name,r,low,high)
    data = json.dumps(glyphs).encode()
    (dest/(name+".placements.json.gz")).write_bytes(gzip.compress(data,mtime=0))
    summary["frames"][name] = dict(glyphs=len(glyphs), sha256=sha256(data).hexdigest(), hits=hits,
                                  visible=len(values), contrast=min(values))
    print(name,len(glyphs),len(hits),len(values),flush=True)

# Compare the two chart strokes and the positions of both selected boxes.
chart = (304,406,1350,590)
counts = [pixels(image(n).crop(chart)) for n in ("home","month","week")]
changes = [delta("home","month",chart),delta("month","week",chart)]
assert min(counts) > 1000 and min(changes) > 1000, (counts,changes)
summary.update(chartInk=counts, chartChanges=changes, clicks=[])
clicks = frames["selected"]["presses"]
assert len(clicks) == 8
for frame_name, key, (trusted,x,y,scroll) in zip(
        ["home","month","table","first","saved","analytics","team","back"], "twci24rr", clicks, strict=True):
    assert trusted and scroll == frames[frame_name]["scroll"]
    hit = next(t for t in reversed(summary["frames"][frame_name]["hits"])
               if t[1] <= x < t[3] and t[2] <= y+scroll < t[4])
    assert hit[0] == key
    event = dict(before=frame_name, key=key, x=x, y=y, scroll=scroll)
    if key in "ci":
        event["changed"] = delta(frame_name, "first" if key=="c" else "second",
                                  (x-12,y-12,x+12,y+12))
        assert event["changed"] > 80
    summary["clicks"].append(event)
assert frames["second"]["display"] == frames["selected"]["display"]
assert frames["saved"]["sha256"] == frames["restored"]["sha256"]
assert frames["analytics"]["sha256"] == frames["back"]["sha256"]
assert frames["second"]["sha256"] == frames["selected"]["sha256"]
assert all(n in "".join(r["text"] for r in frames["selected"]["f"]["runs"])
           for n in ["2 of 10 selected","Cover page","Table of contents","Supporting documentation"])
(dest / "positions.json").write_text(json.dumps(summary,indent=2))

# Compare native frames to all raw inputs. The first ASCII probe can fail
# on word-segmenting ports. Its Latin retry must read the identical source.
trace = json.loads((dest/"native.json").read_text())
library = {s.split("\x1f",1)[1] for s in (site/"schedule.txt").read_text().split("\x1e")}
invoked = set()
sources = []
results = []
for i,q in enumerate(trace["probes"]+trace["queries"]):
    lua = "source" in q
    cell, fuel = ("\u01b2","\u01b0") if lua else ("\ue811","\ue813")
    if lua:
        src = q["source"]
        src = "".join(chr(ord(c)-512) if 544<=ord(c)<=638 else c for c in src)
        if i == 0 and q["start"]==0:
            assert src == (site/"loading.lua").read_text()
            continue
        if src in library:
            assert q["args"]
            invoked.add(src)
        else:
            assert src in records or src == (site/"loading.lua").read_text()
        if not q["event"]:
            sources.append(src)
    assert q["start"] == 129 and q["end"] == 130
    run = q["prefix"]+q["input"]+fuel*q["fuel"]
    got = [(g.cluster,p.x_advance/16) for g,p in shape(run) if p.x_advance]
    widths = [129,*(1+m for m in q["marks"]),130]
    assert got == [(j,w if q["prefix"][j]==cell else w*128+2) for j,w in enumerate(widths)], (i,run[:30])
    results.append(dict(input=sha256(run.encode()).hexdigest(),cells=got))
assert sources == [(site/"loading.lua").read_text(),*records]
assert invoked == library, library - invoked
summary["schedule"] = len(invoked)
for run,w in trace["advances"].items():
    assert sum(p.x_advance for g,p in shape(run))/16 == w
summary.update(records=len(records), inputs=len(results), advances=len(trace["advances"]))
(dest/"reads.json.gz").write_bytes(gzip.compress(json.dumps(results).encode(),mtime=0))
(dest/"full-replay.json").write_text(json.dumps(summary,indent=2))
print(summary["engine"],summary["inputs"],summary["advances"],summary["chartChanges"])
