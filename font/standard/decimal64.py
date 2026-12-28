"""Bridge decimal groups and bitwise integers without passing through text.

Read decimal continuations one digit at a time into the same representation
used by the ALU. Formatting divides unsigned magnitudes by ten and defers
each remainder until the more significant digits have been emitted.
"""

from itertools import pairwise

from lex import BYTES
from lex import INTEGERS as U
from runtime import PTR
from words32 import D, Z


def decimal64(m, register, promote, take):
    text, _ = register("text", [*BYTES, "close"])

    def char(c):
        return text[BYTES[ord(c)]]

    r = m.rule
    full = [D] * 11
    digits = list(range(2, 13))
    refs = [*U, *PTR]
    wide = ["longBits", "wideNumber"]
    bus, fetch = register("target", refs)
    queue, read = register("bitResult", D)
    decimal = U[:10]

    # The lexer retains embedded zeros as groups of width one. It
    # never removes a leading zero inside a nonzero continuation.
    split = {g: [U[int(c)] for c in str(i)] for i, g in enumerate(U)}
    r(
        ["moreDigits", U, U],
        ["expandBits", "?", "decimalDigits", (2, split), "decimalEnd", (3, bus)],
        [take],
        fetch,
    )
    r(
        ["extendNumber", wide, refs, refs, U, PTR],
        ["wordKind", 2, 3, 4, "decimalDigits", (5, split), "decimalEnd"],
    )
    r(["bits", *full, "decimalDigits"], ["appendDigits", *digits])
    r(
        ["appendDigits", *full, decimal],
        ["mulTen", "?", *digits, "decimalStep", (13, bus)],
        after=fetch,
    )
    for c in range(10):
        step = {
            g: [queue[D[(10 * i + c) % 64]], "mulTen", U[(10 * i + c) // 64]]
            for i, g in enumerate(D)
        }
        r(["mulTen", U[c], D], [(3, step)])
    # A decimal outside the signed range requires floating conversion.
    # Do not silently turn it into a wrapped integer.
    r(["mulTen", Z, "decimalStep"], ["checkDecimal", *["?"] * 11], after=read * 11)
    r(["checkDecimal", *[D] * 10, D[:8]], ["appendDigits", *digits])
    r(["appendDigits", *full, "decimalEnd"], ["packLong", *digits])

    # Negation here is an unsigned magnitude operation, including -2^63.
    r(["printed", wide, refs, refs, PTR], ["wordKind", 2, 3, 4, "format64"])
    r(
        ["bits", *[D] * 10, D[8:16], "format64"],
        [char("-"), "absolute64", *digits, "decimalMagnitude"],
    )
    r(["bits", *full, "format64"], ["magnitude64", *digits, "decimalMagnitude"])
    slots = ["?" + str(i) for i in range(11, 1, -1)] + ["?"]
    reverse = list(fetch)
    for tag in reversed(slots[:-1]):
        reverse.extend([promote(tag), *fetch])
    r(
        ["magnitude64", *full, "decimalMagnitude"],
        ["decimalOut", *slots, *[(j, bus) for j in digits]],
        after=reverse,
    )
    r(["decimalOut", *[Z] * 11], [])
    r(["decimalOut", *full], ["divTen", Z, *digits, "digitEnd"])
    for c in range(10):
        step = {
            g: [queue[D[(64 * c + i) // 10]], "divTen", U[(64 * c + i) % 10]]
            for i, g in enumerate(D)
        }
        r(["divTen", U[c], D], [(3, step)])
    r(["divTen", decimal, "digitEnd"], ["decimalOut", *["?"] * 11, "emitDigit", 2], after=read * 11)
    r(["emitDigit", decimal], [(2, {g: char(str(i)) for i, g in enumerate(decimal)})])

    # Past the signed boundary the numeral is a float. Use the same
    # most-significant-first division as decimalOut. Count trailing
    # zeroes until there are three significant digits, then keep the
    # remaining rotations in the exponent. Check nonzero suffixes separately.
    from arithmetic import VALUES
    from lex import SIGNED

    r(
        ["checkDecimal", *[D] * 10, D[8:]],
        ["reduceTen", *slots, U[2], *[(j, bus) for j in digits]],
        after=reverse,
    )
    increment = dict(pairwise(U))
    for hi in range(1, 16):
        lo = max(0, 100 - 64 * hi)
        vals = D[lo : min(64, 1000 - 64 * hi)]
        r(
            ["reduceTen", *[Z] * 9, D[hi], vals, U],
            ["largeTen", (12, dict(zip(vals, U[64 * hi + lo :]))), 13],
        )
    r(["reduceTen", *full, U], ["divTen", Z, *digits, "countTen", 13])
    r(
        ["divTen", Z, "countTen", U[:-1]],
        ["reduceTen", *["?"] * 11, (4, increment)],
        after=read * 11,
    )
    # Multiplying a valid signed magnitude by ten can set bit 66.
    # Preserve it in the first division's carry instead of dropping
    # the high limb. A nonzero remainder still requires rounding.
    r(["mulTen", U[1], "decimalStep"], ["overflowDigits", *["?"] * 11], after=read * 11)
    r(
        ["overflowDigits", *full],
        ["divTen", U[1], *slots, "countTen", U[2], *[(j, bus) for j in digits]],
        after=reverse,
    )
    # After the first three digits, count the zeroes. The source lexer
    # delivers groups through decimalEnd and the text reader through
    # decimalText. Keep the two cursor types separate.
    r(["largeTen", U, U[:-1], Z], ["largeTen", 2, (3, increment)])
    r(
        ["extendNumber", "scientific", U[:-1], U, Z, PTR],
        ["largeTen", "?", (3, increment), (4, bus), "decimalEnd"],
        after=fetch,
    )
    r(["largeTen", U, U, "decimalEnd"], ["new", "scientific", "?", 2, (3, bus), "got"], after=fetch)
    # A source fraction of all zeros leaves the existing float intact.
    r(["trailingGroup", ["scientific", "floatPower"], SIGNED, SIGNED, PTR], ["got", 5])
    chars = BYTES[48:58]
    whitespace = [BYTES[ord(c)] for c in " \n\t\v\r\f"]
    end = [*whitespace, "close"]
    signs = ["positive", "minus"]
    _, pull = register("text", [*BYTES, "close"])
    r(["largeTen", U, U, "decimalText"], ["largeText", "?", 2, 3], after=pull)
    r(["largeText", chars[0], U, U[:-1]], ["largeText", "?", 3, (4, increment)], after=pull)
    # N = m * 10**(E-2), 100 <= m < 1000. At E >= 23 an increment
    # below 1000 cannot change the rounded float unless N lies exactly
    # on a rounding midpoint: both N and the midpoint are multiples of
    # 2**21. A binary64 midpoint has exactly 54 significant bits in
    # its odd part. Accept only odd parts strictly larger than that:
    # additional digits can only increase the bit length. Confirm the
    # entire suffix before accepting. At E >= 26 even 5**24 suffices.
    spans = [
        (
            [U[i] for i in range(100, 1000) if ((i // (i & -i)) * 5 ** (e - 2)).bit_length() > 54],
            [U[e - 1]],
        )
        for e in (23, 24, 25)
    ]
    for coeff, exps in [*spans, (U[100:1000], U[25:307])]:
        r(["largeText", chars[1:], coeff, exps], ["lowSuffix1", "?", 3, (4, increment)], after=pull)
    for i in range(1, 4):
        tag = "lowSuffix" + str(i)
        r([tag, end, U, U], ["largeText", 2, 3, 4])
        if i < 3:
            r(
                [tag, chars, U, U[:307]],
                ["lowSuffix" + str(i + 1), "?", 3, (4, increment)],
                after=pull,
            )
        r([tag, BYTES, U, U, signs], ["tailInteger", 2])
    for sign, k in zip(signs, (1, -1)):
        r(
            ["largeText", end, U, U, sign],
            [
                "numberEnd",
                2,
                "new",
                "scientific",
                "?",
                (3, {g: VALUES[i * k] for i, g in enumerate(U)}),
                (4, bus),
                "got",
            ],
            after=fetch,
        )
    # Additional significant digits need rounding. Leave a precision
    # stop instead of returning nil for a potentially valid decimal.
    # An unrepresentable numeral may still have an invalid suffix.
    # Reject malformed exponents and garbage bytes even in this path.
    r(["largeText", BYTES, U, U, signs], ["tailInteger", 2])
    for scan in ("tailInteger", "tailFraction", "tailDigits", "tailSpaces"):
        if scan != "tailSpaces":
            r([scan, chars], [scan, "?"], after=pull)
        r([scan, whitespace], ["tailSpaces", "?"], after=pull)
        r([scan, "close"], ["decimalPrecision"])
    r(["tailInteger", BYTES[46]], ["tailFraction", "?"], after=pull)
    for scan in ("tailInteger", "tailFraction"):
        r([scan, [BYTES[69], BYTES[101]]], ["tailPower", "?"], after=pull)
    r(["tailPower", [BYTES[43], BYTES[45]]], ["tailSigned", "?"], after=pull)
    for scan in ("tailPower", "tailSigned"):
        r([scan, chars], ["tailDigits", "?"], after=pull)
    for scan in (
        "tailInteger",
        "tailFraction",
        "tailPower",
        "tailSigned",
        "tailDigits",
        "tailSpaces",
    ):
        r([scan, [*BYTES, "close"]], ["badNumeric", 2])

    r(["numberEnd", BYTES, "new", "scientific", U, SIGNED, "got"], ["badNumeric", 2])
