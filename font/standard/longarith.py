"""Binary multiplication and non-restoring division over 11 sextets.

Each bit of the left operand drives one pass over the right operand and
accumulator. Their queues are ordinary GSUB marks, consumed oldest first.
No temporary heap records are needed between the start and the result.
"""

from arithmetic import VALUES
from lex import INTEGERS as U
from lex import SIGNED
from machine import rename
from runtime import COUNT, PTR
from words32 import D, Z


def long_arithmetic(m, register, promote, rhs, operand, output, result):
    r = m.rule
    numbers = [*SIGNED, *PTR]
    wide = ["longBits", "wideNumber"]
    operations = ["mul", "floorDiv", "mod", "math.fmod"]
    full = [D] * 11
    digits = list(range(2, 13))
    one = D[1]
    normal, invert = "keepQuotient", "flipQuotient"
    sign = ["plus64", "minus64"]
    reverse = ["?" + str(i) for i in range(11, 1, -1)] + ["?"]
    bus, fetch = register("target", numbers)

    def backward(read):
        actions = list(read)
        for tag in reversed(reverse[:-1]):
            actions.extend([promote(tag), *read])
        return actions

    # For the first nonzero limb, map n to -n (or n-1); then perform
    # the carry-free transformation of the higher limbs.
    inv = rename(D, D[::-1])
    top = {d: D[15 - (i % 16)] for i, d in enumerate(D)}
    complement = [*((i, inv) for i in range(2, 12)), (12, top)]
    for i in range(11):
        first = D[1:16] if i == 10 else D[1:]
        pattern = [*[Z] * i, first, *[D] * (10 - i)]
        r(
            ["absolute64", *pattern],
            ["magnitude64", *[Z] * i, (i + 2, rename(first, first[::-1])), *complement[i + 1 :]],
        )
        r(
            ["decrement64", *pattern],
            ["start64", *[D[63]] * i, (i + 2, dict(zip(first, D))), *digits[i + 1 :], invert],
        )

    fixed_floor(m, bus, fetch, promote)
    # For unit divisors no bit iterations are needed. Negation still wraps
    # at the signed lower limit.
    r(
        ["decimalLeftOp", wide, numbers, numbers, one, "floorDiv"],
        ["wordKind", 2, 3, 4, "unitQuotient"],
    )
    r(["bits", *full, "unitQuotient"], ["packLong", *digits])
    r(
        ["decimalLeftOp", wide, numbers, numbers, VALUES[-1], "floorDiv"],
        ["negNumber", 2, 3, 4],
    )

    r(
        ["mathDecimal", "scientific", U[19:], SIGNED, ["math.ceil", "math.floor"]],
        ["new", "scientific", 3, 4, "got"],
    )
    # Rounding an integer preserves its value. abs wraps for -2^63.
    r(
        ["mathDecimal", wide, numbers, numbers, ["math.ceil", "math.floor", "math.tointeger"]],
        ["wordKind", 2, 3, 4, "unitQuotient"],
    )
    r(["mathDecimal", wide, numbers, numbers, "math.abs"], ["wordKind", 2, 3, 4, "absoluteValue"])
    r(["bits", *[D] * 10, D[8:16], "absoluteValue"], ["bits", *digits, "negativeBits"])
    r(["bits", *full, "absoluteValue"], ["packLong", *digits])

    # Truncation for fmod uses the dividend's sign and an unbiased
    # magnitude. Share the division loop with % and //.
    for a, b in [(PTR, numbers), (SIGNED, PTR)]:
        r(["call", COUNT[2], a, b, "math.fmod"], ["expandBits", 3, "wideRhs", 4, "math.fmod"])
    r(
        ["bits", *[D] * 10, D[8:16], "longLeft", "math.fmod", sign],
        ["absolute64", *digits, "dividend", "remainder64", sign[1]],
    )
    r(
        ["bits", *full, "longLeft", "math.fmod", sign],
        ["start64", *digits, normal, "remainder64", sign[0]],
    )

    # Scale an existing wide integer by a power of two using the
    # logical shifter. Multiplication has the same low 64 bits.
    powers = {U[1 << i]: U[i] for i in range(1, len(U).bit_length()) if 1 << i < len(U)}
    for side in ("decimalLeftOp", "decimalOp"):
        r(
            [side, wide, numbers, numbers, list(powers), "mul"],
            ["wordKind", 2, 3, 4, "shiftBits", (5, powers), "shl"],
        )

    # The decimal reader may already have fetched the wide operand.
    for op in operations:
        r([op, PTR, PTR], ["expandBits", 2, "wideRhs", 3, op])
    r(
        ["decimalOp", wide, numbers, numbers, SIGNED, operations],
        ["wordKind", 2, 3, 4, "wideRhs", 5, 6],
    )
    r(
        ["decimalLeftOp", wide, numbers, numbers, SIGNED, operations],
        ["expandBits", "?", "savedLeft", 2, 3, 4, (5, bus), 6],
        after=fetch,
    )
    # A product too large for the small integer fast path still uses
    # the normal operator, including pending additions from odd factors.
    r(["wideTimes", U[2:], SIGNED], ["expandBits", 2, "wideRhs", 3, "mul"])
    for tail, extra in [("wideRhs", [numbers]), ("savedLeft", [wide, numbers, numbers])]:
        end = [tail, *range(14, 14 + len(extra))]
        for op in operations:
            pattern = [tail, *extra, op]
            if op != "mul":
                r(
                    ["bits", *[Z] * 11, *pattern],
                    ["raise", "zeroModError" if op == "mod" else "zeroDivideError"],
                )
                r(
                    ["bits", *[D] * 10, D[8:16], *pattern],
                    ["absolute64", *digits, *end, op, sign[1]],
                )
            r(["bits", *full, *pattern], ["magnitude64", *digits, *end, op, sign[0]])
        save = [(j, rhs) for j in digits]
        if tail == "wideRhs":
            r(
                ["magnitude64", *full, tail, numbers, operations, sign],
                [*save, "expandBits", "?", (14, bus), "longLeft", 15, 16],
                after=fetch,
            )
        else:
            r(
                ["magnitude64", *full, tail, wide, numbers, numbers, operations, sign],
                [*save, "wordKind", 14, 15, 16, "longLeft", 17, 18],
            )

    # For a fixed-point number and a wide integer, split the latter
    # at 1000 before multiplying. The quotient times the coefficient
    # and the trailing product are exact under the signed word bound.
    from machine import reorder

    move = reorder(m, bus, fetch, promote)
    negative = SIGNED[: -len(U)]
    nz = [*U[1:1000], *negative]
    absval = {g: VALUES[abs(i)] for i, g in VALUES.items()}
    parts = [*U, *PTR]
    r(
        ["wordKind", "decimalValue", nz, SIGNED, "longLeft", "mul", sign[0]],
        ["bits", *["?"] * 11, "mixedProduct", 3, 4],
        after=operand * 11,
    )
    r(
        ["bothFactors", wide, numbers, numbers, nz, SIGNED],
        ["wordKind", 2, 3, 4, "mixedProduct", 5, 6],
    )
    r(
        ["bothFactors", "decimalValue", Z, PTR, nz, SIGNED],
        ["expandBits", 4, "mixedProduct", 5, 6],
    )
    for fraction, plus, minus in (
        (U[1:1000], "fixedPositive", "negateProduct"),
        (negative, "negateProduct", "fixedPositive"),
    ):
        r(
            ["bits", *[D] * 10, D[8:16], "mixedProduct", fraction, SIGNED],
            ["absolute64", *digits, "absWord", (14, absval), (15, absval), minus],
        )
        r(
            ["bits", *[D] * 10, D[:8], "mixedProduct", fraction, SIGNED],
            ["magnitude64", *digits, "absWord", (14, absval), (15, absval), plus],
        )
    for k in range(12):
        groups, rem = divmod(63 - k, 6)
        fits = [D] * groups + [D[: 1 << rem]] + [Z] * (10 - groups)
        r(
            ["magnitude64", *fits, "absWord", U, U[: 1 << k]],
            ["packLong", *digits, "wholeWord", 14, 15],
        )
    r(["magnitude64", *full, "absWord"], ["binaryPrecision"])
    move(["got", parts, "wholeWord", U, U], ["scaleFixed", 4, 5, "mixedCoefficient", 2])
    move(
        ["got", parts, "mixedCoefficient", parts],
        ["floorDiv", U[1000], 4, "mixedHigh", 2, 4],
    )
    move(["got", parts, "mixedHigh", parts, parts], ["mod", U[1000], 5, "mixedLow", 2, 4])
    move(["got", U[:1000], "mixedLow", parts, parts], ["mul", 2, 5, "tailProduct", 4, 5])
    move(["got", parts, "tailProduct", parts, parts], ["mul", 4, 5, "bulkProduct", 2])
    move(
        ["got", parts, "bulkProduct", parts],
        ["floorDiv", U[1000], 4, "mixedCarry", 2, 4],
    )
    r(["got", parts, "mixedCarry", parts, parts], ["add", 2, 4, "mixedUnits", 5])
    move(["got", parts, "mixedUnits", parts], ["mod", U[1000], 4, "mixedDone", 2])
    r(["got", Z, "mixedDone", parts], ["got", 4, "asFloat"])
    r(["got", U[1:1000], "mixedDone", U], ["new", "decimalValue", 2, 4, "got"])
    r(["got", U[1:1000], "mixedDone", PTR], ["new", "longFraction", 2, 4, "got"])
    # When a binary fraction is on the left the right-hand limbs
    # are already queued. Recover the whole factor before testing
    # whether it is an exact power of two.
    r(
        ["wordKind", "dyadic", numbers, SIGNED, "longLeft", "mul", sign[0]],
        ["bits", *["?"] * 11, "scaleByWord", 3, 4],
        after=operand * 11,
    )
    # For opposite signs, floor(-n/d) is the complement of (n-1)//d.
    # Work in unsigned magnitudes, even for the most negative integer.
    r(["bits", *[Z] * 11, "longLeft", operations, sign], ["clearRight", "got", Z])
    r(
        ["bits", *full, "longLeft", "mod", sign],
        ["bits", *digits, "longLeft", "floorDiv", 15, "remainder64", 15],
    )
    r(["bits", *full, "longLeft", "mul", sign], ["start64", *digits, "mul"])
    r(
        ["bits", *[D] * 10, D[8:16], "longLeft", "floorDiv", sign[1]],
        ["absolute64", *digits, "dividend"],
    )
    r(["magnitude64", *full, "dividend"], ["start64", *digits, normal])
    r(
        ["bits", *[D] * 10, D[8:16], "longLeft", "floorDiv", sign[0]],
        ["start64", *complement, invert],
    )
    r(["bits", *full, "longLeft", "floorDiv", sign[1]], ["decrement64", *digits])
    r(["bits", *full, "longLeft", "floorDiv", sign[0]], ["start64", *digits, normal])
    # Put the most significant digit first. The accumulator is kept
    # modulo 2^66 so even a trial remainder near -2^63 retains its sign.
    answer, collect = register("quotientDigit", D)
    modes = ["mul", normal, invert]
    for mode in modes:
        first = "multiplyBit" if mode == "mul" else "subtractBit"
        r(
            ["start64", *full, mode],
            [
                *[output[Z]] * 11,
                first,
                U[6],
                *reverse,
                *[(j, bus) for j in digits],
                "final64",
                mode,
            ],
            after=backward(fetch),
        )

    # Stream six bits into the accumulator, replacing each outgoing
    # bit by the corresponding quotient bit. In a product the outgoing
    # bit simply chooses between doubling and doubling plus the factor.
    bit_modes = ["multiplyBit", "subtractBit", "restoreBit"]
    ratchet = [rename(D, [D[(2 * i + b) % 64] for i in range(64)]) for b in range(2)]
    steps = U[1:7]
    down = dict(zip(steps, U))
    plus, minus, shift = "plusFactor", "minusFactor", "doubleOnly"
    ops = [plus, minus, shift]
    for state in bit_modes:
        for i, group in enumerate([D[:32], D[32:]]):
            if state == "multiplyBit":
                op = [shift, plus][i]
                carry = 0
            else:
                op = minus if state == "subtractBit" else plus
                carry = i + int(op == minus)
            r([state, steps, group], ["accumulate64", U[carry], op, U[11], state, (2, down), 3])
        r([state, Z, D], [(3, answer), state, U[6]])
        # In a non-restoring division the last trial may have
        # underflowed. In that case the stored remainder is r - d.
        if state != "multiplyBit":
            r(
                [state, U[6], "final64", [normal, invert], "remainder64", sign],
                ["discard64", *["?"] * 11, "readRemainder", state, 4, 6],
                after=collect * 11,
            )
        r([state, U[6], "final64", modes], ["clearRight", "finish64", 4])

    # Multiply and division share the same digit recurrence. For a
    # subtraction use the ones' complement and one initial carry bit.
    for c in range(3):
        twice = {d: U[2 * j + c] for j, d in enumerate(D)}
        r(
            ["accumulate64", U[c], ops, U[1:12]],
            ["limbProduct", "?", "?", U[c], 3, 4],
            after=[*operand, *result],
        )
        r(["limbProduct", D, D, U[c]], ["limbFactor", 2, (3, twice)])
    for i, d in enumerate(D):
        for op, v in [(plus, i), (minus, 63 - i)]:
            r(
                ["limbFactor", d, U[:129], op],
                [rhs[d], "limbTotal", (3, dict(zip(U[:129], U[v:]))), op],
            )
    r(["limbFactor", D, U[:129], shift], [(2, rhs), "limbTotal", 3, shift])
    wrap = {u: output[D[i % 64]] for i, u in enumerate(U[:192])}
    for b in range(2):
        group = [n for j, n in enumerate(U[:192]) if int(j % 64 < 32) == b]
        r(
            ["limbTotal", group, ops, one, ["subtractBit", "restoreBit"], U[:6], D],
            [(2, wrap), "subtractBit" if b else "restoreBit", 6, (7, ratchet[b])],
        )
    r(
        ["limbTotal", U[:192], ops, one, "multiplyBit", U[:6], D],
        [(2, wrap), "multiplyBit", 6, (7, ratchet[0])],
    )
    for c in range(3):
        r(
            ["limbTotal", U[64 * c : 64 * (c + 1)], ops, U[2:12]],
            [(2, wrap), "accumulate64", U[c], 3, (4, dict(zip(U[1:12], U)))],
        )
    # Consume both queues. The nonselected result never leaves the ALU.
    r(["clearRight"], ["discard64", *["?"] * 11], after=operand * 11)
    r(["discard64", *full], [])
    r(["finish64", "mul"], ["discard64", *["?"] * 11, "finishProduct"], after=collect * 11)
    r(["finishProduct"], ["mask64", *["?"] * 11], after=result * 11)
    r(
        ["finish64", [normal, invert]],
        ["discard64", *["?"] * 11, "finishDivision", 2],
        after=result * 11,
    )
    r(["finishDivision", [normal, invert]], ["quotient64", *reverse, 2], after=backward(collect))
    r(["quotient64", *full, normal], ["packLong", *digits])
    r(["quotient64", *full, invert], ["packLong", *complement])

    # With opposite signs the biased dividend gives (d-1-r) instead
    # of r. Restoring -d and complementing can cancel the addition.
    # Lua takes the sign of the divisor, including for a negative input.
    r(
        ["readRemainder", bit_modes, [normal, invert], sign],
        ["remaining64", *["?"] * 11, 2, 3, 4],
        after=result * 11,
    )
    for state in ("subtractBit", "restoreBit"):
        for direction in (normal, invert):
            parts = digits if direction == normal else complement
            add = (state == "restoreBit") != (direction == invert)
            action = ["sum64", Z, *parts, "bitsEnd"] if add else ["clearRight", "mask64", *parts]
            r(["remaining64", *full, state, direction, sign], [*action, "signRemainder", 15])
    r(["got", numbers, "signRemainder", sign[0]], ["got", 2])
    r(["got", numbers, "signRemainder", sign[1]], ["sub", 2, Z])


def fixed_floor(m, bus, fetch, promote):
    """Cancel the common scale of two fixed-point inputs before //.
    The integer quotient is converted back to a floating result.
    """
    r = m.rule
    numbers = [*PTR, *SIGNED]
    # Integral floats already have a common scale of one. In particular
    # a power followed by floor division need not allocate two products.
    nonzero = [x for x in SIGNED if x != Z]
    r(
        ["decimalLeftOp", "decimalValue", Z, SIGNED, nonzero, "floorDiv"],
        ["floorDiv", "?", 4, "asFloat", (5, bus)],
        after=fetch,
    )
    r(["decimalOp", "decimalValue", Z, nonzero, SIGNED, "floorDiv"], ["floorDiv", 4, 5, "asFloat"])
    r(
        ["floorBoth", "decimalValue", Z, SIGNED, Z, nonzero],
        ["floorDiv", "?", 4, "asFloat", (6, bus)],
        after=fetch,
    )
    # In a mixed expression the integral operand has no fractional part.
    r(
        ["decimalLeftOp", "decimalValue", SIGNED, SIGNED, SIGNED, "floorDiv"],
        ["scaleFixed", Z, "?", "divisorFixed", 3, 4, (5, bus)],
        after=fetch,
    )
    r(
        ["decimalOp", "decimalValue", SIGNED, SIGNED, SIGNED, "floorDiv"],
        ["scaleFixed", 3, 4, "divisorFixed", Z, 5],
    )
    r(
        ["wordKind", "decimalValue", SIGNED, SIGNED, "wideRhs", PTR, "floorDiv"],
        ["read", "?", "floorBoth", 3, 4, (6, bus)],
        after=fetch,
    )
    r(
        ["floorBoth", "decimalValue", SIGNED, SIGNED, SIGNED, SIGNED],
        ["scaleFixed", "?", "?2", "divisorFixed", 3, 4, (5, bus), (6, bus)],
        after=[*fetch, promote("?2"), *fetch],
    )
    scaled = {
        g: [D[((i * 1000) >> (6 * k)) & (15 if k == 10 else 63)] for k in range(11)]
        for i, g in VALUES.items()
    }
    r(["scaleFixed", Z, SIGNED], ["packLong", (3, scaled)])
    r(["scaleFixed", SIGNED, Z], ["got", 2])
    r(
        ["scaleFixed", SIGNED, SIGNED],
        [(2, bus), "packLong", (3, scaled), "fixedFraction", "?"],
        after=fetch,
    )
    r(["got", numbers, "fixedFraction", SIGNED], ["add", 2, 4])
    r(["got", Z, "divisorFixed", SIGNED, Z], ["divide", Z, 4])
    r(["got", Z, "divisorFixed", SIGNED, SIGNED], ["divide", Z, 5])
    r(
        ["got", numbers, "divisorFixed", SIGNED, SIGNED],
        [(2, bus), "scaleFixed", 4, 5, "dividendFixed", "?"],
        after=fetch,
    )
    r(
        ["got", numbers, "dividendFixed", numbers],
        ["floorDiv", "?", 2, (4, bus), "fixedQuotient"],
        after=fetch,
    )
    r(["got", SIGNED, "fixedQuotient"], ["new", "decimalValue", Z, 2, "got"])
