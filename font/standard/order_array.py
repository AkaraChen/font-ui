"""Insertion sort with comparisons and writes executed by the Lua machine."""

from lex import BUILTINS, SIGNED, SPELL
from lex import INTEGERS as U
from machine import rename, reorder
from runtime import COUNT, DATA, FALSY, PTR, TRUTHY, VAL
from words32 import D, Z


def order_array(m, register, promote, route):
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    cmp = [*PTR, *BUILTINS]
    option = ["nil", *cmp]
    for n in range(len(COUNT)):
        tail = [VAL] * max(0, n - 2)
        if n > 0:
            arg = [VAL] if n >= 2 else []
            move(
                ["call", COUNT[n], *tail, *arg, PTR, "table.sort"],
                ["read", n + 2, "sortObject", n + 1 if n >= 2 else "nil", n + 2],
            )
        r(["call", COUNT[n], *([VAL] * n), "table.sort"], ["raise", "tableExpected"])
    r(["sortObject", "table", DATA, DATA, VAL, PTR], ["sortArray", 5, 6])
    r(["sortObject", DATA, DATA, DATA, VAL, PTR], ["raise", "tableExpected"])

    move(
        ["sortArray", VAL, PTR], ["read", 3, "unaryReceiver", SPELL["__len"], 3, "sortLength", 2, 3]
    )
    r(["got", SIGNED[: -len(U)] + U[:2], "sortLength", VAL, PTR], ["received", COUNT[0]])
    r(["got", PTR, "sortLength"], ["call", COUNT[1], 2, "math.tointeger", "sortInteger"])
    r(["got", PTR, "sortInteger"], ["expandBits", 2, "testArrayLimit"])
    r(["got", SIGNED, "sortInteger"], ["got", 2, "sortLength"])

    r(["bits", *[D] * 10, D[8:16], "testArrayLimit", VAL, PTR], ["received", COUNT[0]])
    r(["bits", *[D[63]] * 5, D[1], *[Z] * 5, "testArrayLimit", VAL, PTR], ["raise", "tooManyItems"])
    r(["bits", *[D] * 5, D[:2], *[Z] * 5, "testArrayLimit"], ["unsupported.sortLength"])
    r(["bits", *[D] * 11, "testArrayLimit", VAL, PTR], ["raise", "tooManyItems"])
    r(["got", U[2:], "sortLength", "nil", PTR], ["sortPass", U[2], 2, 4, 5])
    move(
        ["got", U[2:], "sortLength", cmp, PTR],
        ["call", COUNT[1], 4, "type", "sortFunction", 2, 4, 5],
    )
    r(["got", "kind.function", "sortFunction", U, cmp, PTR], ["sortPass", U[2], 4, 5, 6])
    r(["got", VAL, "sortFunction", U, cmp, PTR], ["raise", "handlerExpected"])
    r(["got", U[2:], "sortLength", VAL, PTR], ["raise", "handlerExpected"])
    r(["got", VAL, ["sortLength", "sortInteger"], VAL, PTR], ["raise", "invalidLength"])
    inc = rename(U[:-1], U[1:])
    dec = rename(U[1:], U[:-1])
    # i is the end of the current prefix. j walks left until the new
    # value has reached its position. An alias sees both writes.
    outer = [U, U, option, PTR]
    loop = [U, *outer]
    move(["sortPass", *outer], ["le", 3, 2, "sortMore", 2, 3, 4, 5])
    r(["got", "false", "sortMore", *outer], ["received", COUNT[0]])
    r(["got", "true", "sortMore", U], ["sortWalk", 4, 4])
    r(["sortWalk", U[1]], ["sortNext"])
    move(["sortWalk", *loop], ["metaRead", 2, 6, "sortRight", 2, 3, 4, 5, 6])
    r(["got", VAL, "sortRight", U[2:]], ["sortPrevious", 2, (4, dec), 4])
    move(["sortPrevious", VAL, U, *loop], ["metaRead", 3, 8, "sortLeft", 2, 4, 5, 6, 7, 8])
    r(["got", VAL, "sortLeft", VAL], ["sortCheck", 2, 4])
    pair = [VAL, VAL, *loop]
    r(["sortCheck", VAL, VAL, U, U, U, "nil", PTR], ["sortDefault", 2, 3, 4, 5, 6, "nil", 8])
    move(["sortDefault", *pair], ["sortLess", 2, 3, "sortDecision", 2, 3, 4, 5, 6, 7, 8])
    r(["sortLess", VAL, VAL], ["lt", 2, 3, "sortMethods"], after=[route])
    r(["got", VAL, "sortMethods"], ["got", 2])
    r(["raise", VAL, "sortMethods"], ["raise", 2])
    move(["sortCheck", *pair], ["call", COUNT[2], 2, 3, 7, "sortDecision", 2, 3, 4, 5, 6, 7, 8])
    r(["got", FALSY, "sortDecision", VAL, VAL, U], ["sortNext"])
    r(["got", TRUTHY, "sortDecision", VAL, VAL, U, U, U, "nil"], ["sortSwap", 4, 5, 6, 7, 8, 9])
    # With a single comparison Lua sorts a pair, even for an inconsistent predicate.
    r(
        ["got", TRUTHY, "sortDecision", VAL, VAL, U, U, U[2:4], option, PTR],
        ["sortSwap", 4, 5, 6, 7, 8, 9, 10],
    )
    move(
        ["got", TRUTHY, "sortDecision", *pair],
        ["call", COUNT[2], 5, 4, 9, "sortReverse", 4, 5, 6, 7, 8, 9, 10],
    )
    r(["got", TRUTHY, "sortReverse", *pair], ["raise", "invalidOrder"])
    r(["got", FALSY, "sortReverse"], ["sortSwap"])
    move(["sortSwap", *pair], ["metaWrite", 2, 4, 8, "sortPlace", 3, 4, 5, 6, 7, 8])
    r(["sortPlace", VAL, U[2:]], ["sortPlaceAt", 2, (3, dec)])
    move(["sortPlaceAt", VAL, *loop], ["metaWrite", 2, 3, 7, "sortWalk", 3, 4, 5, 6, 7])
    r(["sortNext", U[:-1]], ["sortPass", (2, inc)])
    for label, frame in [
        ("sortLength", [VAL, PTR]),
        ("sortRight", loop),
        ("sortLeft", [VAL, *loop]),
        ("sortDecision", pair),
        ("sortReverse", pair),
        ("sortPlace", [VAL, *loop]),
        ("sortWalk", loop),
    ]:
        r(["raise", VAL, label, *frame], ["raise", 2])
    r(["raise", VAL, "hookValue", ["lt", "le"]], ["raise", 2])


def sort_types(m, register, promote):
    """If there was no order method, primitive ordering requires
    either two numbers or two strings. Run before the numeric path.
    """
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    move(["lt", VAL, VAL, "sortMethods"], ["call", COUNT[1], 2, "type", "sortKind", 2, 3])
    for kind in ("kind.string", "kind.number"):
        move(
            ["got", kind, "sortKind", VAL, VAL],
            ["call", COUNT[1], 5, "type", "sortOther", kind, 4, 5],
        )
        r(["got", kind, "sortOther", kind, VAL, VAL], ["lt", 5, 6])
    r(["got", VAL, "sortKind", VAL, VAL], ["raise", "invalidCompare"])
    r(["got", VAL, "sortOther", VAL, VAL, VAL], ["raise", "invalidCompare"])
