"""Consume a format string by byte, including NUL and computed strings."""

from lex import INTEGERS as U
from lex import SIGNED, SINGLE
from machine import rename, reorder
from runtime import COUNT, DATA, PTR, STRING, VAL


def formatting(m, register, promote):
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    text = [*STRING, *PTR]
    empty = "emptyString"
    inc = rename(U[:-1], U[1:])

    def ch(c):
        return SINGLE[ord(c)]

    pct = ch("%")
    radices = [ch(c) for c in "oxXu"]
    convert = [ch(c) for c in "sdicoxXupqfeEgGaA"]
    state = [U, text, text]
    for n, c in enumerate(COUNT[:-1]):
        call = ["call", COUNT[n + 1], *([VAL] * n), text, "string.format"]
        move(call, ["fmtScan", U[1], n + 3, empty, c, *range(n + 2, 2, -1)])
        r(["got", empty, "fmtByte", *state, c, *([VAL] * n)], ["got", 6])
        r(["fmtError", VAL, *state, c, *([VAL] * n)], ["raise", 2])
    from lex import BYTES

    port, read = register("text", [*BYTES, "close"])
    # Keep one byte cursor per format fragment. Resume from its
    # position after each conversion so a nested formatter never
    # consumes the remainder of an outer format string.
    move(["fmtScan", U, text], ["print", 3, port["close"], "fmtSeek", 2, 2, 3])
    r(["fmtSeek", U[1]], ["fmtLiteral"])
    r(["fmtLiteral"], ["literalByte", "?"], after=read)
    r(["literalByte", "close"], ["got", empty, "fmtByte"])
    r(["literalByte", BYTES[37], U[:-1]], ["fmtStart", (3, inc)])
    move(
        ["literalByte", BYTES, U[:-1], text, empty],
        ["fmtLiteral", (3, inc), 4, (2, rename(BYTES, SINGLE))],
    )
    move(
        ["literalByte", BYTES, U[:-1], text, text],
        ["new", "pair", (2, rename(BYTES, SINGLE)), 5, "fmtAdd", (3, inc), 4],
    )
    move(["fmtAdd", PTR, U, text], ["fmtLiteral", 3, 4, 2])
    r(["fmtSeek", U[2:]], ["fmtSkip", "?", (2, rename(U[2:], U[1:-1]))], after=read)
    r(["fmtSkip", BYTES], ["fmtSeek"])
    r(["fmtSpec", U[:-1]], ["fmtRead", "?", (2, inc)], after=read)
    r(["fmtRead", "close"], ["got", empty, "fmtCode"])
    optBytes = [BYTES[ord(c)] for c in "-+# .0123456789"]
    r(["fmtRead", optBytes], ["got", (2, rename(BYTES, SINGLE)), "fmtCode"])
    r(["fmtRead", BYTES], ["drainRight", "got", (2, rename(BYTES, SINGLE)), "fmtCode"])
    # Keep flags, width, and precision below the cursor. Lua permits
    # at most two digits in each field. Omitted precision differs from zero.
    flags = ["flags", "width1", "width2", "point", "prec1", "prec2"]
    align = ["rightPad", "leftPad", "zeroPad"]
    sign = [empty, ch("+"), ch(" ")]
    alternate = ["false", "true"]
    precision = ["nil", *U[:100]]
    opts = [align, sign, alternate, U[:100], precision]
    default = ["rightPad", empty, "false", U[0], "nil"]
    # Lua 5.5 limits the whole modifier span to 21 bytes. Continue
    # consuming even after a malformed width to distinguish a long span.
    span = U[:22]
    frame = [*state, flags, *opts, span]
    r(
        ["fmtStep", *state, [*flags, "malformed"], *opts, U[0]],
        ["drainRight", "fmtError", "longFormat", 2, 3, 4],
    )
    r(
        ["fmtStep", *state, [*flags, "malformed"], *opts, span[1:]],
        ["fmtSpec", *range(2, 11), (11, rename(span[1:], span[:-1]))],
    )
    # got specifier fmtCode pos fmt out phase align sign alt width precision remaining argc args...
    r(["fmtStart", *state], ["fmtSpec", 2, 3, 4, "flags", *default, span[-1]])
    r(["got", SINGLE, "fmtByte"], ["fmtPart", 2])
    r(["got", pct, "fmtCode", *state, "flags", *default, span], ["fmtPart", 2, 4, 5, 6])
    opt = ["fmtStep", 4, 5, 6, "flags"]

    def flag(c, fields):
        r(["got", ch(c), "fmtCode", *state, "flags", *opts], [*opt, *fields])

    flag("-", ["leftPad", 9, 10, 11, 12])
    flag("+", [8, ch("+"), 10, 11, 12])
    flag("#", [8, 9, "true", 11, 12])
    r(["got", ch(" "), "fmtCode", *state, "flags", align, ch("+")], [*opt, 8, 9])
    flag(" ", [8, ch(" "), 10, 11, 12])
    r(["got", ch("0"), "fmtCode", *state, "flags", "leftPad"], [*opt, 8])
    flag("0", ["zeroPad", 9, 10, 11, 12])
    ds = SINGLE[48:58]
    for phase, following, value in [("flags", "width1", 11), ("point", "prec1", 12)]:
        rest = [12] if value == 11 else []
        move(
            ["got", ds, "fmtCode", *state, phase, *opts],
            ["fmtStep", 4, 5, 6, following, *range(8, value), (2, rename(ds, U[:10])), *rest],
        )
    for phase, following, value in [("width1", "width2", 11), ("prec1", "prec2", 12)]:
        for i in range(10):
            fields = opts.copy()
            fields[value - 8] = U[i]
            move(
                ["got", ds, "fmtCode", *state, phase, *fields],
                [
                    "fmtStep",
                    4,
                    5,
                    6,
                    following,
                    *range(8, value),
                    (2, rename(ds, U[10 * i : 10 * i + 10])),
                    *range(value + 1, 13),
                ],
            )
    r(
        ["got", ch("."), "fmtCode", *state, flags[:3], *opts],
        ["fmtStep", 4, 5, 6, "point", 8, 9, 10, 11, U[0]],
    )
    modifiers = [ch(c) for c in "-+# .0123456789"]
    r(
        ["got", modifiers, "fmtCode", *state, flags, *opts],
        ["fmtStep", 4, 5, 6, "malformed", *default],
    )
    r(
        ["got", modifiers, "fmtCode", *state, "malformed", *opts],
        ["fmtStep", 4, 5, 6, "malformed", *default],
    )
    r(
        ["got", [empty, *SINGLE], "fmtCode", *state, "malformed", *opts, span],
        ["fmtError", "badFormat", 4, 5, 6],
    )
    r(["got", convert, "fmtCode", *frame, COUNT[0]], ["fmtError", "missingValue", 4, 5, 6, 14])
    for codes, forbidden in [
        ("scpu", [align, sign[1:]]),
        ("oxX", [align, sign[1:]]),
        ("scdiup", [align, sign, "true"]),
        ("scp", ["zeroPad"]),
        ("cp", [align, sign, alternate, U, U]),
    ]:
        tail = opts[len(forbidden) :]
        r(
            ["got", [ch(c) for c in codes], "fmtCode", *state, flags, *forbidden, *tail, span],
            ["fmtError", "badFormat", 4, 5, 6],
        )
    dec = rename(COUNT[1:], COUNT[:-1])
    move(
        ["got", ch("q"), "fmtCode", *state, "flags", *default, span, COUNT[1:], VAL],
        ["fmtApply", 2, 15, "fmtRender", 2, *default, 4, 5, 6, (14, dec)],
    )
    r(["got", ch("q"), "fmtCode", *frame], ["fmtError", "quotedModifier", 4, 5, 6])
    unknown = [ch(chr(i)) for i in range(256) if chr(i) not in "cdiouxXaAeEfgGpqs"]
    r(["got", unknown, "fmtCode", *frame], ["fmtError", "badFormat", 4, 5, 6])
    move(
        ["got", convert, "fmtCode", *frame, COUNT[1:], VAL],
        ["fmtApply", 2, 15, "fmtRender", 2, 8, 9, 10, 11, 12, 4, 5, 6, (14, dec)],
    )
    r(["got", [empty, *ds, ch(".")], "fmtCode", *frame], ["fmtError", "badFormat", 4, 5, 6])
    r(["fmtApply", ch("s"), VAL], ["call", COUNT[1], 3, "tostring", "fmtString"])
    move(
        ["fmtApply", [ch("d"), ch("i"), ch("c"), *radices], VAL],
        ["call", COUNT[1], 3, "math.tointeger", "fmtInteger", 2],
    )
    r(["got", "nil", "fmtInteger", convert], ["fmtError", "integerFormat"])
    r(["got", [*SIGNED, *PTR], "fmtInteger", radices], ["expandBits", 2, "fmtRadix", 4])
    r(["got", [*SIGNED, *PTR], "fmtInteger", ch("c")], ["bitAnd", U[255], 2, "fmtChar"])
    r(["got", U[:256], "fmtChar"], ["call", COUNT[1], 2, "string.char", "fmtString"])
    r(
        ["got", [*SIGNED, *PTR], "fmtInteger", convert],
        ["call", COUNT[1], 2, "tostring", "fmtString"],
    )
    r(["got", text, "fmtString"], ["fmtPart", 2])
    r(["raise", VAL, "fmtString"], ["fmtError", 2])
    from hexformat import hex_format

    hex_format(m, register, move, ch, opts, text)
    # Position and pad the converted value without reinterpreting output
    # bytes as format characters. Values may be arbitrary immutable strings.
    r(["fmtPart", text, "fmtRender", convert, *default], ["fmtPart", 2])
    # Separate the prefix from the magnitude. A sign or radix prefix
    # precedes zeroes from either the minimum precision or field width.
    signed = [ch("d"), ch("i")]
    prefix = [*sign, ch("-"), ch("0"), "smallHex", "largeHex"]
    move(
        ["fmtPart", text, "fmtRender", signed, align, sign, "false", U, precision],
        ["call", COUNT[3], U[1], U[1], 2, "string.sub", "fmtFirst", 2, 6, 5, 8, 9],
    )
    r(
        ["got", ch("-"), "fmtFirst", text, sign],
        ["call", COUNT[2], U[2], 4, "string.sub", "fmtNegative"],
    )
    r(["got", text, "fmtNegative"], ["fmtMagnitude", 2, ch("-")])
    r(["got", ch("0"), "fmtFirst", text, sign, align, U, U[0]], ["fmtPad", 5, 6, 7])
    r(["got", SINGLE, "fmtFirst"], ["fmtMagnitude"])
    r(
        ["fmtPart", text, "fmtRender", radices, align, empty, "false", U, precision],
        ["fmtMagnitude", 2, empty, 5, 8, 9],
    )
    r(
        ["fmtPart", ch("0"), "fmtRender", ch("o"), align, empty, "true", U, precision],
        ["fmtMagnitude", 2, empty, 5, 8, "nil"],
    )
    r(
        ["fmtPart", ch("0"), "fmtRender", radices, align, empty, "true", U, precision],
        ["fmtMagnitude", 2, empty, 5, 8, 9],
    )
    for c, pre in [("o", ch("0")), ("x", "smallHex"), ("X", "largeHex")]:
        r(
            ["fmtPart", text, "fmtRender", ch(c), align, empty, "true", U, precision],
            ["fmtMagnitude", 2, pre, 5, 8, 9],
        )
    r(["fmtMagnitude", ch("0"), prefix, align, U, U[0]], ["fmtPad", 3, 4, 5])
    # Zero fills go inside the prefix. Precision overrides the '0' flag.
    for pref, sz in [
        ([empty], 0),
        ([*sign[1:], ch("-"), ch("0")], 1),
        (["smallHex", "largeHex"], 2),
    ]:
        shrink = {g: U[max(0, i - sz)] for i, g in enumerate(U[:100])}
        move(
            ["fmtMagnitude", text, pref, "zeroPad", U[:100], "nil"],
            ["fmtPad", 2, "zeroPad", (5, shrink), "fmtPrefix", 3, "rightPad", 5],
        )
    r(["fmtMagnitude", text, prefix, "zeroPad", U, U], ["fmtMagnitude", 2, 3, "rightPad", 5, 6])
    r(["fmtMagnitude", text, prefix, align, U, "nil"], ["fmtPart", 2, "fmtPrefix", 3, 4, 5])
    # An octal alternate prefix only needs one leading zero.
    move(
        ["fmtMagnitude", text, prefix, align, U, U],
        ["fmtPad", 2, "zeroPad", 6, "fmtPrefix", 3, 4, 5],
    )
    r(["fmtPart", text, "fmtPrefix", empty], ["fmtPad", 2])
    move(
        ["fmtPart", text, "fmtPrefix", ch("0"), align, U],
        ["call", COUNT[3], U[1], U[1], 2, "string.sub", "fmtOctal", 2, 5, 6],
    )
    r(["got", ch("0"), "fmtOctal", text], ["fmtPad", 4])
    r(["got", SINGLE, "fmtOctal", text], ["concat", 4, ch("0"), "fmtPrefixed"])
    r(["fmtPart", text, "fmtPrefix", prefix, align, U], ["concat", 2, 4, "fmtPrefixed", 5, 6])
    r(["got", text, "fmtPrefixed"], ["fmtPad", 2])
    # Even a byte beyond the requested precision can contain a zero.
    # Check it while advancing a single cursor. Build only the prefix
    # to be returned and retain the original value without precision.
    r(
        ["fmtPart", text, "fmtRender", ch("s"), align, empty, "false", U, "nil"],
        ["print", 2, port["close"], "fmtClip", U[0], 2, 5, 8],
    )
    move(
        ["fmtPart", text, "fmtRender", ch("s"), align, empty, "false", U, U],
        ["print", 2, port["close"], "fmtClip", 9, empty, 5, 8],
    )
    r(["fmtClip"], ["fmtClipByte", "?"], after=read)
    r(["fmtClipByte", BYTES[0], U, text, align, U], ["drainRight", "fmtError", "formatZero"])
    r(["fmtClipByte", "close", U, text], ["fmtPad", 4])
    r(["fmtClipByte", BYTES, U[0]], ["fmtClip", 3])
    move(
        ["fmtClipByte", BYTES, U[1:100], text],
        ["new", "pair", (2, rename(BYTES, SINGLE)), 4, "fmtClipped", (3, rename(U[1:100], U[:99]))],
    )
    move(["fmtClipped", PTR, U], ["fmtClip", 3, 2])
    r(["fmtPart", text, "fmtRender", convert, align, empty, "false", U, "nil"], ["fmtPad", 2, 5, 8])
    r(["fmtError", VAL, "fmtRender", convert, *opts], ["fmtError", 2])
    r(["fmtPad", text, align, U[0]], ["fmtPart", 2])
    move(["fmtPad", text, align, U], ["call", COUNT[1], 2, "string.len", "fmtWidth", 2, 3, 4])
    r(["got", PTR, "fmtWidth", text, align, U], ["fmtPart", 4])
    move(["got", U, "fmtWidth", text, align, U], ["sub", 2, 6, "fmtDiff", 4, 5])
    r(["got", SIGNED[: 1 - len(U)], "fmtDiff", text, align], ["fmtPart", 4])
    for flag in align:
        pad = ch("0") if flag == "zeroPad" else ch(" ")
        r(
            ["got", U[1:], "fmtDiff", text, flag],
            ["call", COUNT[2], 2, pad, "string.rep", "fmtPadding", 4, 5],
        )
    r(["got", text, "fmtPadding", text, "leftPad"], ["concat", 2, 4, "fmtString"])
    move(["got", text, "fmtPadding", text, align], ["concat", 4, 2, "fmtString"])
    move(["fmtPart", text, U, text, empty], ["fmtScan", 3, 4, 2])
    move(["fmtPart", text, U, text, text], ["new", "pair", 2, 5, "fmtJoin", 3, 4])
    move(["fmtJoin", PTR, U, text], ["fmtScan", 3, 4, 2])

    # Convert the unsigned two's-complement word. Decimal uses the
    # existing 64-bit divider. Two adjacent sextets supply three
    # hexadecimal digits, or four octal digits, most significant first.
    from words32 import D, Z

    bits = [D] * 11
    digits = list(range(2, 13))
    bus, fetch = register("target", D)
    slots = ["?" + str(i) for i in range(11, 1, -1)] + ["?"]
    reverse = list(fetch)
    for tag in reversed(slots[:-1]):
        reverse.extend([promote(tag), *fetch])
    r(["bits", *[Z] * 11, "fmtRadix", radices], ["fmtPart", ch("0")])
    r(
        ["bits", *bits, "fmtRadix", ch("u")],
        ["magnitude64", *digits, "decimalMagnitude", port["close"], "fmtDecimal", empty],
    )
    r(["fmtDecimal"], ["fmtDecByte", "?"], after=read)
    r(["fmtDecByte", "close", text], ["fmtPart", 3])
    decbyte = BYTES[48:58]
    r(
        ["fmtDecByte", decbyte, text],
        ["new", "pair", (2, rename(decbyte, SINGLE[48:58])), 3, "fmtDecimal"],
    )
    tobus = [(j, bus) for j in digits]
    for base in "oxX":
        fmt = "fmtBase" + base
        r(["bits", *bits, "fmtRadix", ch(base)], [fmt, *slots, *tobus], after=reverse)

        def char(n, base=base):
            return ch(format(n, base))

        def split(transform):
            return {d: transform(i) for i, d in enumerate(D)}

        if base == "o":
            octets = split(lambda i: [char(i >> 3), char(i & 7)])
            marks = [(j, octets) for j in digits]
        else:
            lead = split(lambda i: char(i & 15))
            upper = split(lambda i, fmt=fmt: [char(i >> 2), fmt + "mid", D[i & 3]])
            lower = split(lambda i: [D[i >> 4], char(i & 15)])
            marks = [(2, lead), *((j, upper if j % 2 else lower) for j in digits[1:])]
            for high in range(4):
                mid = {g: char(high * 4 + i) for i, g in enumerate(D[:4])}
                r(["fmtDigits", text, fmt + "mid", D[high], D[:4]], ["fmtDigits", 2, (5, mid)])
        r([fmt, *bits], ["fmtDigits", empty, *marks, "fmtStop"])
    r(["fmtDigits", empty, ch("0")], ["fmtDigits", empty])
    r(["fmtDigits", empty, SINGLE], ["fmtDigits", 3])
    move(["fmtDigits", text, SINGLE], ["new", "pair", 3, 2, "fmtDigits"])
    r(["fmtDigits", text, "fmtStop"], ["fmtPart", 2])

    # %p refers to identities within this Lua state. Numbers, nil and
    # booleans have no address. Separate the bank of immediate literal
    # glyphs from the heap, built-in functions, and main thread.
    from lex import BUILTINS

    addressable = [*PTR, *BUILTINS, "mainThread"]
    r(["fmtApply", ch("p"), text], ["call", COUNT[1], 3, "type", "fmtType", 3])
    r(["fmtApply", ch("p"), addressable], ["fmtAddress", 3])
    r(["fmtApply", ch("p"), VAL], ["fmtPart", "nullAddress"])
    r(["got", "kind.number", "fmtType", text], ["fmtPart", "nullAddress"])
    r(["got", "kind.string", "fmtType", text], ["call", COUNT[1], 4, "string.len", "fmtText", 4])
    r(["got", VAL, "fmtType", PTR], ["fmtAddress", 4])
    # Intern short strings by value, even if they came from independent
    # concatenations. The per-state registry roots the canonical records.
    r(["got", U[:41], "fmtText", text], ["library", "stringAddresses", "fmtPool", 4])
    move(["got", PTR, "fmtPool", text], ["indexed", 4, 2, "fmtLookup", 4, 2])
    r(["got", PTR, "fmtLookup", text, PTR], ["fmtAddress", 2])
    r(["got", "nil", "fmtLookup", text, PTR], ["new", "string", 4, "nil", "addressString", 4, 5])
    move(["addressString", PTR, text, PTR], ["writeIndex", 2, 3, 4, "fmtAddress", 2])
    r(["got", [*U, *PTR], "fmtText", PTR], ["fmtAddress", 4])
    r(
        ["got", [*U, *PTR], "fmtText", STRING],
        [
            "expandBits",
            (4, rename(STRING, U[1 : 1 + len(STRING)])),
            "fmtRadix",
            ch("x"),
            "fmtStatic",
        ],
    )
    r(
        ["fmtAddress", addressable],
        [
            "expandBits",
            (2, rename(addressable, U[1 : 1 + len(addressable)])),
            "fmtRadix",
            ch("x"),
            "fmtDynamic",
        ],
    )
    r(["fmtPart", text, "fmtStatic"], ["concat", 2, ch("L"), "fmtString"])
    r(["fmtPart", text, "fmtDynamic"], ["concat", 2, "smallHex", "fmtString"])

    # Quote from right to left. A control byte needs three decimal
    # digits only if the byte on its right could extend the escape.
    quote = ch('"')
    r(["fmtApply", ch("q"), VAL], ["call", COUNT[1], 3, "type", "fmtQType", 3])
    r(
        ["got", ["kind.nil", "kind.boolean"], "fmtQType", VAL],
        ["call", COUNT[1], 4, "tostring", "fmtString"],
    )
    r(["got", "kind.number", "fmtQType", VAL], ["call", COUNT[1], 4, "math.type", "fmtQNumber", 4])
    from runtime import SPECIAL

    for v, literal in zip(SPECIAL, ["qInf", "qNegativeInf", "qNaN"], strict=True):
        r(["got", "kind.float", "fmtQNumber", v], ["fmtPart", literal])
    r(
        ["got", "kind.float", "fmtQNumber", PTR, "fmtRender", ch("q"), *default],
        ["fmtApply", ch("a"), 4, "fmtRender", ch("a"), *default],
    )
    r(["got", "kind.integer", "fmtQNumber", VAL], ["expandBits", 4, "fmtQInteger"])
    r(["bits", *[Z] * 10, D[8], "fmtQInteger"], ["fmtPart", "quotedMinInteger"])
    r(["bits", *bits, "fmtQInteger"], ["packLong", *digits, "fmtQInt"])
    r(["got", VAL, "fmtQInt"], ["call", COUNT[1], 2, "tostring", "fmtString"])
    r(
        ["got", "kind.string", "fmtQType", text],
        ["call", COUNT[1], 4, "string.len", "fmtQuote", 4, quote, "false"],
    )
    r(["got", VAL, "fmtQType", VAL], ["fmtError", "noLiteral"])
    r(["got", U[0], "fmtQuote", text, text, alternate], ["concat", 5, quote, "fmtString"])
    move(
        ["got", U[1:], "fmtQuote", text, text, alternate],
        ["call", COUNT[3], 2, 2, 4, "string.sub", "fmtEscape", (2, rename(U[1:], U[:-1])), 4, 5, 6],
    )
    special = [*range(32), 34, 92, 127]
    controls = [i for i in special if i not in (10, 34, 92)]
    # A long string can be quoted without a per-byte heap cost when
    # its complete stream is printable and contains no quote or slash.
    r(["got", PTR, "fmtQuote", text, quote, "false"], ["print", 4, port["close"], "fmtPlain", 4])
    r(["fmtPlain"], ["fmtPlainByte", "?"], after=read)
    r(["fmtPlainByte", [BYTES[i] for i in special]], ["drainRight", "unsupported.longEscape"])
    r(["fmtPlainByte", BYTES], ["fmtPlain"])
    r(["fmtPlainByte", "close", text], ["new", "pair", 3, quote, "fmtClose"])
    r(["fmtClose", PTR], ["new", "pair", quote, 2, "fmtStringValue"])
    r(["fmtStringValue", PTR], ["fmtPart", 2])

    def emit(source, encoded, previous, isDigit):
        move(
            ["got", source, "fmtEscape", U, text, text, previous],
            ["new", "pair", 6, encoded, "fmtQJoined", 4, 5, isDigit],
        )

    ctrl = [SINGLE[i] for i in controls]
    move(
        ["got", ctrl, "fmtEscape", U, text, text, alternate],
        [
            "call",
            COUNT[1],
            (2, rename(ctrl, [U[i] for i in controls])),
            "tostring",
            "fmtQDigits",
            7,
            4,
            5,
            6,
        ],
    )
    r(["got", text, "fmtQDigits", "true"], ["fmtPad", 2, "zeroPad", U[3], "fmtControl"])
    r(["got", text, "fmtQDigits", "false"], ["fmtPart", 2, "fmtControl"])
    r(["fmtPart", text, "fmtControl"], ["concat", 2, ch(chr(92)), "fmtEscaped"])
    r(
        ["got", [ch(chr(i)) for i in (10, 34, 92)], "fmtEscape", U, text, text, alternate],
        ["concat", 2, ch(chr(92)), "fmtEscaped", 4, 5, 6],
    )
    move(
        ["got", text, "fmtEscaped", U, text, text],
        ["new", "pair", 6, 2, "fmtQJoined", 4, 5, "false"],
    )
    emit(ds, 2, alternate, "true")
    emit(SINGLE, 2, alternate, "false")
    move(["fmtQJoined", PTR, U, text, alternate], ["got", 3, "fmtQuote", 4, 2, 5])

    # Fixed-point decimal output from the signed thousandths record.
    # Work on the magnitude and apply the sign after rounding so
    # a negative value rounded to zero still displays its sign.
    from arithmetic import VALUES

    number = [*SIGNED, *PTR]
    neg = SIGNED[: -len(U)]
    magnitude = {v: VALUES[abs(k)] for k, v in VALUES.items()}
    dp = U[:100]
    move(
        ["fmtApply", ch("f"), VAL, "fmtRender", ch("f"), *opts],
        ["call", COUNT[1], 3, "tonumber", "fmtFixed", 10, 8, 7, 6, 9],
    )
    r(
        ["got", "nil", "fmtFixed", precision, alternate, sign, align, U],
        ["fmtError", "integerFormat"],
    )
    r(["got", number, "fmtFixed", "nil"], ["got", 2, "fmtFixed", U[6]])
    r(["got", PTR, "fmtFixed", dp], ["read", 2, "fmtFixedKind", 4])
    r(["got", SIGNED, "fmtFixed", dp], ["fmtSigned", U[0], 2, 4])
    r(["fmtFixedKind", "decimalValue", SIGNED, SIGNED, "sigValue"], ["sigNumber", 3, 4])
    r(["fmtFixedKind", DATA, DATA, DATA, "sigValue"], ["unsupported.scientificValue"])
    r(["fmtFixedKind", "decimalValue", SIGNED, SIGNED], ["fmtSigned", 3, 4])
    # Wide integers held in one word are exactly representable.
    r(["fmtFixedKind", "wideNumber", PTR, PTR], ["unpackWord", 3, 4, "fmtExact"])
    r(["digits", *[D] * 6, "fmtExact"], ["packWord", *range(2, 8), "fmtRepack"])
    r(["got", PTR, "fmtRepack"], ["fmtSigned", U[0], 2])
    for a, b in [(neg, neg + [U[0]]), ([U[0]], neg)]:
        r(
            ["fmtSigned", a, b, dp, alternate, sign],
            ["fmtRound", (2, magnitude), (3, magnitude), 4, 5, ch("-")],
        )
    r(["fmtSigned", U, [*U, *PTR]], ["fmtRound", 2, 3])
    fixedSign = [*sign, ch("-")]
    tail = [alternate, fixedSign, align, U]
    for p, step in enumerate([1000, 100, 10]):
        digits3 = U[:1000]
        if p == 0:
            odd = U[1::2]
            r(["fmtRound", U[500], odd, U[0]], ["fmtCarry", 3, U[0]])
        # At a decimal midpoint the binary64 value can lie to
        # either side. An integer part contributes a whole number of
        # ulps, so the residue only depends on the fractional digits
        # and the exponent of the leading bit, not the whole mantissa.
        if p:
            for e in range(-1, 11):
                whole = [U[0]] if e < 0 else U[1 << e : 2 << e]
                up = []
                mid = {}
                for i in range(step // 2, 1000, step):
                    q = i // step
                    exp = e if e >= 0 else (i * (1 << 12) // 1000).bit_length() - 13
                    rem = (i << (52 - exp)) % 1000
                    if rem > 500 or (rem == 0 and q % 2):
                        q += 1
                    if q * step == 1000:
                        up.append(U[i])
                    else:
                        mid[U[i]] = U[q * step]
                if up:
                    r(["fmtRound", up, whole, U[p]], ["fmtCarry", 3, 4])
                r(["fmtRound", list(mid), whole, U[p]], ["fmtRounded", (2, mid), 3, 4])
        above = []
        rounded = {}
        for i, k in enumerate(digits3):
            q, rem = divmod(i, step)
            if rem > step // 2 or (rem == step // 2 and q % 2):
                q += 1
            if q * step == 1000:
                above.append(k)
            else:
                rounded[k] = U[q * step]
        r(["fmtRound", above, [*U, *PTR], U[p]], ["fmtCarry", 3, 4])
        r(["fmtRound", list(rounded), [*U, *PTR], U[p]], ["fmtRounded", (2, rounded), 3, 4])
    r(["fmtRound", U[:1000], [*U, *PTR], dp[3:]], ["fmtRounded", 2, 3, 4])
    r(["fmtCarry", [*U, *PTR]], ["add", U[1], 2, "fmtCarried"])
    r(["got", number, "fmtCarried"], ["fmtRounded", U[0], 2])
    # General and scientific formats share the thousandths rounding path.
    # Convert the requested precision to significant digits, locate the
    # leading decimal digit, then choose notation *after* rounding.
    g = [ch(c) for c in "gG"]
    e = [ch(c) for c in "eE"]
    sci = g + e
    move(
        ["fmtApply", sci, VAL, "fmtRender", sci, *opts],
        ["call", COUNT[1], 3, "tonumber", "sigInput", 10, 5, 8, 7, 6, 9],
    )
    r(
        ["got", "nil", "sigInput", precision, sci, alternate, sign, align, U],
        ["fmtError", "integerFormat"],
    )
    r(["got", number, "sigInput", "nil"], ["got", 2, "sigInput", U[6]])
    r(["got", PTR, "sigInput"], ["read", 2, "fmtFixedKind", "sigValue"])
    r(["got", SIGNED, "sigInput"], ["sigNumber", U[0], 2])
    for a, b in [(neg, neg + [U[0]]), ([U[0]], neg)]:
        r(
            ["sigNumber", a, b, dp, sci, alternate, sign],
            ["sigAbs", (2, magnitude), (3, magnitude), 4, 5, 6, ch("-")],
        )
    r(["sigNumber", U, U], ["sigAbs", 2, 3])
    r(
        ["sigAbs", U, U, dp, g],
        ["sigCount", 2, 3, (4, {v: U[max(i, 1)] for i, v in enumerate(dp)}), 5],
    )
    r(["sigAbs", U, U, dp, e], ["sigCount", 2, 3, (4, inc), 5])
    sig = U[1:10]
    frac = U[:1000]
    groups = [
        (-3, U[1:10], [U[0]]),
        (-2, U[10:100], [U[0]]),
        (-1, U[100:1000], [U[0]]),
        (0, [U[0]], [U[0]]),
        (0, frac, U[1:10]),
        (1, frac, U[10:100]),
        (2, frac, U[100:1000]),
        (3, frac, U[1000:]),
    ]
    for exp, fset, wset in groups:
        # Precision to the left of the point uses the discarded whole
        # digits and a sticky fractional part, including ties to even.
        for n in range(1, exp + 1):
            step = 10 ** (exp + 1 - n)
            for fs, sticky in (([U[0]], False), (frac[1:], True)):
                rounded = {}
                for v in wset:
                    q, rem = divmod(U.index(v), step)
                    if rem * 2 > step or (rem * 2 == step and (sticky or q % 2)):
                        q += 1
                    if q * step < len(U):
                        rounded[v] = U[q * step]
                r(
                    ["sigCount", fs, list(rounded), U[n]],
                    ["fmtRounded", U[0], (3, rounded), U[0], "sigDone", 4],
                )
        places = {k: U[min(3, max(0, i - exp - 1))] for i, k in enumerate(sig, 1)}
        r(
            ["sigCount", fset, wset, sig[max(0, exp) :]],
            ["fmtRound", 2, 3, (4, places), "sigDone", 4],
        )
    r(["sigCount"], ["unsupported.significantDigits"])
    move(["fmtRounded", frac, U, dp, "sigDone", sig, sci, alternate], ["sigOutput", 6, 7, 8, 3, 2])
    trim = {v: U[len(f"{i:03d}".rstrip("0"))] for i, v in enumerate(frac)}
    for exp, fset, wset in groups:
        fixed = U[max(1, exp + 1) : 10]
        # With # retain insignificant zeros. Without it, trim only
        # the fraction (integer zeros to the left of the point remain).
        r(
            ["sigOutput", fixed, g, "false", wset, fset],
            ["call", COUNT[1], 5, "tostring", "fmtPoint", 6, (6, trim), "false"],
        )
        move(
            ["sigOutput", fixed, g, "true", wset, fset],
            [
                "call",
                COUNT[1],
                5,
                "tostring",
                "fmtPoint",
                6,
                (2, {k: U[U.index(k) - exp - 1] for k in fixed}),
                "true",
            ],
        )
        r(["sigOutput", sig, sci, alternate, wset, fset], ["sigExp", U[exp + 3], 2, 3, 4, 5, 6])
    letter = rename(sci, e + e)
    for exp in range(-3, 4):
        # Exponent notation is mandatory for %e. For %g the remaining
        # numbers are integers rounded to a power of ten.
        p = U[exp + 3]
        if exp >= 1:
            trim_whole = {v: U[len(str(i).rstrip("0")) or 1] for i, v in enumerate(U)}
            move(
                ["sigExp", p, sig, g, "false", U, U[0]],
                ["sigExp", p, (6, trim_whole), (4, letter), 5, 6, 7],
            )
        move(["sigExp", p, sig, sci, alternate, U, frac], ["sigDigits", p, 3, 5, 6, 7, (4, letter)])
        for n in range(1, 10):
            # The first digit seeds the string builder, even for zero.
            for sharp in (["false", "true"],) if n > 1 else (["false"], ["true"]):
                point = n > 1 or sharp == ["true"]

                def insert(x, point=point):
                    return [ch(c) for c in x[:1] + ("." if point else "") + x[1:]]

                if exp < 0:
                    part = {
                        v: insert(f"{i:03d}"[-1 - exp :].ljust(n, "0")[:n])
                        for i, v in enumerate(frac)
                    }
                    r(
                        ["sigDigits", p, U[n], sharp, U[0], frac, e],
                        ["fmtDigits", (6, part), "fmtStop", "sigSuffix", 7, p],
                    )
                else:
                    wset = U[0:10] if exp == 0 else U[10**exp : 10 ** (exp + 1)]
                    whole = {v: insert(str(U.index(v))[:n]) for v in wset}
                    count = max(0, n - 1 - exp)
                    part = {
                        v: [ch(c) for c in f"{i:03d}".ljust(count, "0")[:count]]
                        for i, v in enumerate(frac)
                    }
                    r(
                        ["sigDigits", p, U[n], sharp, wset, frac, e],
                        ["fmtDigits", (5, whole), (6, part), "fmtStop", "sigSuffix", 7, p],
                    )
        suffix = {s: [s, ch("-" if exp < 0 else "+"), ch("0"), ch(str(abs(exp)))] for s in e}
        r(
            ["fmtPart", text, "sigSuffix", e, p],
            ["fmtDigits", 2, (4, suffix), "fmtStop", "fmtTrailing", U[0]],
        )
    move(["fmtRounded", U[:1000], number], ["call", COUNT[1], 3, "tostring", "fmtPoint", 2])
    r(["got", text, "fmtPoint", U, U[0], "false"], ["fmtWhole", 2])
    for digits_count in range(4):
        prec = [U[digits_count]] if digits_count < 3 else dp[3:]
        zeros = {v: U[max(0, j - 3)] for j, v in enumerate(dp)}
        rendered = {
            v: [ch("."), *[ch(c) for c in f"{i:03d}"[:digits_count]]]
            for i, v in enumerate(U[:1000])
        }
        r(
            ["got", text, "fmtPoint", U[:1000], prec, alternate],
            ["fmtDigits", 2, (4, rendered), "fmtStop", "fmtTrailing", (5, zeros)],
        )
    r(["fmtPart", text, "fmtTrailing", U[0]], ["fmtWhole", 2])
    move(
        ["fmtPart", text, "fmtTrailing", dp[1:]],
        ["call", COUNT[2], 4, ch("0"), "string.rep", "fmtZeros", 2],
    )
    r(["got", text, "fmtZeros", text], ["concat", 2, 4, "fixedComplete"])
    r(["got", text, "fixedComplete"], ["fmtWhole", 2])
    r(["fmtWhole", text, fixedSign, align, U], ["fmtMagnitude", 2, 3, 4, 5, "nil"])
