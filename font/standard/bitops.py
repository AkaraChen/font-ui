"""64-bit bitwise operators over eleven sextets. The top limb has four bits.

Store a value as two independently compacted words. For operations, expand
to little-endian digits including sign extension and truncate at 64 bits.
"""

from arithmetic import VALUES
from lex import INTEGERS as U
from lex import SIGNED, TOKENS
from machine import rename
from runtime import DATA, PTR, SPECIAL
from words32 import D, Z


def bitops(m, register, promote):
    r = m.rule
    numbers = [*PTR, *SIGNED]
    ptr, get = register("target", numbers)
    # The sign-extended small values have already been compacted.
    r(["packLong", *[D] * 6, *[Z] * 5], ["packWord", *range(2, 8)])
    r(["packLong", *[D] * 11], ["packWord", *range(2, 8), "lowPending", *range(8, 13)])
    r(
        ["got", numbers, "lowPending", *[D] * 5],
        [(2, ptr), "packWord", *range(4, 9), Z, "highPending", "?"],
        after=get,
    )
    r(["got", numbers, "highPending", numbers], ["new", "longBits", 2, 4, "got"])
    r(["numberType", "longBits", numbers, numbers], ["got", "kind.integer"])
    r(["classOf", "longBits", numbers, numbers], ["got", "kind.number"])
    r(
        ["classify", "longBits", numbers, numbers, PTR, PTR],
        ["read", "?", "compareBits", 3, 4, (6, ptr)],
        after=get,
    )
    r(
        ["compareBits", "longBits", numbers, numbers, numbers, numbers],
        ["compare", 3, "?", "compareLow", 4, (5, ptr), 6],
        after=get,
    )
    r(["sameValue", "compareLow", numbers, numbers], ["compare", 3, 4])
    r(["different", "compareLow", numbers, numbers], ["different"])
    r(["compareBits", "decimalValue", Z, PTR], ["read", 4, "compareBits"])
    r(["compareBits", DATA, DATA, DATA, numbers, numbers], ["different"])
    r(["expandBits", PTR], ["read", 2, "wordKind"])
    r(
        ["wordKind", "decimalValue", Z, numbers, ["invertBits", "rhsBits", "lhsBits", "shiftBits"]],
        ["expandBits", 4, 5],
    )
    r(["wordKind", "longBits", numbers, numbers], ["expandHalf", 3, "upperRead", 4])
    r(["wordKind", "wideNumber", PTR, PTR], ["unpackWord", 3, 4, "lowerRead", *[Z] * 5])
    r(["expandHalf", PTR], ["read", 2, "halfKind"])
    r(["halfKind", "wideNumber", PTR, PTR], ["unpackWord", 3, 4])
    r(
        ["expandHalf", U],
        ["digits", (2, {v: [D[i % 64], D[i // 64], Z, Z, Z, Z] for i, v in enumerate(U)})],
    )
    r(
        ["digits", *[D] * 5, Z, "upperRead", numbers],
        ["expandHalf", "?", "lowerRead", *range(2, 7), (9, ptr)],
        after=get,
    )
    r(["digits", *[D] * 6, "lowerRead", *[D] * 5], ["bits", *range(2, 8), *range(9, 14)])
    r(
        ["expandBits", SIGNED],
        [
            "bits",
            (
                2,
                {
                    v: [D[(n >> (6 * i)) & (15 if i == 10 else 63)] for i in range(11)]
                    for n, v in VALUES.items()
                },
            ),
        ],
    )
    r(
        [
            "post",
            [t for t in TOKENS if t not in ("power", "widePart", "lp", "ls", "dot", "colon")],
            PTR,
            "complement",
        ],
        ["expandBits", 3, "invertBits"],
    )
    r(["wordKind", "decimalValue", SIGNED, numbers, "invertBits"], ["raise", "integerFormat"])
    inv = rename(D, D[::-1])
    r(
        ["bits", *[D] * 10, D[:16], "invertBits"],
        ["packLong", *((i, inv) for i in range(2, 12)), (12, rename(D[:16], D[:16][::-1]))],
    )
    # Propagate the carry of two's-complement negation through the
    # trailing zero sextets, then invert all more significant bits.
    r(
        ["negNumber", "wideNumber", PTR, PTR],
        ["unpackWord", 3, 4, "lowerRead", *[Z] * 5, "negativeBits"],
    )
    r(
        ["negNumber", "longBits", numbers, numbers],
        ["expandHalf", 3, "upperRead", 4, "negativeBits"],
    )
    for i in range(11):
        first = D[1:16] if i == 10 else D[1:]
        invert = [(j, inv) for j in range(3 + i, 12)]
        if i < 10:
            invert.append((12, rename(D, D[::-1]) | dict(zip(D[:16], D[:16][::-1]))))
        r(
            ["bits", *[Z] * i, first, *[D] * (10 - i), "negativeBits"],
            ["packLong", *[Z] * i, (2 + i, rename(first, first[::-1])), *invert],
        )
    # Stream each pair through the same low-bit ALU as ordinary integers.
    ops = ["bitAnd", "bitOr", "bitXor"]
    rhs, operand = register("bitOperand", D)
    output, result = register("bitResult", D)
    from longarith import long_arithmetic
    from widealu import wide_alu

    long_arithmetic(m, register, promote, rhs, operand, output, result)
    wide_alu(m, ptr, get, rhs, operand, output, result)
    # The second word is staged off stack. Drop it on a conversion
    # error in the first word before pcall can resume the caller.
    marks = list(rhs.values())
    drop = m.a.change({x: [] for x in marks})
    clear = m.projection([(["H", *[marks] * 11], [(i, drop) for i in range(11, 0, -1)])])
    # A pointer can hold an out-of-range float, and infinities and
    # NaN are immediate values. Reject both before combining any bits.
    # An error in the left operand must drop the staged right operand.
    shifts = ["shr", "shl"]
    for op in [*ops, *shifts]:
        r([op, SPECIAL, [*numbers, *SPECIAL]], ["raise", "integerFormat"])
        r([op, numbers, SPECIAL], ["raise", "integerFormat"])
    for kind, error in [
        ("decimalValue", "integerFormat"),
        ("floatPower", "integerFormat"),
        ("table", "tableBitwise"),
    ]:
        r(["wordKind", kind, DATA, DATA, "lhsBits", ops], ["raise", error], before=[clear])
        r(["wordKind", kind, DATA, DATA, "rhsBits", numbers, ops], ["raise", error])
        if kind != "decimalValue":
            r(["wordKind", kind, DATA, DATA, "invertBits"], ["raise", error])
            r(["wordKind", kind, DATA, DATA, "shiftBits", U, shifts], ["raise", error])
            r(["wideShift", kind, DATA, DATA, shifts, numbers], ["raise", error])
    for op in ops:
        for a, b in [(PTR, numbers), (SIGNED, PTR)]:
            r([op, a, b], ["expandBits", 2, "rhsBits", 3, op])
        r(
            ["bits", *[D] * 11, "rhsBits", numbers, op],
            ["expandBits", "?", *((i, rhs) for i in range(2, 13)), (14, ptr), "lhsBits", op],
            after=get,
        )
        r(["bits", *[D] * 11, "lhsBits", op], ["combineBits", op, *range(2, 13), "bitsEnd"])
        r(["combineBits", op, D], [op, "?", 3, "combinedBit", op], after=operand)
        r(["got", D, "combinedBit", op], [(2, output), "combineBits", op])
    r(["combineBits", ops, "bitsEnd"], ["collectBits", *["?"] * 11], after=result * 11)
    r(["collectBits", *[D] * 11], ["packLong", *range(2, 13)])
    # Move one bit at a time, carrying from the adjacent unmodified digit.
    # Right shifts are logical and fill with zero, even for negative values.
    negative = SIGNED[: -len(U)]
    dec = rename(U[1:], U[:-1])
    # All integers which require a wide record have magnitude >= 64.
    # A shift by that magnitude always empties a 64-bit word.
    r(
        ["wideShift", "decimalValue", [x for x in SIGNED if x != Z], numbers, shifts, numbers],
        ["raise", "integerFormat"],
    )
    r(
        ["wordKind", "decimalValue", SIGNED, numbers, "shiftBits", U, shifts],
        ["raise", "integerFormat"],
    )

    r(["bits", *[D] * 11, "shiftBits", U[64], shifts], ["got", Z])
    for op, inverse in [("shr", "shl"), ("shl", "shr")]:
        r(
            ["wideShift", ["wideNumber", "longBits"], DATA, DATA, op, numbers],
            ["expandBits", 6, "shiftBits", U[64], op],
        )
        r([op, PTR, numbers], ["read", 2, "wideShift", op, 3])
        r(["wideShift", "decimalValue", Z, numbers, op, numbers], [op, 4, 6])
        r([op, negative, PTR], [inverse, (2, {VALUES[-i]: U[i] for i in range(1, len(U))}), 3])
        r([op, U[64:], PTR], ["expandBits", 3, "shiftBits", U[64], op])
        r([op, Z, PTR], ["expandBits", 3, "shiftBits", Z, op])
        r([op, U[1:64], numbers], ["expandBits", "?", "shiftBits", 2, (3, ptr), op], after=get)
        r(["bits", *[D] * 11, "shiftBits", Z, op], ["packLong", *range(2, 13)])
        r(
            ["bits", *[D] * 11, "shiftBits", U[1:64], op],
            [op + "0", *range(2, 13), "shiftBits", (14, dec), op],
        )
        for i in range(11):
            n = i if op == "shr" else 10 - i
            neighbor = n + 1 if op == "shr" else n - 1
            for carry in range(2 if i < 10 else 1):
                inputs = [D] * 11
                if i < 10:
                    inputs[neighbor] = (
                        D[carry::2] if op == "shr" else D[carry * 32 : carry * 32 + 32]
                    )
                mask = 15 if n == 10 else 63
                shift = {
                    g: D[((k // 2 + carry * 32) if op == "shr" else (k * 2 + carry)) & mask]
                    for k, g in enumerate(D)
                }
                r(
                    [op + str(i), *inputs],
                    [
                        "bits" if i == 10 else op + str(i + 1),
                        *range(2, n + 2),
                        (n + 2, shift),
                        *range(n + 3, 13),
                    ],
                )
