"""Straight-line Lua scalar operations using the component token stream.

Only a statement reachable from the start cursor may commit, report an
assertion failure or advance the cursor. An incomplete prefix remains ERROR.
"""

from string import digits

import functions
import nullary
import parallel
import symbols
from blocks import blocks, tables
from components import NAMES
from decimal_output import fmt_rules, render_format
from environment import WORDS, commit, environment
from machine import BODY, LETTERS, group, key
from procedures import procedures
from randomstate import randomseed
from system_values import CLOCKS, clock_calls, display_time

VARIABLES = [
    "outer",
    "inner",
    "round",
    "identity",
    "wrap",
    "scale",
    "Message",
    "Show",
    "Check",
    "emit",
    "check",
    "test",
    "show",
    "say",
    "msgs",
    "list",
    "items",
    "tmp",
    "initclock",
    "lastclock",
    "walltime",
    "now",
    "timestamp",
    "old",
    "new",
    "collectgarbage",
]
KEYWORDS = [
    *VARIABLES,
    *parallel.WORDS,
    "os",
    "setlocale",
    *CLOCKS,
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
    "package",
    "path",
    "sub",
    "_VERSION",
    *[w for w in WORDS if w not in NAMES],
]


def locals_and_constants(m, names, values):
    # After the UI recognizer, unmatched chunks can use ordinary scalar
    # locals. Keep the two string classes distinct only for comparisons with
    # the built-in version. Equality of two other strings stays unsupported.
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
    m.lookup(
        "BuiltinString",
        [
            f"sub {prefix} {chars} closeString by {version};",
            f"sub {prefix} {m.chars[BODY.index('C')]} closeString by stringC;",
        ],
    )
    m.lookup(
        "OtherLiteral",
        [f"sub {prefix} {group(m.chars)}' by {prefix};", f"sub {prefix} closeString' by {rest};"],
    )
    m.lookup("StringValue", [f"sub {prefix} by NULL;", f"sub kw_VERSION by {version};"])
    # Only initialized, straight-line locals. The declaration itself is a
    # write barrier: filtered reads see the nearest definition for that name.
    defs = m.array("definition", len(names))
    m.lookup("Definitions", [f"sub kwlocal {group(names)}' k61 by {group(defs)};"])
    # Share the result substitutions between names. Emitting them for
    # every (pass, name, value) overflows the GSUB lookup list.
    for j, value in enumerate(values):
        m.lookup(f"ReadAtom{j}", [f"sub {group(names)} by {value};"], feature=None)
    registers, stores, reads = [], [], []
    for i, (name, decl) in enumerate(zip(names, defs)):
        cells = m.array(f"atom{i}x", len(values))
        registers += cells
        stores.append(f"sub {decl} k61 {group(values)}' by {group(cells)};")
        m.lookup(
            f"Load{i}",
            [f"sub {cell} {name}' lookup ReadAtom{j};" for j, cell in enumerate(cells)],
            [name, decl, *cells, "closeDo"],
            feature=None,
        )
        reads.append(f"sub {name}' lookup Load{i};")
    m.lookup("StoreAll", stores, feature=None)
    # A pass resolves one more level of aliases, independent of spelling.
    for depth in range(3):
        m.lookup(f"Bind{depth}", [f"sub k61 {group(values)}' lookup StoreAll;"])
        m.lookup(f"Resolve{depth}", reads)
    return defs, registers


def operators(m, values, false, clocks):
    """Lua 5.5 lparser.c: unary 12, equality 3, and 2, or 1.

    A binding may still be unresolved on either side. Defer a reduction
    if a tighter neighbour or a left-associative predecessor remains.
    For example, x == nil or false must not reduce nil or false while
    waiting for x. Bounded passes leave unhandled tokens for Locate.
    """
    numeric = set(clocks) | set(map(key, digits))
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
                        if a == b == "stringOther" or (
                            a != b and (a in clocks or b in clocks) and {a, b} <= numeric
                        ):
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
        m.lookup(stage + "Length", ["sub k35' lookup EmptySize;"])
        for i in range(8):
            m.lookup(f"{stage}Not{i}", [f"sub kwnot' lookup Unary {group(values)}';"])
        for name, ops in levels:
            for i in range(8):
                m.lookup(
                    f"{stage}{name}{i}",
                    [f"sub {group(values)}' lookup {name}Guard {group(ops)}' {group(values)}';"],
                )

    return reduce


def scalars(m, head, procedure, layout, closures, noargs):
    false = ["kwnil", "kwfalse"]
    true = ["kwtrue", *map(key, digits), m.mark("stringVersion"), m.mark("stringOther")]
    true.extend([m.mark("debugTable"), m.mark("argvTable")])
    clocks = clock_calls(m)
    # The virtual file environment has one locale. Both C and its POSIX
    # synonym select it; nil queries it. Refuse unmodelled locale changes.
    true.append(m.mark("stringC"))
    locale = "kwos k46 kwsetlocale"
    calls = [f"sub {locale} k40 kwnil k41 by stringC;"]
    for spelling in ("C", "POSIX"):
        chars = " ".join(m.chars[BODY.index(c)] for c in spelling)
        literal = f"openString {chars} closeString"
        calls.extend(
            [f"sub {locale} {literal} by stringC;", f"sub {locale} k40 {literal} k41 by stringC;"]
        )
    m.lookup("Locale", calls)
    true.extend(clocks)
    true.append(procedure)
    refs = tables(m)
    true.extend(refs)
    # A handle can be stored, copied, and tested for identity. Calling
    # the garbage collector requires a heap and remains unsupported.
    gc = m.mark("collector")
    m.lookup("GCRef", [f"sub k61 kwcollectgarbage' by {gc};"])
    true.append(gc)
    values = false + true
    m.lookup("EmptySize", [f"sub k35 {ref} by k48;" for ref in refs], feature=None)
    # Use the same precedence guards for function identity and scalars.
    reduce = operators(m, values + layout[-1], false, clocks)
    declared, targets, reads = environment(m)
    reduce("Literal")
    defs, registers = locals_and_constants(m, head, values + closures)
    m.lookup("BoundCall", [f"sub {group(closures)}' lookup CallInner;"])
    reduce("Local")
    stored = commit(m, values, targets, reads, false, noargs)
    cells = parallel.resolve(m, layout)
    reduce("Global")
    true.extend(layout[-1])
    return true, false, defs, registers, cells, (declared, targets, stored)


def execute(m):
    # The current register bank has room for a single call and a single
    # format. Reject a second use before it can silently reuse old bits.
    for token in ("kwrandomseed",):
        m.lookup("Limit" + token, [f"sub {token} {token}' by bad;"], [token])

    ready = ["beginRun", "execWildcard", "execDeclared", "execAssert", "execSemi"]
    head = [*map(key, LETTERS), *["kw" + n for n in NAMES + VARIABLES]]
    blocks(m)
    head.extend(symbols.intern(m))
    symbols.initialize(m, head)
    arm_defs, arm_cells = symbols.arm_local(m, head)
    noargs = nullary.bind(m, head)
    procedure, body = procedures(m, head)
    rng = randomseed(m)
    layout = parallel.declare(m, head)
    closures, fncode = functions.functions(m, head)
    true, false, defs, registers, cells, (declared, targets, stored) = scalars(
        m, head, procedure, layout, closures, noargs
    )
    ready += ["execLocalValue", "execJoin", "execPrint", "execBlock"]
    tail = m.array("tail", len(LETTERS + digits))
    rules = []

    def advance(prev, inputs, state, after=""):
        m.mark(state)
        rules.append(f"sub {group(prev)} {group(inputs)}' {after} by {state};")

    ready.extend(["execStored", "execSeeded", "execFmtEnd", "execBlockEnd"])
    ready.extend(["execSaved", "execBound", "execFunction"])
    nullary.enter(advance, noargs)
    functions.enter(advance, ready, fncode)
    parallel.statements(advance, ready, cells)
    advance(ready, ["procedure"], "execDefinition")
    code = m.array("execCode", len(body))
    rules.append(f"sub {group(['execDefinition', *code])} {group(body)}' by {group(code)};")
    advance(["execDefinition", *code], ["endProcedure"], "execSaved")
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
    advance(ready, ["openDo"], "execBlock")
    advance(ready, ["closeDo"], "execBlockEnd")
    advance(ready, ["kwprint"], "execWrite")
    advance(["execWrite"], [key("(")], "execPrintArgs")
    templates = fmt_rules(m, head, advance, rules)
    printable = {
        "kwtrue": "true",
        "kwfalse": "false",
        "kwnil": "nil",
        "stringC": "C",
        "stringVersion": "Lua 5.5",
    }
    numout = m.array("execNumber", 10)
    rules.append(
        f"sub {group(['execPrintArgs', *numout])} {group(map(key, digits))}' by {group(numout)};"
    )
    advance(numout, ["printFloat"], "execOut46")
    rules.append(f"sub execOut46 {group(map(key, digits))}' by {group(numout)};")
    advance(numout, [key(")")], "execPrint")
    outputs = m.array("execScalar", len(printable))
    rules.append(f"sub execPrintArgs {group(printable)}' by {group(outputs)};")
    advance(outputs, [key(")")], "execPrint")
    operands = ["execPrintArgs", "execConcat"]
    for name in CLOCKS:
        advance(["execPrintArgs"], [name + "Value"], "execRead" + name)
        advance(["execRead" + name], [key(")")], "execPrint")
    advance(operands, ["kwpackage"], "execPackage")
    advance(["execPackage"], [key(".")], "execAccess")
    advance(["execAccess"], ["kwpath"], "execPath")
    advance(operands, ["openString"], "execText")
    output = [m.mark(f"execOut{ord(c)}") for c in BODY + "\n\t"]
    rules.append(
        f"sub {group(['execText', *output])} {group(m.chars + m.esc)}' by {group(output)};"
    )
    advance(["execText", *output], ["closeString"], "execFinishText")
    strings = ["execFinishText", "execPath"]
    advance(strings, ["concat"], "execConcat")
    advance(strings, [key(")")], "execPrint")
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
    advance(["execThen"], arm_defs, "execArmLocal")
    advance(["execArmLocal"], arm_cells, "execThen")
    advance(["execThen", "execArmAssert"], targets, "execArmField")
    advance(["execArmField"], [key("=")], "execArmPut")
    advance(["execArmPut"], stored, "execThen")
    advance(["execThen", "execArmAssert"], ["kwelse"], "execSkip")
    excluded = {
        "endRun",
        "zeroConflict",
        "openDo",
        "closeDo",
        "kwend",
        "kwif",
        "kwelse",
        "kwdo",
        "kwfunction",
        "kwlocal",
        *targets,
    }
    advance(["execSkip"], [g for g in m.hidden if g not in excluded], "execSkip")
    advance(["execTrue"], ["kwthen"], "execThen")
    advance(["execThen", "execArmAssert"], ["kwassert"], "execTest")
    advance(["execTest"], [key("(")], "execTestArg")
    advance(["execTestArg"], false, "execFalsy")
    advance(["execTestArg"], true, "execTestTrue")
    advance(["execTestTrue"], [key(")")], "execArmAssert")

    advance(["execThen", "execArmAssert"], ["kwend"], "execJoin")
    advance(ready, [key(";")], "execSemi")
    advance(ready, ["kwassert"], "execCall")
    advance(["execCall"], [key("(")], "execArg")
    advance(["execArg"], false, "execFalsy")
    advance(["execArg"], true, "execTruthy")
    advance(["execTruthy"], [key(")")], "execAssert")
    advance(["execFalsy"], [key(")")], "assertionFailed")
    # Leave empty input to the component diagnostic.
    advance([g for g in ready[1:] if g != "execBlock"], ["endRun"], "execDone")
    # Limit direct decimal printing to the same width as the integer
    # comparisons. Longer literals can lose precision in Lua.
    decimal = group(map(key, digits))
    m.lookup("PrintWidth", [f"sub kwprint k40 {decimal}' " + (decimal + " ") * 7 + "by bad;"])
    m.lookup("Execute", rules)
    # First token beyond the consumed prefix carries its source cluster.
    states = [g for g in m.hidden if g.startswith("exec")]
    pending = [g for g in m.hidden if not g.startswith("exec") and g != "assertionFailed"]
    m.lookup("Locate", [f"sub {group(states)} {group(pending)}' by {m.mark('unsupported')};"])
    pad = m.mark("integerPadding")
    m.lookup(
        "IntegerPadding", [f"sub [execPrintArgs {pad}] {numout[0]}' {group(numout)} by {pad};"]
    )
    m.lookup("DropPadding", [f"sub {pad} by NULL;"])
    m.lookup(
        "ScalarText",
        [f"sub {g} by execOut{i + 48};" for i, g in enumerate(numout)]
        + [
            f"sub {value} by " + " ".join(f"execOut{ord(c)}" for c in text) + ";"
            for value, text in zip(outputs, printable.values())
        ],
    )
    # Lua 5.5 luaconf.h, default POSIX search path, no LUA_PATH override.
    path = ";".join(
        root + pattern
        for root in ("/usr/local/share/lua/5.5/", "/usr/local/lib/lua/5.5/", "./")
        for pattern in ("?.lua", "?/init.lua")
    )
    m.lookup("PackagePath", ["sub execPath by " + " ".join(f"execOut{ord(c)}" for c in path) + ";"])
    render_format(m, head, state, first, second, templates, output)
    display_time(m)
    m.lookup(
        "Outcome",
        [
            f"sub beginRun' execDone by {m.mark('complete')};",
            f"sub beginRun' assertionFailed by {m.mark('failed')};",
        ],
        ["beginRun", "execDone", "assertionFailed", "unsupported"],
    )
