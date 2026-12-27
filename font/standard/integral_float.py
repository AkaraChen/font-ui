"""Round wide integer results to binary64 precision inside the font."""

import itertools

from arithmetic import VALUES
from lex import INTEGERS as U
from lex import SIGNED
from runtime import DATA, PTR
from words32 import D, Z


def integral_float(m, register):
    r = m.rule
    numbers = [*PTR, *SIGNED]
    wide = ["longBits", "wideNumber"]
    relations = ["lt", "gt", "le", "ge"]

    ptr, fetch = register("target", PTR)
    exp_bus, exp_fetch = register("target", U)
    high = U[63:1024]
    positive, negative = U[1], VALUES[-1]
    signs = [positive, negative]
    invert = {positive: negative, negative: positive}
    bound = "floatPower"
    # Exact powers that exceed the signed integer range retain their
    # exponent and sign. -2^63 itself has a signed representation.
    r(["integerPower", high, U[2], "asFloat"], ["new", bound, 2, positive, "got"])
    r(["integerPower", U[1024:], U[2], "asFloat"], ["got", "positiveInfinity"])
    r(["numberType", bound, high, signs], ["got", "kind.float"])
    r(["classOf", bound, high, signs], ["got", "kind.number"])
    r(["mathDecimal", bound, high, signs, "math.tointeger"], ["got", "nil"])
    r(["mathDecimal", bound, high, signs, ["math.floor", "math.ceil"]], ["new", bound, 3, 4, "got"])
    r(["mathDecimal", bound, high, signs, "math.abs"], ["new", bound, 3, positive, "got"])
    r(["negNumber", bound, U[63], positive], ["packLong", *[Z] * 10, D[8], "asFloat"])
    r(["negNumber", bound, high, signs], ["new", bound, 3, (4, invert), "got"])
    r(
        ["classify", bound, high, signs, PTR, PTR],
        ["read", "?", "otherPower", 3, 4, (6, ptr), "compare"],
        after=fetch,
    )
    r(
        ["decimalHead", bound, high, signs, PTR, PTR, relations],
        ["read", "?", "otherPower", 3, 4, (6, ptr), 7],
        after=fetch,
    )
    for sign, left, right in [(positive, "more", "less"), (negative, "less", "more")]:
        r(["otherPower", bound, high, sign, high, sign, "compare"], ["compare", 3, 5])
        for op in relations:
            pattern = ["otherPower", bound, high, sign, high, sign, op]
            if sign == positive:
                r(pattern, [op, "?", 3, (5, exp_bus)], after=exp_fetch)
            else:
                r(pattern, [op, 3, 5])
        r(
            ["otherPower", [*wide, "decimalValue", bound], DATA, DATA, high, sign, relations],
            ["ordered", right, 7],
        )
        r(["decimalHead", bound, high, sign, PTR, SIGNED, relations], ["ordered", right, 7])
        r(["decimalTail", bound, high, sign, Z, SIGNED, relations], ["ordered", right, 7])
        r(["wordKind", bound, high, sign, "wideLhs", relations], ["clearRight", "ordered", left, 6])
    r(["otherPower", DATA, DATA, DATA, high, signs, "compare"], ["different"])

    # Exactly half an ulp below a power of two rounds to the even
    # significand. The spacing above it is twice that below it.
    for e in range(63, 67):
        half = 1 << (e - 54)
        small = [v for i, v in VALUES.items() if abs(i) <= half]
        exps = U[e] if e < 66 else U[e:1024]
        r(["decimalLeftOp", bound, exps, signs, small, ["add", "sub"]], ["new", bound, 3, 4, "got"])
    # Both multiplication by -1.0 and subtraction from zero are
    # floating negations. They must not wrap at the integer boundary.
    r(
        ["wordKind", "decimalValue", Z, negative, "wideRhs", PTR, "mul"],
        ["expandBits", 6, "floatNegative"],
    )
    r(["wordKind", "decimalValue", Z, numbers, "floatNegative"], ["expandBits", 4, "floatNegative"])
    r(["bits", *[Z] * 10, D[8], "floatNegative"], ["new", bound, U[63], positive, "got"])
    r(["bits", *[D] * 11, "floatNegative"], ["bits", *range(2, 13), "negativeBits", "asFloat"])

    # Peel an integral float before comparing. Keep integer operands
    # exact, even when they require more than 53 significant bits.
    for op in relations:
        r(["decimalHead", "decimalValue", Z, PTR, PTR, numbers, op], [op, 4, 6])
        r(["decimalTail", "decimalValue", Z, PTR, Z, SIGNED, op], [op, 4, 6])
        r(["wordKind", "decimalValue", Z, numbers, "wideLhs", op], ["expandBits", 4, "wideLhs", op])
    # The other operand may already have reached the limb queue.
    # Preserve the pending conversion to float across either ordering.
    r(
        ["wordKind", "decimalValue", Z, numbers, "longLeft", "mul"],
        ["expandBits", 4, "longLeft", "mul"],
    )
    # For integral floating operands preserve Lua's signed remainder
    # convention, including a non-throwing mod by a floating zero.
    r(["wordKind", "decimalValue", Z, Z, "wideRhs", PTR, "mod"], ["got", "notANumber"])
    r(["wordKind", "decimalValue", Z, numbers, "wideRhs", PTR, "mod"], ["mod", 4, 6, "asFloat"])
    r(
        ["wordKind", "decimalValue", Z, numbers, "longLeft", "mod", ["plus64", "minus64"]],
        ["expandBits", 4, "longLeft", "mod", 7, "asFloat"],
    )
    r(["wordKind", "decimalValue", Z, numbers, "wideRhs", PTR, "mul"], ["mul", 4, 6, "asFloat"])
    r(["wordKind", "decimalValue", Z, numbers, "wideRhs", PTR, "sub"], ["sub", 4, 6, "asFloat"])
    r(
        ["wordKind", "decimalValue", Z, numbers, "wideLhs", ["sub", "add"]],
        ["expandBits", 4, "wideLhs", 6, "asFloat"],
    )
    # Delay the cast until after the signed result is known. A pair
    # of integral floats must not use the wraparound of integer sums.
    r(
        ["addRight", "decimalValue", Z, PTR, PTR],
        ["read", "?", "bothFloats", 4, (5, ptr)],
        after=fetch,
    )
    r(["bothFloats", "decimalValue", Z, PTR, PTR], ["expandBits", 4, "floatRight", 5])
    r(["bothFloats", "decimalValue", Z, SIGNED, PTR], ["add", 4, 5, "asFloat"])
    r(
        ["bothFloats", wide, numbers, numbers, PTR],
        ["wordKind", 2, 3, 4, "wideRhs", 5, "add", "asFloat"],
    )
    r(
        ["addRight", bound, high, signs, PTR],
        ["read", "?", "otherPower", 3, 4, (5, ptr), "add"],
        after=fetch,
    )
    for sign, inf in [(positive, "positiveInfinity"), (negative, "negativeInfinity")]:
        r(
            ["otherPower", bound, high, sign, high, sign, "add"],
            ["compare", 3, (3, exp_bus), 5, "equalPowers", "?", 6],
            after=exp_fetch,
        )
        r(
            ["otherPower", bound, high, sign, high, invert[sign], "add"],
            ["compare", 3, 5, "cancelPowers"],
        )
        r(["sameValue", "equalPowers", U[1023], sign], ["got", inf])
    r(
        ["sameValue", "equalPowers", high[:-1], signs],
        ["new", bound, (3, dict(itertools.pairwise(high))), 4, "got"],
    )
    r(["sameValue", "cancelPowers"], ["got", Z, "asFloat"])
    r(["different", ["equalPowers", "cancelPowers"]], ["binaryPrecision"])
    r(["addLeft", "decimalValue", Z, PTR, Z, SIGNED], ["add", 4, 6, "asFloat"])
    r(
        ["addLeft", wide, numbers, numbers, Z, SIGNED],
        ["wordKind", 2, 3, 4, "wideRhs", 6, "add", "asFloat"],
    )

    # Convert the two's complement representation directly. For a
    # negative operand the one's complement locates the leading bit.
    # At exact powers of two the lower exponent gives the same result.
    r(["floatResult", wide, numbers, numbers, PTR], ["wordKind", 2, 3, 4, "floatBits", 5])
    # Rounding a positive number past INT64_MAX produces +2^63, never
    # the wrapped integer. All numbers within half an ulp tie upward.
    r(
        ["bits", D, D[56:], *[D[63]] * 8, D[7], "floatBits", PTR],
        ["new", bound, U[63], positive, "got"],
    )
    for k in range(1, 11):
        # Exponent 53..62 loses 1..10 low bits. Sextet eight starts
        # at bit 48, sextet nine at bit 54, and sextet ten at bit 60.
        limb, bit = divmod(52 + k, 6)
        for neg in (False, True):
            hi = 15 if limb == 10 else 63
            group = [D[v ^ (hi if neg else 0)] for v in range(1 << bit, 2 << bit)]
            extend = [D[(15 if n == 10 else 63) if neg else 0] for n in range(limb + 1, 11)]
            r(
                ["bits", *[D] * limb, group, *extend, "floatBits", PTR],
                ["roundLow", U[k], 2, 3, 14],
            )
    r(["bits", *[D] * 11, "floatBits", PTR], ["new", "decimalValue", Z, 14, "got"])
    # The correction depends on the discarded bits and parity of
    # the retained low bit only. Resolve exact halves to even.
    for k in range(1, 6):
        step = 1 << k
        correction = {v: VALUES[round(n / step) * step - n] for n, v in enumerate(D)}
        r(["roundLow", U[k], D, D, PTR], ["roundDelta", (3, correction), 5])
    for k in range(6, 11):
        step = 1 << k
        for low, sample in (
            [(D[:32], 0), (D[32], 32), (D[33:], 63)] if k == 6 else [(Z, 0), (D[1:], 1)]
        ):
            carry = {
                v: VALUES[round((64 * n + sample) / step) * step - 64 * n] for n, v in enumerate(D)
            }
            r(["roundLow", U[k], low, D, PTR], ["sub", 3, (4, carry), "roundTail", 5])
    r(["got", SIGNED, "roundTail", PTR], ["roundDelta", 2, 4])
    r(["roundDelta", Z, PTR], ["new", "decimalValue", Z, 3, "got"])
    r(["roundDelta", SIGNED, PTR], ["add", 2, 3, "roundedFloat"])
    r(["got", PTR, "roundedFloat"], ["new", "decimalValue", Z, 2, "got"])
