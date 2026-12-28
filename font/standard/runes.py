"""Range checks and accumulation for UTF-8 bytes."""

from lex import BYTES, SIGNED
from lex import INTEGERS as U
from machine import rename, reorder
from runtime import COUNT, DATA, PTR, RESULTS, STRING, VAL


def intervals(m, register, promote):
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    S = [*STRING, *PTR]
    O = U[1]
    Z = U[0]
    neg = SIGNED[: -len(U)]
    ops = ["utf8.len", "utf8.codepoint"]
    modes = ["false", "true"]
    r(["got", [*SIGNED, *PTR], "checkedRune"], ["call", COUNT[1], 2, "utf8.char"])
    r(["got", VAL, "checkedRune"], ["raise", "charRangeError"])
    r(["call", COUNT[2], "nil", S, ops], ["call", COUNT[1], 4, 5])
    r(["call", COUNT[3], [*SIGNED, "nil"], "nil", S, ops], ["call", COUNT[3], 3, O, 5, 6])
    r(["call", COUNT[4], VAL, [*SIGNED, "nil"], "nil", S, ops], ["call", COUNT[4], 3, 4, O, 6, 7])
    r(
        ["call", COUNT[4], VAL, "nil", SIGNED, S, "utf8.len"],
        ["call", COUNT[4], 3, neg[-1], 5, 6, "utf8.len"],
    )
    r(
        ["call", COUNT[4], VAL, "nil", SIGNED, S, "utf8.codepoint"],
        ["call", COUNT[4], 3, 5, 5, 6, "utf8.codepoint"],
    )
    # Preserve the last byte of the range even when it is a continuation.
    for op in ops:
        end = neg[-1] if op == "utf8.len" else 3
        r(["call", COUNT[2], SIGNED, S, op], ["runeBounds", end, 3, 4, op, "false"])
        r(["call", COUNT[3], SIGNED, SIGNED, S, op], ["runeBounds", 3, 4, 5, op, "false"])
        for flag, mode in [(["false", "nil"], "false"), (VAL, "true")]:
            r(["call", COUNT[4], flag, SIGNED, SIGNED, S, op], ["runeBounds", 4, 5, 6, op, mode])
        r(["call", COUNT[3], "nil", SIGNED, S, op], ["call", COUNT[2], 4, 5, op])
    ctx = [S, ops, modes]
    move(
        ["runeBounds", SIGNED, SIGNED, *ctx],
        ["call", COUNT[1], 4, "string.len", "runeSize", 2, 3, 4, 5, 6],
    )
    # Negative i and j are byte positions relative to len+1.
    inc = rename(U[:-1], U[1:])
    move(
        ["got", U[:-1], "runeSize", neg, SIGNED, *ctx],
        ["add", (2, inc), 4, "runeRight", 2, 5, 6, 7, 8],
    )
    move(["got", SIGNED, "runeRight", U, SIGNED, *ctx], ["runeCheck", 4, 2, 5, 6, 7, 8])
    r(["got", U, "runeSize", U], ["runeCheck", 2, 4])
    move(["runeCheck", U[:-1], SIGNED, neg, *ctx], ["add", (2, inc), 4, "runeLeft", 2, 3, 5, 6, 7])
    move(["got", SIGNED, "runeLeft", U, SIGNED, *ctx], ["runeCheck", 4, 5, 2, 6, 7, 8])
    r(["runeCheck", U, SIGNED, [*neg, Z], *ctx], ["raise", "utfStart"])
    move(
        ["runeCheck", U[:-1], SIGNED, U[1:], S, "utf8.len", modes],
        ["le", (2, inc), 4, "utfInitial", 2, 3, 4, 5, "utf8.len", 7],
    )
    r(["got", "false", "utfInitial", U, SIGNED, U, *ctx], ["raise", "utfStart"])
    r(["got", "true", "utfInitial"], ["utfEnd"])
    r(["runeCheck", U, SIGNED, U[1:], S, "utf8.codepoint", modes], ["utfEnd", 2, 3, 4, 5, 6, 7])
    move(["utfEnd", U, SIGNED, U, *ctx], ["le", 2, 3, "utfFinal", 3, 4, 5, 6, 7])
    r(["got", "false", "utfFinal", SIGNED, U, *ctx], ["raise", "utfFinish"])
    move(["got", "true", "utfFinal", SIGNED, U, *ctx], ["le", 4, 5, "utfInRange", 4, 5, 6, 7, 8])
    r(["got", "false", "utfInRange", SIGNED, U, S, "utf8.len", modes], ["got", Z])
    r(["got", "false", "utfInRange", SIGNED, U, S, "utf8.codepoint", modes], ["received", COUNT[0]])
    # Byte i is consumed only if its start is in [i,j].
    move(["got", "true", "utfInRange", U, U, *ctx], ["beginRunes", 6, 5, 5, 4, 7, 8])
    vals = [*U, *PTR]
    # A range of more than twelve code points uses the same open-list
    # representation as byte and unpack. Spill only if a 13th result exists.
    slots, _ = register("arg", VAL)
    last = len(RESULTS) - 1
    r(
        [
            "got",
            vals,
            "decodedPoint",
            U,
            U,
            U,
            "utf8.codepoint",
            modes,
            RESULTS[-1],
            *[vals] * last,
        ],
        [
            "collectPack",
            "nil",
            Z,
            "spillPoint",
            2,
            4,
            5,
            6,
            8,
            *[(i, slots) for i in range(10, 10 + last)],
        ],
    )
    move(
        ["got", PTR, "spillPoint", vals, U, U, U, modes],
        ["got", 4, "decodedPoint", 5, 6, 7, "utf8.codepoint", 8, U[last], 2],
    )
    # The decoder returns a code point and the width of its encoding.
    for i in range(1, 7):
        incpos = rename(U[:-i], U[i:])
        move(
            ["got", vals, "decodedPoint", U[i], U[:-i], U, "utf8.codepoint", modes, RESULTS[:-1]],
            ["moreRunes", (5, incpos), 6, 7, 8, (9, rename(RESULTS[:-1], RESULTS[1:])), 2],
        )
        r(
            ["got", vals, "decodedPoint", U[i], U[:-i], U, "utf8.len", modes, U[:-1]],
            ["moreRunes", (5, incpos), 6, 7, 8, (9, inc)],
        )
        move(
            ["got", vals, "decodedPoint", U[i], U[:-i], U, "utf8.codepoint", modes, U[:-1], PTR],
            ["writeIndex", 2, (9, inc), 10, "moreRunes", (5, incpos), 6, 7, 8, (9, inc), 10],
        )
    move(
        ["got", "false", "runeTest", U, U, "utf8.codepoint", modes, U, PTR],
        ["discardRune", "writeIndex", 8, "n", 9, "spread", 8, 9],
    )
    r(
        ["raise", "utfInvalid", "runeRange", U, U, "utf8.codepoint", modes, U, PTR],
        ["raise", "utfInvalid"],
    )
    count = [*RESULTS, *U]
    move(["moreRunes", U, U, ops, modes, count], ["le", 3, 2, "runeTest", 2, 3, 4, 5, 6])
    r(
        ["got", "false", "runeTest", U, U, "utf8.codepoint", modes, RESULTS],
        ["discardRune", "received", 8],
    )
    r(["got", "false", "runeTest", U, U, "utf8.len", modes, U], ["discardRune", "got", 8])
    r(["got", "true", "runeTest"], ["readRune"])
    r(
        ["raise", "utfInvalid", "runeRange", U, U, "utf8.len", modes, U],
        ["received", COUNT[2], 4, "nil"],
    )
    for i, c in enumerate(RESULTS):
        r(
            ["raise", "utfInvalid", "runeRange", U, U, "utf8.codepoint", modes, c, *[vals] * i],
            ["raise", "utfInvalid"],
        )


def scan(m, text, fetch):
    r = m.rule
    S = [*STRING, *PTR]
    dec = rename(U[1:], U[:-1])
    modes = ["false", "true"]
    for op, count in [("utf8.len", U[0]), ("utf8.codepoint", COUNT[0])]:
        r(
            ["beginRunes", S, U, U, U, op, modes],
            ["print", 2, text["close"], "skipRunes", 3, 4, 5, op, 7, count],
        )
    r(["skipRunes", U[1]], ["readRune"])
    r(["skipRunes", U[2:]], ["skipByte", "?", (2, dec)], after=fetch)
    r(["skipByte", BYTES], ["skipRunes"])
    for flag, mode in zip(modes, ["strict", "lax"]):
        r(
            ["readRune", U, U, ["utf8.len", "utf8.codepoint"], flag],
            ["runeHead", mode, "runeRange", 2, 3, 4, 5],
        )
    r(
        ["firstByte", BYTES[:128], ["strict", "lax"], "runeRange"],
        ["got", (2, rename(BYTES[:128], U[:128])), "decodedPoint", U[1]],
    )

    # The iterator index is the previous byte position. Skip exactly
    # those bytes, then skip any continuation bytes to find the next lead.
    for f, mode in zip(["UTF8Iterator", "UTF8IteratorLax"], ["strict", "lax"]):
        r(["startIterator", S, U, f], ["print", 2, text["close"], "iterSkip", 3, U[1], mode])
    inc = rename(U[:-1], U[1:])
    c = COUNT
    r(["iterSkip"], ["iterIn", "?"], after=fetch)
    valid = ["strict", "lax"]
    r(["iterIn", "close", U, U, valid], ["received", c[0]])
    r(["iterIn", BYTES, U[1:], U[:-1]], ["iterSkip", (3, dec), (4, inc)])
    r(["iterIn", BYTES[128:192], U[0], U[:-1]], ["iterSkip", U[0], (4, inc)])
    for mode in valid:
        r(["iterIn", BYTES, U[0], U, mode], ["firstByte", 2, mode, "runeRange", "iterAt", 4])
    vals = [*U, *PTR]
    r(["iterCheck"], ["iterEnd", "?"], after=fetch)
    r(["iterEnd", "close", vals, U], ["received", c[2], 3, 4])
    r(["iterEnd", BYTES[128:192], vals, U], ["discardRune", "raise", "utfInvalid"])
    r(["iterEnd", BYTES, vals, U], ["discardRune", "received", c[2], 3, 4])


def offsets(m, register, promote):
    """Walk byte boundaries, including the end sentinel. A partial head is
    sufficient for offset even if that sequence cannot be decoded."""
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    S = [*STRING, *PTR]
    neg = SIGNED[: -len(U)]
    inc = rename(U[:-1], U[1:])
    Z, O = U[:2]
    c = COUNT
    fn = "utf8.offset"
    r(["call", c[3], "nil", SIGNED, S, fn], ["call", c[2], 4, 5, fn])
    r(["call", c[2], U, S, fn], ["seekStart", O, 3, 4])
    move(["call", c[2], neg, S, fn], ["call", c[1], 4, "string.len", "seekBack", 3, 4])
    r(["got", U[:-1], "seekBack", neg, S], ["seekByte", (2, inc), 4, 5])
    r(["call", c[3], SIGNED, SIGNED, S, fn], ["seekStart", 3, 4, 5])
    # Position one always exists, even at the end of the empty string.
    r(["seekStart", O, SIGNED, S], ["seekByte", O, 3, 4])
    move(["seekStart", SIGNED, SIGNED, S], ["call", c[1], 4, "string.len", "seekLimit", 2, 3, 4])
    move(["got", U[:-1], "seekLimit", neg, SIGNED, S], ["add", (2, inc), 4, "seekRelative", 5, 6])
    r(["got", U[1:], "seekRelative"], ["seekByte", 2])
    r(["got", [*neg, Z], "seekRelative", SIGNED, S], ["raise", "boundsExpected"])
    move(["got", U[:-1], "seekLimit", U[1:], SIGNED, S], ["le", (2, inc), 4, "seekValid", 4, 5, 6])
    r(["got", U, "seekLimit", Z, SIGNED, S], ["raise", "boundsExpected"])
    r(["got", "true", "seekValid"], ["seekByte"])
    r(["got", "false", "seekValid", U, SIGNED, S], ["raise", "boundsExpected"])


def find_offset(m, text, fetch, register, promote):
    """Scan once. Save earlier head/end pairs for backward offsets, and
    extend a non-ASCII lead through the continuation bytes actually seen.
    The boundary after the last byte also has a position."""
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    S = [*STRING, *PTR]
    neg = SIGNED[: -len(U)]
    inc = rename(U[:-1], U[1:])
    dec = rename(U[1:], U[:-1])
    towards = rename(neg, neg[1:] + U[:1])
    Z, O = U[:2]
    cont = BYTES[128:192]
    single = BYTES[:128]
    multi = BYTES[192:]
    old = ["prevASCII", "prevMulti", "prevBad"]
    move(["seekByte", U, SIGNED, S], ["print", 4, text["close"], "seekSkip", 2, O, 3, "seekStop"])
    r(["seekSkip"], ["seekIn", "?"], after=fetch)
    # Positive distances never need the prefix again.
    r(["seekIn", BYTES, U[2:], U[:-1], U[1:]], ["seekSkip", (3, dec), (4, inc), 5])
    for chars, tag in [(single, "prevASCII"), (multi, "prevMulti")]:
        move(
            ["seekIn", chars, U[2:], U[:-1], SIGNED], ["seekSkip", (3, dec), (4, inc), 5, tag, 4, 4]
        )
    move(
        ["seekIn", cont, U[2:], U[:-1], SIGNED, "prevMulti", U, U],
        ["seekSkip", (3, dec), (4, inc), 5, "prevMulti", 7, 4],
    )
    # A run of continuation bytes at byte 1 has no valid lead. It
    # still occupies a step when walking backward, and selecting it fails.
    r(
        ["seekIn", cont, U[2:], O, SIGNED, "seekStop"],
        ["seekSkip", (3, dec), U[2], 5, "prevBad", O, O, "seekStop"],
    )
    r(["seekIn", cont, U[2:], U[:-1]], ["seekSkip", (3, dec), (4, inc)])
    r(["seekIn", cont, O, U, [*neg, *U[1:]]], ["seekFailed", Z, Z])
    move(["seekIn", cont, O, U, Z, "prevMulti", U, U], ["seekSpan", 7, 4])
    r(["seekIn", cont, O, U, Z, "prevASCII", U, U], ["seekDone", 7, 8])
    r(["seekIn", cont, O, U, Z, "prevBad"], ["seekFailed", Z, Z, "prevBad"])
    r(["seekIn", cont, O, U, Z, "seekStop"], ["discardRune", "raise", "utfContinuation"])
    r(["seekIn", "close", O, U, neg], [text["close"], "seekEarlier", 5])
    r(["seekIn", BYTES, O, U, neg], ["seekEarlier", 5])
    r(["seekEarlier", neg[-1], "prevBad", U, U], ["seekFailed", Z, Z])
    r(["seekEarlier", neg[-1], old, U, U], ["seekDone", 4, 5])
    r(["seekEarlier", neg, old, U, U], ["seekEarlier", (2, towards)])
    r(["seekEarlier", neg, "seekStop"], ["discardRune", "got", "nil"])
    r(["seekIn", [*BYTES, "close"], O, U, U], ["seekChoose", 2, 4, 5])
    r(["seekChoose", "close", U, [Z, O]], [text["close"], "seekDone", 3, 3])
    r(["seekChoose", "close", U, U], [text["close"], "seekMissing", Z, Z])
    r(["seekChoose", single, U, [Z, O]], ["seekDone", 3, 3])
    r(["seekChoose", multi, U, [Z, O]], ["seekSpan", 3, 3])
    r(["seekChoose", BYTES, U[:-1], U[2:]], ["seekAhead", (3, inc), (4, dec)])
    r(["seekAhead"], ["seekNext", "?"], after=fetch)
    r(["seekNext", cont, U[:-1]], ["seekAhead", (3, inc)])
    r(["seekNext", [*BYTES, "close"]], ["seekChoose", 2])
    r(["seekSpan"], ["seekExtend", "?"], after=fetch)
    r(["seekExtend", cont, U, U[:-1]], ["seekSpan", 3, (4, inc)])
    r(["seekExtend", "close"], [text["close"], "seekDone"])
    r(["seekExtend", BYTES], ["seekDone"])
    for action in ["seekDone", "seekMissing", "seekFailed"]:
        r([action, U, U, old, U, U], [action, 2, 3])
    move(["seekDone", U, U, "seekStop"], ["discardRune", "received", COUNT[2], 3, 2])
    r(["seekMissing", U, U, "seekStop"], ["discardRune", "got", "nil"])
    r(["seekFailed", U, U, "seekStop"], ["discardRune", "raise", "utfContinuation"])


def codes(m, register, promote, look, take):
    from lex import BODY, FOR
    from runtime import NAMES

    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    S = [*STRING, *PTR]
    neg = SIGNED[: -len(U)]
    Z = U[0]
    c = COUNT
    fn = "utf8.codes"
    aux = ["UTF8Iterator", "UTF8IteratorLax"]
    cont = U[128:192]
    entries = [*U[:256], "nil"]
    r(["call", c[1], S, fn], ["beginCodes", 3, aux[0]])
    r(["call", c[2], ["nil", "false"], S, fn], ["beginCodes", 4, aux[0]])
    r(["call", c[2], VAL, S, fn], ["beginCodes", 4, aux[1]])
    r(["beginCodes", S, aux], ["call", c[1], 2, "string.byte", "validateCodes", 2, 3])
    r(["got", cont, "validateCodes", S, aux], ["raise", "utfInvalid"])
    r(["got", entries, "validateCodes", S, aux], ["received", c[3], Z, 4, 5])
    # Handle decoder continuations before general value and error dispatch.
    r(["raise", "utfInvalid", "runeRange", "iterAt", U], ["raise", "utfInvalid"])
    r(["got", [*U, *PTR], "decodedPoint", U, "iterAt", U], ["iterCheck", 2, 6])
    # The result triple is usable directly or in a generic for loop.
    look(["received", c[3], Z, S, aux, "iterValue"], ["iterTriple", 4, 5])
    r(["iterTriple", BODY, S, aux], ["new", 3, 4, Z, "newLoop"], [take])
    r(["newLoop", PTR], ["call", c[0], 2, "yieldFn", 2])
    move(["invoke", S, aux, U, PTR, "got"], ["call", c[2], 4, 2, 3, "iterPair", 5, 2, 3])
    r(["received", c[0], "iterPair", PTR, S, aux], ["received", c[0]])
    move(
        ["received", c[2], [*U, *PTR], U, "iterPair", PTR, S, aux],
        ["replace", 6, 7, 8, 4, "received", c[2], 3, 4],
    )
    r(["raise", VAL, "iterPair", PTR, S, aux], ["raise", 2])
    r(["raise", VAL, "yieldFn", PTR, [*NAMES, *PTR], NAMES, FOR], ["raise", 2])
    r(["raise", VAL, "iterValue", [*NAMES, *PTR], NAMES, FOR], ["raise", 2])
    r(["call", c[1], S, aux], ["call", c[2], Z, 3, 4])
    r(["call", c[2], neg, S, aux], ["received", c[0]])
    move(["call", c[2], U, S, aux], ["startIterator", 4, 3, 5])
    r(["call", c[2], S, S, aux], ["call", c[1], 3, "math.tointeger", "iteratorPosition", 4, 5])
    r(["call", c[2], VAL, S, aux], ["startIterator", 4, Z, 5])
    r(["got", "nil", "iteratorPosition", S, aux], ["startIterator", 4, Z, 5])
    r(["got", SIGNED, "iteratorPosition", S, aux], ["call", c[2], 2, 4, 5])
    r(["got", PTR, "iteratorPosition", S, aux], ["received", c[0]])
