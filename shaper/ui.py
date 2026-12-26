"""Geist sizes, icons, solid tiles and sloped edges for the in-font layout library."""

from functools import lru_cache
from math import atan2, cos, pi, sin
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.tables.C_O_L_R_ import LayerRecord
from fontTools.ttLib.tables.C_P_A_L_ import Color
from fontTools.varLib.instancer import instantiateVariableFont

UNIT = 16
COLORS = dict(
    ink="#141414",
    muted="#66666b",
    paper="#ffffff",
    panel="#fafafa",
    tint="#f0f0f1",
    border="#e3e3e5",
    shade="#f4f4f5",
    accent="#acacb0",
    graphite="#474750",
    silver="#acb3be",
)
# size, weight, color, line height, tracking (px)
STYLES = dict(
    body=(14, 420, "ink", 20, 0),
    muted=(14, 410, "muted", 20, 0),
    small=(12.5, 490, "muted", 18, 0),
    badge=(12, 570, "ink", 16, 0),
    medium=(14, 540, "ink", 20, 0),
    inverse=(13, 540, "paper", 18, 0),
    title=(16, 560, "ink", 22, -0.2),
    brand=(16, 660, "ink", 22, -0.25),
    large=(30, 610, "ink", 38, -0.85),
)


@lru_cache(None)
def geist(weight):
    return instantiateVariableFont(TTFont("font/sources/Geist.ttf"), {"wght": weight})


def lettering(ch, size, weight, tracking):
    face = geist(weight)
    scale = size * UNIT / face["head"].unitsPerEm
    name = face.getBestCmap()[ch]
    pen = TTGlyphPen(None)
    outline = DecomposingRecordingPen(face.getGlyphSet())
    face.getGlyphSet()[name].draw(outline)
    outline.replay(TransformPen(pen, (scale, 0, 0, scale, 0, 0)))
    return pen.glyph(), round(face["hmtx"][name][0] * scale + tracking * UNIT)


def arc(x, y, radius, start, end):
    return [
        (x + radius * cos(a), y + radius * sin(a))
        for a in (start + (end - start) * i / 16 for i in range(17))
    ]


def contour(pen, points):
    for i, (x, y) in enumerate(points):
        (pen.lineTo if i else pen.moveTo)((round(x * UNIT), round(-y * UNIT)))
    pen.closePath()


def tile(w, h, bleed=0):
    pen = TTGlyphPen(None)
    contour(pen, [(-bleed, 0), (w + bleed, 0), (w + bleed, h), (-bleed, h)])
    return pen.glyph()


def corner(radius, index):
    pen = TTGlyphPen(None)
    start = index * pi / 2
    contour(pen, [(0, 0), *arc(0, 0, radius, start, start + pi / 2)])
    return pen.glyph()


BLEED = 0.4375  # Keep adjacent opaque strips joined at fractional zoom.


def edge(width, rise, stroke):
    """A chord with round caps, or the triangle immediately below it."""
    pen = TTGlyphPen(None)
    if stroke:
        angle = atan2(-rise, width) + pi / 2
        contour(
            pen,
            arc(0, 0, 0.72, angle, angle + pi)
            + arc(width, -rise, 0.72, angle + pi, angle + 2 * pi),
        )
    else:
        # A pixel of overlap with the solid tiles below fractional endpoints.
        bottom = max(0, -rise) + 1
        contour(
            pen,
            [
                (-BLEED, 0), (0, 0), (width, -rise), (width + BLEED, -rise),
                (width + BLEED, bottom), (-BLEED, bottom),
            ],
        )
    return pen.glyph()


def symbols():
    # Coordinates on a 16px square. Stroked lines have round joins and ends.
    def line(*points, stroke=1.35):
        for (x, y), (u, v) in zip(points, points[1:]):
            a = atan2(v - y, u - x) + pi / 2
            contour(
                pen,
                arc(x, y, stroke / 2, a, a + pi)
                + arc(u, v, stroke / 2, a + pi, a + 2 * pi),
            )

    def rect(x, y, w, h, r=1.2, stroke=1.35):
        for d in (0, stroke):
            if w <= 2 * d or h <= 2 * d:
                return
            points = []
            for i, (cx, cy) in enumerate(
                (
                    (x + w - r, y + h - r),
                    (x + r, y + h - r),
                    (x + r, y + r),
                    (x + w - r, y + r),
                )
            ):
                points.extend(arc(cx, cy, max(0, r - d), i * pi / 2, (i + 1) * pi / 2))
            contour(pen, points[::-1] if d else points)

    def ring(x, y, r, stroke=1.35):
        rect(x - r, y - r, 2 * r, 2 * r, r, stroke)

    def finish(name, color="ink"):
        nonlocal pen
        glyph = pen.glyph()
        pen = TTGlyphPen(None)
        return name, color, glyph

    pen = TTGlyphPen(None)
    rect(0.8, 1.5, 14.4, 13, 2.4)
    line((5.9, 2.4), (5.9, 13.4))
    yield finish("panel")
    ring(8, 8, 7.6, 1.6)
    line((4.8, 5.4), (6.3, 4.4), (8, 4.1), (9.7, 4.4), (11.2, 5.4), stroke=1.6)
    yield finish("orbit")
    for direction, name in [(1, "up"), (-1, "down")]:

        def p(x, y):
            return x, 8 + (y - 8) * direction

        line(p(1.6, 11.4), p(6.1, 6.9), p(9.1, 9.9), p(14.4, 4.6))
        line(p(10, 4.6), p(14.4, 4.6), p(14.4, 9))
        yield finish(name)
    ring(8, 8, 6.8)
    ring(8, 8.5, 1.8)
    line((9.3, 7.2), (11.6, 4.9))
    yield finish("gauge")
    for y in (2, 9):
        rect(1, y, 5, 5, 1.1)
        line((8.5, y + 1), (14.3, y + 1))
        line((8.5, y + 4), (12, y + 4))
    yield finish("list")
    for x, h in ((1.2, 6), (5.3, 12), (9.4, 9)):
        rect(x, 14 - h, 5.4, h, 1.2)
    yield finish("bars")
    line(
        (2.3, 3),
        (6.3, 3),
        (8.2, 5),
        (13.7, 5),
        (14.3, 5.7),
        (14.3, 12.4),
        (13.5, 13.2),
        (2.5, 13.2),
        (1.7, 12.4),
        (1.7, 3.8),
        (2.3, 3),
    )
    yield finish("folder")
    ring(6.1, 4.8, 3.2)
    line(
        (1.5, 14),
        (1.5, 12),
        (2.4, 10.8),
        (3.8, 10.1),
        (8.4, 10.1),
        (9.8, 10.8),
        (10.7, 12),
        (10.7, 14),
    )
    line((11, 2.5), (12.4, 3.4), (12.7, 5), (12.2, 6.4), (11, 7.1))
    line((12.6, 10.2), (14.3, 11.8), (14.3, 14))
    yield finish("users")
    for y in (4, 8, 12):
        line(
            (2.5, y),
            (3.2, y + 1),
            (5, y + 1.6),
            (8, y + 1.9),
            (11, y + 1.6),
            (12.8, y + 1),
            (13.5, y),
        )
    line(
        (2.5, 12),
        (2.5, 4),
        (3.2, 3),
        (5, 2.4),
        (8, 2.1),
        (11, 2.4),
        (12.8, 3),
        (13.5, 4),
        (13.5, 12),
    )
    yield finish("database")
    rect(2.4, 1, 11.2, 14, 2)
    line((5.6, 5), (10.4, 5))
    line((5.6, 8), (10.4, 8))
    line((5.6, 11), (8.6, 11))
    yield finish("file")
    for x in (3, 8, 13):
        ring(x, 8, 1.1)
    yield finish("more", "muted")
    rect(1.3, 2.7, 13.4, 12, 2.3)
    line((2, 6.4), (14, 6.4))
    for x in (5, 11):
        line((x, 1.3), (x, 4))
    yield finish("calendar", "paper")


def install(font):
    cmap = {}
    palette = font["CPAL"]
    color_ids = {}

    def paint(name, value):
        color_ids[name] = palette.numPaletteEntries
        palette.numPaletteEntries += 1
        for colors in palette.palettes:
            colors.append(Color.fromHex(value))

    for name, value in COLORS.items():
        paint(name, value)

    def add(name, glyph, color=None, width=0):
        name = "ui." + name
        cp = 0xE300 + len(cmap)
        assert cp <= 0xF8FF
        cmap[cp] = name
        glyph.recalcBounds(font["glyf"])
        font["glyf"][name] = glyph
        font["hmtx"][name] = (width, glyph.xMin)
        if color:
            font["COLR"].ColorLayers[name] = [LayerRecord(name, color_ids[color])]
        return cp

    # Store only font metrics and the shared library, never the input program.
    frame = add("frame", TTGlyphPen(None).glyph())
    data = [
        f"local unit, marker = {UNIT}, {frame}",
        "local styles, icons, paints = {}, {}, {}",
    ]
    for style, (size, weight, color, height, tracking) in STYLES.items():
        for ch in range(32, 127):
            glyph, width = lettering(ch, size, weight, tracking)
            cp = add(f"{style}.{ch:02X}", glyph, color, width)
        baseline = round(height / 2 + size * 0.355)
        data.append(f"styles.{style} = {{{cp - 126},{height},{baseline}}}")
    for name, color, glyph in symbols():
        data.append(f"icons.{name} = {add('icon.' + name, glyph, color)}")
    for color in COLORS:
        data.append(f"paints.{color} = {frame + len(cmap)}")
        bleed = BLEED if color in ("graphite", "silver") else 0
        for i in range(11):
            for j in range(11):
                add(f"{color}.{i}.{j}", tile(2**i, 2**j, bleed), color)
        for r in range(1, 17):
            for i in range(4):
                add(f"{color}.r{r}.{i}", corner(r, i), color)
    # Close to horizontal, keep quarter-pixel precision. Steeper slopes can
    # use shorter chords. Nothing here depends on a page, dates or samples.
    data.append("local edges = {}")
    for width, limit in ((2, 192), (4, 32), (8, 16)):
        rises = [i / 4 for i in range(1, 17)] + list(range(5, limit + 1))
        data.append(f"edges[{width}] = {{ limit = {limit} }}")
        for color in ("graphite", "silver", "ink", "muted"):
            center = frame + len(cmap) + len(rises)
            data.append(f"edges[{width}].{color} = {center}")
            for rise in [-r for r in reversed(rises)] + [0] + rises:
                add(
                    f"edge.{color}.{width}.{int(rise * 4)}",
                    edge(width, rise, color in ("ink", "muted")),
                    color,
                )
    # Translucent tiles must abut, unlike the overlapping solid ones.
    levels = 48
    data.append(f"local wash, levels = {frame + len(cmap)}, {levels}")
    for i in range(levels):
        name = f"wash.{i}"
        paint(name, f"#ffffff{round(225 * i / (levels - 1)):02x}")
        for power in range(1, 11):
            add(f"{name}.{power}", tile(2**power, 4), name)
    font.setGlyphOrder(font["glyf"].glyphOrder)
    for table in font["cmap"].tables:
        if table.isUnicode():
            table.cmap.update(cmap)
    font["LUI "] = newTable("LUI ")
    font["LUI "].data = ("\n".join(data) + "\n").encode() + Path(__file__).with_name(
        "layout.lua"
    ).read_bytes()
