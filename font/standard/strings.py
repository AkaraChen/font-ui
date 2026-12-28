"""String library over the same byte stream used by comparison and display."""

from lex import BUILTINS, BYTES, SIGNED, SINGLE
from lex import INTEGERS as UINT
from machine import rename, reorder
from runtime import COUNT, DATA, PTR, RESULTS, STRING, VAL

EMPTY = "emptyString"
ZERO, ONE = UINT[:2]
STRINGLIKE = [*STRING, *PTR]


def library(m, register, text, read_text, promote):
    r = m.rule
    from runes import find_offset

    find_offset(m, text, read_text, register, promote)
    argc = COUNT
    neg = SIGNED[: -len(UINT)]
    inc = rename(UINT[:-1], UINT[1:])
    dec = rename(UINT[1:], UINT[:-1])
    byte = rename(BYTES, UINT[:256])
    single = rename(BYTES, SINGLE)
    for group, kind in [
        ("nil", "nil"),
        (["true", "false"], "boolean"),
        (SIGNED, "number"),
        (STRING, "string"),
        (BUILTINS, "function"),
    ]:
        r(["call", argc[1], group, "type"], ["got", "kind." + kind])
    r(["call", argc[1], PTR, "type"], ["read", 3, "classOf"])
    for kind, tag in [
        ("closure", "function"),
        ("table", "table"),
        ("pair", "string"),
        ("repetition", "string"),
        ("identityString", "string"),
        ("decimalValue", "number"),
        ("string", "string"),
    ]:
        r(["classOf", kind, DATA, DATA], ["got", "kind." + tag])

    subject, read_subject = register("subject", STRINGLIKE)
    r(["call", argc[1], PTR, "string.len"], ["read", 3, "sizeOf", 3])
    r(["call", argc[1], STRINGLIKE, "string.len"], ["countBytes", 3])
    r(["countBytes", STRINGLIKE], ["print", 2, text["close"], "countNext", ZERO])
    r(["countNext"], ["countByte", "?"], after=read_text)
    r(["countByte", BYTES, UINT[:-1]], ["countNext", (3, inc)])
    # At the boundary, defer a carry until the text port has drained.
    # This leaves short lengths on their existing fast path. Multiple
    # carries feed the same wide integer adder as Lua expressions.
    r(["countByte", BYTES, UINT[-1]], ["countNext", ZERO, "byteCarry"])
    r(["countByte", "close", UINT], ["got", 3])

    # Length and extraction are separate walks. Normalize a relative
    # position by incrementing it once per byte in the first walk.
    position, read_position = register("position", UINT)
    source, read_source = register("left", [*BYTES, "close"])
    shifted = {v: SIGNED[i + 1] if i < len(SIGNED) - 1 else v for i, v in enumerate(SIGNED)}
    fixed = {v: v for v in SIGNED}
    # Clamp full-width integer positions before normalizing relative
    # indices. The high word of a long integer includes its sign bit.
    slices = ["string.sub", "string.byte"]
    r(
        ["call", argc[3], PTR, [*SIGNED, *PTR], STRINGLIKE, slices],
        ["read", 3, "rangeBound", "boundEnd", 4, 5, 6],
    )
    r(
        ["call", argc[3], SIGNED, PTR, STRINGLIKE, slices],
        ["read", "?", "rangeBound", "boundStart", 3, (4, subject), 5, 6],
        after=read_subject,
    )
    r(["call", argc[2], PTR, STRINGLIKE, slices], ["read", 3, "rangeBound", "boundOnly", 4, 5])
    r(["rangeBound", "longBits", PTR, [*PTR, *SIGNED]], ["read", 3, "boundHigh"])
    r(["rangeBound", "longBits", UINT, [*PTR, *SIGNED]], ["clamped", UINT[-1]])
    r(["rangeBound", "wideNumber", PTR, PTR], ["clamped", UINT[-1]])
    r(["boundHigh", "wideNumber", PTR, PTR], ["unpackWord", 3, 4, "boundDigits"])
    limb = UINT[:64]
    for sign, bound in [(limb[:8], UINT[-1]), (limb[8:16], SIGNED[0])]:
        r(["digits", *[limb] * 4, sign, ZERO, "boundDigits"], ["clamped", bound])
    r(["clamped", SIGNED, "boundEnd"], ["call", argc[3], 2])
    r(["clamped", SIGNED, "boundOnly"], ["call", argc[2], 2])
    signed, fetch = register("limit", SIGNED)
    r(
        ["clamped", SIGNED, "boundStart", SIGNED],
        ["call", argc[3], (2, signed), 4, "?"],
        after=fetch,
    )
    for op in ("string.sub", "string.byte"):
        r(["call", argc[3], SIGNED, SIGNED, STRINGLIKE, op], ["range", 3, 4, 5, op])
    r(["call", argc[2], SIGNED, STRINGLIKE, "string.sub"], ["range", UINT[-1], 3, 4, "string.sub"])
    r(["call", argc[2], SIGNED, STRINGLIKE, "string.byte"], ["range", 3, 3, 4, "string.byte"])
    r(["call", argc[1], STRINGLIKE, "string.byte"], ["range", ONE, ONE, 3, "string.byte"])
    for i, ends in enumerate([UINT, neg]):
        for j, starts in enumerate([UINT, neg]):
            counter = f"range{i}{j}"
            step = f"shift{i}{j}"
            r(
                ["range", ends, starts, STRINGLIKE],
                ["print", "?", text["close"], counter, 2, 3, (4, subject)],
                after=read_subject,
            )
            r([counter], [step, "?"], after=read_text)
            adjust = [(3, shifted if i else fixed), (4, shifted if j else fixed)]
            r([step, BYTES, SIGNED, SIGNED], [(2, source), counter, *adjust])
            r([step, "close", SIGNED, SIGNED], [source["close"], "sliceStart", *adjust])
    r(["sliceStart", [*neg, ZERO], SIGNED, "string.sub"], ["discardSource", "got", EMPTY])
    r(["sliceStart", [*neg, ZERO], SIGNED, "string.byte"], ["discardSource", "received", argc[0]])
    # With one position string.byte(s, i) uses i as the end as well.
    # Otherwise start positions below one are clipped like string.sub.
    r(["sliceStart", UINT, [*neg, ZERO], "string.byte"], ["sliceStart", 2, ONE, "string.byte"])
    r(["sliceStart", UINT, [*neg, ZERO], "string.sub"], ["sliceStart", 2, ONE, "string.sub"])
    r(["sliceStart", UINT, UINT], ["sliceNext", EMPTY, 2, 3])
    r(["sliceNext"], ["sliceByte", "?"], after=read_source)
    r(["sliceByte", "close", VAL, UINT, UINT, "string.sub"], ["got", 3])
    r(["sliceByte", "close", VAL, UINT, UINT, "string.byte"], ["received", argc[0]])
    r(["sliceByte", BYTES, VAL, ZERO, UINT, "string.sub"], ["discardSource", "got", 3])
    r(["sliceByte", BYTES, VAL, ZERO, UINT, "string.byte"], ["discardSource", "received", argc[0]])
    r(["sliceByte", BYTES, VAL, UINT[1:], UINT[2:]], ["sliceNext", 3, (4, dec), (5, dec)])
    r(["sliceByte", BYTES, VAL, UINT[1:], ONE, "string.byte"], ["beginBytes", (2, byte), (4, dec)])
    r(
        ["beginBytes", UINT, UINT],
        ["byteValues", "?", argc[1], 2, (3, position)],
        after=read_position,
    )
    r(["byteValues", ZERO, RESULTS], ["discardSource", "received", 3])
    r(["byteValues", UINT[1:]], ["nextValue", "?", (2, dec)], after=read_source)
    r(["nextValue", "close", UINT, RESULTS], ["received", 4])
    for i, c in enumerate(RESULTS[:-1]):
        r(
            ["nextValue", BYTES, UINT, c],
            ["byteValues", "?", RESULTS[i + 1], (2, byte), (3, position)],
            after=read_position,
        )
    # When a thirteenth byte really exists, spill the preceding results
    # once. Consume the remaining source register in order.
    slots, _ = register("arg", VAL)
    move = reorder(m, *register("target", DATA), promote)
    last = len(RESULTS) - 1
    r(
        ["nextValue", BYTES, UINT, RESULTS[-1], *[UINT[:256]] * last],
        [
            "collectPack",
            "nil",
            ZERO,
            "spillByte",
            (2, byte),
            3,
            *[(j, slots) for j in range(5, 5 + last)],
        ],
    )
    move(["saveByte", UINT, UINT, UINT, PTR], ["writeIndex", 2, 4, 5, "savedByte", 3, 4, 5])
    r(["savedByte", ZERO], ["discardSource", "finishBytes"])
    r(["savedByte", UINT[1:]], ["spillNext", "?", (2, dec)], after=read_source)
    r(["spillNext", "close", UINT], ["finishBytes"])
    r(["spillNext", BYTES, UINT, UINT[:-1]], ["saveByte", (2, byte), 3, (4, inc)])
    move(["finishBytes", UINT, PTR], ["writeIndex", 2, "n", 3, "spread", 2, 3])
    r(
        ["sliceByte", BYTES, EMPTY, UINT[1:], ONE, "string.sub"],
        ["sliceNext", (2, single), (4, dec), ONE, "string.sub"],
    )
    r(
        ["sliceByte", BYTES, VAL, UINT[1:], ONE, "string.sub"],
        ["new", "pair", (2, single), 3, "foldText", (4, dec), ONE, "string.sub"],
    )
    # Canonical single-byte substrings are valid general Action keys.
    r(["foldText", PTR, UINT], ["sliceNext", 2, 3])
    r(["discardSource"], ["dropSource", "?"], after=read_source)
    r(["dropSource", BYTES], ["discardSource"])
    r(["dropSource", "close"], [])

    # Convert the evaluated argument stack, whose rightmost value is
    # first, into a persistent string tree.
    for name, limit in [("string.char", 256), ("utf8.char", 128)]:
        for i, c in enumerate(argc):
            r(
                ["call", c, *([UINT[:limit]] * i), name],
                [
                    "moreChars",
                    EMPTY,
                    *[(j, rename(UINT[:limit], SINGLE[:limit])) for j in range(3, i + 3)],
                    "charsDone",
                ],
            )
    r(["call", argc[1], [*neg, *UINT[256:]], "string.char"], ["raise", "charRangeError"])
    converters = ["string.char", "utf8.char"]
    r(
        ["call", argc[1], STRINGLIKE, "string.char"],
        ["call", argc[1], 3, "math.tointeger", "checkedChar"],
    )
    r(["call", argc[1], VAL, converters], ["raise", "charRangeError"])
    # Mixed-width arguments take the same checked conversion as individual
    # calls. Large final arguments already arrive as a private snapshot.
    for i, c in enumerate(argc[2:], 2):
        r(
            ["call", c, *[VAL] * i, converters],
            [
                "collectPack",
                "nil",
                ZERO,
                *[(j, slots) for j in range(3, i + 3)],
                "charArgs",
                UINT[i],
                i + 3,
            ],
        )
    r(["call", argc[3], STRINGLIKE, PTR, STRINGLIKE, "string.rep"], ["read", 4, "wideRep"])
    r(["wideRep", "longBits", PTR, DATA], ["read", 3, "boundHigh", "repWide"])
    r(["clamped", neg, "repWide"], ["got", EMPTY])
    r(["clamped", UINT, "repWide"], ["raise", "repSizeError"])
    r(["moreChars", STRINGLIKE, "charsDone"], ["got", 2])
    r(["moreChars", STRINGLIKE, SINGLE], ["new", "pair", 2, 3, "moreChars"])

    for kind in ("lower", "upper", "reverse"):
        r(
            ["call", argc[1], STRINGLIKE, "string." + kind],
            ["print", 3, text["close"], "convert", EMPTY, kind],
        )
        r(["convertByte", "close", STRINGLIKE, kind], ["got", 3])
    r(["convert"], ["convertByte", "?"], after=read_text)
    for kind, fn in [("lower", bytes.lower), ("upper", bytes.upper)]:
        mapping = {g: SINGLE[fn(bytes([i]))[0]] for i, g in enumerate(BYTES)}
        r(
            ["convertByte", BYTES, STRINGLIKE, kind],
            ["new", "pair", (2, mapping), 3, "converted", kind],
        )
    r(
        ["convertByte", BYTES, STRINGLIKE, "reverse"],
        ["new", "pair", "?", (2, single), (3, subject), "converted", "reverse"],
        after=read_subject,
    )
    r(["converted", PTR], ["convert", 2])

    # A repetition retains the original byte sequence once. Length
    # only needs a single walk, even when the subject is itself a rope.
    r(["call", argc[2], [ZERO, *neg], STRINGLIKE, "string.rep"], ["got", EMPTY])
    r(["call", argc[2], UINT[1:], STRINGLIKE, "string.rep"], ["new", "repetition", 3, 4, "got"])
    r(["printed", "repetition", UINT, STRINGLIKE, PTR], ["emitCopies", 3, 4])
    r(["emitCopies", ZERO, STRINGLIKE], [])
    r(
        ["emitCopies", UINT[1:], STRINGLIKE],
        ["print", "?", "emitCopies", (2, dec), 3, (3, subject)],
        after=read_subject,
    )
    r(["call", argc[3], STRINGLIKE, [ZERO, *neg], STRINGLIKE, "string.rep"], ["got", EMPTY])
    r(["call", argc[3], STRINGLIKE, ONE, STRINGLIKE, "string.rep"], ["got", 5])


def wide_repetition(m, register, promote):
    r = m.rule
    argc = COUNT
    r(["call", argc[2], PTR, STRINGLIKE, "string.rep"], ["read", 3, "wideRep", 4])
    # Factor a large count into groups of 64 plus a partial group.
    # Neither group needs to allocate one heap cell per copy.
    from machine import reorder
    from words32 import D, Z

    move = reorder(m, *register("target", DATA), promote)
    r(["wideRep", "wideNumber", PTR, PTR, STRINGLIKE], ["unpackWord", 3, 4, "wideCopies", 5])
    r(["digits", D, D, D, D, D, D[32:], "wideCopies", STRINGLIKE], ["got", EMPTY])
    move(
        ["digits", D, D, D, D, D, D[:32], "wideCopies", STRINGLIKE],
        ["packWord", 3, 4, 5, 6, 7, Z, "copies64", 2, 9],
    )
    move(
        ["got", [*UINT, *PTR], "copies64", D, STRINGLIKE],
        ["call", COUNT[2], UINT[64], 5, "string.rep", "copyBlock", 2, 4, 5],
    )
    move(
        ["got", PTR, "copyBlock", UINT, D, STRINGLIKE],
        ["new", "repetition", 4, 2, "copyTail", 5, 6],
    )
    # The quotient can itself span more than one immediate. Recursion
    # consumes a base-64 limb on each descent, keeping the remainder.
    move(
        ["got", PTR, "copyBlock", PTR, D, STRINGLIKE],
        ["call", COUNT[2], 4, 2, "string.rep", "copyRemainder", 5, 6],
    )
    r(["got", PTR, "copyRemainder"], ["copyTail", 2])
    r(["copyTail", PTR, Z, STRINGLIKE], ["got", 2])
    move(["copyTail", PTR, D, STRINGLIKE], ["new", "repetition", 3, 4, "copyJoin", 2])
    r(["copyJoin", PTR, PTR], ["new", "pair", 2, 3, "got"])
    r(["wideRep", "longBits", PTR, DATA, STRINGLIKE], ["read", 3, "boundHigh", "repWide"])


def char_results(m, register, promote):
    r = m.rule
    argc = COUNT
    last = len(RESULTS) - 1
    converters = ["string.char", "utf8.char"]
    inc = rename(UINT[:-1], UINT[1:])
    move = reorder(m, *register("target", DATA), promote)
    move(["got", PTR, "spillByte", UINT, UINT], ["saveByte", 4, 5, UINT[last + 1], 2])
    r(["got", UINT[:256], "checkedChar"], ["got", (2, rename(UINT[:256], SINGLE))])
    r(["got", VAL, "checkedChar"], ["raise", "charRangeError"])
    move(["got", PTR, "charArgs", UINT, converters], ["charRun", ONE, 4, 2, EMPTY, 5])
    run = [UINT, UINT, PTR, STRINGLIKE, converters]
    move(["charRun", *run], ["indexed", 2, 4, "charItem", *range(2, 7)])
    move(["got", VAL, "charItem", *run], ["call", argc[1], 2, 8, "charPiece", *range(4, 9)])
    r(["raise", VAL, "charPiece", *run], ["raise", 2])
    move(["got", STRINGLIKE, "charPiece", *run], ["new", "pair", 2, 7, "charLink", 4, 5, 6, 8])
    move(
        ["charLink", PTR, UINT, UINT, PTR, converters], ["compare", 3, 4, "charDone", 2, 3, 4, 5, 6]
    )
    r(["sameValue", "charDone", PTR, UINT, UINT, PTR, converters], ["got", 3])
    move(
        ["different", "charDone", PTR, UINT[:-1], UINT, PTR, converters],
        ["charRun", (4, inc), 5, 6, 3, 7],
    )
