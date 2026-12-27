"""Bytewise string.find. Keep the two streams separate so an escaped NUL
cannot terminate a string. Retry at the next byte after a partial match."""

from lex import BYTES, INTEGERS, SIGNED
from machine import rename
from runtime import COUNT, FALSY, TRUTHY
from strings import STRINGLIKE as S


def search(m, register, text, read_text):
    r = m.rule
    zero, one = INTEGERS[:2]
    neg = SIGNED[: -len(INTEGERS)]
    inc = rename(INTEGERS[:-1], INTEGERS[1:])
    shift = rename(SIGNED[:-1], SIGNED[1:])
    dec = rename(INTEGERS[1:], INTEGERS[:-1])
    modes = ["plain", "pattern"]
    alphabet = [*BYTES, "close"]
    hold, fetch = register("subject", S)
    pattern, read_pattern = register("left", alphabet)
    r(["call", COUNT[2], S, S, "string.find"], ["search", "pattern", one, 3, 4])
    r(["call", COUNT[3], SIGNED, S, S, "string.find"], ["search", "pattern", 3, 4, 5])
    for flag, mode in ((FALSY, "pattern"), (TRUTHY, "plain")):
        r(["call", COUNT[4], flag, SIGNED, S, S, "string.find"], ["search", mode, 4, 5, 6])
    r(
        ["search", modes, neg, S, S],
        ["print", "?", text["close"], "offsetScan", 2, 3, 4, 5, (5, hold)],
        after=fetch,
    )
    r(["offsetScan"], ["offsetByte", "?"], after=read_text)
    r(["offsetByte", BYTES, modes, SIGNED[:-1]], ["offsetScan", 3, (4, shift)])
    r(["offsetByte", "close", modes, SIGNED[:-1]], ["startFind", 3, (4, shift)])
    r(["search", modes, INTEGERS], ["startFind", 2, 3])
    r(["startFind", modes, [zero, *neg]], ["startFind", 2, one])
    r(
        ["startFind", modes, INTEGERS, S],
        ["print", "?", text["close"], "savePattern", 2, 3, 4, (4, hold)],
        after=fetch,
    )
    r(["savePattern"], ["saveByte", "?"], after=read_text)
    # A special character requires backtracking. Release the partial
    # literal streams and give the original values to the pattern parser.
    r(
        ["saveByte", [BYTES[ord(c)] for c in "^$*+?-%[]()"], "pattern"],
        [pattern["close"], "drainPattern", "drainHaystack", "rxStart", "string.find"],
    )
    # The next source byte can be read in the same step that stores
    # the current pattern byte. The two projections are disjoint.
    r(["saveByte", BYTES], [(2, pattern), "saveByte", "?"], after=read_text)
    r(
        ["saveByte", "close", modes, INTEGERS, S, S],
        [pattern["close"], "print", "?", text["close"], "skipTo", 3, 4, 4, 5, 6, (6, hold)],
        after=fetch,
    )
    r(["skipTo", modes, one, INTEGERS[1:]], ["firstPattern", 2, (4, dec), 4])
    r(["skipTo", modes, INTEGERS[2:]], ["skipFind", "?", 2, (3, dec)], after=read_text)
    r(["skipFind", BYTES], ["skipTo"])
    r(["skipFind", "close", modes, INTEGERS, INTEGERS, S, S], ["drainPattern", "got", "nil"])
    # On a mismatch at offset zero both streams are already positioned
    # for the next trial. Reuse the leading pattern byte and advance the
    # two bounds together. A partial match still uses the full retry.
    r(["firstPattern"], ["firstNeedle", "?"], after=read_pattern)
    r(["firstNeedle", "close"], ["patternByte", "close"])
    r(["firstNeedle", BYTES, modes], ["candidate", "?", 2, 3, "atStart"], after=read_text)
    r(["candidate", "close", BYTES, modes, "atStart"], ["candidate", "close", 3, 4])
    r(
        ["patternByte", "close", modes, INTEGERS, INTEGERS, S, S],
        ["drainHaystack", "received", COUNT[2], 4, 5],
    )
    r(["patternByte", BYTES], ["candidate", "?", 2], after=read_text)
    r(
        ["candidate", "close", BYTES, modes, INTEGERS, INTEGERS, S, S],
        ["drainPattern", "got", "nil"],
    )
    r(["candidate", BYTES, BYTES[ord(".")], "pattern"], ["matchedByte", "pattern"])
    for byte in BYTES:
        r(["candidate", byte, byte], ["matchedByte"])
    r(
        ["matchedByte", modes, "atStart", INTEGERS[:-1]],
        ["patternByte", "?", 2, (4, inc)],
        after=read_pattern,
    )
    r(
        ["candidate", BYTES, BYTES, modes, "atStart", INTEGERS[:-1], INTEGERS[:-1]],
        ["candidate", "?", 3, 4, "atStart", (6, inc), (7, inc)],
        after=read_text,
    )
    r(["matchedByte", modes, INTEGERS[:-1]], ["patternByte", "?", 2, (3, inc)], after=read_pattern)
    r(
        ["candidate", BYTES, BYTES, modes, INTEGERS, INTEGERS[:-1]],
        ["drainPattern", "drainHaystack", "startFind", 4, (6, inc)],
    )
    for op, read in [("drainPattern", read_pattern), ("drainHaystack", read_text)]:
        r([op], [op + "Byte", "?"], after=read)
        r([op + "Byte", BYTES], [op])
        r([op + "Byte", "close"], [])
