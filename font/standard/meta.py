"""Metatable storage belongs to the table identity, not to an alias."""

import itertools

from lex import BUILTINS, CONSTANTS, INTEGERS, SIGNED
from runtime import COUNT, DATA, ENV, FALSY, NAMES, PTR, RESULTS, SPECIAL, STRING, VAL


def meta(m, register, promote, remove, pop, env, getenv, getcaller):
    r = m.rule
    pointer, fetch = register("target", PTR)
    # A private key cannot collide with any user key. Consult an old
    # table's protection field before replacing it, including with nil.
    r(
        ["call", COUNT[2], ENV, PTR, "setmetatable"],
        ["indexed", "metaSlot", "?", "maySet", 3, 4, (4, pointer)],
        after=fetch,
    )
    r(["got", "nil", "maySet", ENV, PTR], ["installMeta", 4, 5])
    r(["got", PTR, "maySet"], ["indexed", "__metatable", 2, "protect"])
    r(["got", "nil", "protect", ENV, PTR], ["installMeta", 4, 5])
    r(["got", VAL, "protect", ENV, PTR], ["raise", "nil"])
    m.hide("withMeta")
    r(["installMeta", ENV, PTR], ["withMeta", "writeIndex", 2, "metaSlot", 3, "got", 3])
    access(m, register, promote)
    r(["got", "nil", "visibleMeta"], ["got", "nil"])
    r(["got", PTR, "visibleMeta"], ["indexed", "__metatable", 2, "getProtected", 2])
    r(["got", "nil", "getProtected", PTR], ["got", 4])
    r(["got", VAL, "getProtected", PTR], ["got", 2])

    r(["call", COUNT[1], PTR, "tostring"], ["read", 3, "asText", 3])
    r(["asText", "table", ENV, DATA, PTR], ["indexed", "metaSlot", 5, "stringMeta", 5])
    # Identities are stable across aliases. Keep built-in function
    # numbers in a disjoint range, separate from Lua closures.
    r(
        ["asText", ["thread", "dead", "busy", "asleep"], DATA, DATA, PTR],
        ["objectText", "kind.thread", 5],
    )
    r(["asText", "closure", DATA, DATA, PTR], ["objectText", "kind.function", 5])
    r(["call", COUNT[1], BUILTINS, "tostring"], ["objectText", "kind.function", 3])
    identity = dict(zip(PTR + BUILTINS, INTEGERS))
    r(
        ["objectText", ["kind.table", "kind.function", "kind.thread"], PTR + BUILTINS],
        ["new", "identityString", 2, (3, identity), "got"],
    )
    r(["got", "nil", "stringMeta", PTR], ["objectText", "kind.table", 4])
    r(["asText", DATA, DATA, DATA, PTR], ["new", "string", 5, "nil", "got"])
    # Both fields are raw metatable reads. Preserve the original pointer
    # across __name lookup so changing a name never conflates two objects.
    r(["got", PTR, "stringMeta"], ["indexed", "__tostring", 2, "convertByMeta", 2])
    r(["got", "nil", "convertByMeta", PTR], ["indexed", "nameField", 4, "metaTypeName"])
    r(["got", VAL, "metaTypeName", PTR], ["call", COUNT[1], 2, "type", "nameKind", 2, 4])
    r(
        ["got", "kind.string", "nameKind", VAL, PTR],
        ["new", "identityString", 4, (5, identity), "got"],
    )
    r(["got", VAL, "nameKind", VAL, PTR], ["objectText", "kind.table", 5])
    method = [*PTR, *BUILTINS]
    r(
        ["got", method, "convertByMeta", PTR, PTR],
        ["call", COUNT[1], "?", 2, "stringResult", (5, pointer)],
        after=fetch,
    )
    r(["got", VAL, "stringResult"], ["call", COUNT[1], 2, "type", "checkText", 2])
    r(["got", "kind.string", "checkText", VAL], ["got", 4])
    r(["got", "kind.number", "checkText", VAL], ["new", "string", 4, "nil", "got"])
    r(["got", VAL, "checkText", VAL], ["raise", "invalidText"])
    r(["raise", VAL, "stringResult"], ["raise", 2])

    # Protected calls use the same call and result paths. Only failures
    # explicitly raised by the machine may become a false result.
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["call", c, *([VAL] * i), "pcall"],
            ["call", RESULTS[i - 1], *range(3, i + 3), "protected"],
        )
    # xpcall forwards the supplied argument vector and preserves the
    # handler as a Lua value while the callee runs or suspends.
    send, transfer = register("target", VAL)
    for i, c in enumerate(RESULTS[:-2]):
        tail = [VAL] * i
        n = RESULTS[i + 2]
        r(
            ["call", n, *tail, [*BUILTINS, *PTR], VAL, "xpcall"],
            ["call", c, *range(3, i + 3), "?", "xprotected", 3 + i, (4 + i, send)],
            after=transfer,
        )
        r(["call", n, *tail, VAL, VAL, "xpcall"], ["raise", "handlerExpected"])
    r(["call", RESULTS[1], VAL, "xpcall"], ["raise", "handlerExpected"])
    r(["call", RESULTS[0], "xpcall"], ["raise", "handlerExpected"])
    for i, c in enumerate(RESULTS[:-1]):
        r(
            ["received", c, *([VAL] * i), "xprotected", VAL],
            ["received", RESULTS[i + 1], *range(3, i + 3), "true"],
        )
    r(["got", VAL, "xprotected", VAL], ["received", COUNT[2], 2, "true"])
    r(["raise", VAL, "xprotected", VAL], ["call", COUNT[1], 2, 4, "handling", 4, INTEGERS[1]])
    r(["got", VAL, "handling", VAL, INTEGERS], ["received", COUNT[2], 2, "false"])
    # A handler that raises invokes the same handler on the new error.
    # Lua 5.5 ldo.h and lstate.c reserve 10% above LUAI_MAXCCALLS
    # for the overflow handler. This counts message-handler recursion,
    # separate from the finite bank of saved source cursors.
    limit = 200
    ceiling = limit * 11 // 10
    depths = INTEGERS[1 : limit - 1] + INTEGERS[limit : ceiling - 1]
    inc = {g: INTEGERS[i + 1] for i, g in enumerate(INTEGERS[:-1])}
    r(
        ["raise", VAL, "handling", VAL, INTEGERS[limit - 1]],
        ["call", COUNT[1], "stackOverflow", 4, "handling", 4, INTEGERS[limit]],
    )
    r(["raise", VAL, "handling", VAL, depths], ["call", COUNT[1], 2, 4, "handling", 4, (5, inc)])
    r(
        ["raise", VAL, "handling", VAL, INTEGERS[ceiling - 1]],
        ["received", COUNT[2], "handlingFailed", "false"],
    )
    r(["call", COUNT[2], VAL, CONSTANTS, "string.find"], ["raise", "stringExpected"])
    r(["got", VAL, "protected"], ["received", COUNT[2], 2, "true"])
    for i, count in enumerate(RESULTS):
        for callee, error in (([*SIGNED, *SPECIAL], "callNumber"), ("nil", "callNil")):
            call = ["call", count, *([VAL] * i), callee]
            # pcall and xpcall invoke their target inside the C frame.
            # Its name cannot be inferred from the outer Lua call site.
            r([*call, ["protected", "xprotected"]], ["raise", error, 4 + i])
            r([*call, "methodReceiver", PTR], ["badCall", error])
            r(call, ["badCall", error])
    r(["call", COUNT[0], "type"], ["raise", "nil"])
    r(["call", COUNT[0], "error"], ["raise", "noErrorObject"])
    r(["call", COUNT[2], INTEGERS[0], VAL, "error"], ["raise", 4])
    r(["call", COUNT[2], INTEGERS, PTR, "error"], ["raise", 4])
    r(["call", COUNT[1], "nil", "error"], ["raise", "noErrorObject"])
    r(["call", COUNT[1], VAL, "error"], ["raise", 3])
    r(["raise", VAL, "protected"], ["received", COUNT[2], 2, "false"])
    # Unwind only known continuations. A stuck VM state cannot
    # masquerade as an exception caught by pcall.
    from lex import FOR, REPEAT, WHILE
    from loops import BOUNDS

    r(["raise", VAL, ["ignore", "ret", "group", "negate", "firstHook", "ignoreHook"]], ["raise", 2])
    r(["raise", VAL, "methodReceiver", PTR], ["raise", 2])
    # A failed right operand abandons the pending left operand too.
    r(
        [
            "raise",
            VAL,
            [
                "add",
                "sub",
                "mul",
                "divide",
                "mod",
                "floorDiv",
                "power",
                "concat",
                "equal",
                "unequal",
                "lt",
                "gt",
                "le",
                "ge",
                "shl",
                "shr",
                "bitAnd",
                "bitOr",
                "bitXor",
            ],
            VAL,
        ],
        ["raise", 2],
    )
    r(["raise", VAL, ["let", "set"], NAMES], ["raise", 2])
    r(["raise", VAL, "block", ENV], ["raise", 2])
    r(["raise", VAL, "retry", REPEAT], ["raise", 2])
    r(["raise", VAL, "again", WHILE], ["raise", 2])
    r(["raise", VAL, "advance", BOUNDS, BOUNDS, BOUNDS, NAMES, FOR], ["raise", 2])
    r(["raise", VAL, "got"], ["errorFrame", "?", 2], after=[remove, pop, *getenv])
    r(["errorFrame", ENV, VAL], ["errorCaller", "?", 3], after=getcaller)
    r(["errorCaller", ENV, VAL], [(2, env), "raise", 3])
    for i, c in enumerate(RESULTS):
        # An error in argument evaluation aborts this application before
        # the callee can run. Discard only the already evaluated values.
        r(["raise", VAL, "arg", c, *([VAL] * i), VAL], ["raise", 2])
        r(["raise", VAL, "returnMore", c, *([VAL] * i)], ["raise", 2])


def access(m, register, promote):
    """Resolve missing keys without changing rawget, rawset or next."""
    from machine import reorder
    from runtime import KEY_STRINGS

    r = m.rule
    bus, fetch = register("target", DATA)
    move = reorder(m, bus, fetch, promote)
    keys = [*VAL, *KEY_STRINGS]
    present = [g for g in VAL if g != "nil"]
    r(["metaRead", keys, PTR, "lvalue"], ["indexed", 2, 3, "lvalue"])
    move(["metaRead", keys, PTR], ["read", 3, "readTarget", 2, 3])
    r(["readTarget", "table", ENV, DATA, keys, PTR], ["seekEntry", 3, 5, "getMissing", 5, 6])
    r(["readTarget", DATA, DATA, DATA, keys, PTR], ["basicIndex", 5, 6])
    move(["basicIndex", keys, VAL], ["call", COUNT[1], 3, "debug.getmetatable", "getMeta", 2, 3])
    r(["got", present, "getMissing", keys, PTR], ["got", 2])
    move(["metaWrite", VAL, keys, PTR], ["indexed", 3, 4, "setMissing", 3, 4, 2])
    move(["got", present, "setMissing", keys, PTR, VAL], ["writeIndex", 6, 4, 5])
    for mode, name in [("get", "__index"), ("set", "__newindex")]:
        move(
            ["got", "nil", mode + "Missing", keys, PTR],
            ["indexed", "metaSlot", 5, mode + "Meta", 4, 5],
        )
        r(["got", PTR, mode + "Meta"], ["indexed", name, 2, mode + "Hook"])
        r(["got", PTR, mode + "Hook"], ["read", 2, "indexHook", mode, 2])
        r(
            ["indexHook", "closure", DATA, DATA, mode, PTR, list(KEY_STRINGS)],
            [mode + "Invoke", 6, (7, KEY_STRINGS)],
        )
        r(["indexHook", "closure", DATA, DATA, mode, PTR, VAL], [mode + "Invoke", 6, 7])
        r(
            ["got", BUILTINS, mode + "Hook", list(KEY_STRINGS)],
            [mode + "Invoke", 2, (4, KEY_STRINGS)],
        )
        r(["got", BUILTINS, mode + "Hook", VAL], [mode + "Invoke", 2, 4])
    r(["got", "nil", ["getMeta", "getHook"], keys, PTR], ["got", "nil"])
    r(["got", "nil", ["getMeta", "getHook"], keys, VAL], ["raise", "nil"])
    move(
        ["indexHook", "table", ENV, DATA, "get", PTR, keys, [v for v in VAL if v not in PTR]],
        ["metaRead", 7, 6],
    )
    move(
        ["indexHook", "table", ENV, DATA, "set", PTR, keys, [v for v in VAL if v not in PTR], VAL],
        ["metaWrite", 9, 7, 6],
    )
    move(["got", "nil", ["setMeta", "setHook"], keys, PTR, VAL], ["writeIndex", 6, 4, 5])
    # Only table-to-table delegation is a pure walk. Keep one checkpoint
    # per walk, doubling the distance to the next checkpoint (Brent).
    # Encountering the very same table again proves a cycle. Finish the
    # walk at a function handler, which may mutate the chain on its own.
    one, zero = INTEGERS[1], INTEGERS[0]
    double = {n: INTEGERS[min(2 * i, len(INTEGERS) - 1)] for i, n in enumerate(INTEGERS)}
    dec = dict(zip(INTEGERS[1:], INTEGERS))
    renew = {n: dec[v] for n, v in double.items() if n != zero}
    for mode in ("get", "set"):
        start, check, link = mode + "Chain", mode + "Check", mode + "Link"
        write = mode == "set"
        move(
            ["indexHook", "table", ENV, DATA, mode, PTR, keys, PTR, *([VAL] if write else [])],
            [start, 6, 7, 9 if write else "nil", 8],
        )
        move(
            [start, PTR, keys, VAL, PTR, link, PTR, INTEGERS, INTEGERS],
            ["compare", 2, 7, check, 2, 3, 4, 7, 8, 9],
        )
        move([start, PTR, keys, VAL, PTR], ["compare", 2, 5, check, 2, 3, 4, 5, zero, one])
        r(
            ["sameValue", check, PTR, keys, VAL, PTR, INTEGERS, INTEGERS],
            ["raise", mode + "LoopError"],
        )
        target = ["metaWrite", 5, 4, 3] if write else ["metaRead", 4, 3]
        move(
            ["different", check, PTR, keys, VAL, PTR, zero, INTEGERS[1:]],
            [*target, link, 3, (8, renew), (8, double)],
        )
        move(
            ["different", check, PTR, keys, VAL, PTR, INTEGERS[1:], INTEGERS],
            [*target, link, 6, (7, dec), 8],
        )
        r(["raise", VAL, link, PTR, INTEGERS, INTEGERS], ["raise", 2])
    r(["got", VAL, "getLink", PTR, INTEGERS, INTEGERS], ["got", 2])
    r(["setLink", PTR, INTEGERS, INTEGERS], [])
    r(["raise", VAL, "stmt"], ["raise", 2])
    callables = [*PTR, *BUILTINS]
    move(["getInvoke", callables, VAL, VAL], ["call", COUNT[2], 3, 4, 2, "firstHook"])
    move(["setInvoke", callables, VAL, VAL, VAL], ["call", COUNT[3], 5, 3, 4, 2, "ignoreHook"])
    r(["got", VAL, "firstHook"], ["got", 2])
    r(["got", VAL, "ignoreHook"], [])


def operators(m, register, promote, args):
    """Metamethods are looked up at reduction time, left operand first.
    Raw comparisons used by the table implementation never enter here."""
    from lex import METHODS, SPELL, TOKENS
    from machine import reorder
    from runtime import KEY_STRINGS, TRUTHY

    r = m.rule
    bus, fetch = register("target", DATA)
    move = reorder(m, bus, fetch, promote)
    handlers = {
        "equal": "eq",
        "unequal": "eq",
        "lt": "lt",
        "le": "le",
        "concat": "concat",
        "add": "add",
        "sub": "sub",
        "mul": "mul",
        "power": "pow",
        "divide": "div",
        "floorDiv": "idiv",
        "mod": "mod",
        "bitAnd": "band",
        "bitOr": "bor",
        "bitXor": "bxor",
        "shr": "shr",
        "shl": "shl",
    }
    names = {op: SPELL["__" + k] for op, k in handlers.items()}
    ops = list(names)
    eq = ["equal", "unequal"]
    methods = [*PTR, *BUILTINS]
    # Avoid heap reads for numeric operands or programs without metatables.
    candidates = [*ops, "gt", "ge"]
    enter = m.a.change({op: ["hookBinary", op] for op in candidates})
    primitives = [*CONSTANTS, *BUILTINS, "mainThread"]
    receivers = [*PTR, *primitives]
    route = m.projection(
        [
            (["H", candidates, receivers], [(1, enter)]),
            (["H", candidates, VAL, receivers], [(1, enter)]),
        ]
    )
    enabled = m.projection([(["H", "withMeta"], [(0, route)])])
    for op, other in (("gt", "lt"), ("ge", "le")):
        move(["hookBinary", op, VAL, VAL], ["hookBinary", other, 4, 3])
    # __eq applies only to distinct tables. Check identity before invoking
    # either handler, and preserve the ordinary primitive and string path.
    move(["hookBinary", eq, PTR, PTR], ["compare", 3, 4, "eqRaw", 2, 3, 4])
    for op in eq:
        r(["hookBinary", op, VAL, VAL], [op, 3, 4])
    r(["sameValue", "eqRaw", eq, PTR, PTR], ["sameValue", 3])
    move(["different", "eqRaw", eq, PTR, PTR], ["read", 5, "eqLeft", 3, 4, 5])
    move(["eqLeft", "table", ENV, DATA, eq, PTR, PTR], ["read", 6, "eqRight", 5, 6, 7])
    r(["eqRight", "table", ENV, DATA, eq, PTR, PTR], ["leftTable", 5, 6, 7])
    for step in ("eqLeft", "eqRight"):
        r([step, DATA, DATA, DATA, eq, PTR, PTR], ["different", 5])
    # The same operation may see an integer in a single glyph or a
    # heap-backed number. Check both kinds before looking up a handler.
    immediate = [*SIGNED, *SPECIAL]
    numeric = ["decimalValue", "scientific", "ratio", "wideNumber", "longBits", "longFraction"]
    nonnumeric = ["thread", "asleep", "dead", "busy", "closure"]
    move(["hookBinary", ops, PTR, immediate], ["read", 3, "rightKind", 2, 3, 4])
    r(["rightKind", numeric, DATA, DATA], ["noMethod"])
    r(["rightKind", DATA, DATA, DATA], ["leftNumber"])
    move(["hookBinary", ops, VAL, PTR], ["read", 4, "tryLeft", 2, 3, 4])
    # Same-type numeric arithmetic keeps its primitive semantics. When
    # another operand requires dispatch, try the left type first.
    direct = [*primitives, *SIGNED, *SPECIAL]
    move(
        ["hookBinary", ops, VAL, direct],
        ["call", COUNT[1], 4, "debug.getmetatable", "leftMeta", 2, 3, 4],
    )
    r(["hookBinary", ops, VAL, VAL], ["rightSide", 2, 3, 4])
    r(["tryLeft", "table", ENV, DATA], ["leftTable"])
    r(["tryLeft", numeric, DATA, DATA, ops, [*immediate, *STRING], PTR], ["noMethod", 5, 6, 7])
    move(["tryLeft", numeric, DATA, DATA, ops, PTR, PTR], ["read", 6, "rightKind", 5, 6, 7])
    r(["tryLeft", numeric, DATA, DATA], ["leftNumber"])
    r(["leftNumber", ops, VAL, VAL], ["library", "kind.number", "leftMeta", 2, 3, 4])
    move(
        ["tryLeft", nonnumeric, DATA, DATA, ops, VAL, PTR],
        ["call", COUNT[1], 7, "debug.getmetatable", "leftMeta", 5, 6, 7],
    )
    r(["tryLeft", DATA, DATA, DATA], ["rightSide"])
    move(["leftTable", ops, VAL, PTR], ["indexed", "metaSlot", 4, "leftMeta", 2, 3, 4])
    move(["rightSide", ops, PTR, VAL], ["read", 3, "tryRight", 2, 3, 4])
    move(
        ["rightSide", ops, direct, VAL],
        ["call", COUNT[1], 3, "debug.getmetatable", "rightMeta", 2, 3, 4],
    )
    r(["rightSide", ops, VAL, VAL], ["noMethod", 2, 3, 4])
    move(
        ["tryRight", "table", ENV, DATA, ops, PTR, VAL],
        ["indexed", "metaSlot", 6, "rightMeta", 5, 6, 7],
    )
    move(
        ["tryRight", [*numeric, *nonnumeric], DATA, DATA, ops, PTR, VAL],
        ["call", COUNT[1], 6, "debug.getmetatable", "rightMeta", 5, 6, 7],
    )
    r(["tryRight", DATA, DATA, DATA], ["noMethod"])
    for side, fallback in (("left", "rightSide"), ("right", "noMethod")):
        move(["got", PTR, side + "Meta", ops], ["indexed", (4, names), 2, side + "Method", 4])
        r(["got", "nil", [side + "Meta", side + "Method"]], [fallback])
        move(
            ["got", methods, side + "Method", ops, VAL, VAL],
            ["call", COUNT[2], 5, 6, 2, "hookValue", 4],
        )
        r(
            ["got", [*SIGNED, *SPECIAL], side + "Method", ops, VAL, VAL],
            ["failedBinary", 4, "callNumber"],
        )
    # A rejected binary handler has its own function name. Recover
    # it from the dispatched metamethod, even if > reversed operands.
    method_name = {op: KEY_STRINGS[key] for op, key in names.items()}
    call_errors = ["callNumber", "callTable"]
    r(
        ["failedBinary", ops, call_errors],
        ["call", COUNT[2], INTEGERS[3], (2, method_name), "string.sub", "failedBinaryName", 3],
    )
    r(
        ["got", [*STRING, *PTR], "failedBinaryName", call_errors],
        ["new", "pair", 2, "metamethodCall", "badCallMid", 4],
    )
    # After declining __concat, reject invalid values at reduction
    # time, before a lazy pair can escape to user code.
    text = [*STRING, *SIGNED, *SPECIAL]
    both = ["kind.string", "kind.number"]
    bad_kind = {
        "kind." + kind.lower(): "concat" + kind
        for kind in ["Function", "Table", "Thread", "Boolean", "Nil"]
    }
    err = list(bad_kind)
    move(["concat", VAL, PTR], ["call", COUNT[1], 3, "type", "checkConcatLeft", 2, 3])
    r(["got", both, "checkConcatLeft", VAL, PTR], ["concatRight", 4, 5])
    invalid = [
        ("Boolean", ["true", "false"]),
        ("Nil", "nil"),
        ("Function", BUILTINS),
        ("Thread", "mainThread"),
    ]
    for kind, glyphs in invalid:
        r(["concat", VAL, glyphs], ["raise", "concat" + kind])
    for state in ("concat", "concatRight"):
        r([state, PTR, VAL], ["call", COUNT[1], 2, "type", "checkConcatRight", 2, 3])
        for kind, glyphs in invalid:
            r([state, glyphs, VAL], ["raise", "concat" + kind])
    r(["got", both, "checkConcatRight", PTR, VAL], ["new", "pair", 4, 5, "got"])
    r(["concatRight", text, PTR], ["new", "pair", 2, 3, "got"])
    r(["got", err, ["checkConcatLeft", "checkConcatRight"], VAL, VAL], ["raise", (2, bad_kind)])
    # These states are reached only after the metamethod lookup has
    # declined the operation, or when no metatable was installed.
    for state in ("decimalLeftOp", "decimalOp"):
        r(
            [
                state,
                "table",
                ENV,
                DATA,
                SIGNED,
                ["add", "sub", "mul", "mod", "divide", "power", "floorDiv"],
            ],
            ["raise", "tableArithmetic"],
        )
    for state in ("decimalHead", "decimalTail"):
        r(
            [state, "table", ENV, DATA, [*PTR, *SIGNED], SIGNED, ["lt", "gt", "le", "ge"]],
            ["raise", "invalidCompare"],
        )
    r(["noMethod", eq, VAL, VAL], ["different", 2])
    r(["noMethod", ops, VAL, VAL], [2, 3, 4])
    r(["got", TRUTHY, "hookValue", eq], ["sameValue", 4])
    r(["got", FALSY, "hookValue", eq], ["different", 4])
    r(["got", TRUTHY, "hookValue", ["lt", "le"]], ["got", "true"])
    r(["got", FALSY, "hookValue", ["lt", "le"]], ["got", "false"])
    r(["got", VAL, "hookValue", ops], ["got", 2])

    suffix = [
        t
        for t in TOKENS
        if t
        not in (
            "power",
            "widePart",
            "binaryPlaces",
            "roundPlaces",
            "hexPrecision",
            "binaryUp",
            "binaryDown",
            "decimalPart",
            "scaleUp",
            "scaleDown",
            "lp",
            "ls",
            "dot",
            "colon",
            *METHODS,
        )
    ]
    for op, name in [("lengthOf", "__len"), ("neg", "__unm"), ("complement", "__bnot")]:
        field = SPELL[name]
        r(["post", suffix, PTR, op], ["read", 3, "unaryReceiver", field, 3])
        r(
            ["unaryReceiver", "table", ENV, DATA, field, PTR],
            ["indexed", "metaSlot", 6, "unaryMeta", field, 6],
        )
        if op == "lengthOf":
            r(
                ["post", suffix, direct, op],
                ["call", COUNT[1], 3, "debug.getmetatable", "unaryMeta", field, 3],
            )
            r(
                ["unaryReceiver", [*numeric, *nonnumeric], DATA, DATA, field, PTR],
                ["call", COUNT[1], 6, "debug.getmetatable", "unaryMeta", field, 6],
            )
        r(["got", PTR, "unaryMeta", field], ["indexed", field, 2, "unaryMethod", field])
        move(["got", methods, "unaryMethod", field, VAL], ["call", COUNT[2], 5, 5, 2, "firstHook"])
        if op == "lengthOf":
            for ids, error in [([*SPECIAL, *SIGNED], "lengthNumber"), (BUILTINS, "lengthFunction")]:
                r(["got", "nil", ["unaryMeta", "unaryMethod"], field, ids], ["raise", error])
            r(
                ["got", "nil", ["unaryMeta", "unaryMethod"], field, PTR],
                ["call", COUNT[1], 5, "rawlen"],
            )
            r(["unaryReceiver", DATA, DATA, DATA, field, PTR], ["sizeOf", 2, 3, 4, 6])
        elif op == "neg":
            r(["unaryReceiver", DATA, DATA, DATA, field, PTR], ["negNumber", 2, 3, 4])
        else:
            r(["unaryReceiver", DATA, DATA, DATA, field, PTR], ["expandBits", 6, "invertBits"])

    # Arguments already live in reverse order on the caller's hidden
    # stack. The table itself becomes the first formal of __call.
    depth = INTEGERS[1:16]
    _, getarg = register("arg", VAL)
    r(
        ["invoke", "table", ENV, DATA, PTR, "got"],
        [(5, args), "indexed", "metaSlot", 5, "callMeta", depth[0]],
    )
    r(["got", PTR, "callMeta", depth], ["indexed", SPELL["__call"], 2, "callMethod", 4])
    r(["got", PTR, "callMethod", depth], ["read", 2, "methodInfo", 2, 4])
    r(["methodInfo", "table", ENV, DATA, PTR, depth[-1]], ["badMethod", "callChainError"])
    r(
        ["methodInfo", "table", ENV, DATA, PTR, depth[:-1]],
        [(5, args), "indexed", "metaSlot", 5, "callMeta", (6, dict(itertools.pairwise(depth)))],
    )
    from lex import FUN

    r(["methodInfo", "closure", ENV, FUN, PTR, depth], ["callViaTable", 3, 4, 5, 6])
    r(["methodInfo", DATA, DATA, DATA, PTR, depth], ["invoke", 2, 3, 4, 5, "got"])
    # Pack accepts the complete open vector, including a long prefix of
    # table receivers. Other builtins consume the usual fixed call frame.
    r(["got", "table.pack", "callMethod", depth], ["collectPack", "nil", INTEGERS[0]])
    r(["got", BUILTINS, "callMethod", depth], ["methodArgs", "?", COUNT[0], 2], after=getarg)
    for i, c in enumerate(COUNT):
        r(["methodArgs", "?", c], ["call", 3])
        if i + 1 < len(COUNT):
            r(["methodArgs", VAL, c], ["methodArgs", "?", COUNT[i + 1], 2], after=getarg)
    for state in ["callMeta", "callMethod"]:
        r(["got", VAL, state, depth], ["badMethod", "callTable"])
    # Drop every saved argument before a protected call can catch the
    # error and invoke a new closure.
    r(["badMethod", VAL], ["clearMethod", "?", 2], after=getarg)
    r(["clearMethod", "?", "callTable", "hookValue", ops], ["failedBinary", 5, "callTable"])
    r(["clearMethod", "?"], ["raise"])
    r(["clearMethod", VAL], ["badMethod"])
    return enabled
