"""Straight-line Lua scalar operations using the component token stream.

Only a statement reachable from the start cursor may commit, report an
assertion failure or advance the cursor. An incomplete prefix remains ERROR.
"""

from string import digits

from components import NAMES
from environment import WORDS, commit, environment
from machine import BODY, LETTERS, group, key

KEYWORDS = [
    "global",
    "const",
    "assert",
    "nil",
    "true",
    "false",
    "not",
    "if",
    "then",
    "else",
    "do",
    "print",
    "_VERSION",
    *[w for w in WORDS if w not in NAMES],
]


def locals_and_constants(m, names, values):
    # After the UI recognizer, unmatched chunks can use ordinary scalar
    # locals. Keep the two string classes distinct only for comparisons with
    # the built-in version. Equality of two other strings stays unsupported.
    m.lookup("UndoPrefix", ["sub beginRun p0' by kwlocal;"])
    prefix = m.mark("scalarQuote")
    m.lookup(
        "StringArgument",
        [
            f"sub kwlocal {group(names)} k61 openString' by {prefix};",
            f"sub [equal unequal] openString' by {prefix};",
            f"sub kwassert k40 openString' by {prefix};",
        ],
    )
    version = m.mark("stringVersion")
    rest = m.mark("stringOther")
    chars = " ".join(m.chars[BODY.index(c)] for c in "Lua 5.5")
    m.lookup("BuiltinString", [f"sub {prefix} {chars} closeString by {version};"])
    m.lookup(
        "OtherLiteral",
        [f"sub {prefix} {group(m.chars)}' by {prefix};", f"sub {prefix} closeString' by {rest};"],
    )
    m.lookup("StringValue", [f"sub {prefix} by NULL;", f"sub kw_VERSION by {version};"])
    # Only initialized, straight-line locals. The declaration itself is a
    # write barrier: filtered reads see the nearest definition for that name.
    defs = m.array("definition", len(names))
    m.lookup("Definitions", [f"sub kwlocal {group(names)}' k61 {group(values)} by {group(defs)};"])
    registers = []
    for i, (name, decl) in enumerate(zip(names, defs)):
        cells = m.array(f"atom{i}x", len(values))
        registers += cells
        m.lookup(f"Store{i}", [f"sub {decl} k61 {group(values)}' by {group(cells)};"])
        m.lookup(
            f"Load{i}",
            [f"sub {cell} {name}' by {v};" for cell, v in zip(cells, values)],
            [name, *cells],
        )
    return defs, registers


def scalars(m, head):
    # Lua truth is independent of numeric value, including zero.
    false = ["kwnil", "kwfalse"]
    true = ["kwtrue", *map(key, digits), "stringVersion", "stringOther"]
    true.extend([m.mark("debugTable"), m.mark("argvTable")])
    values = false + true
    declared, targets, reads = environment(m, values, false)
    defs, registers = locals_and_constants(m, head, values)
    stored = commit(m, values, targets, reads, false)
    unary = [f"sub kwnot {g} by kw{str(g in false).lower()};" for g in values]
    for i in range(4):
        m.lookup(f"Not{i}", unary)
    comparison = []
    for op in ("equal", "unequal"):
        for a in values:
            for b in values:
                if a == b == "stringOther":
                    continue
                result = (a == b) == (op == "equal")
                comparison.append(f"sub {a} {op} {b} by kw{str(result).lower()};")
    m.lookup("Compare", comparison)
    return true, false, defs, registers, (declared, targets, stored)


def execute(m):
    ready = ["beginRun", "execWildcard", "execDeclared", "execAssert", "execSemi"]
    head = [*map(key, LETTERS), *["kw" + n for n in NAMES]]
    true, false, defs, registers, (declared, targets, stored) = scalars(m, head)
    ready += ["execLocalValue", "execJoin", "execPrint", "execBlock"]
    tail = m.array("tail", len(LETTERS + digits))
    rules = []

    def advance(prev, inputs, state, after=""):
        m.mark(state)
        rules.append(f"sub {group(prev)} {group(inputs)}' {after} by {state};")

    ready.append("execStored")
    advance(ready, targets, "execField")
    advance(["execField"], [key("=")], "execPut")
    advance(["execPut"], stored, "execStored")
    advance(ready, ["kwglobal"], "execGlobal")
    advance(["execGlobal"], [key("<")], "execAttr")
    advance(["execAttr"], ["kwconst"], "execConst")
    advance(["execConst"], [key(">")], "execConstAll")
    advance(["execConstAll", "execGlobal"], [key("*")], "execWildcard")
    advance(["execGlobal", "execMore"], head + declared, "execDeclared")
    advance(["execDeclared"], tail, "execDeclared")
    advance(["execDeclared"], [key(",")], "execMore")
    advance(ready, ["kwdo"], "execBlock")
    advance(ready, ["kwprint"], "execWrite")
    advance(["execWrite"], [key("(")], "execPrintArgs")
    advance(["execPrintArgs"], ["openString"], "execText")
    output = [m.mark(f"execOut{ord(c)}") for c in BODY + "\n\t"]
    rules.append(
        f"sub {group(['execText', *output])} {group(m.chars + m.esc)}' by {group(output)};"
    )
    advance(["execText", *output], ["closeString"], "execFinishText")
    advance(["execFinishText"], [key(")")], "execPrint")
    advance(ready, ["kwlocal"], "execLocal")
    advance(["execLocal"], defs, "execName")
    advance(["execName"], [key("=")], "execAssign")
    advance(["execAssign"], registers, "execLocalValue")
    # A non-nested false branch walks over tokens without evaluating calls.
    # An active branch executes assertions and must reach a closing end.
    advance(ready, ["kwif"], "execIf")
    advance(["execIf"], false, "execFalse")
    advance(["execIf"], true, "execTrue")
    advance(["execFalse"], ["kwthen"], "execSkip")
    advance(["execSkip"], ["kwend"], "execJoin")
    advance(["execSkip"], ["kwelse"], "execThen")
    advance(["execThen"], targets, "execArmField")
    advance(["execArmField"], [key("=")], "execArmPut")
    advance(["execArmPut"], stored, "execThen")
    advance(["execThen"], ["kwelse"], "execSkip")
    excluded = {"endRun", "kwend", "kwif", "kwelse", "kwdo", "kwfunction", "kwlocal", *targets}
    advance(["execSkip"], [g for g in m.hidden if g not in excluded], "execSkip")
    advance(["execTrue"], ["kwthen"], "execThen")
    advance(["execThen"], ["kwassert"], "execTest")
    advance(["execTest"], [key("(")], "execTestArg")
    advance(["execTestArg"], false, "execFalsy")
    advance(["execTestArg"], true, "execTestTrue")
    advance(["execTestTrue"], [key(")")], "execThen")
    advance(["execThen"], ["kwend"], "execJoin")
    advance(ready, [key(";")], "execSemi")
    advance(ready, ["kwassert"], "execCall")
    advance(["execCall"], [key("(")], "execArg")
    advance(["execArg"], false, "execFalsy")
    advance(["execArg"], true, "execTruthy")
    advance(["execTruthy"], [key(")")], "execAssert")
    advance(["execFalsy"], [key(")")], "assertionFailed")
    # Leave empty input to the component diagnostic.
    advance([g for g in ready[1:] if g != "execBlock"], ["endRun"], "execDone")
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
