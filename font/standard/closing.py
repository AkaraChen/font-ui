"""To-be-closed locals follow the block stack, in reverse declaration order."""

from labels import JUMPS
from lex import ELSE, END, FI, NEXT, SIGNED, SPELL, TOKENS, UNTIL
from machine import reorder
from runtime import COUNT, DATA, ENV, FALSY, KEY_STRINGS, NAMES, OP, PTR, RESULTS, VAL


def closing(m, look, take, register, promote):
    r = m.rule
    bus, fetch = register("target", DATA)
    move = reorder(m, bus, fetch, promote)
    r(["stmt", "iterState", VAL, "toClose", VAL], ["callClose", 5, "nil", "stmt"])
    r(["stmt", "iterState", VAL], ["stmt"])
    look(["prefixLocal", SPELL["close"]], ["closingBracket"], [take])
    look(["closingBracket", "gt"], ["closingName"], [take])
    look(["closingName", NAMES], ["equals", 2, "armClosing", 2], [take])
    for n, stage in enumerate(
        ["equals", "pairEq", "tripleEq", "quadEq", "fiveEq", "sixEq", "sevenEq", "eightEq"], 1
    ):
        attr = "localAttribute" if n == 1 else stage + "Attr"
        if n > 3:
            look([stage, "lt"], [attr], [take])
            look([attr, SPELL["const"]], [stage + "Close"], [take])
            look([stage + "Close", "gt"], [stage], [take])
        look([attr, SPELL["close"]], ["remember." + stage], [take])
        r(["remember." + stage, "gt"], ["closing." + stage], [take])
        move(
            ["closing." + stage, *[NAMES] * n],
            ["resume." + stage, *range(2, n + 2), "armClosing", 2],
        )
        look(["resume." + stage], [stage])
    # At this point all initializers have run and the locals are bound.
    r(["stmt", "armClosing", NAMES], ["readBinding", 3, "checkClosing", 3])
    # nil and false skip the metamethod, but the variable retains its
    # lexical lifetime and still inhibits tail calls.
    r(["got", FALSY, "checkClosing", NAMES], ["stmt", "toClose", 2])
    r(
        ["got", VAL, "checkClosing", NAMES],
        ["call", COUNT[1], 2, "debug.getmetatable", "checkCloser", 2, 4],
    )
    r(["got", PTR, "checkCloser"], ["indexed", SPELL["__close"], 2, "closingField"])
    for stage in ("checkCloser", "closingField"):
        r(
            ["got", "nil", stage, VAL, NAMES],
            ["new", "pair", (5, KEY_STRINGS), "closePrefix", "badClosing"],
        )
    r(["badClosing", PTR], ["new", "pair", "notClosable", 2, "closeFailure"])
    r(["closeFailure", PTR], ["raise", 2])
    r(["got", VAL, "closingField", VAL, NAMES], ["stmt", "toClose", 4])
    # Popping an entry re-reads the method. The method may have changed.
    r(
        ["statement", [*END, *ELSE, *FI, *NEXT, "endDo", "eof"], "toClose", VAL],
        ["callClose", 4, "nil", "stmt"],
    )
    # The predicate is still inside a repeat body. Only close after
    # testing it, then use the existing continuation for the back edge.
    terminal = [t for t in TOKENS if t not in [*OP, "lp", "dot", "ls"]]
    r(["statement", UNTIL, "toClose", VAL], ["expr", "testWithClose", "toClose", 4], [take])
    r(["post", terminal, VAL, "testWithClose"], ["closingUntil", 3])
    move(["closingUntil", VAL, "toClose", VAL], ["callClose", 4, "nil", "closingUntil", 2])
    r(["closingUntil", VAL, "block", ENV, "retry"], ["got", 2, "untilTest", 4])
    # A nonlocal edge leaves each crossed block only after its
    # closing methods complete. Resume the same unresolved edge.
    move(
        ["leaveJump", JUMPS, "takeJump", "toClose", VAL], ["callClose", 5, "nil", "leaveJump", 2, 3]
    )
    r(["raise", VAL, "afterClose", "leaveJump", JUMPS, "takeJump"], ["raise", 2])
    r(["statement", "jumpClose", "toClose", VAL], ["callClose", 4, "nil", "stmt"], [take])
    r(["statement", "jumpOut", "toClose", VAL], ["callClose", 4, "nil", "stmt"])
    r(["escapeLoop", "toClose", VAL], ["callClose", 3, "nil", "escapeLoop"])
    move(["returnTo", TOKENS, VAL, "toClose", VAL], ["callClose", 5, "nil", "ret", 3])
    move(["unwind", VAL, "toClose", VAL], ["callClose", 4, "nil", "unwind", 2])
    move(["raise", VAL, "toClose", VAL], ["callClose", 4, 2, "raise", 2])
    for stage, extras in [("wideExit", [VAL, PTR]), ("returnTable", [PTR, VAL])]:
        move([stage, *extras, "toClose", VAL], ["callClose", 5, "nil", stage, 2, 3])
        r(["raise", VAL, "afterClose", stage, *extras], ["raise", 2])
        r([stage, *extras, "iterState", VAL], [stage, 2, 3])
    for i, c in enumerate(RESULTS):
        r(
            ["exitList", c, *[VAL] * i, "toClose", VAL],
            ["callClose", "?", "nil", "exitList", c, *range(3, i + 3), (i + 4, bus)],
            after=fetch,
        )
        r(["raise", VAL, "afterClose", "exitList", c, *[VAL] * i], ["raise", 2])
    r(["callClose", FALSY, VAL], [])
    r(
        ["callClose", VAL, VAL],
        ["call", COUNT[1], 2, "debug.getmetatable", "closingMeta", 2, 3],
    )
    r(["got", PTR, "closingMeta"], ["indexed", SPELL["__close"], 2, "closingMethod"])
    r(
        ["got", "nil", ["closingMeta", "closingMethod"], VAL, VAL],
        ["raise", "missingClose", "afterClose"],
    )
    # A reassigned numeric handler fails on invocation. Propagate its
    # error through the same continuation as an error in the handler.
    r(["got", SIGNED, "closingMethod", VAL, VAL], ["raise", "callNumber", "afterClose"])
    # Lua 5.5 passes only the object for a normal scope exit.
    move(["got", VAL, "closingMethod", VAL, "nil"], ["call", COUNT[1], 4, 2, "afterClose"])
    move(["got", VAL, "closingMethod", VAL, VAL], ["call", COUNT[2], 5, 4, 2, "afterClose"])
    r(["got", VAL, "afterClose"], [])
    for i, c in enumerate(RESULTS):
        r(["received", c, *[VAL] * i, "afterClose"], [])
    r(["raise", VAL, "afterClose", ["stmt", "escapeLoop"]], ["raise", 2])
    r(["raise", VAL, "afterClose", ["ret", "unwind", "raise", "closingUntil"], VAL], ["raise", 2])
