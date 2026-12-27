"""Short circuit operators skip only their own RHS, respecting precedence."""

from lex import BUILTINS, CONSTANTS, FUN, METHODS, SIGNED, TOKENS
from runtime import FALSY, MEMBER_NAMES, NAMES, OP, STRING, TRUTHY, VAL


def logic(m, look, take, skip, remove):
    r = m.rule
    # Even on the evaluated arm, a logical operator adjusts its RHS
    # to one value. Shield outer assignment, return and argument lists.
    r(["post", TOKENS, VAL, "logicalValue"], ["post", 2, 3])
    # Lower precedence operators have already reduced the LHS.
    for op, jump, evaluate in [("and", FALSY, TRUTHY), ("or", TRUTHY, FALSY)]:
        r(["post", op, evaluate], ["expr", "logicalValue"], [take])
        look(["post", op, jump], ["skipAtom", op, 3], [take])
    look(["skipAtom", ["not", "sub", "length", "bitXor"]], ["skipAtom"], [take])
    look(
        [
            "skipAtom",
            ["chunkValue", "chunkString", *STRING, *CONSTANTS, *SIGNED, *NAMES, *BUILTINS],
        ],
        ["skipMore"],
        [take],
    )
    for f, jump in zip(FUN, skip):
        look(["skipAtom", f], ["skipMore"], [remove, jump])
    look(["skipMore", "decimalPart"], ["skipAtom"], [take])
    # Both a fused string method and a colon followed by a member name
    # continue the skipped prefix. A bare string is also an argument list.
    look(["skipMore", [*METHODS, *STRING, "chunkString"]], ["skipMore"], [take])
    look(["skipMore", ["dot", "colon"]], ["skipName"], [take])
    look(["skipName", MEMBER_NAMES], ["skipMore"], [take])
    for left, right in [("lp", "rp"), ("lb", "rb"), ("ls", "rs")]:
        for state in ["skipAtom", "skipMore", "skipInside"]:
            look([state, left], ["skipInside", "until." + right], [take])
        look(["skipInside", right, "until." + right, ["and", "or"]], ["skipMore", 4], [take])
        look(["skipInside", right, "until." + right], ["skipInside"], [take])
    look(["skipInside", [t for t in TOKENS if t != "eof"]], ["skipInside"], [take])
    look(["skipMore", "and", "or"], ["skipAtom", "or"], [take])
    look(["skipMore", [t for t in OP if t not in ("and", "or")]], ["skipAtom"], [take])
    r(["skipMore", TOKENS, ["and", "or"], VAL], ["post", 2, 4])
