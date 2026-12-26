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


def numbers(m, take, register):
    r = m.rule
    low = bank("digit", BASE)
    high = {i: f"high{i + LIMIT // BASE}" for i in range(-LIMIT // BASE, LIMIT // BASE)}
    highs = list(high.values())
    units = {g: low[i % BASE] for i, g in VALUES.items()}
    blocks = {g: high[i // BASE] for i, g in VALUES.items()}
    inverse = {g: VALUES[-i] for i, g in VALUES.items()}
    r(["atom", "sub"], ["expr", "neg"], [take])
    r(["post", TOKENS, SIGNED, "neg"], ["got", (3, inverse)])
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
