"""Non-finite values of Lua floating division. Integer division by zero
still goes through the error path. NaN is unordered, even with itself."""

from lex import INTEGERS as U
from lex import SIGNED, TOKENS
from runtime import COUNT, DATA, PTR, SPECIAL


def nonfinite(m, register):
    address, fetch = register("target", PTR)
    r = m.rule
    pos, neg, nan = SPECIAL
    plus, minus = U[1:], SIGNED[: -len(U)]
    finite = [
        "decimalValue",
        "scientific",
        "longFraction",
        "ratio",
        "dyadic",
        "floatPower",
        "wideNumber",
        "longBits",
    ]
    zero = U[0]
    # Preserve the sign through the denominator read. Other consumers
    # of this slot can treat negative zero like ordinary floating zero.
    for sign, value in [(plus, neg), (minus, pos), (zero, nan)]:
        r(["decimalOp", "negativeZero", zero, zero, sign, "divide"], ["got", value])
    r(["decimalOp", "negativeZero", zero, zero], ["decimalOp", "decimalValue", zero, zero])
    for divisor, positive, negative in [
        (pos, "decimalValue", "negativeZero"),
        (neg, "negativeZero", "decimalValue"),
    ]:
        r(["divide", divisor, U], ["new", positive, zero, zero, "got"])
        r(["divide", divisor, minus], ["new", negative, zero, zero, "got"])
    r(["divide", minus, zero], ["new", "negativeZero", zero, zero, "got"])
    # Integer // and % trap on zero. A floating operand instead
    # follows floating division or produces an unordered remainder.
    r(["decimalLeftOp", "decimalValue", SIGNED, SIGNED, zero, "mod"], ["got", nan])
    r(["decimalOp", "decimalValue", zero, zero, SIGNED, "mod"], ["got", nan])
    r(["decimalLeftOp", "decimalValue", zero, SIGNED, zero, "floorDiv"], ["divide", zero, 4])
    r(["decimalOp", "decimalValue", zero, zero, SIGNED, "floorDiv"], ["divide", zero, 5])
    r(["got", SPECIAL, "asFloat"], ["got", 2])
    r(["mod", PTR, [pos, neg]], ["read", 2, "modFloat", "infiniteDividend"])
    r(["modFloat", finite, DATA, DATA, "infiniteDividend"], ["got", nan])
    r(["mod", [pos, neg], PTR], ["read", "?", "modFloat", 2, 3, (3, address)], after=fetch)
    for sign, inf, other in [(plus, pos, neg), (minus, neg, pos)]:
        r(["modFloat", "scientific", SIGNED, sign, inf, PTR], ["got", 6])
        r(["modFloat", "scientific", SIGNED, sign, other, PTR], ["got", other])
    r(["divide", zero, zero], ["got", nan])
    r(["divide", zero, plus], ["got", pos])
    r(["divide", zero, minus], ["got", neg])
    r(
        ["post", [t for t in TOKENS if t != "power"], SPECIAL, "neg"],
        ["got", (3, {neg: pos, pos: neg, nan: nan})],
    )
    r(
        ["negNumber", "scientific", SIGNED, SIGNED],
        ["new", "scientific", 3, (4, dict(zip(SIGNED, reversed(SIGNED)))), "got"],
    )
    r(["call", COUNT[1], SPECIAL, "type"], ["got", "kind.number"])
    r(["call", COUNT[1], SPECIAL, "math.type"], ["got", "kind.float"])
    r(["call", COUNT[1], SPECIAL, "math.tointeger"], ["got", "nil"])
    r(["call", COUNT[1], SPECIAL, ["math.ceil", "math.floor"]], ["got", 3])
    r(["call", COUNT[1], [pos, neg], "math.abs"], ["got", pos])
    r(["call", COUNT[1], SPECIAL, "tostring"], ["new", "string", 3, "nil", "got"])
    for value in (pos, neg):
        r(["compare", value, value], ["sameValue"])
    numeric = [*SPECIAL, *SIGNED]
    for op in ("lt", "gt", "le", "ge"):
        r(
            [op, SPECIAL, PTR],
            ["read", "?", "orderSpecial", 2, (3, address), op, "rhs"],
            after=fetch,
        )
        r([op, PTR, SPECIAL], ["read", 2, "orderSpecial", 3, op, "lhs"])
        r(["orderSpecial", finite, DATA, DATA, SPECIAL, op, "rhs"], [op, 5, zero])
        r(["orderSpecial", finite, DATA, DATA, SPECIAL, op, "lhs"], [op, zero, 5])
        r([op, nan, numeric], ["got", "false"])
        r([op, numeric, nan], ["got", "false"])
        for x in [pos, neg]:
            r([op, x, x], ["got", "true" if op in ("le", "ge") else "false"])
        smaller = op in ("lt", "le")
        for x in [pos, neg]:
            r([op, x, numeric], ["got", "true" if (x == pos) == smaller else "false"])
            r([op, numeric, x], ["got", "false" if (x == pos) == smaller else "true"])
    for op in ("add", "sub", "mul", "divide", "mod"):
        r([op, nan, numeric], ["got", nan])
        r([op, numeric, nan], ["got", nan])
    for x, opposite in [(pos, neg), (neg, pos)]:
        r(["add", x, opposite], ["got", nan])
        r(["sub", x, x], ["got", nan])
    for x, opposite in [(pos, neg), (neg, pos)]:
        r(["add", x, numeric], ["got", x])
        r(["add", numeric, x], ["got", x])
        r(["sub", x, numeric], ["got", opposite])
        r(["sub", numeric, x], ["got", x])
        r(["mod", numeric, x], ["got", nan])
        r(["mod", x, zero], ["got", zero])
        for group, value in [(plus, pos), (minus, neg)]:
            r(["mod", x, group], ["got", 3 if x == value else x])
        for group, value in [(plus, x), (minus, opposite), (zero, nan)]:
            r(["mul", x, group], ["got", value])
            r(["mul", group, x], ["got", value])
    r(["divide", [pos, neg], [pos, neg]], ["got", nan])
    # modf returns an integer part and a floating fractional part.
    r(["call", COUNT[1], nan, "math.modf"], ["received", COUNT[2], nan, nan])
    r(
        ["call", COUNT[1], [pos, neg, *SIGNED], "math.modf"],
        ["new", "decimalValue", zero, zero, "modfPart", 3],
    )
    r(["call", COUNT[1], PTR, "math.modf"], ["read", 3, "modfValue", 3])
    r(
        ["modfValue", "scientific", U[19:], SIGNED, PTR],
        ["new", "decimalValue", zero, zero, "modfPart", 5],
    )
    r(
        ["modfValue", "decimalValue", SIGNED, SIGNED, PTR],
        ["new", "decimalValue", 3, zero, "modfPart", 4],
    )
    r(
        ["modfValue", ["longBits", "wideNumber"], DATA, DATA, PTR],
        ["new", "decimalValue", zero, zero, "modfPart", 5],
    )
    r(["modfPart", PTR, [*PTR, *SIGNED, pos, neg]], ["received", COUNT[2], 2, 3])
