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


def numbers(m, take, register, look):
    r = m.rule
    low = bank("digit", BASE)
    high = {i: f"high{i + LIMIT // BASE}" for i in range(-LIMIT // BASE, LIMIT // BASE)}
    highs = list(high.values())
    units = {g: low[i % BASE] for i, g in VALUES.items()}
    blocks = {g: high[i // BASE] for i, g in VALUES.items()}
    inverse = {g: VALUES[-i] for i, g in VALUES.items()}
    from runtime import PTR

    look(["post", "decimalPart", UINT], ["decimalLiteral", 3], [take])
    r(["decimalLiteral", UINT[:1000], UINT], ["new", "decimalValue", 2, 3, "got"], [take])
    r(
        ["post", [t for t in TOKENS if t not in ("power", "lp", "ls", "dot")], PTR, "neg"],
        ["read", 3, "negNumber"],
    )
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
        ["post", [t for t in TOKENS if t != "power"], SIGNED, "complement"],
        ["got", (3, {g: VALUES.get(~i, "overflow") for i, g in VALUES.items()})],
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
                ["packInt", 3, (4, {g: high.get(fn(i, j), "overflow") for j, g in high.items()})],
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
                mapping = {g: high.get(j + sign * i + amount, "overflow") for j, g in high.items()}
                r(
                    [op + "Adjust", h, digits, highs],
                    ["packInt", (3, rename(digits, low)), (4, mapping)],
                )
    for i, d in enumerate(low):
        r(
            ["packInt", d, highs],
            ["got", (3, {h: VALUES.get(j * BASE + i, "overflow") for j, h in high.items()})],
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
    # Preserve the numeric subtype through mixed sums with an integral float.
    for op in ("add", "sub"):
        r([op, PTR, SIGNED], ["read", 2, "decimalOp", 3, op])
        r(["decimalOp", "decimalValue", ZERO, SIGNED, SIGNED, op], [op, 4, 5, "asFloat"])
    r(["got", SIGNED, "asFloat"], ["new", "decimalValue", ZERO, 2, "got"])
    r(["call", COUNT[1], SIGNED, "math.abs"], ["got", (3, absolute)])
    r(["call", COUNT[1], SIGNED, ["math.ceil", "math.floor", "math.tointeger"]], ["got", 3])
    r(["call", COUNT[1], SIGNED, "math.type"], ["got", "kind.integer"])
    r(["call", COUNT[1], PTR, "math.type"], ["read", 3, "numberType"])
    r(["numberType", "decimalValue", SIGNED, SIGNED], ["got", "kind.float"])
    r(["call", COUNT[1], VAL, "math.type"], ["got", "nil"])
    save, fetch = register("limit", SIGNED)
    for name, cmp in [("math.min", "le"), ("math.max", "ge")]:
        r(["call", COUNT[1], SIGNED, name], ["got", 3])
        for i in range(2, len(COUNT)):
            r(
                ["call", COUNT[i], *([SIGNED] * i), name],
                [cmp, 3, (3, save), 4, "choose", COUNT[i - 1], "?", 4, *range(5, 5 + i - 2), name],
                after=fetch,
            )
    for truth, j in [("true", 6), ("false", 5)]:
        r(["got", truth, "choose", COUNT, SIGNED, SIGNED], ["call", 4, j])

    # Work with magnitudes. For opposite signs a non-zero remainder
    # requires the next lower quotient. Lua's remainder follows the divisor.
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
        r([op, ZERO, SIGNED], ["runtime.error.zero"])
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
    r(["divided", ZERO, UINT, UINT, "mod", ["up", "down"], signs], ["got", ZERO])
    r(["divided", UINT, UINT, UINT, "mod", "up"], ["remainderSign", 2])
    r(["divided", UINT, UINT, UINT, "mod", "down"], ["sub", 2, 3, "adjustMod"])
    r(["got", UINT, "adjustMod"], ["remainderSign", 2])
    r(["remainderSign", UINT, "minus"], ["got", (2, inverse)])
    r(["remainderSign", UINT, "positive"], ["got", 2])

    r(["power", ZERO, SIGNED], ["got", UINT[1]])
    r(["power", UINT[1:], SIGNED], ["powerStep", UINT[1], 2, 3])
    r(["powerStep", SIGNED, ZERO, SIGNED], ["got", 2])
    r(
        ["powerStep", SIGNED, UINT[1:], SIGNED],
        ["mul", "?", 2, "againPower", (3, dec), 4, (4, save)],
        after=fetch,
    )
    r(["got", SIGNED, "againPower"], ["powerStep", 2])
