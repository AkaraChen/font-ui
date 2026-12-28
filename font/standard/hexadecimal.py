"""Round extended hexadecimal text inside GSUB while retaining integer wraparound."""

import itertools

from lex import BYTES
from lex import INTEGERS as U
from runtime import PTR
from words32 import D, Z


def extended_hex(m, register, digit, end, fetch):
    r = m.rule
    full = [D] * 11
    digits = BYTES[48:58]
    letters = BYTES[65:91] + BYTES[97:123]
    valid = [g for g, v in digit.items() if v in U[:16]]
    dot = BYTES[46]
    signs = ["positive", "minus"]
    marker = [BYTES[80], BYTES[112]]
    inc_count = dict(itertools.pairwise(U))
    whole_hex = "wholeHex"
    mask = {d: D[i % 16] for i, d in enumerate(D)}
    queue, read = register("bitResult", D)
    bus, get = register("target", U)
    # Keep both the low word for integer wraparound and the leading
    # significant bits for a later decimal point. At this transition the
    # unsigned accumulator contains 13 significant hexadecimal digits.
    prefix = [D] * 9
    nib = U[:16]
    sticky = ["exactTail", "stickyTail"]
    exact = sticky[0]
    long_hex = "longHexText"
    split = {v: [v, queue[v]] for v in D}
    r(
        ["captureHex", nib, *prefix, *prefix],
        [
            "radix",
            U[16],
            (2, bus),
            2,
            *range(3, 12),
            Z,
            Z,
            long_hex,
            Z,
            "?",
            Z,
            exact,
            *range(12, 21),
        ],
        after=get,
    )

    # Count the remaining digits and retain the first discarded nibble.
    # After that, only a sticky bit is needed to round a tie.
    r(
        ["baseByte", digits[0], U[16], *[Z] * 11, long_hex, U[1:-1]],
        ["baseByte", "?", *range(3, 16), (16, inc_count)],
        after=fetch,
    )
    r(
        ["baseByte", valid, U[16], *full, long_hex, Z, nib, Z, exact],
        [
            "radix",
            U[16],
            (2, digit),
            (2, {g: bus[digit[g]] for g in valid}),
            *range(4, 15),
            long_hex,
            U[1],
            17,
            "?",
            exact,
        ],
        after=get,
    )
    for group, flag in [([digits[0]], 19), (valid[1:], sticky[1])]:
        r(
            ["baseByte", group, U[16], *full, long_hex, U[1:-1], nib, nib, sticky],
            [
                "radix",
                U[16],
                (2, digit),
                *range(4, 15),
                long_hex,
                (16, inc_count),
                17,
                18,
                flag,
            ],
        )
    r(["baseByte", valid, U[16], *full, long_hex, U[-1]], ["binaryPrecision"])
    r(
        ["baseByte", end, U[16], *full, long_hex, U, nib, nib, sticky, *prefix, signs],
        ["numberEnd", 2, "packLong", *range(4, 14), (14, mask), "baseEnd", 29],
    )
    r(["baseByte", dot, U[16], *full, long_hex], ["roundTailByte", "?"], after=fetch)
    # All digits after the prefix are zero. Fold their place value
    # into the exponent before converting, without a wide intermediate.
    r(
        ["baseByte", marker, U[16], *full, long_hex, U[:-1], Z, Z, exact, *prefix, signs],
        [
            "startScaledHex",
            "hexDigits",
            (16, {g: bus[v] for g, v in inc_count.items()}),
            *range(20, 29),
            Z,
            Z,
            "?",
            29,
        ],
        after=get,
    )
    r(["startScaledHex"], ["readPower", "?"], after=fetch)
    r(["baseByte", marker, U[16], *full, long_hex], ["binaryPrecision"])
    r(["roundTailByte", digits[0]], ["roundTailByte", "?"], after=fetch)
    r(["roundTailByte", [*digits[1:], *letters[:6], *letters[26:32], *marker]], ["binaryPrecision"])
    r(
        ["roundTailByte", end, U, nib, nib, sticky, *prefix, signs],
        ["numberEnd", 2, "roundPrefix", 3, 4, 5, 6, *range(7, 17)],
    )
    r(["roundTailByte", BYTES, U, nib, nib, sticky, *prefix, signs], ["badNumeric", 2])
    # Round up to 61 leading bits (including the sticky bit) once.
    # The upper nine sextets precede two more nibbles and one flag.
    # Retain the count separately: its alphabet is much larger.
    r(
        ["roundPrefix", U, nib, nib, sticky, *prefix, signs],
        [
            "packLong",
            (2, bus),
            (3, queue),
            (4, queue),
            (5, {exact: queue[Z], sticky[1]: queue[U[1]]}),
            *range(6, 15),
            Z,
            Z,
            "roundAppend",
            "?",
            "?",
            "?",
            "?",
            "baseEnd",
            15,
        ],
        after=get + read * 3,
    )
    r(
        ["got", PTR, "roundAppend", U, nib, nib, U[:2]],
        [
            "shl",
            U[9],
            2,
            "appendHigh",
            4,
            (5, {v: U[i * 32] for i, v in enumerate(nib)}),
            (6, {v: U[2 * i] for i, v in enumerate(nib)}),
            7,
        ],
    )
    for step, following in [
        ("appendHigh", "appendLow"),
        ("appendLow", "appendSticky"),
        ("appendSticky", "unscale"),
    ]:
        r(
            ["got", PTR, step, U, U],
            ["add", "?", 2, "asFloat", following, 4, (5, bus)]
            if following == "unscale"
            else ["add", "?", 2, following, 4, (5, bus)],
            after=get,
        )
    r(["got", PTR, "unscale", U], ["read", 2, "roundMagnitude", 4])
    r(["roundMagnitude", "decimalValue", Z, PTR, U], ["expandBits", 4, "hexRoundBits", 5])
    # Bit 57..60 contains the original leading bit. Rounding can
    # carry into bit 61. Restore the exponent removed above.
    for i in range(57, 62):
        j, k = divmod(i, 6)
        top = [*([D] * j), D[1 << k : 2 << k], *([Z] * (10 - j))]
        power_of_two = [*([Z] * j), D[1 << k], *([Z] * (10 - j))]
        first_over = (1024 - i + 5 + 3) // 4
        r(["bits", *top, "hexRoundBits", U[first_over:]], ["got", "positiveInfinity"])
        first_wide = (63 - i + 5 + 3) // 4
        counts = U[first_wide:first_over]
        r(
            ["bits", *power_of_two, "hexRoundBits", counts],
            [
                "new",
                "floatPower",
                (14, {v: U[i + 4 * n - 5] for n, v in enumerate(counts, first_wide)}),
                U[1],
                "got",
            ],
        )
        for n in range(first_wide):
            shift = 4 * n - 5
            r(
                ["bits", *top, "hexRoundBits", U[n]],
                [
                    "bits",
                    *range(2, 13),
                    "shiftBits",
                    U[abs(shift)],
                    "shr" if shift < 0 else "shl",
                    "asFloat",
                ],
            )
    r(
        ["baseByte", BYTES, U[16], *full, long_hex, U, nib, nib, sticky, *prefix, signs],
        ["badNumeric", 2],
    )
    r(
        ["baseByte", valid, U[16], *prefix[:8], D[1:16], Z, Z, whole_hex],
        ["captureHex", (2, digit), *((i, split) for i in range(4, 13)), *["?"] * 9],
        after=read * 9,
    )
