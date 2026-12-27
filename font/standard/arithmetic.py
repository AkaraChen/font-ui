"""Small signed integers in two radix-32 digits while computing.
The layout port remains 7-bit. Numeric values are not layout marks.
"""

from lex import INTEGERS as UINT
from lex import SIGNED, TOKENS
from machine import bank, rename

BASE = 32
LIMIT = len(UINT)
VALUES = dict(enumerate(SIGNED, 1 - LIMIT))
ZERO = UINT[0]
ORDERS = ["lt", "gt", "le", "ge"]


def numbers(m, take, register, look, promote):
    r = m.rule
    low = bank("digit", BASE)
    high = {i: f"high{i + LIMIT // BASE}" for i in range(-LIMIT // BASE, LIMIT // BASE)}
    highs = list(high.values())
    # Carry or bit operations can put the result outside the immediate
    # range. Keep the high digit until the full value is reassembled.
    extended = {
        i: high.get(i, f"extraHigh{i + LIMIT // BASE * 2}")
        for i in range(-2 * LIMIT // BASE, 2 * LIMIT // BASE)
    }
    units = {g: low[i % BASE] for i, g in VALUES.items()}
    blocks = {g: high[i // BASE] for i, g in VALUES.items()}
    inverse = {g: VALUES[-i] for i, g in VALUES.items()}
    from runtime import PTR

    # Keep a pending unary minus until the complete literal has been
    # assembled. Integer continuations use decimal64 in both directions.
    look(["post", "widePart", [*SIGNED, *PTR]], ["moreDigits", 3], [take])
    r(
        ["moreDigits", UINT, PTR],
        ["read", "?", "extendNumber", 2, 3, (3, register("target", PTR)[0])],
        [take],
        register("target", PTR)[1],
    )
    look(["post", "decimalPart", PTR], ["decimalTailLiteral", 3], [take])
    # Only a final group of zeroes is redundant. Intervening zeros
    # determine the place value of all following groups.
    look(["decimalTailLiteral", ZERO, PTR], ["zeroTail", 3], [take])
    r(["zeroTail", "decimalPart", PTR], ["new", "longFraction", ZERO, 3, "got"])
    r(["zeroTail", TOKENS, PTR], ["trimFraction", 3])
    r(["decimalTailLiteral", UINT[:1000], PTR], ["new", "longFraction", 2, 3, "got"], [take])
    r(["classOf", "longFraction", SIGNED, PTR], ["got", "kind.number"])
    r(["numberType", "longFraction", SIGNED, PTR], ["got", "kind.float"])
    r(["trimFraction", PTR], ["read", 2, "trailingGroup", 2])
    # For literals spanning several whole-number
    # groups, the prefix is still an integer. Perform the float cast.
    r(
        ["trailingGroup", ["wideNumber", "longBits"], [*SIGNED, *PTR], [*SIGNED, *PTR], PTR],
        ["got", 5, "asFloat"],
    )
    r(["trailingGroup", "longFraction", ZERO, PTR, PTR], ["trimFraction", 4])
    r(["trailingGroup", ["decimalValue", "longFraction"], SIGNED, [*PTR, *SIGNED], PTR], ["got", 5])
    # Negation applies to every fractional group including the prefix.
    carry, recover = register("subject", SIGNED)
    r(
        ["negNumber", "longFraction", SIGNED, PTR],
        ["read", "?", "negNumber", "negatedGroup", (3, inverse), (4, register("target", PTR)[0])],
        after=register("target", PTR)[1],
    )
    r(
        ["got", PTR, "negatedGroup", SIGNED],
        ["new", "longFraction", "?", 2, (4, carry), "got"],
        after=recover,
    )
    # Read a hexadecimal significand and apply the net binary shift
    # once. Even an exact integral result has Lua float subtype.
    base = [*UINT, *PTR]
    shift = ["binaryUp", "binaryDown"]
    look(["post", "binaryPlaces", base], ["binaryOffset", 3], [take])
    look(["binaryOffset", UINT, base], ["binarySuffix", (2, inverse), 3], [take])
    look(["post", shift, base], ["binaryPower", 2, ZERO, 3], [take])
    look(["binarySuffix", shift, SIGNED, base], ["binaryPower", 2, 3, 4], [take])
    r(["binarySuffix", TOKENS, SIGNED, base], ["got", 3, "binaryScale", 4])
    r(["binaryPower", UINT, "binaryUp", SIGNED, base], ["add", 2, 4, "binaryScale", 5], [take])
    r(
        ["binaryPower", UINT, "binaryDown", SIGNED, base],
        ["add", (2, inverse), 4, "binaryScale", 5],
        [take],
    )
    r(["got", SIGNED, "binaryScale", ZERO], ["got", ZERO, "asFloat"])
    r(["got", ZERO, "binaryScale", base], ["got", 4, "asFloat"])
    r(["got", UINT[1:53], "binaryScale", UINT], ["shl", 2, 4, "asFloat"])
    r(["got", UINT[1:10], "binaryScale", PTR], ["shl", 2, 4, "asFloat"])
    r(["got", UINT[1024:], "binaryScale", base], ["got", "positiveInfinity"])
    r(["got", SIGNED[: len(UINT) - 1 - 1126], "binaryScale", base], ["got", ZERO, "asFloat"])
    powers = {UINT[1 << e]: UINT[e] for e in range(11)}
    r(["got", UINT[53:1024], "binaryScale", list(powers)], ["add", 2, (4, powers), "powerExponent"])
    r(["got", UINT, "powerExponent"], ["integerPower", 2, UINT[2], "asFloat"])
    divisors = {VALUES[-n]: UINT[1 << n] for n in range(1, 11)}
    r(["got", list(divisors), "binaryScale", UINT], ["divide", (2, divisors), 4, "asFloat"])
    # A wide significand may still have an exact integral quotient.
    # Inspect the low bit before shifting so non-integral results never
    # silently round toward zero. Stop when precision is exhausted.
    from words32 import D

    bus, fetch_base = register("subject", base)
    negatives = SIGNED[: -len(UINT)]
    closer = {VALUES[-n]: VALUES[1 - n] for n in range(1, len(UINT))}
    r(
        ["got", negatives, "binaryScale", PTR],
        ["expandBits", "?", "binaryHalve", 2, (4, bus)],
        after=fetch_base,
    )
    r(
        ["bits", D[::2], *[D] * 10, "binaryHalve", negatives],
        ["bits", *range(2, 13), "shiftBits", UINT[1], "shr", "binaryAgain", (14, closer)],
    )
    sign_bus, get_sign = register("target", SIGNED)
    r(
        ["got", base, "binaryAgain", SIGNED],
        ["got", "?", "binaryScale", 2, (4, sign_bus)],
        after=get_sign,
    )
    # Keep odd non-integral significands in a normalized binary record.
    # Significands have at most 52 bits, hence the retained scale range
    # never crosses into subnormal values.
    dyadic = "dyadic"
    scales = [VALUES[-i] for i in range(1, 1023)]
    integers = [*PTR, *SIGNED]
    transfer, collect = register("subject", integers)
    r(
        ["got", scales, "binaryScale", UINT[2::2]],
        ["got", (2, closer), "binaryScale", (4, dict(zip(UINT[::2], UINT)))],
    )
    r(
        ["got", scales, "binaryScale", UINT[1::2]],
        ["new", dyadic, "?", 2, "got", (4, transfer)],
        after=collect,
    )
    r(
        ["bits", D[1::2], *[D] * 10, "binaryHalve", scales],
        ["packLong", *range(2, 13), "keepDyadic", 14],
    )
    r(["got", integers, "keepDyadic", scales], ["new", dyadic, 2, 4, "got"])
    r(["numberType", dyadic, integers, scales], ["got", "kind.float"])
    r(["classOf", dyadic, integers, scales], ["got", "kind.number"])
    r(["mathDecimal", dyadic, integers, scales, "math.tointeger"], ["got", "nil"])
    r(["negNumber", dyadic, integers, scales], ["sub", 3, ZERO, "keepDyadic", 4])
    # Unlike a general ratio, the odd coefficient and its scale form
    # a unique pair. No cross product can overflow during comparison.
    r(
        ["classify", dyadic, integers, scales, PTR, PTR],
        ["read", "?", "ratioRight", 3, 4, (6, transfer)],
        after=collect,
    )
    r(
        ["ratioRight", dyadic, integers, scales, integers, scales],
        ["compare", 3, "?", "matchScale", 4, (5, transfer), 6],
        after=collect,
    )
    r(["sameValue", "matchScale", scales, scales], ["compare", 3, 4])
    r(["different", "matchScale", scales, scales], ["different"])
    # k * 2^e with odd k and e < 0 is never an integer. When
    # comparing n to that value both < and <= test n <= floor(k*2^e).
    # For negative k use ~(~k >> -e) to extend the sign through the shift.
    from machine import reorder

    reorder_number = reorder(m, *register("target", integers), promote)
    rounded = rename(ORDERS, ["le", "gt", "le", "gt"])
    for kind, other in (("decimalHead", PTR), ("decimalTail", ZERO)):
        r(
            [kind, dyadic, integers, scales, other, SIGNED, ORDERS],
            ["lt", 3, ZERO, "dyadicSign", 3, (4, inverse), 6, (7, rounded)],
        )
    reorder_number(["got", "true", "dyadicSign", integers, UINT], ["shr", 5, 4, "dyadicFloor"])
    r(["got", "false", "dyadicSign", integers], ["expandBits", 4, "invertBits", "dyadicInv"])
    reorder_number(["got", integers, "dyadicInv", UINT], ["shr", 4, 2, "dyadicFlip"])
    r(["got", integers, "dyadicFlip"], ["expandBits", 2, "invertBits", "dyadicFloor"])
    for order in ("le", "gt"):
        r(["got", integers, "dyadicFloor", SIGNED, order], [order, 2, 4])
    # For integral peers keep all 64 bits.
    from runtime import DATA

    wide = ["longBits", "wideNumber"]
    r(
        ["decimalHead", dyadic, integers, scales, PTR, PTR, ORDERS],
        ["read", "?", "integerPeer", 3, 4, 6, (6, transfer), 7],
        after=collect,
    )
    for peer in ([wide, integers, integers], ["decimalValue", ZERO, integers]):
        r(
            ["integerPeer", *peer, integers, scales, PTR, ORDERS],
            ["lt", 5, ZERO, "dyadicSign", 5, (6, inverse), 7, (8, rounded)],
        )
    for order in ("le", "gt"):
        r(["got", integers, "dyadicFloor", PTR, order], [order, 2, 4])
    # Resolve which operand is fractional *before* queuing either
    # word for comparison. The sign test uses that same queue.
    reverse_round = rename(ORDERS, ["gt", "le", "gt", "le"])
    # For two normalized fractions leave the larger exponent's
    # coefficient unchanged. The other is odd, so any nonzero shift
    # discards a nonzero remainder and the floor comparison is strict.
    align_peer = reorder(m, *register("subject", [*integers, *ORDERS]), promote)
    align_peer(
        ["integerPeer", dyadic, integers, scales, integers, scales, PTR, ORDERS],
        ["sub", 4, 6, "scaleDelta", 3, 5, 8],
    )
    for op in ORDERS:
        align_peer(["got", ZERO, "scaleDelta", integers, integers, op], [op, 5, 4])
    align_peer(
        ["got", scales, "scaleDelta", integers, integers, ORDERS],
        ["lt", 5, ZERO, "dyadicSign", 5, (2, inverse), 4, (6, rounded)],
    )
    align_peer(
        ["got", UINT[1:], "scaleDelta", integers, integers, ORDERS],
        ["lt", 4, ZERO, "dyadicSign", 4, 2, 5, (6, reverse_round)],
    )
    r(
        ["wordPeer", dyadic, integers, scales, PTR, PTR, ORDERS],
        ["lt", 3, ZERO, "dyadicSign", 3, (4, inverse), 5, (7, reverse_round)],
    )
    r(["wordPeer", DATA, DATA, DATA, PTR, PTR, ORDERS], ["expandBits", 5, "wideRhs", 6, 7])
    # Division by a positive binary power uses the same normalizer as
    # hexadecimal literals. Preserve a nonzero remainder as a dyadic.
    downscale = {UINT[1 << e]: VALUES[-e] for e in range(1, 11)}
    r(
        ["decimalLeftOp", wide, integers, integers, list(downscale), "divide"],
        ["wordKind", 2, 3, 4, "powerQuotient", (5, downscale)],
    )
    r(
        ["bits", *[D] * 10, D[8:16], "powerQuotient", scales],
        ["bits", *range(2, 13), "negativeBits", "absoluteCoefficient", 14, "negateProduct"],
    )
    r(
        ["bits", *[D] * 10, D[:8], "powerQuotient", scales],
        ["bits", *range(2, 13), "binaryHalve", 14],
    )
    # Convert a proper, positive thousandths limb to an odd binary
    # coefficient and its scale. Use integer rounding to nearest-even,
    # including the carry into the retained 53 bits.
    fractions = {}
    for thousandths in range(1, 1000):
        width = 52 + (999 // thousandths).bit_length()
        top, rem = divmod(thousandths << width, 1000)
        if rem > 500 or (rem == 500 and top % 2):
            top += 1
        while not top & 1:
            top >>= 1
            width -= 1
        fractions[UINT[thousandths]] = [
            *(D[(top >> shift) & 63] for shift in range(0, 66, 6)),
            "rightFraction",
            VALUES[-width],
        ]
    # A short hexadecimal literal can use a small integer ratio.
    # Convert power-of-two denominators without modifying either value.
    r(
        ["decimalLeftOp", "ratio", SIGNED, list(downscale), SIGNED, "mod"],
        ["decimalLeftOp", dyadic, 3, (4, downscale), 5, 6],
    )
    r(
        ["wordKind", "ratio", SIGNED, list(downscale), "wideRhs", PTR, ["mod", "sub"]],
        ["got", 3, "rightFraction", (4, downscale), 6, 7],
    )
    r(
        ["binaryPeer", "ratio", SIGNED, list(downscale), integers, scales, ["mod", "sub"]],
        ["binaryPeer", dyadic, 3, (4, downscale), 5, 6, 7],
    )
    # Round a decimal peer once and compare it as a normalized dyadic.
    # The source of a decimalTail is the right-hand operand, whereas
    # integerPeer refers to the left-hand operand of the same operation.
    align_peer(
        ["decimalTail", dyadic, integers, scales, list(fractions), ZERO, ORDERS],
        ["roundPeer", 5, 3, 4, 7],
    )
    r(
        ["roundPeer", list(fractions), integers, scales, ORDERS],
        ["packLong", (2, fractions), 3, 4, 5],
    )
    r(
        ["integerPeer", "decimalValue", list(fractions), ZERO, integers, scales, PTR, ORDERS],
        ["packLong", (3, fractions), 5, 6, 8],
    )
    align_peer(
        ["got", integers, "rightFraction", scales, integers, scales, ORDERS],
        ["sub", 4, 6, "scaleDelta", 2, 5, 7],
    )
    r(
        ["wordKind", "decimalValue", list(fractions), ZERO, "wideRhs", PTR, "mod"],
        ["packLong", (3, fractions), 6, "mod"],
    )
    r(
        ["wordKind", dyadic, integers, scales, "wideRhs", PTR, ["mod", "sub"]],
        ["got", 3, "rightFraction", 4, 6, 7],
    )
    reorder_align = reorder(m, *register("subject", [*integers, "mod", "sub"]), promote)
    align_ops = ["mod", "sub"]
    reorder_align(
        ["got", integers, "rightFraction", scales, PTR, align_ops],
        ["read", 5, "binaryPeer", 2, 4, 6],
    )
    # Align two fractional operands at the smaller exponent. Do not
    # allow a high bit to move through the sign position. For positive
    # operands within this range both difference and residue fit.
    reorder_align(
        ["binaryPeer", dyadic, integers, scales, integers, scales, align_ops],
        ["sub", 6, 4, "binaryDistance", 3, 5, 4, 6, 7],
    )
    reorder_align(
        ["got", UINT[:63], "binaryDistance", integers, integers, scales, scales, align_ops],
        ["expandBits", 4, "alignOperand", 2, 5, 7, 8, "before"],
    )
    reorder_align(
        ["got", scales[:62], "binaryDistance", integers, integers, scales, scales, align_ops],
        ["expandBits", 5, "alignOperand", (2, inverse), 4, 6, 8, "after"],
    )
    for k in range(63):
        at, bit = divmod(62 - k, 6)
        fits = [*[D] * at, D[: 2 << bit], *[ZERO] * (10 - at)]
        r(
            ["bits", *fits, "alignOperand", UINT[k]],
            ["bits", *range(2, 13), "shiftBits", UINT[k], "shl", "binaryAligned"],
        )
    for op in align_ops:
        for side, order in [("before", [4, 2]), ("after", [2, 4])]:
            reorder_align(
                ["got", integers, "binaryAligned", integers, scales, op, side],
                [op, *order, "asFloat", "scaledCoefficient", 5],
            )
    # The divisor stays within the signed word for all shifts here.
    reorder_align(
        ["decimalLeftOp", dyadic, integers, scales[:52], [*UINT[1:1025], *scales[:1024]], "mod"],
        ["shl", (4, inverse), 5, "binaryDivisor", 3, 4],
    )
    r(
        ["got", integers, "binaryDivisor", integers, scales],
        ["mod", 2, 4, "asFloat", "scaledCoefficient", 5],
    )
    # Subtract exact eighths from a wide integral value. Round the signed
    # numerator only after combining the two operands. Reject a shift that
    # would lose the sign before reaching the floating point conversion.
    eighth = {VALUES[125 * n]: VALUES[n] for n in range(-7, 8) if n}
    r(
        ["wordKind", "decimalValue", list(eighth), ZERO, "wideRhs", PTR, "sub"],
        ["expandBits", "?", "minusEighths", (3, eighth), (6, transfer)],
        after=collect,
    )
    r(
        ["wordKind", "decimalValue", ZERO, integers, "minusEighths"],
        ["expandBits", 4, "minusEighths"],
    )
    for hi, top in ((D[:8], D[0]), (D[56:], D[15])):
        r(
            ["bits", *[D] * 9, hi, top, "minusEighths", SIGNED],
            ["bits", *range(2, 13), "shiftBits", UINT[3], "shl", "subtractPart", 14],
        )
    reorder_number(
        ["got", integers, "subtractPart", SIGNED],
        ["sub", 4, 2, "asFloat", "scaledCoefficient", VALUES[-3]],
    )
    # A full hexadecimal word can have its sign bit set. Round its
    # unsigned magnitude to 53 bits once, before applying the exponent.
    # Only the discarded bits and parity of the retained bit matter.
    look(["post", "roundPlaces", integers], ["literalWidth", 3], [take])
    look(["literalWidth", UINT, integers], ["literalEnd", (2, inverse), 3], [take])
    look(["literalEnd", shift, SIGNED, integers], ["literalPower", 2, 3, 4], [take])
    r(["literalEnd", TOKENS, SIGNED, integers], ["got", 3, "literalScale", 4])
    for mode, power in zip(shift, (2, (2, inverse))):
        r(
            ["literalPower", UINT, mode, SIGNED, integers],
            ["add", power, 4, "literalScale", 5],
            [take],
        )
    r(
        ["got", SIGNED, "literalScale", integers],
        ["expandBits", "?", "literalBits", 2, (4, transfer)],
        after=collect,
    )
    limbs = list(range(2, 13))
    for k in range(1, 12):
        at, bit = divmod(52 + k, 6)
        top = D[1 << bit : 2 << bit]
        r(
            ["bits", *[D] * at, top, *[ZERO] * (10 - at), "literalBits", SIGNED],
            ["literalRound", *limbs, UINT[k], 14],
        )
        step = 1 << k
        # The second digit contains the retained parity when k>=6.
        if k < 6:
            groups = [
                (
                    [
                        d
                        for v, d in enumerate(D)
                        if v % step > step // 2 or v % step == step // 2 and v & step
                    ],
                    D,
                )
            ]
        elif k == 6:
            groups = [(D[33:], D), (D[32], D[1::2])]
        else:
            half = step // 128
            groups = [
                (
                    D,
                    [
                        d
                        for v, d in enumerate(D)
                        if v % (half * 2) > half or v % (half * 2) == half and v & (2 * half)
                    ],
                ),
                (D[1:], D[half :: half * 2]),
            ]
        for lo, hi in groups:
            r(
                ["literalRound", lo, hi, *[D] * 9, UINT[k], SIGNED],
                ["bits", *limbs, "shiftBits", UINT[k], "shr", "literalCarry", UINT[k], 14],
            )
    r(
        ["literalRound", *[D] * 11, UINT, SIGNED],
        ["bits", *limbs, "shiftBits", 13, "shr", "literalShift", 13, 14],
    )
    r(["got", PTR, "literalCarry"], ["add", UINT[1], 2, "literalShift"])
    r(
        ["got", PTR, "literalShift", UINT, SIGNED],
        [(2, transfer), "add", 4, 5, "literalReady", "?"],
        after=collect,
    )
    r(["got", SIGNED, "literalReady", PTR], ["got", 2, "binaryScale", 4])
    # For a positive integral power of two only the exponent changes.
    # Check every limb so a nearby integer cannot take this path.
    r(
        ["wordKind", dyadic, integers, scales, "wideRhs", PTR, "mul"],
        ["expandBits", "?", "scaleByWord", 3, 4, (6, transfer)],
        after=collect,
    )
    r(["wordKind", "decimalValue", ZERO, integers, "scaleByWord"], ["expandBits", 4, "scaleByWord"])
    for slot in range(11):
        choices = {D[1 << bit]: UINT[6 * slot + bit] for bit in range(6) if 6 * slot + bit < 63}
        r(
            [
                "bits",
                *[ZERO] * slot,
                list(choices),
                *[ZERO] * (10 - slot),
                "scaleByWord",
                integers,
                scales,
            ],
            ["add", (slot + 2, choices), "?", "scaledPower", 14, (15, transfer)],
            after=collect,
        )
    r(
        ["got", scales, "scaledPower", integers],
        ["got", "?", "keepDyadic", 2, (4, transfer)],
        after=collect,
    )
    r(["got", ZERO, "scaledPower", integers], ["got", 4, "asFloat"])
    r(["got", UINT[1:11], "scaledPower", integers], ["shl", 2, 4, "asFloat"])
    # Multiplication by a small integer affects the coefficient only.
    # Up to ten factor bits plus a binary64 significand fit in int64.
    # Round this product once, then remove trailing zero bits using
    # the binary literal normalizer (scaling by powers of two is exact).
    factors = [VALUES[i] for i in range(-1024, 1025)]
    for state in ("decimalOp", "decimalLeftOp"):
        r(
            [state, dyadic, integers, scales, factors, "mul"],
            ["mul", 3, "?", "asFloat", "scaledCoefficient", 4, (5, transfer)],
            after=collect,
        )
    r(["got", PTR, "scaledCoefficient"], ["read", 2, "roundedCoefficient"])
    r(
        ["roundedCoefficient", "decimalValue", ZERO, integers, scales],
        ["lt", ZERO, 4, "coefficientSign", 4, 5],
    )
    r(
        ["got", "true", "coefficientSign", integers, scales],
        ["sub", 4, ZERO, "absoluteCoefficient", 5, "negateProduct"],
    )
    r(["got", "false", "coefficientSign", integers, scales], ["got", 4, "absoluteCoefficient", 5])
    r(
        ["got", base, "absoluteCoefficient", scales],
        ["got", "?", "binaryScale", 2, (4, sign_bus)],
        after=get_sign,
    )
    # Align a small integer with the fractional bits. The largest
    # supported sum fits in exactly 53 significant bits.
    align = scales[:41]
    for op in ["add", "sub"]:
        r(
            ["decimalOp", dyadic, integers, align, SIGNED, op],
            [
                "shl",
                "?",
                "?2",
                "alignedBinary",
                3,
                (4, {g: transfer[inverse[g]] for g in align}),
                4,
                (5, transfer),
                op,
            ],
            after=[*collect, promote("?2"), *collect],
        )
        r(
            ["got", integers, "alignedBinary", integers, align, op],
            [op, "?", 2, (4, transfer), "keepDyadic", 5],
            after=collect,
        )
    # Preserve a binary float whose scaled integer part would exceed
    # a signed word. Do not shift it through the modular integer ALU.
    # A carry during rounding can produce 2^53. Inspect the leading
    # bits before shifting so 2^63 and 2^64 cannot wrap to minint or 0.
    r(
        ["got", UINT[10:1024], "binaryScale", PTR],
        ["expandBits", "?", "measureShift", 2, 4, (4, transfer)],
        after=collect,
    )
    for k in range(10, 54):
        slot, bit = divmod(k, 6)
        top = [*[ZERO] * slot, D[1 << bit], *[ZERO] * (10 - slot)]
        r(["bits", *top, "measureShift", UINT, PTR], ["add", UINT[k], 14, "powerExponent"])
        lead = [*[D] * slot, D[1 << bit : 2 << bit], *[ZERO] * (10 - slot)]
        r(["bits", *lead, "measureShift", UINT[1024 - k : 1024], PTR], ["got", "positiveInfinity"])
        if 63 - k > 10:
            r(["bits", *lead, "measureShift", UINT[10 : 63 - k], PTR], ["shl", 14, 15, "asFloat"])
    r(
        ["bits", *[D] * 11, "measureShift", UINT, PTR],
        ["new", "shiftedFloat", "?", 14, "got", (15, transfer)],
        after=collect,
    )
    for kind, other in (("decimalHead", PTR), ("decimalTail", ZERO)):
        r(
            [kind, "shiftedFloat", integers, UINT, other, SIGNED, ORDERS],
            ["lt", 3, ZERO, "shiftedSign", 7],
        )
    r(["got", "true", "shiftedSign", ORDERS], ["ordered", "less", 4])
    r(["got", "false", "shiftedSign", ORDERS], ["ordered", "more", 4])
    r(["scaledRight", "floatPower", UINT, SIGNED, integers, UINT], ["different"])
    r(["negNumber", "shiftedFloat", integers, UINT], ["sub", 3, ZERO, "negShift", 4])
    r(["got", integers, "negShift", UINT], ["new", "shiftedFloat", 2, 4, "got"])
    r(["classOf", "shiftedFloat", integers, UINT], ["got", "kind.number"])
    r(["numberType", "shiftedFloat", integers, UINT], ["got", "kind.float"])
    r(
        ["classify", "shiftedFloat", integers, UINT, PTR, PTR],
        ["read", "?", "scaledRight", 3, 4, (6, transfer)],
        after=collect,
    )
    r(["got", [*SIGNED, *PTR], "binaryScale", base], ["binaryPrecision", 2, 4])
    r(["post", "hexPrecision", base], ["binaryPrecision", 3])
    for mode in ("scaleUp", "scaleDown"):
        look(["post", mode, UINT], ["exponent", ZERO, 3, mode], [take])
        r(["post", mode, PTR], ["read", 3, "floatingBase", mode], [take])
    look(["floatingBase", "decimalValue", UINT, UINT], ["exponent", 3, 4])
    r(["exponent", UINT], ["scale", 2], [take])
    r(
        ["scale", UINT, ZERO, ZERO, ["scaleUp", "scaleDown"]],
        ["new", "decimalValue", ZERO, ZERO, "got"],
    )
    r(["scale", UINT[312:], UINT, UINT, "scaleUp"], ["got", "positiveInfinity"])
    r(["scale", UINT[328:], UINT, UINT, "scaleDown"], ["new", "decimalValue", ZERO, ZERO, "got"])
    r(["scale", ZERO, UINT, UINT, ["scaleUp", "scaleDown"]], ["new", "decimalValue", 3, 4, "got"])
    step = rename(UINT[1:], UINT[:-1])
    for n in range(10):
        frac = UINT[n * 100 : (n + 1) * 100]
        r(
            ["scale", UINT[1:], frac, UINT[:127], "scaleUp"],
            [
                "scale",
                (2, step),
                (3, dict(zip(frac, UINT[0:1000:10]))),
                (4, dict(zip(UINT[:127], UINT[n::10]))),
                "scaleUp",
            ],
        )
        r(
            ["scale", UINT[1:], UINT[:1000:10], UINT[n::10], "scaleDown"],
            [
                "scale",
                (2, step),
                (3, dict(zip(UINT[:1000:10], frac))),
                (4, dict(zip(UINT[n::10], UINT))),
                "scaleDown",
            ],
        )
    # Keep integral powers of ten exact while the digits fit the signed
    # accumulator. Round once when converting the result to a float.
    number, read_number = register("target", UINT)
    zeros = {v: [ZERO] * n for n, v in enumerate(UINT[:15]) if n}
    r(
        ["scale", list(zeros), ZERO, UINT, "scaleUp"],
        ["expandBits", "?", "decimalDigits", (2, zeros), "decimalEnd", "asFloat", (4, number)],
        after=read_number,
    )
    for exponent in range(15, 19):
        safe = UINT[: 1 + ((1 << 63) - 1) // 10**exponent]
        r(
            ["scale", UINT[exponent], ZERO, safe, "scaleUp"],
            [
                "expandBits",
                "?",
                "decimalDigits",
                *[ZERO] * exponent,
                "decimalEnd",
                "asFloat",
                (4, number),
            ],
            after=read_number,
        )
    # Once the scale leaves the fixed point range, keep the decimal
    # order separately. Normalize the significant digits to [100, 999].
    # Refuse to truncate extra precision.
    for direction, delta in [("scaleUp", 1), ("scaleDown", -1)]:
        r(
            ["scale", UINT[:512], ZERO, UINT[1000::10], direction],
            [
                "new",
                "scientific",
                (2, {v: VALUES[delta * i + 3] for i, v in enumerate(UINT[:512])}),
                (4, dict(zip(UINT[1000::10], UINT[100:]))),
                "got",
            ],
        )
        for i in range(3):
            values = UINT[10**i : 10 ** (i + 1)]
            for j in [0, -3]:
                exp = {n: VALUES[delta * k + i + j] for k, n in enumerate(UINT[:512])}
                mant = {v: UINT[UINT.index(v) * 10 ** (2 - i)] for v in values}
                if j == 0:
                    r(
                        ["scale", list(exp), ZERO, values, direction],
                        ["new", "scientific", (2, exp), (4, mant), "got"],
                    )
                else:
                    r(
                        ["scale", list(exp), values, ZERO, direction],
                        ["new", "scientific", (2, exp), (3, mant), "got"],
                    )
    r(["classOf", "scientific", SIGNED, SIGNED], ["got", "kind.number"])
    r(["numberType", "scientific", SIGNED, SIGNED], ["got", "kind.float"])
    look(["post", "decimalPart", UINT], ["decimalLiteral", 3], [take])
    r(["decimalLiteral", UINT[:1000], UINT], ["new", "decimalValue", 2, 3, "got"], [take])
    r(
        [
            "post",
            [t for t in TOKENS if t not in ("power", "widePart", "lp", "ls", "dot")],
            PTR,
            "neg",
        ],
        ["read", 3, "negNumber"],
    )
    r(["negNumber", "decimalValue", ZERO, ZERO], ["new", "negativeZero", ZERO, ZERO, "got"])
    r(["negNumber", "negativeZero", ZERO, ZERO], ["new", "decimalValue", ZERO, ZERO, "got"])
    r(
        ["negNumber", "decimalValue", SIGNED, SIGNED],
        ["new", "decimalValue", (3, inverse), (4, inverse), "got"],
    )
    r(["atom", "sub"], ["expr", "neg"], [take])
    r(["post", [t for t in TOKENS if t != "power"], SIGNED, "neg"], ["got", (3, inverse)])
    # Signed high digits preserve sign extension for bitwise operations.
    from operator import and_, or_, xor

    r(["atom", "bitXor"], ["expr", "complement"], [take])
    r(
        ["post", [t for t in TOKENS if t != "power"], UINT[-1], "complement"],
        ["expandBits", 3, "invertBits"],
    )
    r(
        ["post", [t for t in TOKENS if t != "power"], SIGNED[:-1], "complement"],
        ["got", (3, {g: VALUES[~i] for i, g in VALUES.items() if ~i in VALUES})],
    )
    for op, fn in [("bitOr", or_), ("bitAnd", and_), ("bitXor", xor)]:
        r([op, SIGNED, SIGNED], [op + "Low", (2, units), (2, blocks), (3, units), (3, blocks)])
        for i, d in enumerate(low):
            r(
                [op + "Low", d, highs, low],
                [op + "High", 3, (4, {g: low[fn(i, j)] for j, g in enumerate(low)})],
            )
        for i, h in high.items():
            r(
                [op + "High", h, low, highs],
                ["packInt", 3, (4, {g: extended[fn(i, j)] for j, g in high.items()})],
            )
    for op, sign in [("add", 1), ("sub", -1)]:
        a = op + "Low"
        r([op, SIGNED, SIGNED], [a, (2, units), (2, blocks), (3, units), (3, blocks)])
        carry = bank(op + "Carry", BASE)
        for i, d in enumerate(low):
            mapping = {}
            for j, e in enumerate(low):
                result = j + sign * i
                mapping[e] = (low if 0 <= result < BASE else carry)[result % BASE]
            r([a, d, highs, low], [op + "Adjust", 3, (4, mapping)])
        # A borrow or carry changes the left operand, not the subtrahend.
        # Keep the adjustment separate until both high digits are known.
        for amount, digits in [(0, low), (sign, carry)]:
            for i, h in high.items():
                mapping = {g: extended[j + sign * i + amount] for j, g in high.items()}
                r(
                    [op + "Adjust", h, digits, highs],
                    ["packInt", (3, rename(digits, low)), (4, mapping)],
                )

    def packed(n):
        if n in VALUES:
            return ["got", VALUES[n]]
        return ["packLong", *[UINT[(n >> (6 * k)) & (15 if k == 10 else 63)] for k in range(11)]]

    for i, d in enumerate(low):
        r(
            ["packInt", d, list(extended.values())],
            [(3, {h: packed(j * BASE + i) for j, h in extended.items()})],
        )

    # Double and halve, deferring one addition for each odd digit.
    r(["mul", SIGNED, SIGNED], ["times", 2, 3])
    r(["times", list(inverse)[: LIMIT - 1], SIGNED], ["times", (2, inverse), (3, inverse)])
    r(["times", ZERO, SIGNED], ["got", ZERO])
    r(["times", UINT[1], SIGNED], ["got", 3])
    twice = {g: VALUES[2 * i] for i, g in VALUES.items() if 2 * i in VALUES}
    for odd in (0, 1):
        half = {UINT[i]: UINT[i // 2] for i in range(2 + odd, LIMIT, 2)}
        r(
            ["times", list(half), list(twice)],
            ["times", (2, half), (3, twice), *(["plus", 3] if odd else [])],
        )
    r(["times", UINT[2:], SIGNED], ["wideTimes", 2, 3])
    r(["post", TOKENS, PTR, "plus", SIGNED], ["add", 3, 5])
    r(["post", TOKENS, SIGNED, "plus", SIGNED], ["add", 3, 5])

    for op in ORDERS:
        r([op, SIGNED, SIGNED], ["order", (2, blocks), (2, units), (3, blocks), (3, units), op])
    for h in highs:
        r(["order", h, low, h, low], ["lowOrder", 3, 5])
    for group, digit in [(highs, "order"), (low, "lowOrder")]:
        for i, g in enumerate(group):
            mapping = {
                t: "less" if j < i else "more" if j > i else "same" for j, t in enumerate(group)
            }
            if digit == "order":
                r([digit, g, low, group, low], ["ordered", (4, mapping)])
            else:
                r([digit, g, group], ["ordered", (3, mapping)])
    for op in ORDERS:
        states = (
            {"less", "same"}
            if op == "le"
            else {"more", "same"}
            if op == "ge"
            else {"less"}
            if op == "lt"
            else {"more"}
        )
        r(
            ["ordered", ["less", "same", "more"], op],
            ["got", (2, {x: "true" if x in states else "false" for x in ["less", "same", "more"]})],
        )

    from runtime import COUNT, VAL

    negative = SIGNED[: LIMIT - 1]
    inc = rename(UINT[:-1], UINT[1:])
    dec = rename(UINT[1:], UINT[:-1])
    for op, reverse in [("shl", "shr"), ("shr", "shl")]:
        r([op, negative, SIGNED], [reverse, (2, inverse), 3])
        r([op, ZERO, SIGNED], ["got", 3])
        r([op, UINT[64:], SIGNED], ["got", ZERO])
    r(
        ["shr", UINT[1:64], UINT],
        ["shr", (2, dec), (3, {g: UINT[i >> 1] for i, g in enumerate(UINT)})],
    )
    r(["shl", UINT[1:64], list(twice)], ["shl", (2, dec), (3, twice)])
    from lex import BUILTINS, CONSTANTS
    from runtime import DATA

    rounding = ["math.ceil", "math.floor"]
    r(["call", COUNT[1], [*BUILTINS, *CONSTANTS], rounding], ["raise", "roundNumberExpected"])
    r(["mathDecimal", ["table", "closure"], DATA, DATA, rounding], ["raise", "roundNumberExpected"])
    from elementary import elementary

    elementary(m, register)
    absolute = {g: UINT[abs(n)] for n, g in VALUES.items()}
    r(
        ["call", COUNT[1], PTR, ["math.abs", "math.floor", "math.ceil", "math.tointeger"]],
        ["read", 3, "mathDecimal", 4],
    )
    r(
        ["mathDecimal", "decimalValue", SIGNED, SIGNED, "math.abs"],
        ["new", "decimalValue", (3, absolute), (4, absolute), "got"],
    )
    r(["mathDecimal", "decimalValue", ZERO, SIGNED, "math.tointeger"], ["got", 4])
    r(["mathDecimal", "decimalValue", SIGNED, SIGNED, "math.tointeger"], ["got", "nil"])
    r(
        ["mathDecimal", "decimalValue", negative, SIGNED[1:], "math.floor"],
        ["got", (4, rename(SIGNED[1:], SIGNED[:-1]))],
    )
    r(
        ["mathDecimal", "decimalValue", UINT[1:], SIGNED[:-1], "math.ceil"],
        ["got", (4, rename(SIGNED[:-1], SIGNED[1:]))],
    )
    r(["mathDecimal", "decimalValue", SIGNED, SIGNED, ["math.floor", "math.ceil"]], ["got", 4])
    # Reduce nonnegative fractional sums in two limbs, carrying from
    # thousandths into whole units when necessary.
    ptr, get_ptr = register("target", PTR)
    value, get_value = register("limit", SIGNED)
    r(["add", PTR, PTR], ["read", 2, "addRight", 3])
    # An integral floating operand can carry a signed whole part.
    # Preserve the float subtype on both immediate and wide sums.
    r(["addRight", "decimalValue", ZERO, SIGNED, PTR], ["add", 4, 5, "asFloat"])
    r(["addLeft", "decimalValue", ZERO, SIGNED, ZERO, SIGNED], ["add", 4, 6, "asFloat"])
    r(
        ["addRight", "decimalValue", UINT, UINT, PTR],
        ["read", "?", "addLeft", 3, 4, (5, ptr)],
        after=get_ptr,
    )
    r(
        ["addLeft", "decimalValue", UINT, UINT, UINT, UINT],
        ["add", 3, "?", "sumIntegral", 4, (5, value), 6],
        after=get_value,
    )
    r(
        ["got", UINT[:1000], "sumIntegral", UINT, UINT],
        [(2, value), "add", 4, 5, "sumFraction", "?"],
        after=get_value,
    )
    r(
        ["got", UINT[1000:], "sumIntegral", UINT[:-1], UINT],
        [
            (2, {u: value[UINT[n]] for n, u in enumerate(UINT[1000:])}),
            "add",
            (4, inc),
            5,
            "sumFraction",
            "?",
        ],
        after=get_value,
    )
    r(
        ["got", UINT, "sumFraction", UINT],
        ["new", "decimalValue", "?", 2, (4, value), "got"],
        after=get_value,
    )
    # A ratio such as 4/3 can be added directly to an integral float
    # by using its signed whole part in the common numerator.
    r(
        ["addRight", "ratio", SIGNED, UINT, PTR],
        ["read", "?", "addLeft", "ratio", 3, 4, (5, ptr)],
        after=get_ptr,
    )
    r(
        ["addLeft", "decimalValue", ZERO, SIGNED, "ratio", SIGNED, UINT],
        [(4, value), "decimalOp", "ratio", 6, 7, "?", "add"],
        after=get_value,
    )
    # Preserve the numeric subtype through mixed sums with an integral float.
    for op in ("add", "sub", "mul", "divide", "mod", "floorDiv", "power"):
        r([op, SIGNED, PTR], ["read", "?", "decimalLeftOp", 2, (3, ptr), op], after=get_ptr)
        r(
            ["decimalLeftOp", "decimalValue", ZERO, [*SIGNED, *PTR], SIGNED, op],
            [op, "?", 4, (5, value), "asFloat"],
            after=get_value,
        )
        r([op, PTR, SIGNED], ["read", 2, "decimalOp", 3, op])
        r(["decimalOp", "decimalValue", ZERO, [*SIGNED, *PTR], SIGNED, op], [op, 4, 5, "asFloat"])
    from machine import reorder

    parts = [*UINT, *PTR]
    nonzero = [*UINT[1:], *negative]
    product = reorder(m, *register("target", [*SIGNED, *PTR]), promote)
    # Long decimals store least-significant groups first. Bias one
    # digit by -1000 so the sum and carry always fit an immediate.
    # Preserve interior zero groups, trimming only the final result.
    digit = UINT[:1000]
    carries = UINT[:2]
    trim = rename(negative[-1000:], digit)
    # The low groups of two fractions need not have the same weight.
    # Measure both, then append only the missing zero groups. No operand
    # is mutated: aliases still point at the original final group.
    for sign, finish, digits in (
        ("Plus", "fixedPositive", digit),
        ("Minus", "negateProduct", [ZERO, *negative[-999:]]),
    ):
        polarity = ZERO if sign == "Plus" else UINT[1]
        tail, side = "tail" + sign, "prefix" + sign
        # Optimistically add equal length chains in one pass. Keep the
        # operands until the leading groups confirm their relative weight.
        product(
            ["addRight", "longFraction", digits[1:], PTR, PTR],
            ["read", 5, tail, 3, 4, ZERO, "trySum", 3, 4, 5, polarity],
        )
        r(["got", PTR, "trySum", SIGNED, PTR, PTR, polarity], ["trimFraction", 2, finish])
        # The consumed groups cancel out of the depth difference. Count
        # only the chain still pending when one operand reaches its head.
        r(
            [tail, "longFraction", digits, PTR, digits, SIGNED, carries],
            ["read", 4, "fractionDepth", UINT[1], "rightLonger"],
        )
        r(
            [tail, "decimalValue", digits, SIGNED, digits, PTR, carries],
            ["read", 6, "fractionDepth", UINT[1], "leftLonger"],
        )
        r([tail, "ratio", SIGNED, UINT, digits, PTR, carries], ["resetSum"])
        # Swapped operands can arrive after reducing the short right side.
        product(
            [
                "addLeft",
                "longFraction",
                digits[1:],
                PTR,
                digits,
                UINT if sign == "Plus" else [ZERO, *negative],
            ],
            ["new", "decimalValue", 5, 6, "got", "shortSide", 3, 4, polarity],
        )
        product(
            ["got", PTR, "alignLeft", PTR, polarity],
            ["read", 4, "read" + sign, 2, ZERO, "tidySum", finish],
        )
        for carry in (0, 1):
            digit_set = set(digits)
            biased = {x: VALUES[abs(n) + carry - 1000] for n, x in VALUES.items() if x in digit_set}
            for kind, prefix, parent in (
                ("longFraction", PTR, side),
                ("decimalValue", UINT if sign == "Plus" else [ZERO, *negative], "sumWhole"),
            ):
                product(
                    [tail, kind, digits, prefix, digits, prefix, carries[carry]],
                    [
                        "add",
                        (3, biased),
                        (5, absolute),
                        parent,
                        (4, absolute) if kind == "decimalValue" else 4,
                        (6, absolute) if kind == "decimalValue" else 6,
                    ],
                )
        for ids, more, result in [(list(trim), ZERO, (2, trim)), (digit, UINT[1], 2)]:
            product(
                ["got", ids, side, PTR, PTR], ["read", 4, "read" + sign, 5, more, "moreSum", result]
            )
        for kind, prefix in [("longFraction", PTR), ("decimalValue", SIGNED)]:
            product(["read" + sign, kind, digits, prefix, PTR, carries], ["read", 5, tail, 3, 4, 6])
        # If either operand is a ratio, reuse the division path to
        # materialize a terminating expansion before aligning the pair.
        numerators = UINT if sign == "Plus" else negative
        product(
            ["addLeft", "longFraction", digits[1:], PTR, "ratio", numerators, UINT[1:]],
            [
                "mul",
                UINT[1000],
                (6, absolute),
                "fixedDividend",
                7,
                finish,
                "shortSide",
                3,
                4,
                polarity,
            ],
        )
        r(
            [
                "fractionDepth",
                "ratio",
                numerators,
                UINT[1:],
                ZERO,
                "otherDepth",
                UINT,
                PTR,
                PTR,
                polarity,
            ],
            [
                "mul",
                UINT[1000],
                (3, absolute),
                "fixedDividend",
                4,
                finish,
                "alignRatio",
                8,
                polarity,
            ],
        )
    r(["resetSum", "moreSum", digit], ["resetSum"])
    r(
        ["resetSum", "trySum", SIGNED, PTR, PTR, UINT[:2]],
        ["new", "longFraction", 3, 4, "got", "countPair", 5, 6],
    )
    for direction, delta in (("leftLonger", 2), ("rightLonger", (2, inverse))):
        # Each read of an operand prefix reverses their order. Undo
        # that reversal once per discarded speculative sum, including
        # the last one next to the leading decimal groups.
        other = "rightLonger" if direction == "leftLonger" else "leftLonger"
        r(["got", UINT[1:], direction, "moreSum", digit], ["got", 2, other])
        product(
            ["got", UINT[1:], direction, "trySum", SIGNED, PTR, PTR, UINT[:2]],
            ["new", "longFraction", 5, 6, "got", "resumeAlign", delta, 7, 8],
        )
    product(["got", PTR, "resumeAlign", SIGNED, PTR, UINT[:2]], ["got", 4, "matchDepth", 2, 5, 6])
    signs = UINT[:2]
    product(["got", PTR, "alignRatio", PTR, signs], ["got", 4, "countPair", 2, 5])
    product(
        ["got", PTR, "shortSide", SIGNED, PTR, signs],
        ["new", "longFraction", 4, 5, "got", "countPair", 2, 6],
    )
    r(
        ["got", PTR, "countPair", PTR, signs],
        ["read", 2, "fractionDepth", ZERO, "firstDepth", 2, 4, 5],
    )
    r(
        ["fractionDepth", "longFraction", SIGNED, PTR, UINT[:-1]],
        ["read", 4, "fractionDepth", (5, inc)],
    )
    r(["fractionDepth", "decimalValue", SIGNED, SIGNED, UINT], ["got", 5])
    product(
        ["got", UINT, "firstDepth", PTR, PTR, signs],
        ["read", 5, "fractionDepth", ZERO, "otherDepth", 2, 4, 5, 6],
    )
    r(["got", UINT, "otherDepth", UINT, PTR, PTR, signs], ["sub", 2, 4, "matchDepth", 5, 6, 7])
    r(["got", ZERO, "matchDepth", PTR, PTR, signs], ["got", 4, "alignLeft", 5, 6])
    product(
        ["got", UINT[1:], "matchDepth", PTR, PTR, signs],
        ["new", "longFraction", ZERO, 5, "got", "padLeft", (2, dec), 4, 6],
    )
    product(
        ["got", negative, "matchDepth", PTR, PTR, signs],
        ["new", "longFraction", ZERO, 4, "got", "padRight", (2, inverse), 5, 6],
    )
    product(["got", PTR, "padLeft", UINT, PTR, signs], ["got", 4, "matchDepth", 5, 2, 6])
    product(
        ["got", PTR, "padRight", UINT[1:], PTR, signs],
        ["got", (4, rename(UINT[1:], [ZERO, *negative[::-1][:-1]])), "matchDepth", 2, 5, 6],
    )
    product(["got", list(trim), "sumWhole", UINT, UINT], ["add", 4, 5, "sumFraction", (2, trim)])
    product(["got", digit, "sumWhole", UINT[:-1], UINT], ["add", (4, inc), 5, "sumFraction", 2])
    product(["got", PTR, "moreSum", digit], ["new", "longFraction", 4, 2, "got"])
    r(["got", PTR, "tidySum"], ["trimFraction", 2])

    # Multiply an integer by a fractional operand with up to three
    # decimal places. Compute both partial products as integers, using
    # the existing wide ALU on overflow. Splitting the absolute fractional
    # product avoids floor division rounding a negative carry down.
    for state in ("decimalOp", "decimalLeftOp"):
        for fraction, factor, finish in (
            (UINT[1:1000], UINT, "fixedPositive"),
            (UINT[1:1000], negative, "negateProduct"),
            (negative, UINT, "negateProduct"),
            (negative, negative, "fixedPositive"),
        ):
            product(
                [state, "decimalValue", fraction, SIGNED, factor, "mul"],
                [
                    "mul",
                    (3, absolute),
                    (5, absolute),
                    "fixedParts",
                    (4, absolute),
                    (5, absolute),
                    finish,
                ],
            )
    r(["got", parts, "fixedParts"], ["floorDiv", UINT[1000], 2, "carryParts", 2])
    product(["got", UINT, "carryParts", parts], ["mod", UINT[1000], 4, "tailParts", 2])
    product(
        ["got", UINT[:1000], "tailParts", UINT, UINT, UINT], ["mul", 5, 6, "unitsProduct", 4, 2]
    )
    r(["got", parts, "unitsProduct", UINT], ["add", 2, 4, "fixedSum"])
    product(["got", UINT, "fixedSum", UINT[:1000]], ["new", "decimalValue", 4, 2, "got"])
    r(["got", PTR, "fixedSum", ZERO], ["new", "decimalValue", ZERO, 2, "got"])
    product(["got", PTR, "fixedSum", UINT[1:1000]], ["new", "longFraction", 4, 2, "got"])
    r(["got", PTR, "negateProduct"], ["read", 2, "negNumber"])
    r(["got", PTR, "fixedPositive"], ["got", 2])
    product(
        ["wordKind", "decimalValue", nonzero, SIGNED, "wideRhs", PTR, "mul"],
        ["read", 6, "bothFactors", 3, 4],
    )
    product(
        ["bothFactors", "decimalValue", ZERO, SIGNED, SIGNED, SIGNED],
        ["decimalOp", "decimalValue", 5, 6, 4, "mul"],
    )
    for f1, f2, finish in (
        (UINT[1:1000], UINT[1:1000], "fixedPositive"),
        (UINT[1:1000], negative, "negateProduct"),
        (negative, UINT[1:1000], "negateProduct"),
        (negative, negative, "fixedPositive"),
    ):
        r(
            ["bothFactors", "decimalValue", f1, SIGNED, f2, SIGNED],
            [
                "scaleFixed",
                (3, absolute),
                (4, absolute),
                "scaleFactor",
                (5, absolute),
                (6, absolute),
                finish,
            ],
        )
    product(["got", parts, "scaleFactor", UINT, UINT], ["scaleFixed", 4, 5, "millionParts", 2])
    r(["got", parts, "millionParts", parts], ["mul", 2, 4, "microParts"])
    r(["got", parts, "microParts"], ["mod", UINT[1000], 2, "exactParts", 2])
    r(["got", ZERO, "exactParts", parts], ["floorDiv", UINT[1000], 4, "fixedParts", ZERO, ZERO])
    r(["got", UINT[1:], "exactParts"], ["unsupported.microProduct"])

    # Divide a fixed decimal by an integer without dropping its tail.
    # Work in thousandths, preserving both the whole and fractional
    # limbs through wide division. Only commit an exact quotient.
    for fraction, divisor, finish in (
        (UINT[1:1000], UINT[1:], "fixedPositive"),
        (UINT[1:1000], negative, "negateProduct"),
        (negative, UINT[1:], "negateProduct"),
        (negative, negative, "fixedPositive"),
    ):
        r(
            ["decimalLeftOp", "decimalValue", fraction, SIGNED, divisor, "divide"],
            ["scaleFixed", (3, absolute), (4, absolute), "fixedDividend", (5, absolute), finish],
        )
    # For zero denominators the sign of a nonzero leading digit is
    # enough. Reuse normal division to propagate infinity or NaN.
    r(["decimalLeftOp", "decimalValue", nonzero, SIGNED, ZERO, "divide"], ["divide", ZERO, 3])
    for tag, factor in [("decimalValue", None), ("negativeZero", inverse)]:
        r(["decimalDivisor", tag, ZERO, ZERO, PTR], ["read", 5, "divideSign", tag])
        for frac, pos in [(ZERO, 4), (nonzero, 3)]:
            r(
                ["divideSign", "decimalValue", frac, SIGNED, tag],
                ["divide", ZERO, pos if factor is None else (pos, factor)],
            )
    r(["divide", PTR, PTR], ["read", 2, "decimalDivisor", 3])
    product(
        ["decimalDivisor", "decimalValue", ZERO, nonzero, PTR],
        ["read", 5, "decimalLeftOp", 4, "divide"],
    )
    product(
        ["decimalDivisor", "decimalValue", nonzero, SIGNED, PTR],
        ["read", 5, "bothFixed", 3, 4],
    )
    # When the divisor also has a fractional part, scale both inputs
    # once. Carry the remaining factor of 1000 in the numerator.
    product(
        ["bothFixed", "decimalValue", ZERO, SIGNED, nonzero, SIGNED],
        ["decimalOp", "decimalValue", 5, 6, 4, "divide"],
    )
    for fraction, factor, finish in (
        (UINT[1:1000], UINT, "fixedPositive"),
        (UINT[1:1000], negative, "negateProduct"),
        (negative, UINT, "negateProduct"),
        (negative, negative, "fixedPositive"),
    ):
        r(
            ["decimalOp", "decimalValue", fraction, SIGNED, factor, "divide"],
            [
                "scaleFixed",
                (3, absolute),
                (4, absolute),
                "scaleNumerator",
                ZERO,
                (5, absolute),
                finish,
            ],
        )
        product(
            ["bothFixed", "decimalValue", fraction, SIGNED, factor, SIGNED],
            [
                "scaleFixed",
                (5, absolute),
                (6, absolute),
                "scaleNumerator",
                (3, absolute),
                (4, absolute),
                finish,
            ],
        )
    product(
        ["got", parts, "scaleNumerator", UINT, UINT],
        ["scaleFixed", 4, 5, "shiftNumerator", 2],
    )
    r(["got", parts, "shiftNumerator", parts], ["mul", UINT[1000], 2, "fixedDividend", 4])
    product(
        ["got", parts, "fixedDividend", parts],
        ["mod", 4, 2, "fixedRemainder", 2, 4],
    )
    product(
        ["got", ZERO, "fixedRemainder", parts, parts],
        ["floorDiv", 5, 4, "fixedParts", ZERO, ZERO],
    )
    # Compare a ratio with a decimal whose least-significant group
    # follows the thousandths. Convert the ratio using the same signed
    # division path, then compare the group chains by value.
    product(
        ["fractionOther", "ratio", SIGNED, UINT[1:], SIGNED, PTR, "compare"],
        ["ratioRight", "longFraction", 5, 6, 3, 4],
    )
    for n, finish in ((UINT, "fixedPositive"), (negative, "negateProduct")):
        product(
            ["ratioRight", "longFraction", SIGNED, PTR, n, UINT[1:]],
            ["mul", UINT[1000], (5, absolute), "fixedDividend", 6, finish, "matchTail", 3, 4],
        )
    product(
        ["got", PTR, "matchTail", SIGNED, PTR],
        ["new", "longFraction", 4, 5, "got", "matchOther", 2],
    )
    r(["got", PTR, "matchOther", PTR], ["compare", 2, 4])

    # Carry a nonzero remainder into the next base-1000 group.
    # Only emit exact terminating decimals. Reuse the representation
    # of literals with more than three digits after the decimal point.
    positive = [*UINT[1:], *PTR]
    # When division in thousandths leaves a remainder, test the
    # denominator after removing factors 2 and 5. A remaining factor
    # not cancelled by that remainder requires a rational result.
    recurring = {}
    for denominator, d in enumerate(UINT[1:], 1):
        i = denominator
        for factor in (2, 5):
            while i % factor == 0:
                i //= factor
        if i != 1:
            recurring[d] = UINT[i]
    product(
        ["got", UINT[1:], "fixedRemainder", parts, list(recurring)],
        ["mod", (5, recurring), 2, "repeatRemainder", 2, 4, 5],
    )
    r(["got", ZERO, "repeatRemainder", UINT, parts, UINT], ["digitsFrom", 4, 5, 6])
    r(["got", positive, "fixedRemainder", parts, parts], ["digitsFrom", 2, 4, 5])
    # The input numerator is scaled by 1000. Restore that factor on
    # the denominator, then reduce both by their greatest common divisor.
    # An alignment with a longer decimal cannot recursively re-enter this path.
    r(
        [
            "got",
            UINT[1:],
            "repeatRemainder",
            UINT,
            parts,
            UINT,
            ["fixedPositive", "negateProduct"],
            ["matchTail", "shortSide", "alignRatio"],
        ],
        ["unsupported.fractionPrecision"],
    )
    product(
        ["got", UINT[1:], "repeatRemainder", UINT, parts, UINT],
        ["mul", UINT[1000], 6, "ratioScale", 5],
    )
    product(
        ["got", parts, "ratioScale", parts],
        ["mod", 2, 4, "euclid", 2, 4, 2],
    )
    product(
        ["got", positive, "euclid", parts],
        ["mod", 2, 4, "euclid", 2],
    )
    product(["got", ZERO, "euclid", parts, parts, parts], ["floorDiv", 4, 5, "reduceDen", 4, 6])
    product(["got", UINT, "reduceDen", parts, parts], ["floorDiv", 4, 5, "reduceNum", 2])
    product(["got", UINT[1:], "reduceNum", UINT], ["new", "ratio", 4, 2, "got"])
    for state in ("reduceDen", "reduceNum"):
        r(["got", PTR, state], ["unsupported.fractionPrecision"])
    product(
        ["digitsFrom", positive, parts, parts],
        ["floorDiv", 4, 3, "fixedParts", ZERO, ZERO, "digitRemainder", 2, 4, UINT[5]],
    )
    product(
        ["got", PTR, "digitRemainder", parts, parts, UINT[1:6]],
        ["mul", UINT[1000], 4, "digitDividend", 5, 2, 6],
    )
    product(
        ["got", parts, "digitDividend", parts],
        ["mod", 4, 2, "digitDivisor", 2, 4],
    )
    product(
        ["got", ZERO, "digitDivisor", parts, parts, PTR, UINT[1:6]],
        ["floorDiv", 5, 4, "appendFraction", 6],
    )
    product(
        ["got", positive, "digitDivisor", parts, parts, PTR, UINT[1:6]],
        [
            "floorDiv",
            5,
            4,
            "appendFraction",
            6,
            "digitRemainder",
            2,
            5,
            (7, dict(zip(UINT[1:6], UINT[:5]))),
        ],
    )
    r(["got", UINT[:1000], "appendFraction", PTR], ["new", "longFraction", 2, 4, "got"])
    r(["got", PTR, "digitRemainder", parts, parts, ZERO], ["unsupported.fractionPrecision"])

    # Fractions carry their own sign. When an integer crosses zero
    # borrow a unit to keep both limbs of a decimal pointing the same way.
    for state in ("decimalOp", "decimalLeftOp"):
        r(
            [state, "decimalValue", SIGNED, SIGNED, SIGNED, "add"],
            [(3, value), "add", 4, 5, "normalizeDecimal", "?"],
            after=get_value,
        )
    r(
        ["decimalOp", "decimalValue", SIGNED, SIGNED, SIGNED, "sub"],
        [
            (3, {x: value[y] for x, y in inverse.items()}),
            "add",
            (4, inverse),
            5,
            "normalizeDecimal",
            "?",
        ],
        after=get_value,
    )
    r(
        ["decimalLeftOp", "decimalValue", SIGNED, SIGNED, SIGNED, "sub"],
        [(3, value), "add", 4, (5, inverse), "normalizeDecimal", "?"],
        after=get_value,
    )
    # Integer remainder already has the divisor's sign. When the
    # whole part divides exactly and the fraction points the other
    # way, start from one divisor and borrow a unit to normalize.
    r(
        ["decimalLeftOp", "decimalValue", nonzero, SIGNED, nonzero, "mod"],
        [(3, value), "mod", "?2", 4, "fractionRem", "?", (5, value), 5],
        after=[*get_value, promote("?2"), *get_value],
    )
    for left, right in [(negative, UINT[1:]), (UINT[1:], negative)]:
        r(
            ["got", ZERO, "fractionRem", left, right],
            ["got", "?", "normalizeDecimal", 4, (5, value)],
            after=get_value,
        )
    r(["got", SIGNED, "fractionRem", nonzero, nonzero], ["got", 2, "normalizeDecimal", 4])
    for sign, whole in [(1, UINT[1:]), (-1, negative)]:
        borrow = {VALUES[-sign * i]: VALUES[sign * (1000 - i)] for i in range(1, 1000)}
        adjust = {VALUES[sign * i]: VALUES[sign * (i - 1)] for i in range(1, len(UINT))}
        r(
            ["got", whole, "normalizeDecimal", list(borrow)],
            [
                "new",
                "decimalValue",
                "?",
                (2, adjust),
                (4, {k: value[v] for k, v in borrow.items()}),
                "got",
            ],
            after=get_value,
        )
    r(
        ["got", SIGNED, "normalizeDecimal", SIGNED],
        ["new", "decimalValue", "?", 2, (4, value), "got"],
        after=get_value,
    )
    from runtime import DATA

    # Carry an exact integral float outside the immediate range in a
    # decimal record with a wide whole part. Do not lose its Lua subtype.
    r(["got", PTR, "asFloat"], ["read", 2, "floatResult", 2])
    from integral_float import integral_float

    integral_float(m, register)
    r(["floatResult", DATA, DATA, DATA, PTR], ["got", 5])
    r(["negNumber", "decimalValue", ZERO, PTR], ["read", 4, "negNumber", "asFloat"])
    r(
        ["mathDecimal", "decimalValue", ZERO, PTR, ["math.floor", "math.ceil", "math.tointeger"]],
        ["got", 4],
    )
    r(["numberType", "decimalValue", ZERO, PTR], ["got", "kind.float"])
    r(["fractionPart", "decimalValue", ZERO, PTR], ["fractionText", ZERO])
    r(["printed", "decimalValue", ZERO, PTR, PTR], ["print", 4, "read", 5, "fractionPart"])
    r(["got", SIGNED, "asFloat"], ["new", "decimalValue", ZERO, 2, "got"])
    r(["call", COUNT[1], SIGNED, "math.abs"], ["got", (3, absolute)])
    r(["call", COUNT[1], SIGNED, ["math.ceil", "math.floor", "math.tointeger"]], ["got", 3])
    from runtime import RESULTS

    for n, c in enumerate(RESULTS[2:], 2):
        r(["call", c, *[VAL] * n, ["type", "math.type"]], ["call", COUNT[1], n + 2, n + 3])
    r(["call", COUNT[1], SIGNED, "math.type"], ["got", "kind.integer"])
    r(["call", COUNT[1], PTR, "math.type"], ["read", 3, "numberType"])
    r(["numberType", "decimalValue", SIGNED, SIGNED], ["got", "kind.float"])
    r(["call", COUNT[1], VAL, "math.type"], ["got", "nil"])
    from runtime import STRING

    comparable = [*PTR, *SIGNED, *STRING]
    select, read_selected = register("target", comparable)
    for name, cmp in [("math.min", "le"), ("math.max", "ge")]:
        r(["call", COUNT[0], name], ["raise", "missingValueError"])
        r(["call", COUNT[1], VAL, name], ["got", 3])
        for i in range(2, len(COUNT)):
            r(
                ["call", COUNT[i], *([comparable] * i), name],
                [
                    cmp,
                    3,
                    (3, select),
                    4,
                    "choose",
                    COUNT[i - 1],
                    "?",
                    4,
                    *range(5, 5 + i - 2),
                    name,
                ],
                after=read_selected,
            )
    for truth, j in [("true", 6), ("false", 5)]:
        r(["got", truth, "choose", COUNT, comparable, comparable], ["call", 4, j])

    save, fetch = register("limit", [*SIGNED, *PTR])
    r(
        ["got", [*SIGNED, *PTR], "otherProduct", SIGNED, SIGNED],
        [(2, save), "mul", 4, 5, "compareProduct", "?"],
        after=fetch,
    )
    r(["got", [*SIGNED, *PTR], "compareProduct", [*SIGNED, *PTR]], ["compare", 2, 4])
    # Work with magnitudes. For opposite signs a non-zero remainder
    # requires the next lower quotient. Lua's remainder follows the divisor.
    r(["call", COUNT[2], ZERO, SIGNED, "math.fmod"], ["raise", "zeroDivideError"])
    for numbers, sign in [(UINT, "positive"), (negative, "minus")]:
        r(
            ["call", COUNT[2], SIGNED, numbers, "math.fmod"],
            ["quotient", (3, absolute), (4, absolute), ZERO, "mod", "up", sign],
        )
    for op in ("floorDiv", "mod", "divide"):
        for i, d in enumerate([UINT[1:], negative]):
            for j, n in enumerate([UINT, negative]):
                r(
                    [op, d, n],
                    [
                        "quotient",
                        (2, absolute),
                        (3, absolute),
                        ZERO,
                        op,
                        "down" if i != j else "up",
                        "minus" if i else "positive",
                    ],
                )
        # Raise through ordinary call unwinding. Floating /0 already
        # produced infinity or NaN above and must not enter this handler.
        if op != "divide":
            r([op, ZERO, SIGNED], ["raise", "zeroModError" if op == "mod" else "zeroDivideError"])
    r(["quotient", UINT[1], UINT, ZERO], ["divided", ZERO, UINT[1], 3])
    r(
        ["quotient", UINT, UINT, UINT],
        ["sub", 2, (2, save), 3, "quotientStep", "?", 3, 4],
        after=fetch,
    )
    r(["got", negative, "quotientStep", UINT, UINT, UINT], ["remainder", 4, 5, 6])
    r(["remainder", UINT, UINT, UINT], ["divided", "?", 2, (3, save), 4], after=fetch)
    r(
        ["got", UINT, "quotientStep", UINT, UINT, UINT[:-1]],
        ["quotient", "?", 2, (4, save), (6, inc)],
        after=fetch,
    )
    signs = ["minus", "positive"]
    r(["divided", UINT, UINT, UINT, "floorDiv", "up", signs], ["got", 4])
    r(["divided", ZERO, UINT, UINT, "floorDiv", "down", signs], ["got", (4, inverse)])
    r(
        ["divided", UINT[1:], UINT, UINT[:-1], "floorDiv", "down", signs],
        ["got", (4, {n: inverse[v] for n, v in inc.items()})],
    )
    r(["divided", ZERO, UINT, UINT, "divide", "up", signs], ["got", 4])
    r(["divided", ZERO, UINT, UINT, "divide", "down", signs], ["got", (4, inverse)])
    # Keep an unreduced signed fraction when the result does not fit
    # the fixed decimal scale. Only finish arithmetic we can represent.
    for i in range(2, 1001):
        if 1000 % i == 0:
            fraction = {UINT[j]: UINT[j * (1000 // i)] for j in range(1, i)}
            r(
                ["divided", list(fraction), UINT[i], UINT, "divide", "up", signs],
                ["new", "decimalValue", (2, fraction), 4, "got"],
            )
            r(
                ["divided", list(fraction), UINT[i], UINT, "divide", "down", signs],
                [
                    "new",
                    "decimalValue",
                    (2, {x: inverse[y] for x, y in fraction.items()}),
                    (4, inverse),
                    "got",
                ],
            )
    r(
        ["divided", UINT[1:], UINT, UINT, "divide", ["up", "down"], signs],
        ["mul", "?", "?2", "numerator", 2, 3, (3, save), (4, save), 6],
        after=[*fetch, promote("?2"), *fetch],
    )
    r(["got", UINT, "numerator", UINT], ["add", 2, 4, "saveFraction"])
    r(["got", UINT, "saveFraction", UINT, "up"], ["new", "ratio", 2, 4, "got"])
    r(["got", UINT, "saveFraction", UINT, "down"], ["new", "ratio", (2, inverse), 4, "got"])
    r(["negNumber", "ratio", SIGNED, UINT], ["new", "ratio", (3, inverse), 4, "got"])
    r(["classOf", "ratio", SIGNED, UINT], ["got", "kind.number"])
    r(["numberType", "ratio", SIGNED, UINT], ["got", "kind.float"])
    # Round a signed rational using the positive denominator.
    # ceil(a/b) = -floor(-a/b), including negative nonintegral a/b.
    r(
        ["mathDecimal", "ratio", SIGNED, UINT, "math.floor"],
        ["floorDiv", "?", 3, (4, save)],
        after=fetch,
    )
    r(
        ["mathDecimal", "ratio", SIGNED, UINT, "math.ceil"],
        ["floorDiv", "?", (3, inverse), (4, save), "negateRatio"],
        after=fetch,
    )
    r(["got", SIGNED, "negateRatio"], ["got", (2, inverse)])
    r(["mathDecimal", "ratio", SIGNED, UINT, "math.abs"], ["new", "ratio", (3, absolute), 4, "got"])
    r(
        ["mathDecimal", "ratio", SIGNED, UINT, "math.tointeger"],
        ["mod", "?2", "?", "ratioRemainder", (3, save), 3, (4, save), 4],
        after=[*fetch, promote("?2"), *fetch],
    )
    r(["got", ZERO, "ratioRemainder", SIGNED, UINT], ["floorDiv", "?", 4, (5, save)], after=fetch)
    r(["got", SIGNED, "ratioRemainder", SIGNED, UINT], ["got", "nil"])
    for side in ("decimalOp", "decimalLeftOp"):
        r(
            [side, "ratio", SIGNED, UINT, SIGNED, "add"],
            ["mul", "?", "?2", "addNumerator", 3, 4, (4, save), (5, save)],
            after=[*fetch, promote("?2"), *fetch],
        )
    r(["got", SIGNED, "addNumerator", SIGNED], ["add", 2, 4, "fractionSum"])
    r(["got", SIGNED, "fractionSum", UINT], ["new", "ratio", 2, 4, "got"])
    r(["divided", ZERO, UINT, UINT, "mod", ["up", "down"], signs], ["got", ZERO])
    r(["divided", UINT, UINT, UINT, "mod", "up"], ["remainderSign", 2])
    r(["divided", UINT, UINT, UINT, "mod", "down"], ["sub", 2, 3, "adjustMod"])
    r(["got", UINT, "adjustMod"], ["remainderSign", 2])
    r(["remainderSign", UINT, "minus"], ["got", (2, inverse)])
    r(["remainderSign", UINT, "positive"], ["got", 2])

    # Exponentiation returns a float. Use exact integer intermediates
    # while all significant bits fit. Powers of two require only a shift
    # and are exact all the way up to the signed magnitude limit.
    numbers = [*SIGNED, *PTR]
    r(["power", PTR, PTR], ["read", "?", "powerBase", 2, (3, ptr)], after=get_ptr)
    r(["powerBase", "decimalValue", ZERO, UINT[2], PTR], ["expandBits", 5, "binaryLargeExponent"])
    r(["bits", *[D] * 10, D[8:16], "binaryLargeExponent"], ["got", ZERO, "asFloat"])
    r(["bits", *[D] * 10, D[:8], "binaryLargeExponent"], ["got", "positiveInfinity"])
    r(["power", negative, SIGNED], ["integerPower", (2, inverse), 3, "reciprocal"])
    r(["got", SIGNED, "reciprocal"], ["divide", 2, UINT[1]])
    r(["power", UINT, SIGNED], ["integerPower", 2, 3, "asFloat"])
    r(
        [
            "decimalLeftOp",
            ["wideNumber", "longBits", "ratio", "scientific", "longFraction"],
            DATA,
            DATA,
            ZERO,
            "power",
        ],
        ["new", "decimalValue", ZERO, UINT[1], "got"],
    )
    r(
        ["integerPower", UINT[11:1075], UINT[2], "reciprocal"],
        ["got", (2, inverse), "binaryScale", UINT[1]],
    )
    # Positive integer powers of an exact binary fraction. Cancel
    # powers of two first, then reuse the checked integer exponentiator
    # on the absolute coefficient. Negation follows the final scaling.
    binary_den = {UINT[1 << e]: VALUES[-e] for e in range(11)}
    eighths = {VALUES[x * 125]: VALUES[x] for x in range(-7, 8) if x}
    r(
        ["decimalLeftOp", "decimalValue", list(eighths), ZERO, UINT[1:63], "power"],
        ["fractionPower", (3, eighths), VALUES[-3], 5],
    )
    r(
        ["decimalLeftOp", "ratio", SIGNED, list(binary_den), UINT[1:63], "power"],
        ["fractionPower", 3, (4, binary_den), 5],
    )
    even = {g: VALUES[x // 2] for x, g in VALUES.items() if not x % 2}
    r(["fractionPower", list(even), negatives, UINT], ["fractionPower", (2, even), (3, closer), 4])
    for step in range(11):
        powers = {UINT[e]: VALUES[-step * e] for e in range(1, 63)}
        for e, sgn in [(UINT[1:63:2], ["negateProduct"]), (UINT[2:63:2], [])]:
            r(
                ["fractionPower", negatives, VALUES[-step], e],
                ["fractionPower", (2, inverse), 3, 4, *sgn],
            )
        r(
            ["fractionPower", UINT, VALUES[-step], UINT[1:63]],
            ["integerPower", "?", 2, "powerScale", (4, powers), (4, transfer)],
            after=collect,
        )
    r(
        ["got", base, "powerScale", SIGNED],
        ["got", "?", "binaryScale", 2, (4, sign_bus)],
        after=get_sign,
    )
    r(["integerPower", UINT[1075:], UINT[2], "reciprocal"], ["got", ZERO, "asFloat"])
    r(["integerPower", ZERO, SIGNED], ["got", UINT[1]])
    for e in range(1, 11):
        exponents = UINT[1 : 62 // e + 1]
        r(
            ["integerPower", exponents, UINT[1 << e]],
            ["shl", (2, {x: UINT[k * e] for k, x in enumerate(exponents, 1)}), UINT[1]],
        )
    for exponent in range(1, 63):
        exact = []
        for n, g in VALUES.items():
            power = abs(n) ** exponent
            if power < (1 << 63) and power % (1 << max(power.bit_length() - 53, 0)) == 0:
                exact.append(g)
        r(["integerPower", UINT[exponent], exact], ["powerStep", UINT[1], 2, 3])
    r(["powerStep", numbers, ZERO, SIGNED], ["got", 2])
    r(
        ["powerStep", numbers, UINT[1:], SIGNED],
        ["mul", "?", 2, "againPower", (3, dec), 4, (4, save)],
        after=fetch,
    )
    r(["got", numbers, "againPower"], ["powerStep", 2])
