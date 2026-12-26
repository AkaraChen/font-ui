"""String library over the same byte stream used by comparison and display."""

from lex import BUILTINS, BYTES, SIGNED, SINGLE
from lex import INTEGERS as UINT
from machine import rename
from runtime import COUNT, DATA, PTR, STRING, VAL

EMPTY = "emptyString"
ZERO, ONE = UINT[:2]
STRINGLIKE = [*STRING, *PTR]


def library(m, register, text, read_text):
    r = m.rule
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
        ("string", "string"),
    ]:
        r(["classOf", kind, DATA, DATA], ["got", "kind." + tag])

    r(["call", argc[1], STRINGLIKE, "string.len"], ["countBytes", 3])
    r(["countBytes", STRINGLIKE], ["print", 2, text["close"], "countNext", ZERO])
    r(["countNext"], ["countByte", "?"], after=read_text)
    r(["countByte", BYTES, UINT[:-1]], ["countNext", (3, inc)])
    r(["countByte", "close", UINT], ["got", 3])

    # Length and extraction are separate walks. Normalize a relative
    # position by incrementing it once per byte in the first walk.
    source, read_source = register("slice", [*BYTES, "close"])
    shifted = {v: SIGNED[i + 1] if i < len(SIGNED) - 1 else v for i, v in enumerate(SIGNED)}
    fixed = {v: v for v in SIGNED}
    for op in ("string.sub", "string.byte"):
        r(["call", argc[3], SIGNED, SIGNED, STRINGLIKE, op], ["range", 3, 4, 5, op])
    r(["call", argc[2], SIGNED, STRINGLIKE, "string.sub"], ["range", UINT[-1], 3, 4, "string.sub"])
    r(["call", argc[2], SIGNED, STRINGLIKE, "string.byte"], ["range", 3, 3, 4, "string.byte"])
    r(["call", argc[1], STRINGLIKE, "string.byte"], ["range", ONE, ONE, 3, "string.byte"])
    subject, read_subject = register("subject", STRINGLIKE)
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
    r(["sliceStart", [*neg, ZERO], SIGNED, "string.byte"], ["discardSource", "got", "nil"])
    r(["sliceStart", UINT, [*neg, ZERO], "string.byte"], ["discardSource", "got", "nil"])
    r(["sliceStart", UINT, [*neg, ZERO], "string.sub"], ["sliceStart", 2, ONE, "string.sub"])
    r(["sliceStart", UINT, UINT], ["sliceNext", EMPTY, 2, 3])
    r(["sliceNext"], ["sliceByte", "?"], after=read_source)
    r(["sliceByte", "close", VAL, UINT, UINT, "string.sub"], ["got", 3])
    r(["sliceByte", "close", VAL, UINT, UINT, "string.byte"], ["got", "nil"])
    r(["sliceByte", BYTES, VAL, ZERO, UINT, "string.sub"], ["discardSource", "got", 3])
    r(["sliceByte", BYTES, VAL, ZERO, UINT, "string.byte"], ["discardSource", "got", "nil"])
    r(["sliceByte", BYTES, VAL, UINT[1:], UINT[2:]], ["sliceNext", 3, (4, dec), (5, dec)])
    r(["sliceByte", BYTES, VAL, UINT[1:], ONE, "string.byte"], ["discardSource", "got", (2, byte)])
    r(
        ["sliceByte", BYTES, VAL, UINT[1:], ONE, "string.sub"],
        ["new", "pair", (2, single), 3, "foldText", (4, dec), ONE, "string.sub"],
    )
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

    r(["call", argc[2], SIGNED, STRINGLIKE, "string.rep"], ["repeatText", EMPTY, 3, 4])
    r(["repeatText", STRINGLIKE, [*neg, ZERO], STRINGLIKE], ["got", 2])
    r(
        ["repeatText", STRINGLIKE, UINT[1:], STRINGLIKE],
        ["new", "pair", "?", 2, "repeatText", (3, dec), 4, (4, subject)],
        after=read_subject,
    )
