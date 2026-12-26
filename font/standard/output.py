"""Traverse immutable layout records and emit a flat stream of glyphs.
No arithmetic, bindings or instructions leave the font."""

from controls import PROPERTIES
from display import OUT, text_metrics
from lex import CHAR, COLORS, KEY, KEYS, LIT, NUM, STYLES
from machine import rename
from runtime import ENV, FIELDS, PTR, VAL

TAGS = [
    "stop",
    "flow",
    "reserved",
    "Text",
    "Space",
    "end",
    "padding",
    "gap",
    "radius",
    "fill",
    "onClick",
    "label",
    "break",
]


def output(m, proj, copy, drop):
    a = m.a
    r = m.rule
    m.hide(OUT)
    bit = dict(zip(TAGS, OUT))
    fill = rename(COLORS, OUT[1 : 1 + len(COLORS)])
    number = rename(NUM, OUT)
    keys = rename(KEY, [OUT[ord(c)] for c in KEYS])
    r(["final", PTR], ["tree", 2, "finish"])
    r(["tree", PTR], ["read", 2, "walk"])
    # For each axis: 0 overlays intrinsic spans, 1 advances by the
    # preceding span plus gap, 2 stretches to the available span.
    for kind, x, y in [("Row", 1, 0), ("Column", 2, 1)]:
        r(["walk", kind, ENV, "nil"], [bit["flow"], OUT[x], OUT[y], "children", 3, "endBox"])
    for bank_id, style in enumerate(STYLES):
        leading, baseline = text_metrics(style)
        r(
            ["walk", "Text", style, VAL],
            [bit["Text"], OUT[bank_id], OUT[leading], OUT[baseline], "print", 4, "break"],
        )
    r(["walk", "Space", "nil", "nil"], [bit["Space"], OUT[0]])
    r(["walk", "Space", NUM[:-1], "nil"], [bit["Space"], (3, rename(NUM[:-1], OUT[1:]))])
    r(["endBox"], [bit["end"]])
    r(["finish"], [bit["stop"], "halt"])
    # Following the links once builds a stack of visits in source order.
    r(["children", "nil"], [])
    r(["children", PTR], ["read", 2, "list"])
    for parent in ENV:
        r(["list", VAL, FIELDS, parent], ["children", parent, "attr", 2, 3])
    r(["attr", PTR, "child"], ["tree", 2])
    for name in ["gap", "padding", "radius"]:
        r(["attr", NUM, name], [bit[name], (2, number)])
    for i, prop in enumerate(PROPERTIES):
        if prop in ("outline", "shadow", "swatch", "stroke"):
            r(["attr", COLORS, prop], [OUT[14], OUT[i], (2, fill)])
            continue
        r(["attr", VAL, prop], [OUT[13], OUT[i], "print", 2, "break"])
    r(["attr", COLORS, "fill"], [bit["fill"], (2, fill)])
    r(["attr", KEY, "onClick"], [bit["onClick"], (2, keys)])
    r(["attr", VAL, "label"], [bit["label"], "print", 2, "break"])
    r(["break"], [bit["break"]])
    # Delayed concatenation preserves left/right order without copying
    # strings at every operator. Numeric conversion is a font substitution.
    r(["print", PTR], ["read", 2, "printed", 2])
    r(["printed", "pair", VAL, VAL, PTR], ["print", 4, "read", 5, "joined"])
    r(["joined", "pair", VAL, VAL], ["print", 3])
    r(["printed", "string", VAL, "nil", PTR], ["print", 3])
    r(["print", KEY], [(2, keys)])
    r(["print", [*NUM, *STYLES, *COLORS]], ["format", 2])
    for items, spellings in [(NUM, map(str, range(len(NUM)))), (STYLES, STYLES), (COLORS, COLORS)]:
        for glyph, text in zip(items, spellings):
            r(["format", glyph], [OUT[ord(c)] for c in text])
    # A separate cursor walks the literal's glyphs in the original code.
    for lit in LIT:
        src = "src." + lit
        begin = proj([(["H", src], [(1, a.change({src: [src, "letter"]}))])])
        r(["print", lit], ["letters"], after=[begin])
    read = a.context(
        [
            (
                ["letter", CHAR],
                [
                    (1, a.change({g: [g, "letter", "bus." + g] for g in CHAR})),
                    (0, a.change({"letter": []})),
                ],
            ),
            (["letter", "close"], [(0, a.change({"letter": "bus.close"}))]),
        ]
    )
    scan = proj([(["H", "letter"], [(1, read)])])
    # Advance across original letters. Drop the bus before reading again.
    r(["letters"], ["byte", "?"], after=[scan, copy, drop])
    r(["byte", CHAR], [(2, rename(CHAR, OUT[32:127])), "letters"])
    r(["byte", "close"], [])
