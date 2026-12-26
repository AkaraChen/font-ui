"""Read decimal text in the same byte stream used for string comparison.

Preserve the operands and their types until arithmetic actually requests
conversion. All pending bytes must be consumed, including trailing spaces.
"""

from arithmetic import VALUES
from lex import BYTES, SIGNED, TOKENS
from lex import INTEGERS as U
from machine import rename
from runtime import COUNT, DATA, PTR, SPECIAL, STRING, VAL


def conversions(m, register):
    r = m.rule
    text, fetch = register("text", [*BYTES, "close"])
    nums = [*SIGNED, *PTR]
    bus, get = register("subject", VAL)
    zero = U[0]
    opposite = {v: VALUES[-i] for i, v in VALUES.items()}
    pos = dict(zip(U, U))
    neg = {g: opposite[g] for g in U}
    signs = ["positive", "minus"]
    whitespace = [BYTES[ord(c)] for c in " \n\t\v\r\f"]
    digits = BYTES[48:58]
    dot = BYTES[46]
    e = [BYTES[69], BYTES[101]]
    end = [*whitespace, "close"]
    powers = ["scaleUp", "scaleDown"]
    ropes = ["string", "pair", "repetition", "delimited", "identityString"]
    # The explicit radix form has no decimal point, exponent or prefix.
    # Convert ASCII digits case-insensitively and validate each against
    # the runtime base before using the shared arithmetic pipeline.
    bases = U[2:37]
    letters = BYTES[65:91] + BYTES[97:123]
    symbols = digits + letters
    digit = rename(symbols, U[:36] + U[10:36])
    r(["call", COUNT[2], "nil", VAL, "tonumber"], ["call", COUNT[1], 4, "tonumber"])
    r(
        ["call", COUNT[2], bases, PTR, "tonumber"],
        ["call", COUNT[1], "?", "type", "baseSource", 3, 4, (4, bus)],
        after=get,
    )
    r(["got", "kind.string", "baseSource", bases, PTR], ["baseText", 4, 5])
    r(["got", VAL, "baseSource", bases, PTR], ["raise", "nil"])
    r(["call", COUNT[2], bases, STRING, "tonumber"], ["baseText", 3, 4])
    r(
        ["baseText", bases, [*STRING, *PTR]],
        ["print", "?", text["close"], "baseInitial", 2, (3, bus)],
        after=get,
    )
    r(["call", COUNT[2], SIGNED, VAL, "tonumber"], ["raise", "nil"])
    r(["baseInitial"], ["baseSign", "?"], after=fetch)
    r(["baseSign", whitespace], ["baseSign", "?"], after=fetch)
    for byte, sign in zip([43, 45], signs):
        r(["baseSign", BYTES[byte]], ["baseFirst", "?", sign], after=fetch)
    r(["baseSign", [*BYTES, "close"]], ["baseFirst", 2, "positive"])
    # Accumulate non-decimal and explicit-base input modulo 2^64.
    # A limb times a base fits in two sextets. First split the product,
    # then add the incoming carry and advance. Keep all limbs on the
    # stack so long numerals do not allocate a number per digit.
    from words32 import D, Z

    full = [D] * 11
    queue, read = register("bitResult", D)
    carries = U[:36]
    for n, base in enumerate(bases, 2):
        valid = [g for g, v in digit.items() if U.index(v) < n]
        r(["baseFirst", valid, signs, base], ["baseRead", base, (2, digit), *[Z] * 10, 3])
        r(["baseByte", valid, base], ["radix", base, (2, digit)])
        product = {d: [D[i * n % 64], D[i * n // 64]] for i, d in enumerate(D)}
        r(["radix", base, carries, D], ["carryDigit", base, 3, (4, product)])
    r(["baseFirst", [*BYTES, "close"], signs, bases], ["badNumeric", 2])
    inc = dict(zip(carries, U[1:]))
    for c, carry in enumerate(carries):
        low = {d: queue[D[(i + c) % 64]] for i, d in enumerate(D)}
        for part, next_carry in [(D[: 64 - c], 5), (D[64 - c :], (5, inc))]:
            if part:
                r(["carryDigit", bases, carry, part, carries], ["radix", 2, (4, low), next_carry])
    r(["radix", bases, carries, signs], ["radixReady", 2, 3, *["?"] * 11, 4], after=read * 11)
    r(["radixReady", bases, carries, *full], ["baseRead", 2, *range(4, 15)])
    r(["baseRead", bases, *full], ["baseByte", "?", 2, *range(3, 14)], after=fetch)
    mask = {d: D[i % 16] for i, d in enumerate(D)}
    r(
        ["baseByte", end, bases, *full, signs],
        ["numberEnd", 2, "packLong", *range(4, 14), (14, mask), "baseEnd", 15],
    )
    r(["baseByte", BYTES, bases, *full, signs], ["badNumeric", 2])
    r(["got", nums, "baseEnd", "positive"], ["got", 2])
    r(["got", nums, "baseEnd", "minus"], ["got", 2, "negText"])
    r(["call", COUNT[0], "tonumber"], ["raise", "nil"])
    r(["call", COUNT[1], STRING, "math.tointeger"], ["numberText", 3, "toInteger"])
    r(["call", COUNT[1], PTR, "math.tointeger"], ["read", 3, "integerKind", 3])
    r(["integerKind", ropes, DATA, DATA, PTR], ["numberText", 5, "toInteger"])
    r(["integerKind", "table", DATA, DATA, PTR], ["got", "nil"])
    r(["integerKind", DATA, DATA, DATA, PTR], ["mathDecimal", 2, 3, 4, "math.tointeger"])
    r(["got", "nil", "toInteger"], ["got", "nil"])
    r(["got", nums, "toInteger"], ["call", COUNT[1], 2, "math.tointeger"])
    r(["call", COUNT[1], [*SIGNED, *SPECIAL], "tonumber"], ["got", 3])
    r(["call", COUNT[1], STRING, "tonumber"], ["numberText", 3, "toNumber"])
    r(["call", COUNT[1], PTR, "tonumber"], ["read", 3, "numericType", 3])
    r(
        [
            "numericType",
            [
                "decimalValue",
                "longFraction",
                "ratio",
                "wideNumber",
                "longBits",
                "scientific",
            ],
            DATA,
            DATA,
            PTR,
        ],
        ["got", 5],
    )
    r(["numericType", ropes, DATA, DATA, PTR], ["numberText", 5, "toNumber"])
    r(["numericType", DATA, DATA, DATA, PTR], ["got", "nil"])
    r(["call", COUNT[1], VAL, "tonumber"], ["got", "nil"])
    r(
        [
            "post",
            [t for t in TOKENS if t not in ("power", "lp", "ls", "dot", "colon")],
            STRING,
            "neg",
        ],
        ["numberText", 3, "negText"],
    )
    r(["got", SIGNED, "negText"], ["got", (2, opposite)])
    r(["got", PTR, "negText"], ["read", 2, "negNumber"])
    for op in ("add", "sub", "mul", "divide", "mod", "floorDiv", "power"):
        r([op, STRING, VAL], ["numberText", 2, "coerceRight", op, 3])
        r([op, nums, STRING], ["numberText", "?", "coerceLeft", op, 2, (3, bus)], after=get)
        r(["got", nums, "coerceRight", op, VAL], [op, 2, 5])
        r(["got", nums, "coerceLeft", op, nums], [op, "?", 2, (5, bus)], after=get)
    r(["got", "nil", ["negText", "coerceLeft", "coerceRight"]], ["runtime.error.number"])
    r(["got", VAL, "toNumber"], ["got", 2])
    r(["numberText", [*STRING, *PTR]], ["print", 2, text["close"], "numberStart"])
    r(["numberStart"], ["numberSign", "?"], after=fetch)
    r(["numberSign", whitespace], ["numberStart"])
    for byte, sign in zip([43, 45], signs):
        r(["numberSign", BYTES[byte]], ["digitStart", "?", sign], after=fetch)
    r(["numberSign", [*BYTES, "close"]], ["digitStart", 2, "positive"])
    r(["digitStart", digits[0]], ["leadingZero", "?"], after=fetch)
    r(["leadingZero", [BYTES[88], BYTES[120]], signs], ["baseFirst", "?", 3, U[16]], after=fetch)
    r(["leadingZero", [*BYTES, "close"]], ["wholeDigit", 2, zero])
    r(["digitStart", digits], ["wholeDigit", "?", (2, rename(digits, U[:10]))], after=fetch)
    r(["digitStart", dot], ["needsFraction", "?", zero], after=fetch)
    for i, b in enumerate(digits):
        # The accumulator has one extra digit of headroom for 1000..1279.
        for marker in ["wholeDigit", "powerDigit"]:
            r([marker, b, U[:128]], [marker, "?", (3, dict(zip(U, U[i::10])))], after=fetch)
        r(["needsFraction", b], ["decimalDigit1", "?", U[100 * i]], after=fetch)
        for j, step in [(1, 10), (2, 1)]:
            parts = U[: 1000 : 10 * step]
            r(
                ["decimalDigit" + str(j), b, parts],
                [
                    "decimalDigit" + str(j + 1),
                    "?",
                    (3, rename(parts, U[step * i : 1000 : 10 * step])),
                ],
                after=fetch,
            )
    # Once an integer outgrows the immediate alphabet, feed the unread
    # text stream into the same signed accumulator as source numerals.
    limbs = list(range(2, 13))
    r(
        ["wholeDigit", digits, U[128:]],
        ["expandBits", "?", "decimalDigits", (2, digit), "decimalText", (3, bus)],
        after=get,
    )
    r(
        ["checkDecimal", *[Z] * 10, D[8], "decimalText", "minus"],
        ["appendDigits", *limbs, "decimalText", "minus"],
    )
    r(["appendDigits", *full, "decimalText"], ["textDigit", "?", *limbs], after=fetch)
    r(
        ["textDigit", digits, *full],
        ["mulTen", (2, digit), *range(3, 14), "decimalStep", "decimalText"],
    )
    r(["textDigit", end, *full, "positive"], ["numberEnd", 2, "packLong", *range(3, 14)])
    r(["textDigit", end, *full, "minus"], ["numberEnd", 2, "bits", *range(3, 14), "negativeBits"])
    r(["textDigit", BYTES, *full, signs], ["badNumeric", 2])
    r(["decimalDigit3", digits[0]], ["decimalDigit3", "?"], after=fetch)
    r(["wholeDigit", dot], ["afterPoint", "?"], after=fetch)
    r(["afterPoint", digits], ["needsFraction", 2])
    r(["afterPoint", [*e, *end]], ["decimalDigit3", 2, zero])
    for sign, mapping in zip(signs, [pos, neg]):
        r(["wholeDigit", end, U, sign], ["numberEnd", 2, "got", (3, mapping)])
        r(["wholeDigit", e, U, sign], ["readPower", "?", zero, 3, sign], after=fetch)
        for j in range(1, 4):
            marker = "decimalDigit" + str(j)
            r(
                [marker, end, U, U, sign],
                ["numberEnd", 2, "new", "decimalValue", (3, mapping), (4, mapping), "got"],
            )
            r([marker, e, U, U, sign], ["readPower", "?", 3, 4, sign], after=fetch)
    for c, mode in zip([43, 45], powers):
        r(["readPower", BYTES[c]], ["firstPower", "?", mode], after=fetch)
    r(["readPower", digits], ["firstPower", 2, "scaleUp"])
    r(["firstPower", digits], ["powerDigit", "?", (2, rename(digits, U[:10]))], after=fetch)
    for mode in powers:
        r(["powerDigit", end, U, mode, U, U, "positive"], ["numberEnd", 2, "scale", 3, 5, 6, mode])
        r(
            ["powerDigit", end, U, mode, U, U, "minus"],
            ["numberEnd", 2, "scale", 3, 5, 6, mode, "negText"],
        )
    r(["numberEnd", whitespace], ["numberEnd", "?"], after=fetch)
    r(["numberEnd", "close"], [])
    # Reject malformed input without leaving a stale text cursor.
    for marker, tail in [
        ("digitStart", [signs]),
        ("wholeDigit", [U, signs]),
        ("afterPoint", [U, signs]),
        ("needsFraction", [U, signs]),
        ("readPower", [U, U, signs]),
        ("firstPower", [powers, U, U, signs]),
        ("powerDigit", [U, powers, U, U, signs]),
        *(("decimalDigit" + str(j), [U, U, signs]) for j in range(1, 4)),
    ]:
        r([marker, [*BYTES, "close"], *tail], ["badNumeric", 2])
    for tail in [
        ["got", SIGNED],
        ["bits", *full, "negativeBits"],
        ["packLong", *full, "baseEnd", signs],
        ["packLong", *full],
        ["new", "decimalValue", SIGNED, SIGNED, "got"],
        ["scale", U, U, U, powers],
    ]:
        r(["numberEnd", BYTES, *tail], ["badNumeric", 2])
    r(["badNumeric", BYTES], ["badNumeric", "?"], after=fetch)
    r(["badNumeric", "close"], ["got", "nil"])
