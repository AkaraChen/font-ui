"""Independently encode the data port and verify all native advances."""
import json
from pathlib import Path
import uharfbuzz as hb
from standard import FONT, sha

dest = Path("test-results/standard-dashboard")
data = json.loads((dest / "direct.json").read_text())
font = hb.Font(hb.Face(FONT))
results = []
assert len(data["cases"]) == 11
for case in data["cases"]:
    q = case["probe"]
    source = Path("tests/dashboard-lua", case["file"] + ".lua").read_text()
    assert q["source"] == source
    args = case["args"]
    if isinstance(args, list):
        payload = "\u01b4"
        for arg in args:
            payload += "\u01b5" + "".join(chr(0x1e00+b) for b in arg.encode())
        payload += "\u01b6"
    else:
        payload = "\u0100" + args
    wire = source.translate(str.maketrans("\n\r\t\v\f", "\u01a0\u01a1\u01a2\u01a3\u01a4")) + payload
    assert q["input"] == wire
    buf = hb.Buffer()
    buf.add_str(q["prefix"] + wire + "\u01b0"*q["fuel"])
    buf.guess_segment_properties()
    hb.shape(font, buf, shapers=["ot"])
    cells = [(g.cluster, p.x_advance/16) for g,p in zip(buf.glyph_infos,buf.glyph_positions) if p.x_advance]
    widths = [129, *(1 + b for b in q["marks"]), 130]
    assert cells == [(i,w if q["prefix"][i]=="\u01b2" else 128*w+2) for i,w in enumerate(widths)]
    assert q["marks"][-1] == 0 and q["start"] == 129 and q["end"] == 130
    results.append(dict(file=case["file"], args=args, cells=cells))
(dest / "direct-replay.json").write_text(json.dumps(dict(font=sha(FONT), cases=results)))
print(len(results), sha(FONT))
