"""Resolve a three-symbol display record to one native glyph.

The selector is only a namespace. An operand is a magnitude character,
never a display address. Keep the shaping alphabet small enough to share
the face with Lua, even for the thousands of two-axis combinations.
"""

from lex import COLORS, KEYS, STYLES
from plots import edge, SLOPES, WASH


def assembly(a):
    tables = {}

    def add(family, first, second, cp):
        # These existing side bearings are output-only in the legacy
        # measurement protocol. Its next glyph is never a magnitude.
        if family not in tables:
            a.cmap[0x100000 + family] = f"extent0.{len(tables)}"
        selector = a.cmap[0x100000 + family]
        key = (selector, a.cmap[0xEA00 + first], a.cmap[0xEA00 + second])
        bank = tables.setdefault(family, {})
        assert key not in bank
        bank[key] = a.cmap[cp]

    for bank in range(len(STYLES)):
        for c in range(32, 127):
            add(32 + bank, c, 0, 0xE000 + 128 * bank + c)
    for i in [0, *map(ord, KEYS)]:
        add(3986, i, 0, 0xF9200 + i)
    for cp, name in list(a.cmap.items()):
        if name.startswith("icon."):
            add(228, cp - 0xE400, 0, cp)
    for ink in range(1, len(COLORS) + 1):
        base = 0xF4000 + 256 * (ink - 1)
        for corner in range(128, 192):
            add(3903 + ink, corner, 0, base + corner)
        for x in range(14):
            for y in range(14):
                anchor = x // 7 + 2 * (y // 7)
                add(ink, x, y, base + anchor * 0x3000 + 11 * (x % 7) + y % 7)
        for size in range(7):
            add(3936 + ink, size, 0, 0xF6000 + 16 * ink + size)
        for stroke in (0, 1):
            for slope in range(len(SLOPES)):
                add(3840 + ink * 4 + stroke * 2, slope, 0, edge(ink, stroke, slope))
    for shade in range(WASH):
        add(233, 64, shade, 0xE920 + shade)
        for size in range(1, 64):
            add(4064, size, shade, 0xFE000 + shade * 64 + size)

    # LigatureSet offsets are 16-bit. No selector spans two lookups.
    chunk = {}
    for bank in tables.values():
        if len(chunk) + len(bank) > 4000:
            a.join(chunk)
            chunk = {}
        chunk.update(bank)
    a.join(chunk)
