"""Fixed-point elementary functions and binary range reduction."""

import math

from arithmetic import VALUES, ZERO
from lex import INTEGERS as U
from lex import SIGNED
from machine import rename
from runtime import COUNT, PTR, RESULTS, SPECIAL, VAL
from words32 import D


def fixed(x):
    """Use the same signed thousandths and integral part as Lua literals."""
    scaled = round(1000 * x)
    integer = math.trunc(scaled / 1000)
    return [VALUES[scaled - integer * 1000], VALUES[integer]]


def elementary(m, register):
    base_bus, get_base = register("target", U)
    r = m.rule
    pos, neg, nan = SPECIAL
    minus = SIGNED[: -len(U)]
    # The arguments are already evaluated. Only the first value
    # is inspected by a unary math function, even for open lists.
    unary = [
        "math.sin",
        "math.cos",
        "math.sqrt",
        "math.exp",
        "math.abs",
        "math.ceil",
        "math.floor",
        "math.type",
        "math.tointeger",
        "math.modf",
    ]
    for i, c in enumerate(RESULTS[2:], 2):
        r(["call", c, *([VAL] * i), unary], ["call", COUNT[1], i + 2, i + 3])
    # These are unary substitutions over the immediate integer alphabet.
    # Their run-time input is a value, including calculated arguments,
    # never the spelling of a literal or the name of the caller.
    for name, fn, domain in [
        ("math.sin", math.sin, SIGNED),
        ("math.cos", math.cos, SIGNED),
        ("math.log", math.log, U[1:]),
        ("math.exp", math.exp, [VALUES[n] for n in range(-7, 8)]),
        ("math.sqrt", math.sqrt, U),
    ]:
        allowed = set(domain)
        op = {g: fixed(fn(n)) for n, g in VALUES.items() if g in allowed}
        r(["call", COUNT[1], domain, name], ["new", "decimalValue", (3, op), "got"])
        r(["call", COUNT[1], PTR, name], ["read", 3, "mathDecimal", name])
        r(["mathDecimal", "decimalValue", ZERO, SIGNED, name], ["call", COUNT[1], 4, name])
    r(["call", COUNT[1], ZERO, "math.log"], ["got", neg])
    r(["call", COUNT[1], minus, ["math.sqrt", "math.log"]], ["got", nan])
    r(["call", COUNT[1], SPECIAL, ["math.sin", "math.cos"]], ["got", nan])
    r(["call", COUNT[1], pos, ["math.sqrt", "math.log", "math.exp"]], ["got", pos])
    r(["call", COUNT[1], [nan, neg], ["math.sqrt", "math.log"]], ["got", nan])
    for base in range(2, 37):
        op = {g: fixed(math.log(n, base)) for n, g in enumerate(U) if n}
        r(["call", COUNT[2], U[base], U[1:], "math.log"], ["new", "decimalValue", (4, op), "got"])
    r(["call", COUNT[2], U[2:], ZERO, "math.log"], ["got", neg])
    r(["call", COUNT[2], U[2:], minus, "math.log"], ["got", nan])
    r(
        ["call", COUNT[2], U[2:], PTR, "math.log"],
        ["read", (3, base_bus), 4, "mathDecimal", "?", "math.log"],
        after=get_base,
    )
    r(
        ["mathDecimal", "decimalValue", ZERO, SIGNED, U[2:], "math.log"],
        ["call", COUNT[2], "?", 4, (5, base_bus), "math.log"],
        after=get_base,
    )
    # A wide integer is stored in two words. Find its highest nonzero
    # sextet and normalize the leading 13 bits, retaining the exponent.
    r(
        [
            "mathDecimal",
            ["longBits", "wideNumber"],
            [*PTR, *SIGNED],
            [*PTR, *SIGNED],
            U[2],
            "math.log",
        ],
        ["wordKind", 2, 3, 4, "logBits"],
    )
    r(["bits", *[D] * 10, D[8:16], "logBits"], ["got", nan])
    for i in range(1, 11):
        r(
            ["bits", *[D] * i, D[1:], *[ZERO] * (10 - i), "logBits"],
            ["logShift", i if i > 1 else ZERO, i + 1, i + 2, U[i * 6]],
        )
    # Each right shift moves one more bit into the fractional part.
    inc = rename(U[:64], U[1:65])
    half = [{v: D[carry * 32 + j // 2] for j, v in enumerate(D)} for carry in range(2)]
    for b in range(2):
        for c in range(2):
            r(
                ["logShift", D, D[b::2], D[2 + c :: 2], U[:64]],
                ["logShift", (2, half[b]), (3, half[c]), (4, half[0]), (5, inc)],
            )
    for hi, digit in enumerate(D):
        fraction = {
            v: U[round(1000 * math.log2(1 + (64 * hi + j) / 4096))] for j, v in enumerate(D)
        }
        r(["logShift", D, digit, U[1], U], ["logValue", (2, fraction), 5])
    r(["logValue", U[1000], U[:64]], ["new", "decimalValue", ZERO, (3, inc), "got"])
    r(["logValue", U[:1000], U], ["new", "decimalValue", 2, 3, "got"])
