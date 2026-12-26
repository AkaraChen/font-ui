"""Optional bulk measurement port. Each column's native ink height is a
seven-bit layout symbol. Only completed runs produce the two sentinels.
"""

from fontTools.pens.ttGlyphPen import TTGlyphPen
from machine import rename


def strip(a, out, add):
    # At 64px/em, two pixels of advance per field. Scan the middle of
    # a solid stem, never a hinted letter or a user-visible text run.
    def stem(name, height):
        pen = TTGlyphPen(None)
        pen.moveTo((0, 0))
        pen.lineTo((0, height * 16))
        pen.lineTo((32, height * 16))
        pen.lineTo((32, 0))
        pen.closePath()
        return add(name, 32, pen.glyph())

    from ruler import ruler
    from records import records
    from plots import profiles

    ruler(a, out)
    records(a, out)
    profiles(a, out)
    transitions(a, out)
    start = stem("beginStrip", 130)
    stop = stem("endStrip", 129)
    bars = [stem("stem" + str(i), i + 1) for i in range(128)]
    a.cmap[0x1B1] = "strip"
    a.cmap[0xE810] = "strip"
    a.context(
        [
            (
                ["complete", "halt", "strip"],
                [(1, a.change({"halt": stop})), (0, a.change({"complete": start}))],
            )
        ],
        visible=["complete", "halt", "strip"],
        repeat=1,
    )
    a.context(
        [([out], [(0, a.change(rename(out, bars)))], [[start, *bars]], [])],
        visible=out,
        repeat=1,
    )


def transitions(a, out):
    """Apply one callback result to the current stack or set.

    The head is the top of the stack. The same transition works for
    arbitrary key alphabets, page names never enter this protocol.
    """
    from lex import KEYS
    from machine import bank

    start, stop, push, pop, choose, toggle, group = ops = [
        "state." + k
        for k in ("begin", "end", "push", "pop", "choose", "toggle", "group")
    ]
    new = bank("candidate", len(KEYS))
    old = bank("prior", len(KEYS))
    for base, glyphs in [(0xE800, ops), (0xE840, new), (0xE880, old)]:
        for i, g in enumerate(glyphs):
            a.cmap[base + i] = g
    drop = a.change(dict.fromkeys(old + new, ()))
    # Idempotent push, nonempty pop. Choosing replaces the set.
    a.context(
        [([push, x, y], [(1, drop)]) for x, y in zip(new, old)]
        + [([pop, old, old], [(1, drop)])],
        repeat=1,
    )
    # A toggle either erases the unique prior member and its candidate
    # or inserts the candidate.
    matched = bank("matched", len(KEYS))
    remember = a.change(rename(new, matched))
    for x, y in zip(new, old):
        a.context(
            [
                ([toggle, x, y], [(2, drop), (1, drop)]),
                ([group, x, y], [(1, remember)]),
            ],
            visible=[toggle, group, x, y],
            repeat=1,
        )
    # A group toggles off only if every candidate was already present.
    # Otherwise, restore both matched and unmatched candidates.
    replace = a.change({group: choose})
    a.context([([group, new], [(0, replace)])], visible=[group, *new], repeat=1)
    a.context(
        [([matched], [(0, a.change(dict.fromkeys(matched, ())))], [group], [])],
        visible=[group, *matched],
        repeat=1,
    )
    a.change({**rename(matched, new), group: choose}, repeat=1)
    a.context(
        [([old], [(0, drop)], [[choose]], [])],
        visible=[choose, *old],
        repeat=1,
    )
    values = [out[ord(c)] for c in KEYS]
    a.change(
        {
            start: "complete",
            stop: "halt",
            **dict.fromkeys(ops[2:], ()),
            **rename(new, values),
            **rename(old, values),
        },
        repeat=1,
    )
