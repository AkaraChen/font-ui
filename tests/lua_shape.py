"""Replay browser captures in HarfBuzz, with no JS, Lua or browser involved."""

import json
from io import BytesIO
from pathlib import Path
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

out = Path("test-results")
ttf = Path("web/fonts/PortableUI.ttf")
woff = TTFont(ttf.with_suffix(".woff2"))
woff.flavor = None
buf = BytesIO()
woff.save(buf)
fonts = [hb.Font(hb.Face(data)) for data in (ttf.read_bytes(), buf.getvalue())]
for font in fonts:
    font.set_variations({"PADX": 20})


def shape(font, text, replay):
    b = hb.Buffer()
    b.add_str(text)
    b.guess_segment_properties()
    hb.shape(font, b, {"ss01": replay, "calt": True})
    return [
        (g.cluster, font.glyph_to_string(g.codepoint), p.x_advance)
        for g, p in zip(b.glyph_infos, b.glyph_positions)
    ]


def wire(row, events, focus):
    # Reconstruct the run independently. No event counts, no computed labels.
    cap = 0x251C if row["id"] == focus else 0x251A
    prefix, op, suffix = row["label"]
    digits = [0x2540, 0x2550 + op["initial"] // 10, 0x2560 + op["initial"] % 10]
    adds = [0x2570 + step for step in op["add"]]
    tape = [0x2580 + "ABCD".index(event) for event in events]
    word = "".join(map(chr, digits + adds + tape))
    return (chr(cap) + prefix + word + suffix + chr(cap + 1)).replace(" ", "─")


cases = json.loads((out / "lua.json").read_text())
print("HarfBuzz", hb.version_string(), "TTF + WOFF2")
for case in cases:
    program, events = case["program"], case["events"]
    lines = [wire(row, events, case["focus"]) for row in program]
    assert "\n".join(lines) == case["text"]
    for enabled in (True, False):
        results = []
        for row, line in zip(program, lines):
            glyphs = shape(fonts[0], line, enabled)
            assert glyphs == shape(fonts[1], line, enabled)
            group = "actionFocus" if row["id"] == case["focus"] else "action"
            assert glyphs[0][1] == group and glyphs[-1][1] == group + ".end"
            assert all(
                name.startswith(group + ".") and w > 0 for _, name, w in glyphs[1:-1]
            )
            label = "".join(chr(int(g.split(".")[1], 16)) for _, g, _ in glyphs[1:-1])
            results.append(dict(label=label.replace("─", " "), glyphs=glyphs))
        labels = [r["label"] for r in results]
        if enabled == case["enabled"]:
            assert labels == case["expected"], case["name"]
        if not enabled:
            for (prefix, op, suffix), label in zip(
                (r["label"] for r in program), labels
            ):
                assert label == prefix + str(op["initial"]) + suffix
        case["on" if enabled else "off"] = results
        if case["name"] == "aba":
            # Use these same input characters in a standalone FreeType renderer.
            face = ImageFont.truetype(str(ttf), 32, layout_engine=ImageFont.Layout.RAQM)
            face.set_variation_by_axes([20])
            image = Image.new("RGBA", (260, 240), "white")
            for i, line in enumerate(lines):
                ImageDraw.Draw(image).text(
                    (22, 12 + i * 104),
                    line,
                    font=face,
                    features=["calt", "ss01" if enabled else "-ss01"],
                    embedded_color=True,
                )
            image.save(out / ("hb-on.png" if enabled else "hb-off.png"))
    print(case["name"], *[[r["label"] for r in case[key]] for key in ("on", "off")])
inputs = {case["name"]: case["text"] for case in cases}
assert inputs["aba"] == inputs["disabled"]
(out / "lua-glyphs.json").write_text(json.dumps(cases, indent=2, ensure_ascii=False))


# Exercise every one-digit operand in each dispatch slot, through carry boundaries.
for initial in (0, 9, 10, 90, 99):
    for slot in "ABCD":
        for step in range(10):
            add = [step if name == slot else 0 for name in "ABCD"]
            row = dict(id="A", label=["X", dict(initial=initial, add=add), "!"])
            line = wire(row, slot * 64, None)
            expected = "┚X" + str(initial + 64 * step) + "!┛"
            actual = shape(fonts[0], line, True)
            assert [g[1:] for g in actual] == [g[1:] for g in shape(fonts[0], expected, False)]
print("PASS 200 full-length tapes, including zero and carries across 100")
