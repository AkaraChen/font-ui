"""A bounded Lua evaluator in GSUB. Each rule consumes a prefix of the
working stack. CALL saves a source cursor, not a copy of the function.
The heap is a list of tagged triples. References are shared by closures.
"""

import itertools

from lex import (
    BUILTINS,
    CHAR,
    COLORS,
    CONSTANTS,
    ELSE,
    END,
    EVENT,
    FI,
    FIELDS,
    FUN,
    IF,
    INTEGERS,
    KEY,
    LIT,
    NAMES,
    NUM,
    PC,
    SOURCE,
    STYLES,
    TOKENS,
)
from machine import bank, rename

PTR = bank("p", 576)
ENV = ["nil", *PTR]
PREC = {"equal": 0, "unequal": 0, "concat": 1, "add": 2, "sub": 2, "mul": 3}
OP = list(PREC)
NAMES = [*NAMES, "_VERSION"]
STRING = [*KEY, *LIT, *STYLES, *COLORS, "luaVersion"]
VAL = [*PTR, *CONSTANTS, *STRING, *INTEGERS, *BUILTINS]
FALSY = ["false", "nil"]
TRUTHY = [v for v in VAL if v not in FALSY]
FIELDS = [*FIELDS, "child"]
DATA = [*VAL, *NAMES, *FUN, *FIELDS, "closure", "pair", "table", "string"]
DEPTH = bank("depth", 12)
RET = bank("resume", len(DEPTH))
COUNT = bank("argc", 5)


def runtime(m):
    a = m.a
    r = m.rule
    proj = m.projection

    def ch(src, dest):
        return a.change(rename(src, dest))

    def const(src, dest):
        return a.change(dict.fromkeys(src, dest))

    # Example: r(["load", NAMES], ["find", 2]) keeps the matched
    # name. A tuple (2, map) would instead translate it to a new alphabet.
    # before/after are nested GSUB lookups invoked at H.
    # The source cursor points at the next token. A lookahead is copied
    # only when requested. A move consumes one token, leaving code intact.
    m.hide(SOURCE, PC, RET, DEPTH, EVENT)
    m.start.append(DEPTH[0])

    def at_cursor(ops):
        op = a.context([([PC, SOURCE], ops)], visible=[PC, *SOURCE])
        return proj([(["H", PC], [(1, op)])])

    take = at_cursor([(1, a.change({t: [t, PC] for t in SOURCE})), (0, const([PC], []))])

    def jump(labels):
        return [
            proj([(["H", "src." + t], [(1, a.change({"src." + t: ["src." + t, PC]}))])])
            for t in labels
        ]

    skip = jump(END)
    enter = jump(FUN)
    remove = proj([(["H", PC], [(1, const([PC], []))])])
    push = proj(
        [
            (["H", d, PC], [(2, a.change({PC: s})), (1, a.change({d: n}))])
            for d, n, s in zip(DEPTH, DEPTH[1:], RET)
        ]
    )
    pop = proj(
        [
            (["H", d], [(0, proj([(["H", s], [(1, a.change({s: PC}))])])), (1, a.change({d: n}))])
            for d, n, s in zip(DEPTH[1:], DEPTH, RET)
        ]
    )

    # A single bus moves selected marks to the stack. Partition by glyph
    # range before comparing exact values so we don't scan the entire
    # source for every alternative.
    values = list(dict.fromkeys([*DATA, *TOKENS, *CHAR, "close"]))
    bus = ["bus." + x for x in values]
    m.hide(bus)
    # Factor transfers through a row and column. Only O(sqrt(n))
    # substitutions are needed for n distinct payloads.
    width = 24
    rows = bank("payload", (len(values) + width - 1) // width)
    column = [a.change(dict(zip(rows, values[i::width]))) for i in range(width)]
    transfers = [
        [(1, a.change({"?": rows[i // width]})), (1, column[i % width])] for i in range(len(values))
    ]
    reverse = a.context([([b, "?"], ops) for b, ops in zip(bus, transfers)], visible=["?", *bus])
    copy = [(["H", bus], [(1, reverse)])]
    for i in range(0, len(bus), 24):
        group = bus[i : i + 24]
        read = a.context(
            [(["H", "?", b], ops) for b, ops in zip(group, transfers[i : i + 24])],
            visible=["H", "?", *bus],
        )
        copy.append((["H", "?", group], [(0, read)]))
    copy = proj(copy)
    drop = proj([(["H", bus], [(1, const(bus, []))])])
    peek = at_cursor([(1, a.change({s: ["bus." + v, s] for s, v in zip(SOURCE, TOKENS)}))])

    def look(lhs, rhs, before=()):
        r(lhs, [rhs[0], "?", *rhs[1:]], before, [peek, copy, drop])

    # The environment register points to a linked list of lexical bindings.
    # Hidden argument and caller stacks use the same read port.
    def register(prefix, items):
        marks = [prefix + "." + v for v in items]
        m.hide(marks)
        send = a.change(rename(marks, ["bus." + v for v in items]))
        read = proj(
            [
                (["H", *[marks] * i], [(i, send)])
                for i in range({"arg": len(COUNT) - 1, "caller": len(DEPTH)}.get(prefix, 1), 0, -1)
            ]
        )
        return rename(items, marks), [read, copy, drop]

    env, getenv = register("env", ENV)
    args, getarg = register("arg", VAL)
    m.start.append(env["nil"])
    # Heap allocations have monotonically increasing identities. Rebinding
    # replaces a triple at its old address, preserving aliases.
    free = bank("free", len(PTR) + 1)
    m.hide(free)
    m.start.append(free[0])
    alloc = proj(
        [
            (
                ["H", free[:-1]],
                [(1, a.change({g: [n, "bus." + p] for g, n, p in zip(free, free[1:], PTR)}))],
            )
        ]
    )
    tag = bank("cell", len(PTR))
    stored = ["heap." + v for v in DATA]
    store = rename(DATA, stored)
    address = rename(PTR, tag)
    m.hide(tag, stored)
    mark = a.change(rename(stored, ["bus." + x for x in DATA]))
    back = a.change(rename(["bus." + x for x in DATA], stored))
    waiting = ["later." + x for x in DATA]
    delay = ch(stored, waiting)
    promote_value = proj([(["H", waiting], [(1, ch(waiting, ["bus." + x for x in DATA]))])])
    triple = a.context(
        [([tag, stored, stored, stored], [(1, mark), (2, delay), (3, delay)])], visible=tag + stored
    )

    retire = const(tag, "retired")

    def indirect(write):
        rules = []
        for p, t in zip(PTR, tag):
            action = retire if write else triple
            select = proj([(["H", t], [(1, action)])])
            rules.append((["H", p], [(0, select)]))
        return proj(
            [
                (["H", PTR[i : i + 8]], [(0, proj(rules[i : i + 8], PTR))])
                for i in range(0, len(PTR), 8)
            ]
        )

    restore = proj([(["H", bus], [(1, back)])])

    def promote(g):
        return proj([(["H", g], [(1, a.change({g: "?"}))])])

    # Reading an address passes the three fields to the continuation.
    reads = [
        "found",
        "invoke",
        "printed",
        "joined",
        "walk",
        "list",
        "body",
        "handler",
        "classify",
        "otherType",
    ]
    r(
        ["read", PTR, reads],
        [3, "?", "?2", "?3"],
        [indirect(False)],
        [
            copy,
            restore,
            promote_value,
            promote("?2"),
            copy,
            restore,
            promote_value,
            promote("?3"),
            copy,
            restore,
        ],
    )
    # Commit a new record before resuming the continuation. Hidden data is
    # always appended before the live stack, so traversal order is stable.
    r(
        ["replace", PTR, DATA, DATA, DATA],
        [(2, address), (3, store), (4, store), (5, store)],
        [indirect(True)],
    )
    r(["new", DATA, DATA, DATA], ["allocated", "?", 2, 3, 4], after=[alloc, copy, drop])
    # Keep the new reference for the caller on a separate stack.
    refs, getref = register("result", PTR)
    cont = [
        "got",
        "let",
        "set",
        "replay",
        "final",
        "bind",
        "fieldsDone",
        "firstValue",
        "secondValue",
        "ignore",
    ]
    r(
        ["allocated", PTR, DATA, DATA, DATA, cont],
        [(2, refs), (2, address), (3, store), (4, store), (5, store), 6, "?"],
        after=getref,
    )
    # Stack values are returned to continuations without moving the data.
    for k in cont:
        r(["done", VAL, k], [k, 2])

    # Statements and binding. A definition captures the current environment
    # pointer. The call site supplies independent parameter/local cells.
    look(["stmt"], ["statement"])
    r(["statement", "semi"], ["stmt"], [take])
    # Non-UI chunks can reach EOF without producing a display list.
    r(["statement", "eof", "main"], ["chunk.done"])
    r(["statement", IF], ["expr", "test", 2], [take])
    # File chunks may declare a default policy and explicit writable
    # globals. This experiment starts with an empty global name space.
    look(["statement", "global"], ["globalDecl"], [take])
    look(["globalDecl", "lt"], ["attribute"], [take])
    look(["attribute", "const"], ["bracket"], [take])
    look(["bracket", "gt"], ["defaultGlobal"], [take])
    m.hide("constGlobals")
    r(["defaultGlobal", "mul"], ["constGlobals", "stmt"], [take])
    r(["globalDecl", NAMES], ["binding", "?", "nil", 2, "globalNext"], [take], getenv)
    look(["globalNext"], ["globalSep"])
    look(["globalSep", "comma"], ["globalDecl"], [take])
    r(["globalSep", TOKENS], ["stmt"])
    look(["statement", "local"], ["localName"], [take])
    look(["localName", NAMES], ["equals", 2], [take])
    r(["equals", "eq", NAMES], ["expr", "let", 3], [take])
    look(["equals", "comma", NAMES], ["secondName", 3], [take])
    r(["equals", TOKENS, NAMES], ["let", "nil", 3])
    look(["secondName", NAMES, NAMES], ["pairEq", 2, 3], [take])
    r(["pairEq", "eq", NAMES, NAMES], ["expr", "firstValue", 3, 4], [take])
    look(["firstValue", VAL], ["pairComma", 2])
    r(["pairComma", "comma"], ["expr", "secondValue"], [take])
    # Both right-hand sides see the old lexical environment.
    for name in NAMES:
        r(
            ["secondValue", VAL, VAL, name, NAMES],
            [(2, args), "binding", "?", 3, 5, "pairLast", name],
            after=getenv,
        )
    r(["pairLast", NAMES], ["let", "?", 2], after=getarg)
    look(["statement", BUILTINS], ["builtinCall", 2], [take])
    r(["builtinCall", "lp", BUILTINS], ["got", 3, "ignore"])
    r(["ignore", VAL], ["stmt"])
    look(["statement", NAMES], ["assign", 2], [take])
    r(["assign", "lp", NAMES], ["load", 3, "ignore"])
    r(["assign", "eq", NAMES], ["expr", "set", 3], [take])
    r(["statement", "return"], ["expr", "ret"], [take])
    r(["statement", END], ["discard", "?", "nil"], after=[remove, pop, *getenv])
    r(["let", VAL, NAMES], ["binding", "?", 2, 3, "stmt"], after=getenv)
    # Bindings are (parent, value, name). Environment is restored immediately
    # after peeking it, except when installing a new head.
    r(["binding", ENV, VAL, NAMES], ["new", 2, 3, 4, "bind"])
    r(["bind", PTR], [(2, env)])
    for mode in ["load", "set"]:
        r([mode], ["envRead", "?", mode], after=getenv)
    r(["envRead", ENV], [(2, env), "find", 2])
    r(["find", PTR], ["read", 2, "found", 2])
    # Resolve the built-in only after trying all lexical bindings.
    r(["find", "nil", "load", "_VERSION"], ["got", "luaVersion"])
    for n in NAMES:
        r(["found", ENV, VAL, n, PTR, "load", n], ["got", 3])
        r(["found", ENV, VAL, n, PTR, "set", VAL, n], ["update", 2, 5, 7, n])
    r(["found", ENV, VAL, NAMES, PTR], ["find", 2])
    target, get_target = register("target", PTR)
    r(
        ["update", ENV, PTR, VAL, NAMES],
        ["replace", "?", 2, (3, target), 4, 5, "stmt"],
        after=get_target,
    )

    # Expression parsing. Only completed operands enter the operator stack.
    look(["expr"], ["atom"])
    r(["atom", [*STRING, *INTEGERS, *BUILTINS, *CONSTANTS]], ["got", 2], [take])
    r(["atom", [*END, *ELSE, *FI, "semi", "eof"], "ret"], ["returnTo", 2, "nil"])
    r(["atom", NAMES], ["load", 2], [take])
    r(["atom", "lb"], ["fields", "nil", "table"], [take])
    r(["atom", "lp"], ["expr", "group"], [take])
    for f, j in zip(FUN, skip):
        r(["atom", f], ["capture", "?", f], after=[remove, j, *getenv])
    r(["capture", ENV, FUN], [(2, env), "new", "closure", 2, 3, "got"])
    look(["got", VAL], ["post", 2])
    r(["post", "lp", VAL], ["arguments", COUNT[0], 3], [take])
    r(["post", "lb", ["Column", "Row"]], ["fields", "nil", 3], [take])
    for op in OP:
        lower = [t for t in OP if PREC[t] < PREC[op] or (PREC[t] == PREC[op] and op != "concat")]
        if lower:
            r(["post", lower, VAL, op, VAL], [op, 3, 5])
    r(["post", OP, VAL], ["expr", 2, 3], [take])
    r(["post", TOKENS, VAL, OP, VAL], ["reduce", 3, 4, 5])
    for op in OP:
        r(["reduce", VAL, op, VAL], [op, 2, 4])
    # The terminator is already on the stack. Hand it straight to the
    # caller instead of fetching the very same source token a second time.
    for continuation, mode in [
        ("test", "decide"),
        ("arg", "argEnd"),
        ("ret", "returnTo"),
        ("group", "closeGroup"),
    ]:
        r(["post", TOKENS, VAL, continuation], [mode, 2, 3])
    r(["post", TOKENS, VAL, "let", NAMES], ["binding", "?", 3, 5, "stmt"], after=getenv)
    r(["post", TOKENS, VAL, "ignore"], ["stmt"])
    r(["post", TOKENS, VAL, "field", FIELDS, ENV], ["new", 3, 5, 6, "fieldsDone"])
    r(["post", TOKENS, VAL], ["done", 3])
    r(["closeGroup", "rp", VAL], ["got", 3], [take])
    for op, fn in [("add", int.__add__), ("sub", int.__sub__), ("mul", int.__mul__)]:
        for i, x in enumerate(NUM):
            mapping = {y: NUM[fn(j, i)] for j, y in enumerate(NUM) if 0 <= fn(j, i) < len(NUM)}
            if mapping:
                r([op, x, list(mapping)], ["got", (3, mapping)])
    coercible = [*STRING, *INTEGERS, *PTR]
    r(["concat", coercible, coercible], ["new", "pair", 2, 3, "got"])

    # Arguments are evaluated left-to-right, then popped in reverse to a
    # temporary stack. This supports calls nested in argument expressions.
    look(["arguments"], ["nextArg"])
    r(["nextArg", "rp", COUNT[0]], ["call", COUNT[0]], [take])
    r(["nextArg", TOKENS], ["atom", 2, "arg"])
    for c, n in itertools.pairwise(COUNT):
        r(["argEnd", "comma", VAL, c], ["expr", "arg", n, 3], [take])
        r(["argEnd", "rp", VAL, c], ["call", n, 3], [take])
    r(["call", COUNT[0], "Space"], ["new", "Space", "nil", "nil", "got"])
    r(["call", COUNT[1], NUM, "Space"], ["new", "Space", 3, "nil", "got"])
    m.hide("assert.pass")
    r(["call", COUNT[1], TRUTHY, "assert"], ["assert.pass", "got", 3])
    r(["call", COUNT[1], FALSY, "assert"], ["assert.fail", 3])
    r(["call", COUNT[1], [*CONSTANTS, *coercible], "tostring"], ["new", "string", 3, "nil", "got"])
    r(["call", COUNT[1], VAL, "Text"], ["new", "Text", "body", 3, "got"])
    r(["call", COUNT[2], STYLES, VAL, "Text"], ["new", "Text", 3, 4, "got"])
    r(["call", COUNT[1], PTR, ["Row", "Column"]], ["read", 3, "body", 4])
    for kind in ["Row", "Column"]:
        r(["body", "table", ENV, "nil", kind], ["new", kind, 3, "nil", "got"])
    r(["call", COUNT[2], PTR, KEY, "Action"], ["read", 3, "handler", 3, 4])
    actions = bank("action", len(KEY))
    m.hide(actions)
    for k, h in zip(KEY, actions):
        r(["handler", "closure", ENV, FUN, PTR, k], [h, (5, store), "got", k])
    # Only a lexical function may consume arbitrary argument expressions.
    for i, c in enumerate(COUNT[1:], 1):
        r(["call", c, *([VAL] * i), PTR], [(3, args), "call", COUNT[i - 1], *range(4, 4 + i)])
    r(["call", COUNT[0], PTR], ["read", 3, "invoke", "got"])
    for f, j in zip(FUN, enter):
        r(["invoke", "closure", ENV, f], ["switch", "?", 3], after=[push, j, *getenv])
    # Surplus arguments cannot be left for another call to consume.
    # Lua would discard them. Clear the scratch stack at the end of the
    # parameter list (the caller has already bound its own arguments).
    argmarks = list(args.values())
    discard_arg = proj([(["H", argmarks], [(1, const(argmarks, []))])])
    # Save the caller and activate the captured chain.
    callers, getcaller = register("caller", ENV)
    r(["switch", ENV, ENV], [(2, callers), (3, env), "argsOpen"])
    look(["argsOpen"], ["argsLP"])
    look(["argsLP", "lp"], ["formal"], [take])
    r(["formal", "rp"], ["stmt"], [take], [discard_arg] * (len(COUNT) - 1))
    r(["formal", NAMES], ["param", "?", 2], [take], getarg)
    r(["param", VAL, NAMES], ["binding", "?", 2, 3, "moreParams"], after=getenv)
    look(["moreParams"], ["formalSep"])
    look(["formalSep", "comma"], ["formal"], [take])
    r(["formalSep", "rp"], ["stmt"], [take], [discard_arg] * (len(COUNT) - 1))
    look(["ret", VAL], ["returnTo", 2])
    r(["returnTo", "semi", VAL], ["ret", 3], [take])
    # A return exits all active arms of this invocation. The caller
    # stack, not the intervening block environments, supplies the new head.
    r(["returnTo", [*ELSE, *FI], VAL, "block", ENV], ["unwind", 3])
    r(["unwind", VAL, "block", ENV], ["unwind", 2])
    r(["returnTo", END, VAL], ["discard", "?", 3], after=[remove, pop, *getenv])
    r(["unwind", VAL, "got"], ["discard", "?", 2, "got"], after=[remove, pop, *getenv])
    r(["discard", ENV, VAL], ["restore", "?", 3], after=getcaller)
    r(["restore", ENV, VAL, "got"], [(2, env), "got", 3])
    r(["returnTo", "eof", VAL, "main"], ["unwind", 3, "main"])
    r(["unwind", PTR, "main"], ["events", 2])
    r(["unwind", VAL, "main"], ["chunk.done", 2])
    # Handler lookup uses the key value, independently of presentation order.
    next_event = proj([(["H", EVENT], [(1, a.change(rename(EVENT, ["bus." + v for v in KEY])))])])
    r(["events", PTR], ["event", "?", 2], after=[next_event, copy, drop])
    r(["event", "?", PTR], ["call", COUNT[0], 3, "final"])
    for k, h in zip(KEY, actions):
        select = proj(
            [(["H", h], [(1, a.context([([h, stored], [(1, mark)])], visible=[h, *stored]))])]
        )
        r(
            ["event", k, PTR],
            ["call", COUNT[0], "?", "replay", 3],
            before=[select],
            after=[copy, restore],
        )
    r(["replay", VAL, PTR], ["events", 3])

    # Table constructors. A persistent reverse list allows arbitrary field
    # order and permits nodes built in one function to be returned by another.
    look(["fields", ENV], ["fieldStart", 2])
    r(["fieldStart", "rb", ENV, ["Row", "Column", "table"]], ["node", 3, 4], [take])
    for kind in ["Row", "Column", "table"]:
        r(["node", ENV, kind], ["new", kind, 2, "nil", "got"])
    look(["fieldStart", FIELDS[:-1]], ["fieldEq", 2], [take])
    r(["fieldEq", "eq", FIELDS], ["expr", "field", 3], [take])
    r(["fieldStart", TOKENS], ["atom", 2, "field", "child"])
    look(["fieldsDone", PTR], ["fieldEnd", 2])
    r(["fieldEnd", ["comma", "semi"], PTR], ["fields", 3], [take])
    r(["fieldEnd", "rb", PTR], ["fields", 3])

    # Each decision is an inert mark in the execution trace. No jumps
    # occur while pairing delimiters or when a closure is constructed.
    for i, alt, enter_else, leave in zip(IF, ELSE, jump(ELSE), jump(FI)):
        yes, no, bypass = [i + suffix for suffix in (".true.then", ".false.else", ".false.skip")]
        m.hide(yes, no, bypass)
        r(["decide", ["then", "thenElse"], TRUTHY, i], [yes, "scope", "?"], [take], getenv)
        r(["decide", "thenElse", FALSY, i], [no, "scope", "?"], after=[remove, enter_else, *getenv])
        r(["decide", "then", FALSY, i], [bypass, "stmt"], after=[remove, leave])
        r(["statement", alt, "block", ENV], ["leave", "?", 4], after=[remove, leave, *getenv])
    r(["scope", ENV], [(2, env), "stmt", "block", 2])
    r(["statement", FI, "block", ENV], ["leave", "?", 4], [take], getenv)
    r(["leave", ENV, ENV], [(3, env), "stmt"])

    from output import output
    from syntax import syntax

    syntax(m, look, take, remove, OP)
    return output(m, proj, copy, drop, register)
