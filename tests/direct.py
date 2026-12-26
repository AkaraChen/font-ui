"""Standalone shaping. Only source and an optional raw Lua comment enter HB."""

import hashlib
import json
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

out = Path("test-results")
out.mkdir(exist_ok=True)
ttf = Path("web/fonts/LuaUI.ttf")
woff = ttf.with_suffix(".woff2")
sfnt = TTFont(woff)
sfnt.flavor = None
buf = BytesIO()
sfnt.save(buf)
fonts = [hb.Font(hb.Face(data)) for data in (ttf.read_bytes(), buf.getvalue())]
print("HarfBuzz", hb.version_string(), "woff2", hashlib.sha256(woff.read_bytes()).hexdigest())


def shape(font, source, **features):
    b = hb.Buffer()
    b.add_str(source)
    b.guess_segment_properties()
    hb.shape(font, b, features)
    return [
        (font.glyph_to_string(g.codepoint), p.x_advance, p.x_offset, p.y_offset)
        for g, p in zip(b.glyph_infos, b.glyph_positions)
    ]


def check(source, expected, **features):
    glyphs = shape(fonts[0], source, **features)
    assert glyphs == shape(fonts[1], source, **features)
    names = [name for name, w, _, _ in glyphs if w]
    if expected == "ERROR":
        assert names == [f"u{ord(c):04X}" for c in expected], names
    else:
        assert names[0] == "action" and names[-1] == "action.end", names
        label = "".join(chr(int(g.split(".")[1], 16)) for g in names[1:-1])
        assert label.replace("─", " ") == expected, label
    assert not any(n.startswith("action") for n, *_ in shape(fonts[0], source, calt=False))
    print(source[:52], "→", expected)
    return {"source": source, "glyphs": glyphs, "expected": expected}


results = []
for source, value in [
    ('return Button{label="Score "..(2+3)}', "Score 5"),
    ('return Button { label = "Try++ " .. (7 * 8) }', "Try++ 56"),
    ('return Button{label="Bad "..(1-2)}', "ERROR"),
    ('returnButton{label="Bad "..(1+2)}', "ERROR"),
]:
    results.append(check(source, value))
(out / "expressions.json").write_text(json.dumps(results, indent=2))


def native(source, events):
    from subprocess import check_output

    return check_output(
        ["dist/complete/src/lua", "tests/oracle.lua", events], input=source, text=True
    ).splitlines()


def run(name, source, events):
    wire = source + "--" + events
    trace = {"name": name, "text": wire, "source": source, "events": events}
    for enabled in (True, False):
        glyphs = shape(fonts[0], wire, liga=enabled)
        if enabled:
            assert glyphs == shape(fonts[0], wire), "defaults differ"
        assert glyphs == shape(fonts[1], wire, liga=enabled)
        labels = []
        for g, w, x, y in glyphs:
            if not w:
                continue
            index = len(labels)
            assert g.startswith(f"line{index}."), (name, g)
            assert (x, y) == (-11400 * index, -3400 * index)
            if g.endswith(".begin"):
                label = ""
            elif g.endswith(".end"):
                labels.append(label)
            elif not g.endswith(".pad"):
                label += chr(int(g.split(".")[1], 16)).replace("─", " ")
        assert sum(g[1] for g in glyphs) == 11400 * len(labels)
        expected = native(wire, events if enabled else "")
        assert labels == expected, (name, wire, labels, expected)
        trace["on" if enabled else "off"] = {
            "native": expected,
            "observed": labels,
            "glyphs": glyphs,
        }
    print(name, events, trace["on"]["observed"], trace["off"]["observed"])
    assert not any(n.startswith("line") for n, *_ in shape(fonts[0], wire, calt=False))
    return trace


sample = Path("web/direct.lua").read_text()
change = sample.replace(
    "return Button", "local by = count == 1 and 5 or step return Button"
).replace("count + step", "count + by")
label = sample.replace('"Count "', '(count == 1 and "One " or "Count ")')
both = change.replace("== 1", "== 7").replace('"Count "', '(count == 7 and "Seven " or "N ")')
renamed = (
    sample.replace("Counter", "Meter")
    .replace("count", "score")
    .replace("step", "k")
    .replace("= 0", "= 12")
    .replace('"Count "', '"Points + "')
    .replace("Meter(1)", "Meter(4)")
    .replace("Meter(5)", "Meter(8)")
    .replace("a(), b()", "b(), a()")
)
third = (
    sample.replace("a, b =", "a, b, c =")
    .replace("Counter(5)", "Counter(5), Counter(7)")
    .replace("a(), b()", "c(), b(), a()")
)
one = sample.replace(", b =", " =").replace(", Counter(5)", "").replace(", b()", "")
shared = sample.replace("a(), b()", "a(), b(), a()")
cases = [
    ("initial", sample, ""),
    ("independent", sample, "ABA"),
    ("label", label, "A"),
    ("dynamic", change, "AA"),
    ("late", both, "A" * 7),
    ("after", both, "A" * 8),
    ("later", label.replace("== 1", "== 37"), "A" * 37),
    ("renamed", renamed, "ABA"),
    ("three", third, "CABAA"),
    ("shared", shared, "CBA"),
    ("one", one, "AAA"),
    ("duplicate", Path("web/direct/share.lua").read_text(), "CAB"),
    ("zero", both.replace("== 7", "== 0").replace("and 5", "and 0"), "ABA"),
    ("names", sample.replace("Counter", "F").replace("step", "x").replace("count", "y"), "AB"),
    ("text", sample.replace("Count ", "end .--!=() "), "AB"),
    ("limit", one.replace("= 0", "= 99").replace("Counter(1)", "Counter(9)"), "A" * 48),
]
traces = [run(*case) for case in cases]
rejections = []
for wire in [
    sample.replace("= 0", "= 1  2"),
    sample + "--C",
    sample + "--" + "A" * 49,
    sample.replace("b()", "x()"),
    sample.replace("Counter", "UnsupportedName"),
    sample.replace("step", "count"),
    sample.replace("count = count +", "count = step +"),
    sample.replace("= 0", "= 0return"),
    both.replace("count + by", "count + step"),
    both.replace("by", "step"),
    both.replace("count == 7", "step == 7"),
    sample.replace("count + step", "count + count"),
    sample.replace("a, b", "a, a"),
    sample.replace("Counter(5)", "Meter(5)"),
    sample.replace("Counter(5)", "Counter(10)"),
    sample.replace("count + step", "count * step"),
    sample.replace("= 0", "= 100"),
    sample.replace("Count ", "1234567890123"),
    sample.replace("a, b =", "a ="),
    sample.replace(", Counter(5)", ""),
    sample.replace("count = count", "a = count"),
]:
    rejections.append(check(wire, "ERROR"))
(out / "errors.json").write_text(json.dumps(rejections, indent=2))
(out / "direct.json").write_text(json.dumps(traces, indent=2))

# A separate pixel oracle for Chromium. Use literal glyphs from the real Lua
# output, with all substitution rules removed from this test-only font.
if __name__ == "__main__":
    del sfnt["GSUB"]
    glyphs = [g for g in sfnt.getGlyphOrder() if g.startswith(("line", "focus", "down"))]
    mapping = {g: 0xE000 + i for i, g in enumerate(glyphs)}
    for table in sfnt["cmap"].tables:
        if table.isUnicode():
            table.cmap.update({v: k for k, v in mapping.items()})
    sfnt.save(out / "literal.ttf")
    (out / "literal.json").write_text(json.dumps(mapping))
    import sys

    if len(sys.argv) > 1:
        captures = json.loads(Path(sys.argv[1]).read_text())
        results = []
        for c in captures:
            assert c["text"] == c["source"] + "--" + c["events"]
            r = run(c["name"], c["source"], c["events"])
            assert r["on" if c["enabled"] else "off"]["observed"] == c["labels"]
            results.append(r)
        (out / "replayed.json").write_text(json.dumps(results, indent=2))
