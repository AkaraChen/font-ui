"""Replay real page buffers with stock ot and disable only layout activation."""

from collections import Counter
import gzip
import json
from io import BytesIO
from pathlib import Path
from struct import unpack_from, pack_into
import sys

from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.DefaultTable import DefaultTable
import uharfbuzz as hb
from standard import FONT, sha
from dashboard_positions import positions

dest = Path("test-results/standard-dashboard")
control = dest / "no-layout.ttf"


def disable():
    # Keep every Lua lookup, the cell reader, and all outlines intact.
    # Skip only the MultipleSubst mapping entry selectors to layout.run.
    tt = TTFont(BytesIO(FONT), recalcTimestamp=False)
    raw = bytearray(tt.reader["GSUB"])

    def word(i):
        return unpack_from(">H", raw, i)[0]

    features = word(6)
    lookups = word(8)
    target = tt.getGlyphID("layout.run")
    changed = []
    for i in range(word(features)):
        record = features + 2 + i * 6
        if raw[record : record + 4] != b"calt":
            continue
        table = features + word(record + 4)
        for j in range(word(table + 2)):
            at = table + 4 + j * 2
            header = lookups + word(lookups + 2 + 2 * word(at))
            ext = header + word(header + 6)
            if word(header) != 7 or word(ext + 2) != 2:
                continue
            body = ext + unpack_from(">I", raw, ext + 4)[0]
            seq = body + word(body + 6)
            if word(seq) and word(seq + 2) == target:
                changed.append(word(at))
                pack_into(">H", raw, at, word(at + 2))
    assert len(changed) == 1, changed
    tt["GSUB"] = DefaultTable("GSUB")
    tt["GSUB"].data = bytes(raw)
    tt.save(control)


if "--control" in sys.argv:
    disable()
    sys.exit()

font = hb.Font(hb.Face(FONT))
other = hb.Font(hb.Face(control.read_bytes()))


def shape(text, face=font):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(face, buf, shapers=["ot"])
    return zip(buf.glyph_infos, buf.glyph_positions)


def read(text, face=font):
    return [(g.cluster, p.x_advance / 16) for g, p in shape(text, face) if p.x_advance]


def words(values):
    return [
        (lo + 128 * hi + 8192) % 16384 - 8192
        for lo, hi in zip(values[::2], values[1::2], strict=True)
    ]


def query(port, args, cells=256):
    text = "\ue811" * cells + chr(0xF9100 + port)
    text += "".join(
        chr(0xF9000 + ((v >> shift) & 127)) for v in args for shift in (0, 7)
    )
    text += "\ue813" * 8192
    values = [int(x) for _, x in read(text)]
    assert values[0] == 129 and values[-1] == 130
    return words([x - 1 for x in values[1:-1]])


assert query(1, [719, 719, 0, 0, 720, 0, 0, 0, 1])[0] == 0
assert query(1, [720, 720, 0, 0, 720, 0, 0, 0, 1])[0] == 1
assert query(13, [305, 76, 1, 39]) == [0, 0]
assert query(14, [320, 0]) == []
assert query(14, [320, 1]) == [0]
assert query(14, [320, 2]) == [0, 160]
assert query(15, [192, 0, 2, 0, 0]) == [0, 0]
assert query(15, [192, 2046, 2, 1023, 1023]) == [372, 744]
assert query(16, [86, 93, 536, 358, 672, 232, 1])[:5] == [0, 172, -536, 128, 186]
assert query(18, [145])[-2:] == [144, 47]
assert query(19, [65, 20, 3, 7, 5, 45, 21]) == [65, 27, 8, 72, 29]
assert query(19, [65, 20, 3, 7, 5, 0, 21]) == []
assert query(8, [114, 32, 0, 0, -6, 0, 0, 0, -1, 0]) == [28, 28, 57, 3, 1, 6]
assert query(8, [114, 7, 0, 0, -6, 0, 0, 0, -1, 0]) == []

# Typed continuation packets, including an interval that formerly
# exhausted the Chromium work budget with 1024 padding characters.
assert query(1, [1367, 1367, 0, 0, 0, 0, 0, 0, 2, 1, 1])[-1] == -1
assert query(15, [192, 2046, -2, 2, 1023, 1023, 0, 1023]) == [372, 744, 0, 372]
run = query(16, [0, 28, 552, 244, 552, 182, 1])
assert len(run) == 3 + 3 * 28 and run[:2] == [0, 0] and run[-1] == 2
assert query(16, [0, 32, 500, 300, 490, 250, 1], 300)[0] == 0
assert query(24, [0, 0, 0, 0, 0, 1, 0, 0, 1]) == [-2, -5]
assert query(7, [1, 2, 0]) == [1, *b"Back\0Mixed"]


def pages(port, args, stride):
    cursor = 0
    while True:
        *out, next_cursor = query(port, [*args, cursor], 320)
        assert len(out) % stride == 0
        yield from zip(*[iter(out)] * stride, strict=True)
        if not next_cursor:
            break
        assert cursor < next_cursor < args[0]
        cursor = next_cursor


for span in [64, 65, 1440, 8184]:
    pieces = list(pages(12, [span, 16, 5], 3))
    assert all(x + w == y for (x, w, _), (y, _, _) in zip(pieces, pieces[1:]))
    assert pieces[0][0] == 0 and sum(w for _, w, _ in pieces) == span
    bars = list(pages(10, [span, 2, 4096, 0], 2))
    assert bars[0][0] == -span and bars[-1][0] + (1 << bars[-1][1]) == 0
    assert all(x + (1 << k) - 1 == y for (x, k), (y, _) in zip(bars, bars[1:]))

# Independent hmtx oracle, including a page crossing and fractional carry.
for style in range(6):
    codes = [style * 128 + c for c in range(32, 127)]
    pen = query(25, [style, len(codes), *codes], 300)
    total = page = 0
    expected = [32 + style]
    for code in codes:
        if total // 8192 != page:
            expected.append(-1)
            page += 1
        expected.append(total % 8192)
        advance = font.get_glyph_h_advance(font.get_nominal_glyph(0xE000 + code))
        total += advance
    assert pen == [*expected, (total + 15) // 16]
assert query(6, [144, 220, 5600, 22, 18] + [727] * 220, 512)[-1] > 22

trace = json.loads((dest / "layout-inputs.json").read_text())
frames = json.loads((dest / "layout-frames.json").read_text())
charts = {}
for group in ("tracks", "schedule", "bounds"):
    if "--" + group not in sys.argv:
        continue
    extra = json.loads((dest / group / "inputs.json").read_text())
    for kind in ("probes", "queries"):
        trace[kind].extend(extra[kind])
    snapshots = json.loads((dest / group / "frames.json").read_text())["frames"]
    frames["frames"].extend(snapshots)
    if group == "tracks":
        continue
    for f in snapshots:
        steps = dest / (f["name"] + ".json.gz")
        if steps.exists():
            log = json.loads(gzip.decompress(steps.read_bytes()))
            charts[f["name"]] = [r for r in log if r["action"] == "chart"]
if "--schedule" in sys.argv:
    assert all(charts["schedule/" + name] for name in ("original", "week", "work", "filtered", "all"))
if "--bounds" in sys.argv:
    assert all(charts["bounds/" + name] for name in ("work", "filtered", "all", "inset", "clear"))


def chart_family(code):
    if 0xF0400 <= code < 0xF2C00:
        return "stroke" if code & 512 else "fill"
    if 0xF6010 <= code < 0xF60B0:
        return "solid"
    if 0xFE000 <= code < 0xFEC00 or 0xE920 <= code < 0xE950:
        return "wash"


selectors = Counter()
samples = {}
hits = set()
series = set()
references = {}
measures = {}
for r in trace["probes"] + trace["queries"]:
    char, fuel = ("\u01b2", "\u01b0") if "source" in r else ("\ue811", "\ue813")
    text = r["prefix"] + r["input"] + fuel * r["fuel"]
    expected = list(enumerate([129, *(1 + x for x in r["marks"]), 130]))
    expected = [(i, w if r["prefix"][i] == char else 128 * w + 2) for i, w in expected]
    assert read(text) == expected, r["input"][:55]
    port = ord(r["input"][0]) - 0xF9100
    if port < 1:
        if "source" in r and "lua" not in samples:
            assert read(text, other) == expected
            samples["lua"] = r["source"]
        continue
    selectors[port] += 1
    args = words([ord(c) - 0xF9000 for c in r["input"][1:]])
    output = words(r["marks"])
    if port not in samples:
        negative = read(text, other)
        assert not negative, (port, negative)
        samples[port] = dict(input=args, output=output, disabled=negative)
    if port == 19:
        hits.add(tuple(output))
    if port == 14:
        series.add(args[1])
    if port == 21 and output[:1] == [2]:
        assert not read(text, other)
        references[args[3]] = output
    if port == 23:
        measures[tuple(args[1:])] = output
assert set(selectors) == set(range(1, 28)), selectors
assert {90, 17, 13, 30} <= series
assert references[10] == [2, 9] and references[11] == [2, 10]
assert measures[(10,)] == [9]
assert measures[2, 3] == [1, 2] and measures[2, 3, 2, 3, 2] == [1, 2, 1, 2, 1]
summary = dict(
    sha256=sha(FONT),
    harfbuzz=hb.version_string(),
    selectors=selectors,
    series=sorted(series),
    disabled=len(samples) - 1,
    references=references,
    measures={str(k): v for k, v in measures.items()},
    frames={},
)
for f in frames["frames"]:
    display = (dest / (f["name"] + ".txt")).read_text()
    placements = []
    rectangles = []
    grants = [(r["x"], r["y"], r["x"] + r["input"]["width"], r["y"] + r["input"]["height"])
              for r in charts.get(f["name"], [])]
    ink = Counter()
    for g, c, x, y in positions(font, display, shape(display)):
        placements.append([g.codepoint, x, y])
        # Use the actual outlines after substitution and positioning, not
        # the adapter's slope, bleed or cap constants. The baseline tick
        # is a separate rectangular rule, checked in the pixel comparison.
        if grants and (family := chart_family(c)):
            dx, dy, w, h = font.get_glyph_extents(g.codepoint)
            left, top = x + dx / 16, y - dy / 16
            right, bottom = left + w / 16, top - h / 16
            assert any(a <= left <= right <= b and t <= top <= bottom <= u
                       for a, t, b, u in grants), (f["name"], hex(c), left, top, right, bottom, grants)
            ink[family] += 1
        if 0xF9200 < c < 0xF9280:
            marker = (c - 0xF9200, x, y)
        if c == 0xF9200:
            rect = (*marker, x, y)
            assert rect in hits
            rectangles.append(rect)
    assert rectangles == [
        (ord(t["key"]), t["x"], t["y"], t["x"] + t["w"], t["y"] + t["h"])
        for t in f["targets"]
    ]
    # Trace the platform output all the way to native contour glyphs,
    # including duplicate uses of a path for fill and stroke.
    available = Counter(map(tuple, placements))
    checked = 0
    for chart in charts.get(f["name"], []):
        for record in chart["records"]:
            if record["kind"] == "path":
                for dx, dy, depth, index in record["points"]:
                    address = record["ink"] * 256 + index
                    glyph = font.get_nominal_glyph(address)
                    key = (glyph, chart["x"] + dx, chart["y"] + record["y"] + dy / 4)
                    assert available[key], (f["name"], key)
                    available[key] -= 1
                    checked += 1
    if f["name"] in ("bounds/work", "bounds/filtered", "bounds/all", "bounds/inset"):
        assert set(ink) == {"fill", "stroke", "solid", "wash"} and checked == ink["fill"] + ink["stroke"]
    if f["name"] == "bounds/clear":
        assert not ink
    data = json.dumps(placements).encode()
    (dest / (f["name"] + "-glyphs.json")).write_bytes(data)
    summary["frames"][f["name"]] = dict(
        hits=len(rectangles), glyphs=len(placements), sha256=sha(data), chartPoints=checked, chartInk=ink
    )
for name, data in [("layout-replay", summary), ("layout-controls", samples)]:
    (dest / (name + ".json")).write_text(json.dumps(data, indent=2))
print(summary)
