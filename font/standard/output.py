"""Traverse immutable layout records and emit a flat stream of glyphs.
No arithmetic, bindings or instructions leave the font."""

import lex
from display import OUT, text_metrics
from lex import (
    BYTES,
    CHAR,
    COLORS,
    CONSTANTS,
    INTEGERS,
    KEY,
    KEYS,
    LIT,
    NUM,
    SIGNED,
    SINGLE,
    STYLES,
    TYPES,
)
from machine import rename
from runtime import DATA, ENV, FIELDS, KEY_STRINGS, PTR, STRING, VAL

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


def output(m, proj, copy, drop, register, promote):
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
    parent, get_parent = register("parent", ENV)
    r(
        ["list", VAL, [*FIELDS, *INTEGERS], ENV],
        ["children", "?", "attr", 2, 3, (4, parent)],
        after=get_parent,
    )
    r(["attr", PTR, ["child", *INTEGERS]], ["tree", 2])
    for name in ["gap", "padding", "radius"]:
        r(["attr", NUM, name], [bit[name], (2, number)])
    for i, prop in enumerate(lex.PROPERTIES):
        if prop in ("outline", "shadow", "swatch", "stroke"):
            r(["attr", COLORS, prop], [OUT[14], OUT[i], (2, fill)])
            continue
        r(["attr", VAL, prop], [OUT[13], OUT[i], "print", 2, "break"])
    r(["attr", COLORS, "fill"], [bit["fill"], (2, fill)])
    r(["attr", KEY, "onClick"], [bit["onClick"], (2, keys)])
    r(["attr", VAL, "label"], [bit["label"], "print", 2, "break"])
    # The renderer and equality use one formatter. Buffer printable
    # characters privately so comparison cannot emit layout records.
    alphabet = [*BYTES, "close"]
    text, read_text = register("text", alphabet)
    # When a click target came from a field name or computed string,
    # check precisely the byte run emitted for this attribute. Other
    # already-rendered labels stay on the same display text register.
    m.hide("clickBoundary")
    r(["attr", PTR, "onClick"], ["read", 2, "clickValue", 2])
    r(
        [
            "clickValue",
            ["string", "pair", "repetition", "identityString", "delimited"],
            DATA,
            DATA,
            PTR,
        ],
        ["clickBoundary", "print", 5, "validateClick"],
    )
    r(["attr", STRING, "onClick"], ["clickBoundary", "print", 2, "validateClick"])
    click_letters = [text[BYTES[ord(c)]] for c in KEYS]
    click_valid = a.context(
        [
            (
                ["clickBoundary", click_letters, "invalidClick"],
                [
                    (2, a.change({"invalidClick": []})),
                    (0, a.change({"clickBoundary": bit["onClick"]})),
                ],
            )
        ],
        visible=["clickBoundary", "invalidClick", *text.values()],
    )
    validate = proj([(["H", "clickBoundary"], [(1, click_valid)])])
    r(["validateClick"], ["invalidClick"], after=[validate])
    r(["break"], [bit["break"]])
    # Once evaluation has finished, only layout text remains. Project
    # these bytes together in the display pass instead of draining a
    # register per character on the hot path.
    text_output = rename([text[c] for c in CHAR], OUT[32:127])
    from equality import equality
    from length import length

    length(m, text, read_text)
    from words32 import utf8

    utf8(m, text, read_text)
    equality(m, register, text, read_text, promote)
    from strings import library

    library(m, register, text, read_text, promote)
    from search import search

    search(m, register, text, read_text)
    from patterns import ERRORS

    r(
        ["print", list(ERRORS)],
        [(2, {k: [text[BYTES[ord(c)]] for c in msg] for k, msg in ERRORS.items()})],
    )

    def char(c):
        return text[CHAR[ord(c) - 32]]

    # Lua print goes to an inert byte log, separate from the UI stream.
    from runtime import COUNT, RESULTS

    log = {g: f"log.{i}" for i, g in enumerate(BYTES)}
    m.hide(list(log.values()))
    emit, fetch = register("target", VAL)
    # Calls store evaluated arguments in reverse order. Pull the oldest
    # value first and leave the rest on the stack, including holes. Finish
    # each conversion before starting the next so __tostring can reenter.
    r(["call", COUNT[0], "print"], [log[BYTES[10]], "received", COUNT[0]])
    pieces = {"print": "logPiece", "logMore": "logField"}
    for i, c in enumerate(RESULTS[1:], 1):
        rest = [VAL] * (i - 1)
        for name, piece in pieces.items():
            r(
                ["call", c, *rest, VAL, name],
                [
                    "call",
                    COUNT[1],
                    "?",
                    "tostring",
                    piece,
                    RESULTS[i - 1],
                    *range(3, i + 2),
                    (i + 2, emit),
                ],
                after=fetch,
            )
        r(
            ["logByte", "close", c, *[VAL] * i],
            ["call", c, *range(4, i + 4), "logMore"],
        )
    r(["logTab"], [log[BYTES[9]]])
    r(["emitLog"], ["logByte", "?"], after=read_text)
    r(["logByte", BYTES], [(2, log), "emitLog"])
    r(["logByte", "close", COUNT[0]], [log[BYTES[10]], "received", COUNT[0]])

    # Delayed concatenation preserves left/right order without copying
    # strings at every operator. Numeric conversion is a font substitution.
    r(["print", PTR], ["read", 2, "printed", 2])
    r(
        ["printed", "identityString", VAL, INTEGERS, PTR],
        ["print", 3, char(":"), char(" "), "print", 4],
    )
    r(
        ["printed", "longFraction", INTEGERS, VAL, PTR],
        ["print", 4, "read", 5, "joined"],
    )
    r(["joined", "longFraction", INTEGERS, VAL], ["print", 3])
    # Pair records store the suffix first. Keep both immutable values
    # from this read instead of looking up the same node twice. A
    # single-byte suffix can go directly after the pending prefix.
    r(
        ["printed", "pair", SINGLE, VAL, PTR],
        ["print", "?", (3, rename(SINGLE, [text[c] for c in BYTES])), (4, emit)],
        after=fetch,
    )
    r(["printed", "pair", VAL, VAL, PTR], ["print", "?", "print", 3, (4, emit)], after=fetch)
    r(["printed", "string", VAL, "nil", PTR], ["print", 3])
    # Whole and fractional limbs have the same sign, including -0.x.
    from arithmetic import VALUES

    neg = [VALUES[-n] for n in range(1, 1000)]
    r(["printed", "decimalValue", neg, INTEGERS[0], PTR], [char("-"), char("0"), "fractionText", 3])
    r(["printed", "decimalValue", SIGNED, SIGNED, PTR], ["print", 4, "read", 5, "fractionPart"])
    r(["fractionPart", "decimalValue", SIGNED, SIGNED], ["fractionText", 3])
    endings = {
        g: [char(c) for c in "." + (str(abs(i)).zfill(3).rstrip("0") or "0")]
        for i, g in VALUES.items()
        if abs(i) < 1000
    }
    r(["fractionText", list(endings)], [(2, endings)])
    r(["print", SINGLE], [(2, rename(SINGLE, [text[c] for c in BYTES]))])
    r(["print", "emptyString"], [])
    from runtime import SPECIAL

    for v, spelling in zip(SPECIAL, ["inf", "-inf", "-nan"]):
        r(["print", v], [char(c) for c in spelling])
    r(["print", [*TYPES, *SIGNED, *STYLES, *COLORS, *CONSTANTS, "luaVersion"]], ["format", 2])
    for items, spellings in [
        (SIGNED, map(str, range(1 - len(INTEGERS), len(INTEGERS)))),
        (TYPES, [s[5:] for s in TYPES]),
        (STYLES, STYLES),
        (COLORS, COLORS),
        (CONSTANTS, CONSTANTS),
        (["luaVersion"], ["Lua 5.5"]),
    ]:
        r(
            ["format", items],
            [(2, {g: [char(c) for c in spelling] for g, spelling in zip(items, spellings)})],
        )
    # A separate cursor walks the literal's glyphs in the original code.
    r(["print", "builtinSource"], [char(c) for c in "=[C]"])
    r(["print", "builtinShort"], [char(c) for c in "[C]"])
    for form in ("local", "global", "field", "method", "main"):
        r(["print", form + "Kind"], [char(c) for c in form])
    r(["print", "preloadOrigin"], [char(c) for c in ":preload:"])
    r(["print", "packageConfig"], [text[BYTES[b]] for b in b"/\n;\n?\n!\n-\n"])
    r(["print", "utf8Pattern"], [text[BYTES[b]] for b in b"[\x00-\x7f\xc2-\xfd][\x80-\xbf]*"])
    static = {
        g: [char(c) for c in name.removeprefix("name.")]
        for name, g in KEY_STRINGS.items()
        if g not in lex.IDENTIFIERS
    }
    r(["print", list(static)], [(2, static)])
    # The scanner numbers literal headers monotonically. A cursor can
    # tag one ahead of execution, but its source position is unchanged.
    # Select a page with the GDEF filter, then address its column in
    # source order. The temporary selector is consumed before reading.
    width = 8
    cols = lex.bank("literalOffset", width)

    def headers(items):
        return [prefix + t for prefix in ("src.", "peek.") for t in items]

    literals = headers(LIT)
    place = a.change({src: [src, "letter"] for src in literals})
    clear = a.change({c: [] for c in cols})
    page = a.classified(
        [
            (["H", col, *[literals] * (i + 1)], [(i + 2, place), (1, clear)])
            for i, col in enumerate(cols)
        ]
    )
    assert page
    for start in range(0, len(LIT), width):
        group = LIT[start : start + width]
        begin = a.lookup(6, [page], visible=["H", *cols, *headers(group)])
        r(["print", group], ["letters", (2, rename(group, cols[: len(group)]))], after=[begin])
    # Arguments have stable independent byte runs, like source literals.
    for value, header in zip(lex.ARG_TEXT, lex.ARG_HEADERS):
        place_arg = a.change({header: [header, "letter"]})
        begin = proj([(["H", header], [(1, place_arg)])])
        r(["print", value], ["letters"], after=[begin])
    stored = {t: "spell." + t for t in lex.IDENTIFIERS[: -len(lex.DYNAMIC)]}
    place_letter = a.change({src: [src, "letter"] for src in stored.values()})
    for lit, src in stored.items():
        begin = a.context([(["H", list(stored.values())], [(1, place_letter)])], visible=["H", src])
        r(["print", lit], ["letters"], after=[begin])
    read = a.context(
        [
            (
                ["letter", BYTES],
                [
                    (1, a.change({g: [g, "letter", "bus." + g] for g in BYTES})),
                    (0, a.change({"letter": []})),
                ],
            ),
            (["letter", "close"], [(0, a.change({"letter": "bus.close"}))]),
        ],
        visible=["letter", *BYTES, "close"],
    )
    scan = proj([(["H", "letter"], [(1, read)])])
    # Advance across original letters. Drop the bus before reading again.
    r(["letters"], ["byte", "?"], after=[scan, copy, drop])
    r(["byte", BYTES], [(2, text), "letters"])
    r(["byte", "close"], [])
    return text_output
