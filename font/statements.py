"""Straight-line Lua scalar operations using the component token stream.

Only a statement reachable from the start cursor may commit, report an
assertion failure or advance the cursor. An incomplete prefix remains ERROR.
"""

from string import digits

from components import NAMES
from decimal_output import fmt_rules, render_format
from environment import WORDS, commit, environment
from machine import BODY, LETTERS, group, key
from randomstate import randomseed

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
    "math",
    "randomseed",
    "string",
    "format",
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


def operators(m, values, false):
    """Lua 5.5 lparser.c: unary 12, equality 3, and 2, or 1.

    A binding may still be unresolved on either side. Defer a reduction
    if a tighter neighbour or a left-associative predecessor remains.
    For example, x == nil or false must not reduce nil or false while
    waiting for x. Bounded passes leave unhandled tokens for Locate.
    """
    unary = [f"sub kwnot {g} by kw{str(g in false).lower()};" for g in values]
    m.lookup("Unary", unary, feature=None)
    levels = [("Compare", ["equal", "unequal"]), ("And", ["kwand"]), ("Or", ["kwor"])]
    higher = ["kwnot"]
    for name, ops in levels:
        table = []
        for op in ops:
            for a in values:
                for b in values:
                    if op == "kwor":
                        result = b if a in false else a
                    elif op == "kwand":
                        result = a if a in false else b
                    else:
                        if a == b == "stringOther":
                            continue
                        result = "kw" + str((a == b) == (op == "equal")).lower()
                    table.append(f"sub {a} {op} {b} by {result};")
        m.lookup(name, table, feature=None)
        expr = f"{group(values)}' {group(ops)}' {group(values)}'"
        m.lookup(
            name + "Guard",
            [
                f"ignore sub {group(higher + ops)} {expr}, {expr} {group(higher)};",
                f"sub {group(values)}' lookup {name} {group(ops)}' {group(values)}';",
            ],
            feature=None,
        )
        higher += ops

    def reduce(stage):
        for i in range(8):
            m.lookup(f"{stage}Not{i}", [f"sub kwnot' lookup Unary {group(values)}';"])
        for name, ops in levels:
            for i in range(8):
                m.lookup(
                    f"{stage}{name}{i}",
                    [f"sub {group(values)}' lookup {name}Guard {group(ops)}' {group(values)}';"],
                )

    return reduce


def scalars(m, head):
    false = ["kwnil", "kwfalse"]
    true = ["kwtrue", *map(key, digits), m.mark("stringVersion"), m.mark("stringOther")]
    true.extend([m.mark("debugTable"), m.mark("argvTable")])
    values = false + true
    reduce = operators(m, values, false)
    declared, targets, reads = environment(m)
    reduce("Literal")
    defs, registers = locals_and_constants(m, head, values)
    reduce("Local")
    stored = commit(m, values, targets, reads, false)
    reduce("Global")
    return true, false, defs, registers, (declared, targets, stored)


def execute(m):
    rng = randomseed(m)
    ready = ["beginRun", "execWildcard", "execDeclared", "execAssert", "execSemi"]
    head = [*map(key, LETTERS), *["kw" + n for n in NAMES]]
    true, false, defs, registers, (declared, targets, stored) = scalars(m, head)
    ready += ["execLocalValue", "execJoin", "execPrint", "execBlock"]
    tail = m.array("tail", len(LETTERS + digits))
    rules = []

    def advance(prev, inputs, state, after=""):
        m.mark(state)
        rules.append(f"sub {group(prev)} {group(inputs)}' {after} by {state};")

    ready.extend(["execStored", "execSeeded", "execFmtEnd", "execBlockEnd"])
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
    templates = fmt_rules(m, head, advance, rules)
    advance(["execFmtEnd", "execSeeded"], ["kwend"], "execBlockEnd")
    advance(["execPrintArgs"], ["openString"], "execText")
    output = [m.mark(f"execOut{ord(c)}") for c in BODY + "\n\t"]
    rules.append(
        f"sub {group(['execText', *output])} {group(m.chars + m.esc)}' by {group(output)};"
    )
    advance(["execText", *output], ["closeString"], "execFinishText")
    advance(["execFinishText"], [key(")")], "execPrint")
    advance(ready, ["kwlocal"], "execLocal")
    advance(["execLocal"], defs, "execName")
    first = m.array("execFirst", len(head))
    second = m.array("execSecond", len(head))
    rules.append(f"sub execLocal {group(head)}' k44 by {group(first)};")
    advance(first, [key(",")], "execPair")
    rules.append(f"sub execPair {group(head)}' k61 by {group(second)};")
    advance(second, [key("=")], "execMulti")
    advance(["execMulti"], ["seedStart"], "execRng")
    state = m.array("execBit", len(rng))
    rules.append(f"sub {group(['execRng', *state])} {group(rng)}' by {group(state)};")
    advance(state, ["seedEnd"], "execSeeded")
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
    render_format(m, head, state, first, second, templates, output)
    m.lookup(
        "Outcome",
        [
            f"sub beginRun' execDone by {m.mark('complete')};",
            f"sub beginRun' assertionFailed by {m.mark('failed')};",
        ],
        ["beginRun", "execDone", "assertionFailed", "unsupported"],
    )
