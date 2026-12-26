"""Equality for primitive values, immutable string trees and identities."""

from lex import BUILTINS, BYTES, CONSTANTS, SIGNED
from runtime import DATA, FIELDS, NAMES, PTR, STRING, VAL


def equality(m, register, text, read_text):
    r = m.rule
    # Operands are in reverse order after reduction. Keep the operator
    # until both values have been compared, including the final byte.
    for op in ["equal", "unequal"]:
        r([op, VAL, VAL], ["compare", 2, 3, op])
        for outcome in ("sameValue", "different"):
            value = "true" if (op == "equal") == (outcome == "sameValue") else "false"
            trace = "compare." + op + "." + value
            m.hide(trace)
            r([outcome, op], [trace, "got", value])

    for op in ("lt", "le", "ge", "gt"):
        r([op, [*PTR, *STRING], [*PTR, *STRING]], ["strings", 2, 3, op])
        for outcome, order in [("sameValue", 0), ("beforeText", -1), ("afterText", 1)]:
            holds = {"lt": order < 0, "le": order <= 0, "gt": order > 0, "ge": order >= 0}
            r([outcome, op], ["got", "true" if holds[op] else "false"])
    r(["beforeText"], ["different"])
    r(["afterText"], ["different"])
    for v in [*SIGNED, *CONSTANTS, *BUILTINS, *PTR]:
        r(["compare", v, v], ["sameValue"])
    # Distinct table/closure addresses differ. A string may be a literal,
    # a shared concatenation tree or the result of tostring. Only these
    # heap tags may enter comparison with another string.
    ropes = ["pair", "string"]
    r(["compare", PTR, [*PTR, *STRING]], ["read", 2, "classify", 2, 3])
    r(["classify", ropes, DATA, DATA, PTR], ["stringLeft", 5])
    r(["classify", DATA, DATA, DATA, PTR, VAL], ["different"])
    r(["compare", STRING], ["stringLeft", 2])
    r(["compare", [*VAL, *NAMES, *FIELDS], [*VAL, *NAMES, *FIELDS]], ["different"])
    r(["stringLeft", VAL, PTR], ["other", 2, 3])
    r(["stringLeft", VAL, STRING], ["strings", 2, 3])
    r(["stringLeft", VAL, [*VAL, *NAMES, *FIELDS]], ["different"])
    other, get_other = register("otherPtr", PTR)
    r(["other", VAL, PTR], ["read", "?", "otherType", 2, 3, (3, other)], after=get_other)
    r(["otherType", ropes, DATA, DATA, VAL, PTR], ["strings", 5, 6])
    r(["otherType", DATA, DATA, DATA, VAL, PTR], ["different"])

    left, read_left = register("left", [*BYTES, "close"])
    r(
        ["strings", VAL, VAL],
        ["print", 2, text["close"], "moveText", "print", 3, text["close"], "matchText"],
    )
    r(["moveText"], ["moveByte", "?"], after=read_text)
    r(["moveByte", BYTES], [(2, left), "moveText"])
    r(["moveByte", "close"], [left["close"]])
    r(["matchText"], ["nextByte", "?"], after=read_left)
    r(["nextByte", [*BYTES, "close"]], ["matchByte", "?", 2], after=read_text)
    for c in BYTES:
        r(["matchByte", c, c], ["matchText"])
    r(["matchByte", "close", "close"], ["sameValue"])
    # Always consume both terminators on mismatch, even for empty strings.
    for i, c in enumerate(BYTES):
        r(
            ["matchByte", c, BYTES],
            [
                "drainLeft",
                "drainRight",
                (3, {g: "beforeText" if i < j else "afterText" for j, g in enumerate(BYTES)}),
            ],
        )
    r(["matchByte", BYTES, "close"], ["drainRight", "afterText"])
    r(["matchByte", "close", BYTES], ["drainLeft", "beforeText"])
    for side, read in [("Left", read_left), ("Right", read_text)]:
        r(["drain" + side], ["discard" + side, "?"], after=read)
        r(["discard" + side, BYTES], ["drain" + side])
        r(["discard" + side, "close"], [])
