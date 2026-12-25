"""Portable UI. All coordinates, including line spacing, are in 1/1000 em."""

import events
from pathlib import Path
from tempfile import TemporaryDirectory
from fontTools.colorLib.builder import buildCOLR, buildCPAL
from fontTools.designspaceLib import (
    DesignSpaceDocument,
    AxisDescriptor,
    SourceDescriptor,
)
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont
from fontTools.varLib import build
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).resolve().parent
DEST = HERE.parent / "web" / "fonts"
INK, BLUE, WHITE, EDGE, MUTED, RED, HALO, SELECT = range(8)
PALETTE = [
    "192335",
    "2064ef",
    "ffffff",
    "bdc7d6",
    "727f94",
    "cd304b",
    "c6dbff",
    "c4ddff",
]
LOW, HIGH, R = -1000, 1750, 500
CELL = 600
EPOCH = 3800000000


def rounded(x, y, w, h, r):
    # Two quadratic segments per quarter arc.
    p = TTGlyphPen(None)
    p.moveTo((x + r, y))
    for cx, cy, u, v in [
        (x + r, y + r, 0, -1),
        (x + r, y + h - r, -1, 0),
        (x + w - r, y + h - r, 0, 1),
        (x + w - r, y + r, 1, 0),
    ]:

        def point(a, b):
            return round(cx + r * (a * u + b * v)), round(cy + r * (a * v - b * u))

        p.lineTo(point(1, 0))
        p.qCurveTo(point(1, 0.4142), point(0.7071, 0.7071))
        p.qCurveTo(point(0.4142, 1), point(0, 1))
    p.closePath()
    return p.glyph()


def rect(x, y, w, h):
    p = TTGlyphPen(None)
    p.moveTo((x, y))
    for point in [(x, y + h), (x + w, y + h), (x + w, y)]:
        p.lineTo(point)
    p.closePath()
    return p.glyph()


def cap(width, right, inset, thickness=None):
    """Half a rounded box. A hollow path avoids painting over adjacent tiles."""
    p = TTGlyphPen(None)

    def point(x, y):
        return (width - x if right else x, y)

    def side(d, back=False):
        radius = R - d
        points = [point(width + 42, LOW + d), point(R, LOW + d)]
        for cy, v in [(LOW + R, -1), (HIGH - R, 1)]:
            arc = [
                point(R - round(radius * m), cy + v * round(radius * n))
                for m, n in [(0.4142, 1), (0.7071, 0.7071), (1, 0.4142), (1, 0)]
            ]
            if v == 1:
                arc = arc[::-1] + [point(R, HIGH - d)]
            points.extend(arc)
        points.append(point(width + 42, HIGH - d))
        if back:
            points.reverse()
        (p.lineTo if back else p.moveTo)(points[0])
        p.lineTo(points[1])
        p.qCurveTo(*points[2:4])
        p.qCurveTo(*points[4:6])
        p.lineTo(points[6])
        p.qCurveTo(*points[7:9])
        p.qCurveTo(*points[9:11])
        p.lineTo(points[11])

    side(inset)
    if thickness:
        side(inset + thickness, True)
    p.closePath()
    return p.glyph()


def check():
    p = TTGlyphPen(None)
    p.moveTo((232, 365))
    for point in [(313, 445), (493, 270), (818, 616), (900, 538), (496, 99)]:
        p.lineTo(point)
    p.closePath()
    return p.glyph()


def source(face, weight):
    f = TTFont(HERE / "sources" / (face + ".ttf"))
    return instantiateVariableFont(f, {"wght": weight}).getGlyphSet()


regular, medium, mono = (
    source("Geist", 450),
    source("Geist", 570),
    source("GeistMono", 430),
)
sources = {id(face): face.font.getBestCmap() for face in [regular, medium, mono]}
characters = [*range(33, 127), *range(161, 256), 0x20AC, 0x2019, 0x2014, 0x2500]
characters.remove(173)  # discretionary hyphen


def master(extra):
    glyphs, metrics, layers, cmap = {}, {}, {}, {}

    def put(name, outline, advance=0, cp=None):
        outline.recalcBounds(None)
        glyphs[name] = outline
        metrics[name] = (advance, getattr(outline, "xMin", 0))
        if cp is not None:
            cmap[cp] = name
        return name

    def color(name, width, parts, cp=None):
        # Keep a monochrome outline for hosts that inspect base glyph bounds.
        p = TTGlyphPen(None)
        layers[name] = []
        for i, (piece, tone) in enumerate(parts):
            if isinstance(piece, str):
                ref = piece
            else:
                ref = put(name + ".layer" + str(i), piece)
            glyphs[ref].draw(p, None)
            layers[name].append((ref, tone))
        put(name, p.glyph(), width, cp)

    empty = TTGlyphPen(None).glyph()
    put(".notdef", rect(100, 0, 400, 700), CELL)
    put("space", empty, 260, 32)
    put("gap", empty, 1420, 0x2502)

    for name, cp in events.controls():
        put(name, empty, 0, cp)

    def letter(face, cp, dy=0, scale=1):
        g = face[sources[id(face)][32 if cp == 0x2500 else cp]]
        p = TTGlyphPen(None)
        path = DecomposingRecordingPen(face)
        g.draw(path)
        path.replay(TransformPen(p, (scale, 0, 0, scale, 0, dy)))
        return p.glyph(), round(g.width * scale)

    # A contextual lookup carries the style from the left cap through the
    # run. A stop glyph, another control or the end of the line terminates it.
    classes = {"text": []}

    def add(group, name):
        classes.setdefault(group, []).append(name)

    for cp in characters:
        suffix = "%04X" % cp
        shape, width = letter(regular, cp)
        add("text", put("u" + suffix, shape, width, cp))
        for group, face, dy, scale, tone in [
            ("title", medium, -570, 0.91, INK),
            ("warning", regular, 560, 0.87, RED),
            ("action", medium, 0, 1, WHITE),
            ("actionFocus", medium, 0, 1, WHITE),
            ("entry", mono, 0, 1, INK),
            ("hint", mono, 0, 1, MUTED),
            ("active", mono, 0, 1, INK),
            ("invalid", mono, 0, 1, INK),
            ("invalidFocus", mono, 0, 1, INK),
        ]:
            name = group + "." + suffix
            shape, w = letter(face, cp, dy, scale)
            parts = []
            if group.startswith("action"):
                if group == "actionFocus":
                    parts.extend(
                        [(rect(-42, y, w + 84, 125), HALO) for y in (LOW - 125, HIGH)]
                    )
                bg = "action.bg." + str(w)
                if bg not in glyphs:
                    put(bg, rect(-50, LOW, w + 100, HIGH - LOW))
                parts.append((bg, BLUE))
            elif group not in ("title", "warning"):
                assert w == CELL
                parts += rails(group)
            color(name, w, parts + [(shape, tone)])
            add(group, name)

    for cp, name in [(0x2501, "blank"), (0x2503, "caret"), (0x2504, "selected")]:
        put(name, empty, CELL if name == "blank" else 0, cp)
        add("edit", name)
        for group in ("entry", "hint", "active", "invalid", "invalidFocus"):
            key = group + "." + name
            if name == "blank":
                color(key, CELL, rails(group))
            elif name == "caret":
                color(key, 0, [(rect(-46, -265, 92, 1230), BLUE)])
            else:
                color(key, 0, [(rect(0, -300, CELL, 1300), SELECT)])
            add(group, key)

    # A fullwidth Han character in a fallback face occupies one em. Two
    # brackets carry the rails and resume calt after the script boundary.
    for i, group in enumerate(("entry", "hint", "active", "invalid", "invalidFocus")):
        color(group + ".wide", 100, rails(group, 1100), 0x2530 + i * 2)
        color(group + ".resume", 100, rails(group, 100), 0x0180 + i)
    color("wideSelected", 0, [(rect(0, -300, 1200, 1300), SELECT)], 0x2505)

    for cp, name in [(0x2506, "title"), (0x2507, "warning")]:
        put(name, empty, 0, cp)

    for cp, group in enumerate(
        ("entry", "hint", "active", "invalid", "invalidFocus", "action", "actionFocus"),
        start=0,
    ):
        button = group.startswith("action")
        width = (1200 if button else 850) + extra
        for right in [0, 1]:
            pieces = []
            if group in ("active", "invalidFocus", "actionFocus"):
                pieces.append((cap(width, right, -125, 125), HALO))
            if button:
                pieces.append((cap(width, right, 0), BLUE))
            else:
                edge, stroke = border(group)
                pieces.append((cap(width, right, 0, stroke), edge))
            color(
                group + (".end" if right else ""),
                width,
                pieces,
                0x2510 + cp * 2 + right,
            )

    for radio in [0, 1]:
        for focused in [0, 1]:
            for on in [0, 1]:
                n = radio * 4 + focused * 2 + on

                def box(inset, tone):
                    return rounded(
                        40 + inset,
                        -190 + inset,
                        1080 - 2 * inset,
                        1080 - 2 * inset,
                        (540 if radio else 245) - inset,
                    ), tone

                parts = [box(-160, HALO)] if focused else []
                parts += [box(0, BLUE if on else EDGE)]
                if not on:
                    parts += [box(77, WHITE)]
                elif radio:
                    parts += [box(297, WHITE)]
                else:
                    parts += [(check(), WHITE)]
                color("choice" + str(n), 1710, parts, 0x2520 + n)

    f = FontBuilder(1000, isTTF=True)
    f.setupGlyphOrder(list(glyphs))
    f.setupCharacterMap(cmap)
    f.setupGlyf(glyphs)
    f.setupHorizontalMetrics(metrics)
    f.setupHorizontalHeader(ascent=2000, descent=-1250, lineGap=0)
    f.setupOS2(
        sTypoAscender=2000,
        sTypoDescender=-1250,
        sTypoLineGap=0,
        usWinAscent=2000,
        usWinDescent=1250,
        fsSelection=0xC0,
        version=4,
        sxHeight=520,
        sCapHeight=710,
    )
    f.setupNameTable(
        dict(
            familyName="Portable UI",
            styleName="Regular",
            psName="PortableUI-Regular",
            fullName="Portable UI Regular",
            version="Version 1.000",
            copyright="Copyright 2024 The Geist Project Authors. Copyright 2026 font-ui contributors.",
            licenseDescription="SIL Open Font License 1.1",
            licenseInfoURL="https://openfontlicense.org",
        )
    )
    f.setupPost()
    f.setupMaxp()
    font = f.font
    font["COLR"] = buildCOLR(layers, version=0, glyphMap=font.getReverseGlyphMap())
    font["CPAL"] = buildCPAL(
        [[tuple(c / 255 for c in bytes.fromhex(h + "ff")) for h in PALETTE]]
    )
    classes["input"] = classes["text"] + classes["edit"]
    declarations = "".join(
        "@%s = [%s];\n" % (key, " ".join(names)) for key, names in classes.items()
    )
    features = (HERE / "rules.fea").read_text().replace("# EVENT_RULES", "\n".join(events.rules()))
    addOpenTypeFeaturesFromString(font, declarations + features)
    font["head"].created = font["head"].modified = EPOCH
    return font


def border(group):
    if group.startswith("invalid"):
        return RED, 125
    return (BLUE, 125) if group == "active" else (EDGE, 62)


def rails(group, width=CELL):
    tone, stroke = border(group)
    bands = [(LOW, stroke, tone), (HIGH - stroke, stroke, tone)]
    if group in ("active", "invalidFocus"):
        bands += [(LOW - 125, 125, HALO), (HIGH, 125, HALO)]
    return [(rect(-42, y, width + 84, height), tone) for y, height, tone in bands]


def compile_font():
    doc = DesignSpaceDocument()
    doc.addAxis(
        AxisDescriptor(tag="PADX", name="Padding", minimum=0, default=0, maximum=100)
    )
    with TemporaryDirectory() as tmp:
        for i in [0, 100]:
            path = str(Path(tmp) / f"master{i}.ttf")
            master(i * 5).save(path)
            doc.addSource(
                SourceDescriptor(path=path, name=str(i), location={"Padding": i})
            )
        font, _, _ = build(doc)
        font.recalcTimestamp = False
        font["head"].created = font["head"].modified = EPOCH
        font.save(DEST / "PortableUI.ttf")
        font.flavor = "woff2"
        font.save(DEST / "PortableUI.woff2")


if __name__ == "__main__":
    compile_font()
