"""One fixed-pitch cell per output byte. The advance of each row is 11.4em.
GPOS stacks the ink, leaving a measurable advance per hit target."""

from copy import deepcopy

from components import LIMIT, SLOTS
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables.C_O_L_R_ import LayerRecord
from fontTools.ttLib.tables.C_P_A_L_ import Color
from machine import BODY, group, tile

CELLS = LIMIT + 3
WIDTH = 2400 + 600 * CELLS
LOW, HIGH = -1000, 1750
PITCH = HIGH - LOW + 650
STYLES = ["line", "focus", "down"]


def row(i, style="line"):
    return [
        f"{style}{i}.begin",
        *[f"{style}{i}.{tile(c)[7:]}" for c in BODY],
        f"{style}{i}.pad",
        f"{style}{i}.end",
    ]


def artwork(font):
    glyf = font["glyf"]
    # Measurement alphabet. The Web adapter measures advances, never ink or
    # source tokens. PUA keys are outside the accepted ASCII program alphabet.
    for i, size in enumerate([WIDTH, HIGH - LOW, PITCH]):
        name = f"metric{i}"
        glyf[name] = TTGlyphPen(None).glyph()
        font["hmtx"][name] = (size, 0)
        for cmap in font["cmap"].tables:
            if cmap.isUnicode():
                cmap.cmap[0xE000 + i] = name
    for name, low, high in [
        ("bg", LOW, HIGH),
        ("top", HIGH, HIGH + 125),
        ("bottom", LOW - 125, LOW),
    ]:
        pen = TTGlyphPen(None)
        pen.moveTo((-50, low))
        for point in [(-50, high), (650, high), (650, low)]:
            pen.lineTo(point)
        pen.closePath()
        glyf["cell" + name] = pen.glyph()
        font["hmtx"]["cell" + name] = (0, -50)
    palette = font["CPAL"]
    down = palette.numPaletteEntries
    palette.numPaletteEntries += 1
    for colors in palette.palettes:
        colors.append(Color.fromHex("#1648b5"))
    layers = font["COLR"].ColorLayers
    for i in SLOTS:
        for style in STYLES:
            focus = style == "focus"
            bg = down if style == "down" else 1
            for glyph in row(i, style):
                kind = glyph.split(".")[1]
                if kind in ("begin", "end"):
                    source = ("actionFocus" if focus else "action") + (
                        ".end" if kind == "end" else ""
                    )
                    layers[glyph] = [
                        LayerRecord(r.name, bg if r.colorID == 1 else r.colorID)
                        for r in layers[source]
                    ]
                else:
                    source = "entry." + ("2500" if kind == "pad" else kind)
                    ink = layers[source][-1].name
                    halo = (
                        [LayerRecord("celltop", 6), LayerRecord("cellbottom", 6)] if focus else []
                    )
                    layers[glyph] = halo + [LayerRecord("cellbg", bg), LayerRecord(ink, 2)]
                glyf[glyph] = deepcopy(glyf[source])
                font["hmtx"][glyph] = font["hmtx"][source]


def layout(m, write, numbers):
    # First measure each label in the glyph stream, then pad both sides.
    start = m.array("leftCap", len(SLOTS))
    end = "rightCap"
    count = m.array("length", CELLS + 1)
    pad = m.mark("fill")
    m.lookup(
        "Numbers", [f"sub {group(numbers)} by {group(write[BODY.index(c)] for c in '0123456789')};"]
    )
    m.lookup(
        "Measure",
        [
            f"sub {group(start)} " + (group(write) + " ") * n + f"{end}' by {count[n]};"
            for n in range(1, CELLS + 1)
        ],
        start + write + [end],
    )
    rules, expand = [], []
    for n in range(1, CELLS + 1):
        left = (CELLS - n) // 2
        for g in start:
            tag = m.mark(f"{g}len{n}")
            rules.append(f"sub {g}' {count[n]} by {tag};")
            expand.append(f"sub {tag} by {g} " + (pad + " ") * left + ";")
        expand.append(f"sub {count[n]} by " + (pad + " ") * (CELLS - n - left) + end + ";")
    m.lookup("Center", rules, start + count)
    m.lookup("Fill", expand)
    m.lookup("Caps", [f"sub {g} by {row(i)[0]};" for i, g in enumerate(start)])
    tiles = write + [pad, end]
    m.lookup(
        "Paint",
        [f"sub {group(row(i)[:-1])} {group(tiles)}' by {group(row(i)[1:])};" for i in SLOTS],
        tiles,
    )
    for i in SLOTS:
        for index, style in enumerate(STYLES[1:]):
            m.lookup(
                style + str(i),
                [f"sub {group(row(i))} by {group(row(i, style))};"],
                feature=f"ss{2 + i + index * len(SLOTS):02}",
            )
    m.features["kern"] = [
        f"pos {group(g for style in STYLES for g in row(i, style))} <{-WIDTH * i} {-PITCH * i} 0 0>;"
        for i in SLOTS
        if i
    ]
