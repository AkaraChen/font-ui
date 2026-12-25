"""Straight-line Lua scalar operations using the component token stream.

Only a statement reachable from the start cursor may commit, report an
assertion failure or advance the cursor. An incomplete prefix remains ERROR.
"""

from string import digits

from components import NAMES
from machine import LETTERS, group, key

KEYWORDS = ["global", "const", "assert", "nil", "true", "false", "not"]


def scalars(m):
    # Lua truth is independent of numeric value, including zero.
    false = ["kwnil", "kwfalse"]
    true = ["kwtrue", *map(key, digits)]
    values = false + true
    unary = [f"sub kwnot {g} by kw{str(g in false).lower()};" for g in values]
    for i in range(4):
        m.lookup(f"Not{i}", unary)
    comparison = []
    for op in ("equal", "unequal"):
        for a in values:
            for b in values:
                result = (a == b) == (op == "equal")
                comparison.append(f"sub {a} {op} {b} by kw{str(result).lower()};")
    m.lookup("Compare", comparison)
    return true, false


def execute(m):
    true, false = scalars(m)
    ready = ["beginRun", "execWildcard", "execDeclared", "execAssert", "execSemi"]
    head = [*map(key, LETTERS), *["kw" + n for n in NAMES]]
    tail = m.array("tail", len(LETTERS + digits))
    rules = []

    def advance(prev, inputs, state, after=""):
        m.mark(state)
        rules.append(f"sub {group(prev)} {group(inputs)}' {after} by {state};")

    # Declaration scope starts here. An explicit global can shadow the
    # read-only wildcard. Keep its original name for subsequent resolution.
    advance(ready, ["kwglobal"], "execGlobal")
    advance(["execGlobal"], [key("<")], "execAttr")
    advance(["execAttr"], ["kwconst"], "execConst")
    advance(["execConst"], [key(">")], "execConstAll")
    advance(["execConstAll", "execGlobal"], [key("*")], "execWildcard")
    advance(["execGlobal", "execMore"], head, "execDeclared")
    advance(["execDeclared"], tail, "execDeclared")
    advance(["execDeclared"], [key(",")], "execMore")
    advance(ready, [key(";")], "execSemi")
    advance(ready, ["kwassert"], "execCall")
    advance(["execCall"], [key("(")], "execArg")
    advance(["execArg"], false, "execFalsy")
    advance(["execArg"], true, "execTruthy")
    advance(["execTruthy"], [key(")")], "execAssert")
    advance(["execFalsy"], [key(")")], "assertionFailed")
    # Leave empty input to the component diagnostic.
    advance(ready[1:], ["endRun"], "execDone")
    m.lookup("Execute", rules)
    # First token beyond the consumed prefix carries its source cluster.
    states = [g for g in m.hidden if g.startswith("exec")]
    pending = [g for g in m.hidden if not g.startswith("exec") and g != "assertionFailed"]
    m.lookup("Locate", [f"sub {group(states)} {group(pending)}' by {m.mark('unsupported')};"])
    m.lookup(
        "Outcome",
        [
            f"sub beginRun' execDone by {m.mark('complete')};",
            f"sub beginRun' assertionFailed by {m.mark('failed')};",
        ],
        ["beginRun", "execDone", "assertionFailed"],
    )
