"""Canvas exposes metrics, not glyph IDs. An optional trailing selector
projects seven consecutive layout symbols onto four ink extents and one
advance. Plain shaping keeps all out* markers for independent inspection.
"""

import sys
from pathlib import Path

from fontTools.pens.ttGlyphPen import TTGlyphPen
from lex import COLORS, KEY, QUERY, STYLES, numbered_actions
from machine import bank

OUT = bank("out", 128)


def display(a):
    a.ink = {}
    a.colors = {}

    def add(name, width=0, glyph=None):
        a.gid(name)
        a.metrics[name] = width
        if glyph is not None:
            a.ink[name] = glyph
        return name

    # These tiny measurement outlines are never painted.
    extent = []
    for j in range(4):
        row = {}
        for i, g in enumerate(OUT):
            x, y = [(-(i + 1), 1), (1, i + 1), (i + 1, 1), (1, -(i + 1))][j]
            x, y = x * 16, y * 16
            pen = TTGlyphPen(None)
            pen.moveTo((0, 0))
            for pt in [(0, y), (x, y), (x, 0)]:
                pen.lineTo(pt)
            pen.closePath()
            row[g] = add(f"extent{j}.{i}", 0, pen.glyph())
        extent.append(a.change(row))
    big = add("unit", 49152)
    part = add("part", 16384)
    extent.append(a.change({g: [big] * (i // 3) + [part] * (i % 3) for i, g in enumerate(OUT)}))
    for j in (128, 1):
        extent.append(
            a.change({g: add(f"advance{j}.{i}", j * i + int(j == 1)) for i, g in enumerate(OUT)})
        )
    # Count complete groups from the start, then point to the selected one.
    slots = bank("slot", len(QUERY))
    req = bank("request", len(QUERY))
    # Duplicate registrations invalidate the entire frame, even before
    # the first input. Mark filtering compares each key independently.
    actions = bank("action", len(KEY))
    invalidate = a.change(dict.fromkeys(actions, "duplicate"))
    for action in actions:
        a.context([([actions, actions], [(0, invalidate)])], visible=[action], repeat=1)
    a.context(
        [(["H", "halt"], [(0, a.change({"H": "complete"}))])],
        visible=["H", "halt", "duplicate"],
        repeat=1,
    )
    # Share row and column lookups for the 128 selector values. The
    # intermediate row exists only inside this contextual substitution.
    selectors = numbered_actions(a, "complete", req)
    a.context(
        [(["complete", q], [(0, row), (0, col)]) for q, (row, col) in zip(QUERY, selectors)],
        visible=["complete", *QUERY],
        repeat=1,
    )
    a.context(
        [([req, "halt"], [(1, a.change({"halt": ["halt", *([OUT[0]] * 7)]}))])],
        visible=[*req, "halt"],
        repeat=1,
    )
    a.change({q: [q, slots[0]] for q in req}, repeat=1)
    # First delimit each complete seven-symbol group, then number
    # only those boundaries. A selector past the end cannot wrap to
    # zero. These marks have no width and leave each out glyph intact.
    boundary = "pendingSlot"
    a.context(
        [
            (
                [OUT],
                [(0, a.change({g: [g, boundary] for g in OUT}))],
                [*([OUT] * 6), [slots[0], boundary]],
                [],
            )
        ],
        visible=[slots[0], boundary, *OUT],
        repeat=1,
    )
    numbers = numbered_actions(a, boundary, slots[1:])
    a.context(
        [
            ([boundary], [(0, row), (0, col)], [prev], [])
            for prev, (row, col) in zip(slots, numbers)
        ],
        visible=[*slots, boundary],
        repeat=1,
    )
    actions = []
    select = a.change(dict.fromkeys(slots, "selected"))
    for q, s in zip(req, slots):
        k = a.context([([req, slots], [(1, select)])], visible=[q, s])
        actions.append(([q], [(0, k)]))
    a.context(actions, repeat=1)
    a.context(
        [(["selected", *([OUT] * 7)], list(reversed(list(enumerate(extent, 1)))))],
        visible=["selected", *OUT],
        repeat=1,
    )
    glyphs(a, add)
    from strip import strip

    strip(a, OUT, add)
    from native import native

    from typeset import typeset
    typeset(a, OUT)
    native(a, OUT, add)


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shaper"))
import ui


def text_metrics(style):
    size, _, _, height, _ = ui.STYLES[style]
    return height, round(height / 2 + size * 0.355)


def glyphs(a, add):
    # Reuse the dashboard's Geist geometry. All ink, including text, is
    # intrinsic COLR/CPAL. The host never selects a colour or a corner.
    def paint(cp, name, outline, color, advance=0):
        a.cmap[cp] = add(name, advance, outline)
        a.colors[name] = ui.COLORS["muted" if color == "mutedPaint" else color]

    for i, style in enumerate(STYLES):
        size, weight, color, _, tracking = ui.STYLES[style]
        for c in range(32, 127):
            glyph, width = ui.lettering(c, size, weight, tracking)
            paint(0xE000 + 128 * i + c, f"{style}.{c}", glyph, color, width)

    for i, (name, color, outline) in enumerate(ui.symbols()):
        paint(0xE4C0 + i, "icon." + name, outline, color, 256)

    from plots import plots

    plots(a, add, paint, ui, COLORS)

    # A second, much shorter native run requests one placement at a time.
    # Return a glyph address in the advance, and its four edge constraints
    # in the ink extents. Values from 64 up are relative to the far side.
    # No code, drawing commands or source fragments are passed to this port.
    from fontTools.pens.transformPen import TransformPen

    brushes = bank("brush", len(COLORS))
    params = bank("parameter", 128)
    for i, key in enumerate(params):
        a.cmap[0xE600 + i] = key
        a.gid(key)
    for i, key in enumerate(brushes, 1):
        a.cmap[0xE700 + i] = key
        a.gid(key)
    unit = 64
    addresses = []
    for i, color in enumerate(COLORS):
        row = []
        for j in range(5):
            address = 1152 + 5 * i + j
            if j == 0:
                outline = ui.tile(unit, unit)
            else:
                # Translate the quadrant into a common unit square.
                pen = TTGlyphPen(None)
                corner = ui.corner(unit, j - 1)
                corner.draw(
                    TransformPen(
                        pen, (1, 0, 0, 1, 1024 if j in (2, 3) else 0, -1024 if j in (3, 4) else 0)
                    ),
                    None,
                )
                outline = pen.glyph()
            paint(0xE000 + address, f"{color}.part{j}", outline, color)
            row.append(add(f"address{address}", 16 * address))
        addresses.append(row)

    # Shape geometry is a font property. Each cell has (left, top, right,
    # bottom) pinned to the near or far edge of the allocated rectangle.
    # The field value is saturated to the supported corner family here.
    cells = [
        (0, 0, 3),
        (1, 0, 0),
        (2, 0, 4),
        (0, 1, 0),
        (1, 1, 0),
        (2, 1, 0),
        (0, 2, 2),
        (1, 2, 0),
        (2, 2, 1),
    ]
    from native import tiles

    tiles(a, OUT, add, cells, ui, COLORS)
    rules = []
    for i, (x, y, part) in enumerate(cells):
        slot = f"placement{i}"
        a.cmap[0xE500 + i] = slot
        position = {}
        for value, g in enumerate(params):
            inset = min(value, 16)
            # [near, near + d, far - d, far]. The +1 reserves zero for
            # an absent ink extent (and makes the side unambiguous).
            anchors = [1, 1 + inset, 65 + inset, 65]
            position[g] = [
                f"extent{side}.{anchors[k] - 1}" for side, k in enumerate([x, y, x + 1, y + 1])
            ]
        select = a.change({g: row[part] for g, row in zip(brushes, addresses)})
        rules.append(([slot, params, brushes], [(2, select), (1, a.change(position))]))
    a.context(rules, repeat=1)
    a.cmap[0xE500 + len(cells)] = add("placements.end")
