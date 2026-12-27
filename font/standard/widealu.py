"""64-bit integer comparison and modular addition over the bitwise limbs."""

from arithmetic import VALUES
from lex import INTEGERS as U
from lex import SIGNED
from runtime import COUNT, DATA, PTR
from words32 import D, Z


def wide_alu(m, ptr, get, rhs, operand, output, result):
    r = m.rule
    numbers = [*PTR, *SIGNED]
    wide = ["longBits", "wideNumber"]
    ordered = ["lt", "gt", "le", "ge"]
    unsigned = "math.ult"
    relations = [*ordered, unsigned]
    operations = [*relations, "add", "sub"]
    r(["call", COUNT[2], numbers, numbers, unsigned], ["expandBits", 3, "wideRhs", 4, unsigned])
    # A normalized mantissa of decimal order >= 19 exceeds the entire
    # signed integer range. The operand on the right may have already
    # been expanded into the comparison queue.
    for mantissa, left, right in [(U[1:], "more", "less"), (SIGNED[: -len(U)], "less", "more")]:
        r(
            ["scientificOther", wide, numbers, numbers, U[19:], mantissa, ordered],
            ["ordered", right, 7],
        )
        r(
            ["wordKind", "scientific", U[19:], mantissa, "wideLhs", ordered],
            ["clearRight", "ordered", left, 6],
        )
    # The decimal reader already fetched one operand. Keep the two
    # limbs in order and feed them directly to the shared bit expander.
    r(
        ["decimalHead", wide, numbers, numbers, PTR, PTR, ordered],
        ["read", "?", "wordPeer", 5, 6, (6, ptr), 7],
        after=get,
    )
    r(
        ["decimalHead", wide, numbers, numbers, PTR, numbers, ordered],
        ["wordKind", 2, 3, 4, "wideRhs", 6, 7],
    )
    r(
        ["decimalTail", wide, numbers, numbers, Z, SIGNED, ordered],
        ["wordKind", 2, 3, 4, "wideRhs", 6, 7],
    )
    r(
        ["decimalOp", wide, numbers, numbers, SIGNED, ["add", "sub"]],
        ["wordKind", 2, 3, 4, "wideRhs", 5, 6],
    )
    r(
        ["decimalLeftOp", wide, numbers, numbers, SIGNED, ["add", "sub"]],
        ["expandBits", "?", "savedLeft", 2, 3, 4, (5, ptr), 6],
        after=get,
    )
    r(["addRight", wide, numbers, numbers, PTR], ["wordKind", 2, 3, 4, "wideRhs", 5, "add"])
    r(["sub", PTR, PTR], ["read", "?", "subLeftType", 2, 3, (3, ptr)], after=get)
    r(["subLeftType", "decimalValue", Z, Z, PTR, PTR], ["expandBits", 5, "floatNegative"])
    r(["subLeftType", DATA, DATA, DATA, PTR, PTR], ["expandBits", 5, "wideRhs", 6, "sub"])
    marks = [(j, rhs) for j in range(2, 13)]
    for sign, limbs in [("sumPositive", D[:8]), ("sumNegative", D[8:16])]:
        r(
            ["bits", *[D] * 10, limbs, "floatRight", PTR],
            [*marks, "expandBits", "?", (14, ptr), "floatLeft", sign],
            after=get,
        )
        r(
            ["bits", *[D] * 10, limbs, "floatLeft", sign],
            ["sum64", Z, *range(2, 13), "bitsEnd", sign, "asFloat"],
        )
    r(
        ["bits", *[D] * 11, "floatLeft", ["sumPositive", "sumNegative"]],
        ["sum64", Z, *range(2, 13), "bitsEnd", "asFloat"],
    )
    # The twelfth bit group has two additional carry bits here.
    r(["mask64", *[Z] * 10, D[8], "sumPositive"], ["new", "floatPower", U[63], U[1], "got"])
    r(["mask64", *[Z] * 10, D[16], "sumNegative"], ["new", "floatPower", U[64], VALUES[-1], "got"])
    for sign, possible in [("sumPositive", D[:8]), ("sumNegative", D[24:32])]:
        r(["mask64", *[D] * 10, possible, sign], ["mask64", *range(2, 13)])
        r(["mask64", *[D] * 11, sign], ["binaryPrecision"])
    for op in operations:
        # x - y = x + ~y + 1. Discard overflow in the top four bits.
        save = rhs if op != "sub" else {d: rhs[D[63 - i]] for i, d in enumerate(D)}
        marks = [(j, save) for j in range(2, 13)]
        r(
            ["bits", *[D] * 11, "wideRhs", numbers, op],
            [*marks, "expandBits", "?", (14, ptr), "wideLhs", op],
            after=get,
        )
        if op in ("add", "sub"):
            r(
                ["bits", *[D] * 11, "savedLeft", wide, numbers, numbers, op],
                [*marks, "wordKind", 14, 15, 16, "wideLhs", op],
            )
            r(
                ["bits", *[D] * 11, "wideLhs", op],
                ["sum64", U[int(op == "sub")], *range(2, 13), "bitsEnd"],
            )
        else:
            r(["bits", *[D] * 11, "wideLhs", op], ["order64", "same", op, *range(2, 13), "bitsEnd"])
    # The last unequal limb wins because both streams are little endian.
    # Rotate the sign bit only in the most significant digit.
    comparison = ["less", "same", "more"]
    flip = {d: D[i ^ 8] for i, d in enumerate(D)}
    r(
        ["order64", comparison, ordered, D, "bitsEnd"],
        ["sign64", "?", 2, 3, (4, flip), "bitsEnd"],
        after=operand,
    )
    r(["sign64", D], ["cmp64", (2, flip)])
    r(["order64", comparison, relations, D], ["cmp64", "?", 2, 3, 4], after=operand)
    for i, d in enumerate(D):
        diff = {v: "same" if i == j else "less" if j < i else "more" for j, v in enumerate(D)}
        r(["cmp64", d, comparison, relations, D], ["limb64", 3, 4, (5, diff)])
    r(["limb64", comparison, relations, "same"], ["order64", 2, 3])
    for rel in ("less", "more"):
        r(["limb64", comparison, relations, rel], ["order64", rel, 3])
    r(["order64", comparison, ordered, "bitsEnd"], ["ordered", 2, 3])
    r(["order64", comparison, unsigned, "bitsEnd"], ["ordered", 2, "lt"])
    for c in range(2):
        r(["sum64", U[c], D], ["sumDigit64", "?", (3, dict(zip(D, U[c:])))], after=operand)
    for i, d in enumerate(D):
        r(["sumDigit64", d, U[:65]], ["doneDigit64", (3, dict(zip(U[:65], U[i:])))])
    for c in range(2):
        r(
            ["doneDigit64", U[64 * c : 64 * (c + 1)]],
            [(2, {U[64 * c + i]: output[d] for i, d in enumerate(D)}), "sum64", U[c]],
        )
    r(["sum64", U[:2], "bitsEnd"], ["mask64", *["?"] * 11], after=result * 11)
    r(
        ["mask64", *[D] * 11],
        ["packLong", *range(2, 12), (12, {d: D[i % 16] for i, d in enumerate(D)})],
    )
