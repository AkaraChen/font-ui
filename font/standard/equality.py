"""Equality for primitive values, immutable string trees and identities."""

from lex import BUILTINS, BYTES, CONSTANTS, SIGNED
from runtime import DATA, FIELDS, NAMES, PTR, STRING, VAL


def equality(m, register, text, read_text, promote):
    limb, read_limb = register("orderLimb", SIGNED)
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

    other, get_other = register("otherPtr", PTR)
    value, read_value = register("limit", SIGNED)
    from lex import NUM

    zero = NUM[0]
    # Compare decimal limbs numerically, aligning an integer with a
    # zero fractional part. String pointers keep the byte comparison path.
    for v in [*SIGNED, *CONSTANTS, *BUILTINS, *PTR]:
        r(["compare", v, v], ["sameValue"])
    # Distinct links contribute their own sizes, even when two
    # different ropes represent the same bytes. Identity was handled
    # above and does not require the second walk.
    r(["compare", PTR, PTR, "sharedLength", PTR, PTR], ["read", 2, "sizeOf", 2, "lengthRest", 3])
    r(["classify", "decimalValue", zero, PTR, PTR, [*PTR, *SIGNED]], ["compare", 4, 6])
    # Compare ratios by cross-multiplication, under the integer bound.
    r(
        ["classify", "ratio", SIGNED, SIGNED, PTR, PTR],
        ["read", "?", "ratioRight", 3, 4, (6, other)],
        after=get_other,
    )
    r(
        ["ratioRight", "ratio", SIGNED, SIGNED, SIGNED, SIGNED],
        ["mul", 3, "?", "otherProduct", 4, 5, (6, value)],
        after=read_value,
    )
    for op in ["lt", "le", "ge", "gt", "compare"]:
        state = "classify" if op == "compare" else "decimalHead"
        tail = [] if op == "compare" else [op]
        # Comparison checks decimal order before the normalized significand.
        r(
            [state, "scientific", SIGNED, SIGNED, PTR, PTR, *tail],
            ["read", "?", "scientificOther", 3, 4, (6, other), op],
            after=get_other,
        )
        r(
            ["scientificOther", "scientific", SIGNED, SIGNED, SIGNED, SIGNED, op],
            ["compare", 3, "?", "sciOrder", 3, 4, 5, (5, value), 6, op],
            after=read_value,
        )
        r(
            ["sameValue", "sciOrder", SIGNED, SIGNED, SIGNED, SIGNED, op],
            [op, "?", 4, (6, value)],
            after=read_value,
        )
        r(
            ["different", "sciOrder", SIGNED, SIGNED, SIGNED, SIGNED, op],
            [op, "?", 3, (5, value)],
            after=read_value,
        )
        r(
            [state, "longFraction", SIGNED, PTR, PTR, PTR, *tail],
            ["read", "?", "fractionOther", 3, 4, (6, other), op],
            after=get_other,
        )
        r(
            ["fractionOther", "longFraction", SIGNED, PTR, SIGNED, PTR, op],
            ["compare", "?", "?2", "fractionOrder", 3, 4, (4, other), 5, 6, (6, other), op],
            after=[*get_other, promote("?2"), *get_other],
        )
        r(
            ["sameValue", "fractionOrder", SIGNED, PTR, SIGNED, PTR, op],
            [op, "?", 3, (5, value)],
            after=read_value,
        )
        r(
            ["different", "fractionOrder", SIGNED, PTR, SIGNED, PTR, op],
            [op, "?", 4, (6, other)],
            after=get_other,
        )
        # An extra nonzero limb moves the number away from zero.
        # Order the common leading limbs first, breaking ties only
        # when one side still has a nonzero continuation.
        reverse = {"lt": "gt", "gt": "lt", "le": "ge", "ge": "le", "compare": "compare"}[op]
        extra = ["less", "more"]
        for sign, digits in [
            ("more", SIGNED[len(SIGNED) // 2 :]),
            ("less", SIGNED[: len(SIGNED) // 2]),
        ]:
            r(
                ["decimalTail", "longFraction", digits, PTR, SIGNED, SIGNED, op],
                ["read", 4, "shorterRight", 5, 6, reverse, sign],
            )
            r(
                ["fractionOther", "decimalValue", SIGNED, SIGNED, digits, PTR, op],
                ["read", "?", "shorterRight", 3, 4, (6, other), reverse, sign],
                after=get_other,
            )
            if op != "compare":
                r(
                    ["decimalHead", "longFraction", digits, PTR, PTR, SIGNED, op],
                    ["read", 4, "shorterRight", zero, 6, reverse, sign],
                )
        r(
            ["shorterRight", "longFraction", SIGNED, PTR, SIGNED, SIGNED, op, extra],
            ["read", 4, "shorterRight", 5, 6, op, 8],
        )
        r(
            ["shorterRight", "decimalValue", SIGNED, SIGNED, SIGNED, SIGNED, op, extra],
            ["compare", "?", "?2", "tailWhole", 3, 4, (4, limb), 5, 6, (6, limb), op, 8],
            after=[*read_limb, promote("?2"), *read_limb],
        )
        r(
            ["different", "tailWhole", SIGNED, SIGNED, SIGNED, SIGNED, op, extra],
            [op, "?", 4, (6, limb)],
            after=read_limb,
        )
        r(
            ["sameValue", "tailWhole", SIGNED, SIGNED, SIGNED, SIGNED, op, extra],
            ["compare", "?", "?2", "tailFraction", 3, (3, limb), 5, (5, limb), op, 8],
            after=[*read_limb, promote("?2"), *read_limb],
        )
        r(
            ["different", "tailFraction", SIGNED, SIGNED, op, extra],
            [op, "?", 3, (4, limb)],
            after=read_limb,
        )
        if op == "compare":
            r(["sameValue", "tailFraction", SIGNED, SIGNED, op, extra], ["different"])
        else:
            r(["sameValue", "tailFraction", SIGNED, SIGNED, op, extra], ["ordered", 6, op])
            inverse = reverse
            r([op, PTR, [*PTR, *SIGNED]], ["read", 2, "decimalHead", 2, 3, op])
            r(
                [
                    "decimalHead",
                    ["pair", "string", "delimited", "identityString", "repetition"],
                    DATA,
                    DATA,
                    PTR,
                    PTR,
                    op,
                ],
                ["strings", 5, 6, op],
            )
            r(
                ["decimalHead", "decimalValue", SIGNED, SIGNED, PTR, PTR, op],
                ["read", "?", "decimalTail", 3, 4, (6, other), inverse],
                after=get_other,
            )
            r(
                ["decimalHead", "decimalValue", SIGNED, SIGNED, PTR, SIGNED, op],
                ["decimalOrder", zero, "?", 3, 4, (6, value), inverse],
                after=read_value,
            )
        r(
            [op, SIGNED, PTR],
            ["read", "?", "decimalTail", zero, 2, (3, other), op if op == "compare" else inverse],
            after=get_other,
        )
        r(
            ["decimalTail", "decimalValue", SIGNED, SIGNED, SIGNED, SIGNED, op],
            ["decimalOrder", 3, 4, 5, 6, op],
        )
        r(["sameValue", "checkLimbs", SIGNED, SIGNED, SIGNED, SIGNED, op], [op, 3, 5])
        r(["different", "checkLimbs", SIGNED, SIGNED, SIGNED, SIGNED, op], [op, 4, 6])
    r(
        ["decimalOrder", SIGNED, SIGNED, SIGNED, SIGNED],
        ["compare", "?", "?2", "checkLimbs", 2, 3, (3, limb), 4, 5, (5, limb)],
        after=[*read_limb, promote("?2"), *read_limb],
    )
    for op in ("lt", "le", "ge", "gt"):
        r([op, [*PTR, *STRING], [*PTR, *STRING]], ["strings", 2, 3, op])
        for outcome, order in [("sameValue", 0), ("beforeText", -1), ("afterText", 1)]:
            holds = {"lt": order < 0, "le": order <= 0, "gt": order > 0, "ge": order >= 0}
            r([outcome, op], ["got", "true" if holds[op] else "false"])
    r(["beforeText"], ["different"])
    r(["afterText"], ["different"])
    # Distinct table/closure addresses differ. A string may be a literal,
    # a shared concatenation tree or the result of tostring. Only these
    # heap tags may enter comparison with another string.
    ropes = ["pair", "string", "delimited", "identityString", "repetition"]
    r(["compare", PTR, [*PTR, *STRING, *SIGNED]], ["read", 2, "classify", 2, 3])
    r(
        ["classify", "decimalValue", SIGNED, SIGNED, PTR, PTR],
        ["read", "?", "decimalTail", 3, 4, (6, other), "compare"],
        after=get_other,
    )
    r(
        ["classify", "decimalValue", SIGNED, SIGNED, PTR, SIGNED],
        ["decimalOrder", zero, "?", 3, 4, (6, value), "compare"],
        after=read_value,
    )
    r(["decimalTail", DATA, DATA, DATA, SIGNED, SIGNED, "compare"], ["different"])
    r(["classify", ropes, DATA, DATA, PTR], ["stringLeft", 5])
    r(["classify", DATA, DATA, DATA, PTR, VAL], ["different"])
    r(["compare", STRING], ["stringLeft", 2])
    r(["compare", [*VAL, *NAMES, *FIELDS], [*VAL, *NAMES, *FIELDS]], ["different"])
    r(["stringLeft", VAL, PTR], ["other", 2, 3])
    r(["stringLeft", VAL, STRING], ["strings", 2, 3])
    r(["stringLeft", VAL, [*VAL, *NAMES, *FIELDS]], ["different"])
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
