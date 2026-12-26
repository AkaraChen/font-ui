"""Nonnegative wide numbers as six little-endian base-64 limbs.

The two triples are ordinary heap records. UTF-8 conversion uses numeric
limbs, independently of the spelling that produced the number.
"""

from lex import BYTES, SIGNED, SINGLE
from lex import INTEGERS as UINT
from machine import rename
from runtime import COUNT, DATA, PTR, STRING

D = UINT[:64]
Z, O = D[:2]
S = [*STRING, *PTR]


def wide(m, look, take, register, promote):
    r = m.rule
    ptr, get_ptr = register("target", PTR)
    # Collect high digits first to leave the least significant digit on top.
    # Longer hex literals have eleven sextets with a four-bit top
    # digit. Collapse sign extension only if it represents a small value.
    look(["atom", "hexLong"], ["longHex1"], [take])
    for n in range(1, 11):
        look(["longHex" + str(n), D], ["longHex" + str(n + 1), 2], [take])
    r(["longHex11", D], ["packLong", 2], [take])
    for high in range(44, 64):
        low = D[1:] if high == 44 else D
        r(
            ["packLong", low, D[high], *[D[63]] * 8, D[15]],
            ["got", (2, {x: SIGNED[len(UINT) - 1 + 64 * (high - 64) + D.index(x)] for x in low})],
        )
    from bitops import bitops

    look(["atom", "hexNumber"], ["hex1"], [take])
    for n in range(1, 6):
        look(["hex" + str(n), D], ["hex" + str(n + 1), 2], [take])
    r(["hex6", D], ["packWord", 2], [take])
    for i, hi in enumerate(D[:20]):
        r(["packWord", D, hi, Z, Z, Z, Z], ["got", (2, rename(D, UINT[64 * i : 64 * (i + 1)]))])
    r(["packWord", D, D, D, D, D, D], ["new", 2, 3, 4, "lowerTriple", 5, 6, 7])
    r(["lowerTriple", PTR, D, D, D], [(2, ptr), "new", 3, 4, 5, "upperTriple", "?"], after=get_ptr)
    r(["upperTriple", PTR, PTR], ["new", "wideNumber", 2, 3, "got"])
    r(["unpackWord", PTR, PTR], ["read", 2, "highTriple", 3])
    r(["highTriple", D, D, D, PTR], ["read", "?", "digits", 2, 3, 4, (5, ptr)], after=get_ptr)
    r(["classOf", "wideNumber", PTR, PTR], ["got", "kind.number"])
    r(["numberType", "wideNumber", PTR, PTR], ["got", "kind.integer"])
    # Full numeric equality must examine every limb.
    r(
        ["classify", "wideNumber", PTR, PTR, PTR, PTR],
        ["read", "?", "wideRight", 3, 4, (6, ptr)],
        after=get_ptr,
    )
    r(["wideRight", "decimalValue", Z, PTR], ["read", 4, "wideRight"])
    r(["wideRight", "wideNumber", PTR, PTR, PTR, PTR], ["unpackWord", 3, 4, "wideLeft", 5, 6])
    r(["wideRight", DATA, DATA, DATA, PTR, PTR], ["different"])
    r(
        ["digits", *[D] * 6, "wideLeft", PTR, PTR],
        ["unpackWord", "?", "?2", "equal6", *range(2, 8), (9, ptr), (10, ptr)],
        after=[*get_ptr, promote("?2"), *get_ptr],
    )
    # Stack: a1 ... an marker b1 ... bn. Compare one pair per step.
    pos, read_pos = register("position", UINT)
    for i in range(6, 0, -1):
        a, b = list(range(3, i + 2)), list(range(i + 4, 2 * i + 3))
        marker = "equal" + str(i)
        r(
            ["digits", *[D] * i, marker, *[D] * i],
            ["compare", 2, "?", marker, *a, (i + 3, pos), *b],
            after=read_pos,
        )
        r(["different", marker, *[D] * (2 * i - 2)], ["different"])
        if i > 1:
            r(
                ["sameValue", marker, *[D] * (2 * i - 2)],
                ["digits", *range(3, i + 2), "equal" + str(i - 1), *range(i + 2, 2 * i + 1)],
            )
        else:
            r(["sameValue", marker], ["sameValue"])
    # Extend a left shift at a radix boundary. The machine retains
    # every bit up to 32 and stops on unsupported larger results.
    for i in range(1, 32):
        vals = UINT[: min(len(UINT), 1 << (32 - i))]
        r(
            ["shl", UINT[i], vals],
            [
                "packWord",
                (
                    3,
                    {
                        v: [D[((j << i) >> (6 * k)) & 63] for k in range(6)]
                        for j, v in enumerate(vals)
                    },
                ),
            ],
        )
    bitops(m, register, promote)


def utf8(m, text, read_text):
    r = m.rule
    r(
        ["call", COUNT[1], UINT[128:], "utf8.char"],
        [
            "digits",
            (3, {v: [D[n % 64], D[n // 64], Z, Z, Z, Z] for n, v in enumerate(UINT) if n >= 128}),
            "encodeRune",
        ],
    )
    r(["call", COUNT[1], PTR, "utf8.char"], ["read", 3, "encodeNumber", 3])
    r(
        ["call", COUNT[1], STRING, "utf8.char"],
        ["call", COUNT[1], 3, "math.tointeger", "checkedRune"],
    )
    r(["encodeNumber", "wideNumber", PTR, PTR, PTR], ["unpackWord", 3, 4, "encodeRune"])
    r(["encodeNumber", "longBits", DATA, DATA, PTR], ["raise", "charRangeError"])
    r(
        ["encodeNumber", DATA, DATA, DATA, PTR],
        ["call", COUNT[1], 5, "math.tointeger", "checkedRune"],
    )
    cont = rename(D, SINGLE[128:192])
    # RFC 3629 covers the first four lengths with scalar value constraints.
    # Lua also accepts extended encodings in lax mode.
    for n, base, limit in [(2, 192, 32), (3, 224, 16), (4, 240, 8), (5, 248, 4), (6, 252, 2)]:
        r(
            ["digits", *[D] * (n - 1), D[:limit], *[Z] * (6 - n), "encodeRune"],
            [
                "moreChars",
                "emptyString",
                *((j, cont) for j in range(2, n + 1)),
                (n + 1, rename(D[:limit], SINGLE[base : base + limit])),
                "charsDone",
            ],
        )
    r(["call", COUNT[1], SIGNED[: -len(UINT)], "utf8.char"], ["raise", "charRangeError"])
    r(["digits", *[D] * 6, "encodeRune"], ["raise", "charRangeError"])
    for args, mode in [
        ([], "strict"),
        ([O], "strict"),
        ([O, O], "strict"),
        (["true", O, O], "lax"),
        (["false", O, O], "strict"),
    ]:
        r(
            ["call", COUNT[1 + len(args)], *args, S, "utf8.codepoint"],
            ["print", 3 + len(args), text["close"], "runeHead", mode],
        )
    from runes import scan

    scan(m, text, read_text)
    # Drain to the end of the string after the first character.
    r(["runeHead"], ["firstByte", "?"], after=read_text)
    r(
        ["firstByte", BYTES[:128], ["strict", "lax"]],
        ["discardRune", "got", (2, rename(BYTES[:128], UINT[:128]))],
    )
    for n, base, limit in [(2, 192, 32), (3, 224, 16), (4, 240, 8), (5, 248, 4), (6, 252, 2)]:
        start = 2 if n == 2 else 0
        lead = BYTES[base + start : base + limit]
        for mode in ["strict", "lax"] if n <= 4 else ["lax"]:
            r(
                ["firstByte", lead, mode],
                [
                    "rune" + str(n - 1),
                    "?",
                    (2, rename(lead, D[start:limit])),
                    *[Z] * (6 - n),
                    mode,
                    "width" + str(n),
                ],
                after=read_text,
            )
    for i in range(5, 0, -1):
        r(
            ["rune" + str(i), BYTES[128:192]],
            (["rune" + str(i - 1), "?"] if i > 1 else ["runeResult"])
            + [(2, rename(BYTES[128:192], D))],
            after=read_text if i > 1 else (),
        )
        r(["rune" + str(i), "close"], ["shortRune"])
    r(["firstByte", "close", ["strict", "lax"]], ["raise", "utfInvalid"])
    r(["firstByte", BYTES, ["strict", "lax"]], ["discardRune", "raise", "utfInvalid"])
    for i in range(1, 6):
        r(["rune" + str(i), BYTES], ["discardBadRune"])
    r(["shortRune", D], ["shortRune"])
    r(
        ["shortRune", ["strict", "lax"], ["width" + str(n) for n in range(2, 7)]],
        ["raise", "utfInvalid"],
    )
    r(["discardBadRune", D], ["discardBadRune"])
    r(
        ["discardBadRune", ["strict", "lax"], ["width" + str(n) for n in range(2, 7)]],
        ["discardRune", "raise", "utfInvalid"],
    )
    for i, minimum in [(3, 32), (4, 16), (5, 8), (6, 4)]:
        r(
            [
                "runeResult",
                *[D] * (i - 2),
                D[:minimum],
                Z,
                *[Z] * (6 - i),
                ["strict", "lax"],
                "width" + str(i),
            ],
            ["discardRune", "raise", "utfInvalid"],
        )
    r(
        ["runeResult", D, D[32:], D[13], Z, Z, Z, "strict", "width3"],
        ["discardRune", "raise", "utfInvalid"],
    )
    r(
        ["runeResult", D, D, D[16:], D[4], Z, Z, "strict", "width4"],
        ["discardRune", "raise", "utfInvalid"],
    )
    r(
        ["runeResult", D, D, D, D[5:], Z, Z, "strict", "width4"],
        ["discardRune", "raise", "utfInvalid"],
    )
    widths = ["width" + str(n) for n in range(2, 7)]
    # Counting still validates every byte, but needs no heap object
    # for the decoded scalar.
    r(
        ["runeResult", *[D] * 6, ["strict", "lax"], widths, "runeRange", UINT, UINT, "utf8.len"],
        ["got", Z, "decodedPoint", (9, rename(widths, UINT[2:7])), 11, 12, "utf8.len"],
    )
    r(
        ["runeResult", *[D] * 6, ["strict", "lax"], widths, "runeRange"],
        ["packWord", *range(2, 8), "decodedPoint", (9, rename(widths, UINT[2:7]))],
    )
    r(
        ["runeResult", *[D] * 6, ["strict", "lax"], widths],
        ["discardRune", "packWord", *range(2, 8)],
    )
    r(["discardRune"], ["discardRuneByte", "?"], after=read_text)
    r(["discardRuneByte", BYTES], ["discardRune"])
    r(["discardRuneByte", "close"], [])
