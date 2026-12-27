"""Lex a whole buffer. Identifiers are compared by spelling, including
the terminator. Keep literal bytes beside the program for later copying."""

from string import ascii_letters, digits

from labels import JUMPS, LABELS, NAME_COUNT, resolve
from machine import bank, rename
from ot import seq

CHARS = "".join(map(chr, range(32, 127))) + "\n\r\t\v\f" + "".join(map(chr, range(128, 256)))
KEYS = ascii_letters + digits
LOADED_LOOPS = {"for": 3, "while": 2, "repeat": 2}
DYNAMIC = bank("chunkID", 10)
NAMES = bank("id", NAME_COUNT) + DYNAMIC
ENTRIES = [*bank("chunkEntry", 16), "mainEntry"]
FUN = bank("fn", 70)
END = bank("end", len(FUN))
IF_COUNT = 32
IF = bank("if", IF_COUNT + 8 + 4)
REPEAT = bank("repeat", 12 + LOADED_LOOPS["repeat"])
UNTIL = bank("until", len(REPEAT))
ELSE = bank("else", len(IF))
FI = bank("fi", len(IF))
WHILE = bank("while", 8 + LOADED_LOOPS["while"])
FOR = bank("for", 32 + LOADED_LOOPS["for"])
LOOP = WHILE + FOR
BODY = bank("do", len(LOOP))
NEXT = bank("nextLoop", len(LOOP))
LIT = bank("str", 320)
CHAR = bank("char", 95)
BYTES = [*bank("control", 32), *CHAR, *bank("upperByte", 129)]
SINGLE = bank("chr", 256)
TYPES = [
    "kind." + s
    for s in (
        "string",
        "table",
        "number",
        "boolean",
        "nil",
        "function",
        "integer",
        "float",
        "thread",
        "running",
        "suspended",
        "normal",
        "userdata",
        "dead",
    )
]
KEY = ["chr" + str(ord(c)) for c in KEYS]
NUM = bank("num", 128)
INTEGERS = bank("num", 1280)
SIGNED = [*reversed(bank("negative", len(INTEGERS) - 1)), *INTEGERS]
BUILTINS = [
    "Row",
    "Column",
    "Space",
    "Text",
    "Action",
    "tostring",
    "load",
    "tonumber",
    "collectgarbage",
    "assert",
    "table.create",
    "table.sort",
    "table.insert",
    "table.remove",
    "table.move",
    "table.unpack",
    "table.pack",
    "table.concat",
    "rawget",
    "require",
    "debug.getupvalue",
    "debug.getinfo",
    "debug.traceback",
    "debug.upvalueid",
    "debug.upvaluejoin",
    "debug.setupvalue",
    "debug.getmetatable",
    "debug.setmetatable",
    "select",
    "getmetatable",
    "setmetatable",
    "pcall",
    "xpcall",
    "error",
    "rawset",
    "coroutine.running",
    "coroutine.isyieldable",
    "coroutine.status",
    "coroutine.resume",
    "coroutine.create",
    "coroutine.close",
    "coroutine.wrap",
    "coroutine.yield",
    "rawequal",
    "rawlen",
    "print",
    "type",
    "string.len",
    "string.format",
    "string.find",
    "string.match",
    "string.gsub",
    "string.gmatch",
    "string.char",
    "string.byte",
    "string.pack",
    "string.unpack",
    "string.packsize",
    "string.reverse",
    "string.upper",
    "string.lower",
    "string.sub",
    "string.rep",
    "math.min",
    "math.max",
    "math.abs",
    "math.sin",
    "math.cos",
    "math.log",
    "math.exp",
    "math.sqrt",
    "math.fmod",
    "math.modf",
    "math.ult",
    "math.random",
    "math.randomseed",
    "math.floor",
    "math.ceil",
    "utf8.char",
    "utf8.len",
    "utf8.codepoint",
    "utf8.offset",
    "utf8.codes",
    "ipairs",
    "pairs",
    "next",
    "math.type",
    "math.tointeger",
    "SequenceStep",
    "UTF8Iterator",
    "UTF8IteratorLax",
]
# First-class global functions and module members use ordinary lexical
# bindings. Keep the callable and the identifier in distinct alphabets.
BASE = [s for s in BUILTINS if "." not in s and s[0].islower()]
MEMBERS = [s for s in BUILTINS if "." in s]
LIBRARIES = [*dict.fromkeys(s.split(".")[0] for s in MEMBERS), "package"]
SPELL = {
    s: "name." + s
    for s in (
        *BASE,
        *LIBRARIES,
        "preload",
        "loaded",
        "path",
        "cpath",
        "config",
        *(s.split(".")[1] for s in MEMBERS),
        "maxinteger",
        "nparams",
        "nups",
        "isvararg",
        "name",
        "namewhat",
        "short_src",
        "linedefined",
        "lastlinedefined",
        "currentline",
        "func",
        "ftransfer",
        "ntransfer",
        "istailcall",
        "extraargs",
        "what",
        "huge",
        "pi",
        "mininteger",
        "none",
        "const",
        "close",
        "__close",
        "__pairs",
        "charpattern",
        "collect",
        "stop",
        "restart",
        "isrunning",
        "step",
        "count",
        "incremental",
        "generational",
        "param",
        "__band",
        "__bor",
        "__bxor",
        "__shl",
        "__shr",
        "__bnot",
        "__call",
        "__len",
        "__eq",
        "__le",
        "__lt",
        "__concat",
        "__add",
        "__sub",
        "__mul",
        "__div",
        "__idiv",
        "__pow",
        "__mod",
        "__unm",
    )
}
METHODS = {"method." + s: s for s in BUILTINS if s.startswith("string.")}
CONSTANTS = ["true", "false", "nil"]
FIELDS = ["padding", "gap", "radius", "fill", "onClick", "label"]
STYLES = ["body", "medium", "large", "small", "muted", "title"]
COLORS = ["tint", "panel", "paper", "shade"]
# Keep the original display banks and their ordinal wire IDs as prefixes.
# Additional constructor fields. Position determines the display-list wire ID.
PROPERTIES = [
    "port",
    "slot",
    "px",
    "py",
    "wide",
    "high",
    "grow",
    "stretch",
    "grid",
    "outline",
    "shadow",
    "icon",
    "minWidth",
    "maxWidth",
    "above",
    "below",
    "viewport",
    "inset",
    "channel",
    "initial",
    "listen",
    "toggle",
    "choose",
    "push",
    "pop",
    "all",
    "visible",
    "hidden",
    "active",
    "inactive",
    "item",
    "source",
    "column",
    "summary",
    "series",
    "axis",
    "stroke",
    "swatch",
    "labelFrom",
    "dataKey",
    "tag",
    "align",
    "bind",
    "rowFill",
    "breakAt",
    "cap",
    "selectBy",
    "divisor",
    "shift",
    "curve",
    "guides",
]
FIELDS += PROPERTIES
# Keep one spelling for every interned identifier. Dynamic table keys
# use ordinary string equality and the same byte reader as literals.
IDENTIFIERS = ["key." + n for n in NAMES]
# When debug operations can observe closed cells, keep their original
# spellings and the lexical _ENV reference, including implicit globals.
UPVALUE_FIELDS = ["getinfo", "upvalueid", "upvaluejoin", "getupvalue", "setupvalue"]
ENV_ACCESS = [
    "_ENV",
    *("debug." + field for field in UPVALUE_FIELDS),
    *(SPELL[field] for field in UPVALUE_FIELDS),
]
ROOT_ACCESS = [SPELL["debug"], "_G", "require", SPELL["require"], SPELL["package"]]
SPELLINGS = ["spell." + n for n in IDENTIFIERS[: -len(DYNAMIC)]]
LETTERS = [BYTES[ord(c)] for c in ascii_letters + "_" + digits] + ["close"]
PRESERVED = ["spelling." + g for g in LETTERS]
STYLES += ["brand", "inverse", "badge"]
COLORS += ["ink", "border", "accent", "graphite", "silver", "mutedPaint"]
WORDS = (
    ["local", "function", "return", "end", "global", "if", "then", "else"]
    + [
        "_VERSION",
        "and",
        "or",
        "not",
        "elseif",
        "do",
        "while",
        "for",
        "repeat",
        "until",
        "in",
        "break",
        "goto",
    ]
    + ["_G", "_ENV", "__metatable", "__tostring", "__index", "__newindex", "self", "n"]
    + CONSTANTS
    + [f for f in BUILTINS if f != "SequenceStep"]
    + FIELDS
)
SYMS = dict(
    zip(
        "(){}=,;+-*<>",
        ["lp", "rp", "lb", "rb", "eq", "comma", "semi", "add", "sub", "mul", "lt", "gt"],
    )
)
TOKENS = [
    "inspectionBoundary",
    "floatOverflow",
    "labelFence",
    *SPELL.values(),
    *LABELS,
    *JUMPS,
    "jumpOut",
    "jumpLocal",
    "jumpClose",
    "forwardGoto",
    *NAMES,
    *FUN,
    *END,
    *IF,
    *REPEAT,
    *UNTIL,
    *METHODS,
    *LOOP,
    *NEXT,
    *BODY,
    "endDo",
    "blockDo",
    "statementParen",
    *ELSE,
    *FI,
    *LIT,
    *SINGLE,
    "emptyString",
    *INTEGERS,
    *WORDS,
    *SYMS.values(),
    *STYLES,
    *COLORS,
    "concat",
    "equal",
    "unequal",
    "thenElse",
    "ge",
    "le",
    "dot",
    "ls",
    "rs",
    "length",
    "colon",
    "floorDiv",
    "attrClose",
    "decimalPart",
    "scaleUp",
    "scaleDown",
    "binaryPlaces",
    "roundPlaces",
    "binaryUp",
    "hexPrecision",
    "binaryDown",
    "widePart",
    "hexNumber",
    "hexLong",
    "mod",
    "power",
    "bitAnd",
    "bitXor",
    "bitOr",
    "shl",
    "shr",
    "varargs",
    "divide",
    "eof",
    "bad",
    "chunkValue",
    "chunkString",
]
# Quoted bytes, identifier comparison columns, and the VM's stored
# values have disjoint lifetimes. Reuse their GIDs without changing
# any visible glyph, input codepoint, or the final heap alphabet.
SCAN_SPACE = ["heap." + v for v in [*SIGNED, *LIT, *NAMES]]
EVENT = bank("event", len(KEYS))
SOURCE = ["src." + s for s in TOKENS]
PC = "cursor"
# Separate data port. Bytes stay in a disjoint alphabet until the last
# source token is sealed. These slots alias the (then unused) read bus.
ARG_TEXT = bank("externalString", 8)
ARG_HEADERS = bank("externalHeader", len(ARG_TEXT))
SEP = 0x100
QUERY = bank("query", 128)


def lex(a):
    # Standard PostScript names don't consume custom format-2 indices.
    # Reserve machine states H, n and divide, and leave punctuation alone.
    from fontTools.agl import UV2AGL
    from fontTools.ttLib.standardGlyphOrder import standardGlyphOrder

    latin = set(standardGlyphOrder) - {"H", "n", "divide"}
    raw = {}
    for c in CHARS:
        name = UV2AGL.get(ord(c))
        use = name in latin and (c.isalpha() or ord(c) >= 160)
        raw[c] = name if use else f"u{ord(c):04X}"
    a.cmap.update({ord(c): g for c, g in raw.items()})
    data = ["bus." + g for g in BYTES]
    a.cmap[0x1B4] = "directRequest"
    a.cmap[0x1B5] = "directField"
    a.cmap[0x1B6] = "directEnd"
    a.cmap.update({0x1E00 + i: g for i, g in enumerate(data)})
    a.cmap[SEP] = "events"
    a.cmap.update({SEP + 1 + i: g for i, g in enumerate(QUERY)})
    # Canvas normalizes ASCII line breaks. These aliases preserve them for
    # lexical comments, with no inspection of neighbouring characters.
    a.cmap.update({0x1A0 + i: raw[c] for i, c in enumerate(CHARS[95:100])})
    # Latin aliases let text engines that segment on spaces or punctuation
    # shape a whole source run without losing lexical boundaries.
    a.cmap.update({0x200 + ord(c): raw[c] for c in CHARS[:95]})
    a.cmap[0x1B0] = "fuel"
    a.change({"fuel": []}, repeat=1)
    chars = list(raw.values())

    def change(d):
        return a.change(d, repeat=1)

    def sub(g, x):
        return a.change(dict.fromkeys(seq(g), x))

    def once(rules, **opts):
        return a.context(rules, repeat=1, **opts)

    start = a.change({g: ["boot", g] for g in chars})
    once([([chars], [], [[*chars, "events"]], []), ([chars], [(0, start)])])
    stop = a.change({g: [g, "eof"] for g in chars})
    # Input events are separate from Lua comments, in the same run.
    once(
        [
            (
                [list(map(raw.get, KEYS))],
                [(0, a.change(rename(list(map(raw.get, KEYS)), EVENT)))],
                [["events", *EVENT]],
                [],
            )
        ]
    )
    once([([chars], [], [], [chars]), ([chars], [(0, stop)])])
    change({"events": "frameRequest"})
    # Quoted and commented bytes must not participate in name recognition.
    other = [raw[c] for c in CHARS if c not in "\n\r"]
    rules = [
        ([raw["#"]], [(0, sub(raw["#"], "comment"))], ["boot"], []),
        ([other], [(0, sub(other, "comment"))], ["comment"], []),
    ]
    quoted = {}
    scratch = iter(SCAN_SPACE)

    def quote_bytes(chars):
        return [next(scratch) for _ in chars]

    printable = chars[:95] + chars[97:]
    newline = [raw["\n"], raw["\r"]]
    for i, c in enumerate("\"'"):
        q = raw[c]
        letters = quote_bytes(printable)
        escaped = f"escape{i}"
        space = f"skipSpace{i}"
        quoted[space] = "longTrim"
        inside = [f"open{i}", *letters, space]
        blanks = [raw[c] for c in " \t\n\v\f\r"]
        rules.extend(
            [
                (
                    [raw["\\"], raw["z"]],
                    [(0, sub(raw["\\"], space)), (1, sub(raw["z"], space))],
                    [inside],
                    [],
                ),
                ([blanks], [(0, sub(blanks, space))], [space], []),
            ]
        )
        quoted[escaped] = "escape"
        rules.extend(
            [
                ([newline], [(0, sub(newline, letters[0] + ".newline"))], [escaped], []),
                ([printable], [(0, a.change(rename(printable, letters)))], [escaped], []),
                ([raw["\\"]], [(0, sub(raw["\\"], escaped))], [inside], []),
                ([q], [(0, sub(q, "close"))], [inside], []),
                ([printable], [(0, a.change(rename(printable, letters)))], [inside], []),
            ]
        )
        rules.append((["eof"], [(0, sub("eof", "unterminated"))], [inside + [escaped]], []))
        rules.append(([newline], [(0, sub(newline, "unterminated"))], [inside], []))
        escaped_line = letters[0] + ".newline"
        inside.append(escaped_line)
        quoted[escaped_line] = BYTES[10]
        quoted.update(rename(letters, CHAR + [BYTES[9], BYTES[11], BYTES[12]] + BYTES[128:]))
    bracket_levels = range(5)
    long_lines = {}
    # Bounded long brackets. While inside, quotes and comment starts
    # are ordinary bytes. Delimiters with different levels cannot close it.
    for depth in bracket_levels:
        stop = [raw["]"], *[raw["="]] * depth, raw["]"]]
        for comment in (True, False):
            tag = f"long{depth}.{int(comment)}"
            letters = quote_bytes(chars) if not comment else [tag + "Body"] * len(chars)
            if not comment:
                long_lines[tag] = (letters[CHARS.index("\n")], letters[CHARS.index("\r")])
            group = [tag, *letters]

            def delimiter(seq, last):
                return [
                    (i, sub(g, last if i == len(seq) - 1 else "longTrim"))
                    for i, g in enumerate(seq)
                ]

            rules.append((stop, delimiter(stop, "longTrim" if comment else "close"), [group], []))
            rules.append((["eof"], [(0, sub("eof", "unterminated"))], [group], []))
            rules.append(([chars], [(0, a.change(rename(chars, letters)))], [group], []))
            quoted[tag] = "longTrim" if comment else "open"
            quoted.update(
                rename(
                    letters,
                    ["longTrim"] * len(chars) if comment else [BYTES[ord(c)] for c in CHARS],
                )
            )
    for depth in bracket_levels:
        for comment in (True, False):
            head = ([raw["-"], raw["-"]] if comment else []) + [
                raw["["],
                *[raw["="]] * depth,
                raw["["],
            ]
            rules.append((head, delimiter(head, f"long{depth}.{int(comment)}")))
    rules.append(([raw["-"]], [(0, sub(raw["-"], "comment"))], [], [raw["-"]]))
    for i, c in enumerate("\"'"):
        rules.append(([raw[c]], [(0, sub(raw[c], f"open{i}"))]))
        quoted[f"open{i}"] = "open"
    once(rules)
    once(
        [(["boot", "unterminated"], [(0, sub("boot", "syntax.error.string"))])],
        visible=["boot", "unterminated"],
    )
    # Use the actual scratch glyphs for each bracket level. A CR/LF
    # pair in either order is one newline, while two identical breaks
    # count twice. Only the first newline at the opener disappears.
    a.join({pair: lf for lf, cr in long_lines.values() for pair in [(cr, lf), (lf, cr)]})
    change({cr: lf for lf, cr in long_lines.values()})
    once([([lf], [(0, sub(lf, "longTrim"))], [tag], []) for tag, (lf, _) in long_lines.items()])
    change(quoted)
    change({"longTrim": []})

    def literal(s):
        return ("open", *[CHAR[ord(c) - 32] for c in s], "close")

    # Resolve escapes after finding the closing quote. Only the leading
    # backslash is escaped, so a quoted backslash cannot escape twice.
    escapes = dict(zip("abfnrtv\\'\"", [7, 8, 12, 10, 13, 9, 11, 92, 39, 34]))
    for n in range(256):
        for width in (1, 2, 3):
            escapes[str(n).zfill(width)] = n
        for hi in {format(n // 16, "x"), format(n // 16, "X")}:
            for lo in {format(n % 16, "x"), format(n % 16, "X")}:
                escapes["x" + hi + lo] = n
    from escapes import unicode_escapes

    unicode_escapes(a, BYTES, once, change, sub)
    a.join({("escape", BYTES[10]): BYTES[10]})
    a.join({("escape", *[BYTES[ord(c)] for c in s]): BYTES[n] for s, n in sorted(escapes.items())})
    invalid = ["badEscape", "escape", "unicodeStart", "encode"]
    once(
        [(["boot", invalid], [(0, sub("boot", "syntax.error.escape"))])], visible=["boot", *invalid]
    )
    a.join(
        {literal(s): s for s in STYLES + COLORS}
        | {("open", g, "close"): c for g, c in zip(BYTES, SINGLE)}
        | {("open", "close"): "emptyString"}
    )
    number(a, "open", LIT)
    # Isolate whole identifiers before forming keyword ligatures.
    first = [raw[c] for c in ascii_letters + "_"]
    nums = [raw[c] for c in digits]
    # Keep the byte boundaries until we have validated the entire
    # numeral. Spaces, comments and string bodies break the scan. A
    # digit in an identifier is never the start of a number.
    point = raw["."]

    # All numeric scan tags are restored before interning and labels.
    scan_cells = iter(bank("cell", 256))

    def scan(chars):
        markers = [next(scan_cells) for _ in chars]
        restore.update(rename(markers, chars))
        return markers, [(0, a.change(rename(chars, markers)))]

    restore = {}
    hex_digits = [*nums, *(raw[c] for c in "abcdefABCDEF")]
    x, e, p, sign = [[raw[c] for c in group] for group in ("xX", "eE", "pP", "+-")]
    zero, start_zero = scan([nums[0]])
    integer, decimal_digit = scan(nums)
    fraction, fractional_digit = scan([point, *nums])
    prefix, hex_prefix = scan(x)
    whole, hex_digit = scan(hex_digits)
    leading, hex_point = scan([point])
    suffix, hex_fraction = scan([point, *hex_digits])
    exponent, start_exp = scan([*e, *p])
    exp_sign, polarity = scan(sign)
    power, exp_digit = scan(nums)
    decimal = [*zero, *integer]
    mantissa = [*whole, *suffix]
    pending = [*exponent, *exp_sign]
    active = [*decimal, *fraction, *prefix, *leading, *mantissa, *pending, *power]
    invalid = "badNumber"
    adjacent = [*first, *nums, point]
    once(
        [
            ([nums], [], [[*first, *nums]], []),
            ([x], hex_prefix, [zero], []),
            ([hex_digits], hex_digit, [[*prefix, *whole]], []),
            ([point], hex_point, [prefix], []),
            ([point], hex_fraction, [whole], []),
            ([hex_digits], hex_fraction, [[*leading, *suffix]], []),
            ([p], start_exp, [mantissa], []),
            ([nums], decimal_digit, [decimal], []),
            ([point], fractional_digit, [decimal], []),
            ([nums], fractional_digit, [fraction], []),
            ([e], start_exp, [[*decimal, *fraction]], []),
            ([sign], polarity, [exponent], []),
            ([nums], exp_digit, [[*pending, *power]], []),
            ([adjacent], [(0, sub(adjacent, invalid))], [active], []),
            ([point], [], [point], []),
            ([point], fractional_digit, [], [nums]),
            ([nums[0]], start_zero),
            ([nums], decimal_digit),
        ]
    )
    partial = [*prefix, *leading, *pending]
    once(
        [
            ([prefix], [], [], [[*whole, *leading]]),
            ([leading], [], [], [suffix]),
            ([exponent], [], [], [exp_sign]),
            ([pending], [], [], [power]),
            ([partial], [(0, sub(partial, invalid))]),
        ]
    )
    once(
        [(["boot", invalid], [(0, sub("boot", "syntax.error.number"))])], visible=["boot", invalid]
    )
    # Keep a binary exponent separate from any hexadecimal fraction.
    # The integer reader consumes the concatenated nibbles. Carry the
    # position of the point in bits, independent of the explicit p/P.
    places = [*leading, suffix[0]]
    rest = suffix[1:]
    # A reverse pass discards the zero suffix before counting
    # significant places. Preserve one digit in a bare 0x.0.
    from ot import words

    tail_mark, trim = "endHex", "hexZero"
    once([([rest], [], [], [rest]), ([rest], [(0, a.change({g: [g, tail_mark] for g in rest}))])])
    zero_digit = rest[0]
    cov = a.cover([zero_digit])
    a.lookup(
        8,
        [words(1, 14, 0, 1, 14 + len(cov), 1, a.gid(trim)) + cov + a.cover([trim, tail_mark])],
        repeat=1,
    )
    once([([trim], [(0, sub(trim, zero_digit))], [leading], [])])
    change({tail_mark: [], trim: []})
    once(
        [
            ([rest], [], [], [rest]),
            *[
                (
                    [rest],
                    [
                        (
                            0,
                            a.change(
                                {g: [restore[g], "binaryPlaces", INTEGERS[4 * n]] for g in rest}
                            ),
                        )
                    ],
                    [*[rest] * (n - 1), places],
                    [],
                )
                for n in range(1, 17)
            ],
            ([rest], [(0, a.change({g: [restore[g], "hexPrecision", INTEGERS[0]] for g in rest}))]),
            ([places], [], [], [rest]),
            ([places], [(0, sub(places, ["binaryPlaces", INTEGERS[0]]))]),
        ]
    )
    restore.update({g: [] for g in places})
    # Resolve e/E while validated decimal and hexadecimal exponents
    # are still disjoint from identifiers. Signed and unsigned exponents
    # share the ordinary decimal digit reader, including leading zeroes.
    a.join(
        {
            (g, s): mode
            for group, modes in (
                (exponent[:2], ("scaleUp", "scaleDown")),
                (exponent[2:], ("binaryUp", "binaryDown")),
            )
            for g in group
            for s, mode in zip(exp_sign, modes)
        }
    )
    restore.update(dict.fromkeys(exponent[:2], "scaleUp"))
    restore.update(dict.fromkeys(exponent[2:], "binaryUp"))
    change(restore)
    tail = bank("tail", len(first + nums))
    once([([first + nums], [(0, a.change(rename(first + nums, tail)))], [[*first, *tail]], [])])
    last = a.change({v: [v, "period"] for v in first + tail})
    once([([first + tail], [], [], [tail]), ([first + tail], [(0, last)])])
    spelling = dict(zip(ascii_letters + "_" + digits, tail))

    def symbol(s):
        return (raw[s[0]], *map(spelling.get, s[1:]), "period")

    def word(s):
        if "." not in s:
            return symbol(s)
        lib, name = s.split(".")
        return (*symbol(lib), raw["."], *symbol(name))

    a.join({(raw[":"], *symbol(name.split(".")[1])): method for method, name in METHODS.items()})
    # A hex literal carries a word terminator just like an identifier.
    # Normalize case only inside the literal, preserving mixed case names.
    tailhex = [spelling[c] for c in digits + "abcdefABCDEF"]
    starthex = [raw["x"], raw["X"]]
    once([([starthex], [(0, sub(starthex, "hexStart"))], [raw["0"]], [tailhex])])
    # Lowered to bits before any pointer is live.
    nibble = bank("p", 16)
    once(
        [
            (
                [tailhex],
                [(0, a.change(rename(tailhex, nibble + nibble[10:])))],
                [["hexStart", *nibble]],
                [],
            )
        ]
    )
    once([([nibble[0]], [(0, sub(nibble[0], "trimHex"))], [["hexStart", "trimHex"]], [nibble])])
    float_suffix = ["binaryUp", "binaryDown", "binaryPlaces"]
    once(
        [
            # Fourteen nibbles still fit when the high nibble is
            # one. Check the left edge so this never accepts a
            # matching suffix of an even longer coefficient.
            (
                [float_suffix],
                [],
                ["period", *[nibble] * 13, nibble[1], ["hexStart", "trimHex"]],
                [],
            ),
            # Keep all 64 bits for a floating conversion. Delay
            # rounding until the VM has loaded the unsigned word.
            *[
                (
                    [float_suffix],
                    [
                        (
                            0,
                            a.change(
                                {
                                    "binaryPlaces": "roundPlaces",
                                    "binaryUp": ["roundPlaces", INTEGERS[0], "binaryUp"],
                                    "binaryDown": ["roundPlaces", INTEGERS[0], "binaryDown"],
                                }
                            ),
                        )
                    ],
                    ["period", *[nibble] * n, ["hexStart", "trimHex"]],
                    [],
                )
                for n in range(14, 17)
            ],
            (
                [float_suffix],
                [(0, sub(float_suffix, "hexPrecision"))],
                ["period", *[nibble] * 14],
                [],
            ),
        ]
    )
    # Lua reads an integer hexadecimal mantissa modulo 2^64. Only
    # discard leading nibbles when at least sixteen follow them.
    once([([nibble], [(0, sub(nibble, "trimHex"))], [], [nibble] * 16)])
    change({"trimHex": []})
    a.join(
        {
            (raw["0"], "hexStart", *(nibble[int(c, 16)] for c in format(i, "x")), "period"): n
            for i, n in enumerate(INTEGERS)
        }
    )
    fractions = bank("selected", 1000)
    a.join({word(s): s for s in WORDS} | {word(s): g for s, g in SPELL.items() if s not in BASE})
    change({g: ["name", t] for g, t in zip(first, tail)})
    a.join(
        {
            (raw["."], raw["."], raw["."]): "varargs",
            (raw["<"], raw["<"]): "shl",
            (raw[">"], raw[">"]): "shr",
            (raw["."], raw["."]): "concat",
            (raw["="], raw["="]): "equal",
            (raw["~"], raw["="]): "unequal",
            (raw["<"], raw["="]): "le",
            (raw[">"], raw["="]): "ge",
            (raw["/"], raw["/"]): "floorDiv",
        }
    )
    # Field names are ordinary identifiers in parameters and expressions.
    # A constructor key and its dot/colon uses must have the same
    # identity. Keep the compact field token in all three positions.
    once(
        [
            (
                [FIELDS],
                [(0, a.change({k: "field." + k for k in FIELDS}))],
                [[raw[c] for c in "{,;"]],
                [raw["="]],
            ),
            # A label uses the same interned name as its goto.
            ([FIELDS], [], [[raw[":"]], [raw[":"]]], []),
            (
                [FIELDS],
                [(0, a.change({k: "field." + k for k in FIELDS}))],
                [[raw["."], raw[":"]]],
                [],
            ),
        ],
        visible=[
            *FIELDS,
            *("field." + k for k in FIELDS),
            *SPELL.values(),
            *METHODS,
            "varargs",
            "shl",
            "shr",
            "concat",
            "equal",
            "unequal",
            "le",
            "ge",
            "floorDiv",
            *(raw[c] for c in CHARS if not c.isspace()),
            *tail,
            *WORDS,
            "name",
            "period",
        ],
    )
    change(
        {k: ["name", *map(spelling.get, k), "period"] for k in FIELDS}
        | {"field." + k: k for k in FIELDS}
    )
    intern(a, tail + ["period"])
    # Split the fractional suffix into thousandths, preserving embedded
    # zeros. The last group is padded on the right, independently of
    # the integer reader's leading-zero handling.
    a.join(
        {
            (raw["."], *[raw[c] for c in str(n).zfill(w)]): fractions[n * 10 ** (3 - w)]
            for w in (1, 2, 3)
            for n in range(10**w)
        }
    )
    once([([raw["."]], [(0, sub(raw["."], ["decimalPart", INTEGERS[0]]))], [nums], [])])
    once(
        [
            ([fractions], [], [nums], []),
            ([fractions], [(0, a.change({v: [INTEGERS[0], v] for v in fractions}))]),
        ]
    )
    # Numeric suffixes disappear before any heap addresses are used.
    tail_digits = bank("cell", 10)
    once([([nums], [(0, a.change(rename(nums, tail_digits)))], [[*fractions, *tail_digits]], [])])
    # A trailing group of zeroes does not change the prefix.
    for _ in range(3):
        once(
            [
                ([tail_digits[0]], [], [], [tail_digits]),
                ([tail_digits[0]], [(0, sub(tail_digits[0], []))]),
            ]
        )
    a.join(
        {
            tuple(tail_digits[int(c)] for c in str(n).zfill(w)): fractions[n * 10 ** (3 - w)]
            for w in (3, 2)
            for n in range(10**w)
        }
    )
    change({v: fractions[i * 100] for i, v in enumerate(tail_digits)})
    change({g: ["decimalPart", INTEGERS[i]] for i, g in enumerate(fractions)})
    once([([nums[0]], [], [nums], []), ([nums[0]], [(0, sub(nums[0], "trimZero"))], [], [nums])])
    change({"trimZero": []})
    a.join({tuple(raw[c] for c in str(i)): INTEGERS[i] for i in range(10, len(INTEGERS))})
    change(rename(nums, NUM[:10]))
    # Preserve the boundary between a continuation group and a second
    # statement. This happens before whitespace disappears.
    once([([INTEGERS], [(0, a.change({g: ["widePart", g] for g in INTEGERS}))], [INTEGERS], [])])
    change(
        {g: "bad" for g in [*chars, *tail, "name", "period", "open", "escape"]}
        | {raw[c]: [] for c in " \n\t\r\v\f"}
        | {"comment": []}
        | {
            raw["&"]: "bitAnd",
            raw["~"]: "bitXor",
            raw["|"]: "bitOr",
            raw["."]: "dot",
            raw["%"]: "mod",
            raw["^"]: "power",
            raw["/"]: "divide",
            raw["["]: "ls",
            raw["]"]: "rs",
            raw["#"]: "length",
            raw[":"]: "colon",
        }
        | {raw[c]: v for c, v in SYMS.items()}
        | rename(nums, NUM[:10])
    )
    # Exponents that no longer fit one immediate are at least 1280.
    # This exceeds the binary64 range even after 64 point bits.
    once(
        [
            (
                [INTEGERS],
                [(0, sub(INTEGERS, "hugeExponent"))],
                [["binaryUp", "binaryDown", "scaleUp", "scaleDown"]],
                ["widePart"],
            ),
            (
                ["widePart", INTEGERS],
                [(1, sub(INTEGERS, "discardExponent")), (0, sub("widePart", "discardExponent"))],
                [["hugeExponent", "discardExponent"]],
                [],
            ),
        ]
    )
    change({"hugeExponent": INTEGERS[-1], "discardExponent": []})
    # Names can be observed through table keys, lexical introspection,
    # or error objects returned to a protected caller.
    # Discard the private copies in that case, before the two cursor walks.
    dynamic = [
        *ENV_ACCESS,
        SPELL["debug"],
        "pcall",
        SPELL["pcall"],
        "xpcall",
        SPELL["xpcall"],
        "coroutine.resume",
        SPELL["coroutine"],
        "load",
        SPELL["load"],
        SPELL["close"],
        "_ENV",
        "_G",
        "require",
        SPELL["require"],
        "global",
        "ls",
        "pairs",
        "next",
        "rawget",
        "rawset",
        "setmetatable",
        "string.gsub",
        "method.string.gsub",
    ]
    saved = SPELLINGS + PRESERVED
    once(
        [
            (["boot", dynamic], []),
            (["boot"], [(0, sub("boot", "trimSpelling"))]),
        ],
        visible=["boot", *dynamic],
    )
    once(
        [
            (
                [saved],
                [(0, sub(saved, "omitSpelling"))],
                [["trimSpelling", "omitSpelling"]],
                [],
            )
        ],
        visible=[*saved, "trimSpelling", "omitSpelling"],
    )
    change({"trimSpelling": "boot", "omitSpelling": []} | rename(PRESERVED, LETTERS))
    # Remaining hex numerals did not fit the small direct representation.
    # Regroup bits into six base-64 digits without rounding.
    bits = bank("bit", 2)
    once(
        [
            (
                [INTEGERS[0], "hexStart", *[nibble] * n, "bad"],
                [
                    (n + 2, sub("bad", "trimHex")),
                    (
                        1,
                        sub("hexStart", ["trimHex", *[bits[0]] * ((36 if n <= 8 else 66) - 4 * n)]),
                    ),
                    (0, sub(INTEGERS[0], "hexNumber" if n <= 8 else "hexLong")),
                ],
            )
            for n in range(3, 17)
        ]
    )
    change(
        {g: [bits[int(c)] for c in format(i, "04b")] for i, g in enumerate(nibble)}
        | {"trimHex": []}
    )
    a.join({tuple(bits[int(c)] for c in format(i, "06b")): v for i, v in enumerate(INTEGERS[:64])})
    # Normalize the declaration sugar, then number definitions by source
    # order. A filtered innermost-pair pass identifies matching ends.
    # A direct call can keep the compact primitive token if its name
    # never occurs in a binding position. Otherwise all uses, including
    # earlier closures, must go through the ordinary environment chain.
    once(
        [
            (
                [BASE],
                [(0, a.change({s: SPELL[s] for s in BASE}))],
                [["local", "global", "function", "dot", "colon", "for", "comma", "gt"]],
                [],
            ),
            (
                [BASE],
                [(0, a.change({s: SPELL[s] for s in BASE}))],
                [],
                [["comma", "eq", "lt", "rp", "in"]],
            ),
            ([MEMBERS], [], ["lp"], ["comma"]),
            (
                [MEMBERS],
                [(0, a.change({s: "mutable." + s for s in MEMBERS}))],
                [],
                [["eq", "comma"]],
            ),
        ],
        visible=TOKENS,
    )

    def indirect(direct, triggers):
        # Broadcast a single flag from the start mark. Never inspect a
        # literal, comment, or another spelling to determine a value.
        once(
            [(["boot", triggers], [(0, sub("boot", ["boot", "expandNames"]))])],
            visible=["boot", *triggers],
        )
        once(
            [
                (
                    [list(direct)],
                    [(0, a.change({k: [*seq(v), "expandNames"] for k, v in direct.items()}))],
                    ["expandNames"],
                    [],
                )
            ],
            visible=["expandNames", *direct],
        )
        change({"expandNames": []})

    for s in BASE:
        # A lexical environment may shadow even an unassigned primitive.
        indirect({s: SPELL[s]}, [SPELL[s], *ENV_ACCESS, *ROOT_ACCESS])
    # Keep module reads compact only when the table cannot be aliased.
    members = {s: [SPELL[s.split(".")[0]], "dot", SPELL[s.split(".")[1]]] for s in MEMBERS}
    mutable = {"mutable." + k: v for k, v in members.items()}
    indirect(
        members,
        [*(SPELL[s] for s in LIBRARIES), *mutable, "require", SPELL["require"], "_G", *ENV_ACCESS],
    )
    change(mutable)
    names = [*NAMES, *SPELL.values(), "global", "_VERSION", "_G", "_ENV", "self", "n"]
    a.join(
        {("local", "function", n): "define" + n for n in names}
        | {("global", "function", n): "globalFunction" + n for n in names}
    )
    # Declare the cell first. The closure must capture its own name.
    change(
        {"define" + n: ["local", n, "semi", n, "eq", "function"] for n in names}
        | {"globalFunction" + n: ["global", n, "semi", n, "eq", "function"] for n in names}
    )
    # Method declarations desugar to field assignments. Only the colon
    # form introduces self. Leave the body and its environment untouched.
    members = [*names, *FIELDS]
    once(
        [
            (
                ["function", names, *(["dot", members] * depth), sep, members, "lp"],
                [
                    (4 + 2 * depth, sub("lp", ["eq", "function", "lp", *extra])),
                    (2 + 2 * depth, sub(sep, "dot")),
                    (0, sub("function", [])),
                ],
                [],
                ahead,
            )
            for depth in range(5)
            for sep, ahead, extra in [
                ("dot", [], []),
                ("colon", ["rp"], ["self"]),
                ("colon", [], ["self", "comma"]),
            ]
        ],
        visible=TOKENS,
    )
    a.join({("function", n, "lp"): "namedFunction" + n for n in names}, visible=TOKENS)
    change({"namedFunction" + n: [n, "eq", "function", "lp"] for n in names})
    number(a, "function", FUN[:-6])
    # An elseif is a nested if in the previous else scope. Delay its
    # extra closing end until the original inner arm has been paired.
    number(a, "if", IF[:IF_COUNT])
    number(a, "elseif", IF[IF_COUNT:-4])
    change({i: ["else", i] for i in IF[IF_COUNT:]})
    number(a, "repeat", REPEAT[: -LOADED_LOOPS["repeat"]])
    fixed = bank("repeatHead", len(REPEAT))
    fix_repeat = a.change(rename(REPEAT, fixed))
    a.context(
        [([h, "until"], [(0, fix_repeat), (1, sub("until", u))]) for h, u in zip(REPEAT, UNTIL)],
        visible=[*REPEAT, "until"],
        repeat=len(REPEAT),
    )
    change(rename(fixed, REPEAT))
    number(a, "while", WHILE[: -LOADED_LOOPS["while"]])
    number(a, "for", FOR[: -LOADED_LOOPS["for"]])
    # Resolve functions and both kinds of conditional in the same pass.
    # Resolved delimiters disappear from the next pass's projection.
    paired = bank("paired", len(FUN) + len(IF))
    mark = a.change(rename(FUN + IF, paired))

    # Resolve each closing delimiter in two substitutions. Choosing its
    # row and column separately avoids a separate lookup per destination.
    def targets(item, labels):
        return dict(zip(labels, numbered_actions(a, item, labels)))

    assign_end = targets("end", END + FI[:IF_COUNT] + NEXT)
    assign_extra = dict(
        zip(
            FI[IF_COUNT:],
            numbered_actions(a, "end", [[f, "end"] for f in FI[IF_COUNT:]]),
        )
    )
    assign_else = targets("else", ELSE)
    assign_do = targets("do", BODY)

    def place(pos, ops):
        return [(pos, k) for k in ops]

    pairs = [([f, "end"], [(0, mark), *place(1, assign_end[e])]) for f, e in zip(FUN, END)]
    for i, e, f in zip(IF, ELSE, FI):
        begin = (0, mark)
        finish = assign_extra[f] if i in IF[IF_COUNT:] else assign_end[f]
        pairs.append(
            (
                [i, "then", "end"],
                [begin, (1, sub("then", "pairedThen")), *place(2, finish)],
            )
        )
        pairs.append(
            (
                [i, "then", "else", "end"],
                [
                    begin,
                    (1, sub("then", "thenElse")),
                    *place(2, assign_else[e]),
                    *place(3, finish),
                ],
            )
        )
    resolved = bank("loop", len(LOOP))
    mark_loop = a.change(rename(LOOP, resolved))
    for head, body, end in zip(LOOP, BODY, NEXT):
        pairs.append(
            (
                [head, "do", "end"],
                [
                    (0, mark_loop),
                    *place(1, assign_do[body]),
                    *place(2, assign_end[end]),
                ],
            )
        )
    # Resolving an anonymous function in a loop header can reveal the
    # loop's do after the scan has already passed its head. Leave it
    # available to that head on the next pass. An unresolved end
    # between head and do can still belong to a nested header expression.
    pairs.append((["do", "end"], [], [[*LOOP, "end"]], []))
    pairs.append((["do", "end"], [(0, sub("do", "blockDo")), (1, sub("end", "endDo"))]))
    a.context(
        pairs,
        visible=[
            *FUN,
            *IF,
            *LOOP,
            "do",
            "for",
            "while",
            "if",
            "function",
            "then",
            "else",
            "elseif",
            "end",
        ],
        repeat=len(paired),
    )
    change(
        rename(resolved, LOOP)
        | rename(paired, FUN + IF)
        | {"pairedThen": "then"}
        | dict.fromkeys(IF, "if")
    )
    resolve(a, NAMES[:NAME_COUNT], TOKENS, once, change, sub)
    change(rename(TOKENS, SOURCE) | {"boot": ["init", PC]})
    # Keep these headers outside the token stream. A neighbouring header
    # or the end of the record closes the previous string, even if empty.
    number(a, "directField", ARG_HEADERS)
    change(
        rename(data, BYTES)
        | {h: ["close", h] for h in ARG_HEADERS}
        | {"directEnd": ["close", "directEnd"]}
    )


def numbered_actions(a, item, labels):
    # Select a row then a column on the same glyph. Only the result
    # of the second substitution survives as a label. This shares both
    # selectors instead of allocating a unique lookup per destination.
    width = 12
    rows = bank("labelRow", (len(labels) + width - 1) // width)
    choose = [a.change({item: row}) for row in rows]
    col = [a.change(dict(zip(rows, labels[j::width]))) for j in range(min(width, len(labels)))]
    return [(choose[i // width], col[i % width]) for i in range(len(labels))]


def number(a, item, labels):
    actions = [[(0, row), (0, col)] for row, col in numbered_actions(a, item, labels)]
    rules = [([item], ops, [prev], []) for prev, ops in zip(labels, actions[1:])]
    # Once full, the previous visible glyph is either the final label
    # or an unnumbered item. Do not restart at label zero on overflow.
    full = [labels[-1], item]
    a.context(
        [*rules, ([item], [], [full], []), ([item], actions[0])],
        visible=[item, *labels],
        repeat=1,
    )


def intern(a, alphabet):
    # Compare one column at a time against the first remaining identifier.
    # A mismatch is restored so it can be selected on a later pass.
    root, other = "root", "name"
    # Two octal digits encode each of the 63 legal name characters.
    # A ninth symbol terminates the spelling, so a prefix cannot alias
    # a longer name. This keeps column storage linear in 16 rather
    # than 63 glyphs per character, with no hashing or truncation.
    digits = alphabet[:8]
    pairs = [(digits[i // 8], digits[i % 8]) for i in range(len(alphabet) - 1)]
    a.change(dict(zip(alphabet[:-1], pairs)), repeat=1)
    alphabet = [*digits, alphabet[-1]]
    size = len(alphabet)
    width = 2 * 80 + 1
    # own and compare consume the column markers on every pass.
    scratch = SCAN_SPACE
    assert len(scratch) >= 2 * width * size
    columns = [scratch[i : i + size] for i in range(0, 2 * width * size, size)]
    ref, cand = columns[:width], columns[width:]
    same, miss, valid = [bank(prefix, size) for prefix in ("same", "miss", "valid")]
    select = a.context(
        [([other], [], [[other, root]], []), ([other], [(0, a.change({other: root}))])],
        visible=[root, other],
    )
    # Factor the column number into row and column selectors just like
    # source labels. The first selector preserves the digit as well.
    grid = ref + cand
    stride = 18
    # Row selection consumes each intermediate digit immediately.
    # Label resolution and heap allocation only run after interning.
    cells = iter(bank("cell", len(grid) * size))
    groups = [[next(cells) for _ in alphabet] for _ in range(0, len(grid), stride)]
    select_row = [a.change(rename(alphabet, row)) for row in groups]
    select_col = [
        a.change({x: y for row, col in zip(groups, grid[i::stride]) for x, y in zip(row, col)})
        for i in range(stride)
    ]
    columns = []
    for i, prev in enumerate([root, *ref[:-1], other, *cand[:-1]]):
        actions = [(0, select_row[i // stride]), (0, select_col[i % stride])]
        columns.append(([alphabet], actions, [prev], []))
    order = a.context(columns)
    tests = []
    yes = a.change({g: s for row in cand for g, s in zip(row, same)})
    no = a.change({g: s for row in cand for g, s in zip(row, miss)})
    check = a.context(
        [([same], [(0, a.change(rename(same, valid)))], [[root, other, *valid[:-1]]], [])]
    )
    for r, c in zip(ref, cand):
        compare = a.context(
            [([y], [(0, yes)], [x], []) for x, y in zip(r, c)] + [([c], [(0, no)])], visible=r + c
        )
        tests.append(([c], [(0, compare), (0, check)]))
    compare = a.context(tests)
    # The representative retains its characters in a private projection.
    # Only the duplicates go through the reverse deletion pass.
    saved = [*bank("spellingDigit", 8), PRESERVED[-1]]
    own = a.change(
        {g: s for row in ref for g, s in zip(row, saved)} | dict.fromkeys(ref[-1][:-1], "bad")
    )
    reset = {g: s for row in [valid, miss, same] for g, s in zip(row, alphabet)} | {
        "drop": [],
        valid[-1]: [],
    }
    # Walk back from a matched terminator to the candidate marker.
    # A shorter prefix never reaches that terminator. Only complete
    # duplicates become references to this pass's representative.
    from ot import words

    accepted = sorted([*valid[:-1], other], key=a.gid)
    left = a.cover(accepted)
    right = a.cover([valid[-1], "drop"])
    base = 12 + 2 * len(accepted)
    rev = (
        words(
            1,
            base,
            0,
            1,
            base + len(left),
            len(accepted),
            *(a.gid("duplicate" if g == other else "drop") for g in accepted),
        )
        + left
        + right
    )
    erase = a.lookup(8, [rev])
    # Commit the spelling and reset temporary digits in one pass.
    # Neither the name nor the stored representative is a scratch digit.
    for name, spelling in zip(NAMES, SPELLINGS):
        commit = a.change(reset | {root: [name, spelling], "duplicate": name})
        for k in [select, order, compare, own, erase, commit]:
            a.passes.append(len(a.entries))
            a.entries.append(a.entries[k])
    # Reconstitute the actual key bytes once, after all comparisons.
    # The unassigned suffix of an overlong name remains a lexical error.
    encoded = dict(zip(digits, saved))
    a.join({(encoded[x], encoded[y]): g for (x, y), g in zip(pairs, PRESERVED)})
