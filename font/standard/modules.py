"""One lazily initialized table per open library in this Lua state.

The registry is separate from lexical bindings. Its pointers are stable
across calls, even if a local variable hides the global library name.
"""

from lex import LIBRARIES, MEMBERS, METHODS, NUM, SPELL, TOKENS
from machine import reorder
from runtime import COUNT, DATA, ENV, FALSY, KEY_STRINGS, PTR, RESULTS, STRING, VAL


def modules(m, register, promote):
    r = m.rule
    names = {SPELL[s]: s for s in LIBRARIES}
    r(["defaultValue", list(names)], ["library", 2])
    text = [*STRING, *PTR]
    ref, fetch = register("target", [*VAL])
    # The argument can be calculated at run time, so use the same byte
    # comparator as ==. Keep it until a module name has matched.
    # Until package.loaded is observable, the registry has only the
    # initially opened libraries. Once exposed, every require consults
    # its actual (possibly modified) table, including for built-ins.
    package, preload, loaded = (SPELL[name] for name in ("package", "preload", "loaded"))
    move = reorder(m, *register("target", DATA), promote)
    exposed = m.projection(
        [
            (
                ["H", "slot." + loaded, "requestModule"],
                [(2, m.a.change({"requestModule": "requestCached"}))],
            )
        ]
    )
    r(["call", COUNT[1], text, "require"], ["requestModule", 3], after=[exposed])
    r(["requestModule", text], ["requireFrom", 2, *names, "_G"])
    names_and_root = [*names, "_G"]
    r(
        ["requireFrom", text, names_and_root],
        [
            "compare",
            2,
            "?",
            "testedModule",
            2,
            3,
            (3, {k: ref[KEY_STRINGS[k]] for k in names_and_root}),
        ],
        after=fetch,
    )
    for i, name in enumerate(names):
        r(["sameValue", "testedModule", text, name, *names_and_root[i + 1 :]], ["library", name])
    r(["different", "testedModule", text, names_and_root], ["requireFrom", 3])
    r(["sameValue", "testedModule", text, "_G"], ["find", "nil", "readBinding", "_ENV"])
    r(["requireFrom", text], ["unsupported.module", 2])

    # The registry owns both tables, even if Lua assigns a new value to
    # package or to one of its fields. There is no filesystem searcher.
    r(["cached", "?", preload], ["moduleList", "nil", preload])
    r(["cached", "?", loaded], ["find", "nil", "readBinding", "_ENV", "loadedRoot"])
    r(
        ["got", PTR, "loadedRoot"],
        [
            "new",
            2,
            "_G",
            "nil",
            "moduleList",
            *[v for key in names for v in ("openModule", key)],
            loaded,
        ],
    )
    for key in names:
        r(["moduleList", ENV, "openModule", key], ["new", "libraryField", key, 2, "moduleList"])
    r(["cached", "?", package], ["library", preload, "initPackage"])
    r(["got", PTR, "initPackage"], ["new", 2, preload, "nil", "packageHead"])
    r(["packageHead", PTR], ["library", loaded, "packageLoaded", 2])
    r(["got", PTR, "packageLoaded", PTR], ["new", 2, loaded, 4, "packagePaths"])
    r(
        ["packagePaths", PTR],
        [
            "moduleList",
            2,
            "emptyString",
            SPELL["path"],
            "emptyString",
            SPELL["cpath"],
            "packageConfig",
            SPELL["config"],
            "finishPackage",
        ],
    )
    for value, key in [
        ("emptyString", "path"),
        ("emptyString", "cpath"),
        ("packageConfig", "config"),
    ]:
        r(["moduleList", ENV, value, SPELL[key]], ["new", value, SPELL[key], 2, "moduleList"])
    r(["moduleList", PTR, "finishPackage"], ["new", "table", 2, NUM[0], "moduleReady", package])

    r(["requestCached", text], ["library", loaded, "loadedName", 2])
    move(["got", PTR, "loadedName", text], ["indexed", 4, 2, "loadedValue", 4, 2])
    r(["got", FALSY, "loadedValue", text, PTR], ["library", preload, "loaderTable", 4, 5])
    r(["got", VAL, "loadedValue", text, PTR], ["got", 2])
    move(["got", PTR, "loaderTable", text, PTR], ["indexed", 4, 2, "loader", 4, 5])
    r(["got", "nil", "loader", text, PTR], ["unsupported.module", 4])
    move(
        ["got", VAL, "loader", text, PTR],
        ["call", COUNT[2], "preloadOrigin", 4, 2, "loaderResult", 4, 5],
    )
    for i, count in enumerate(RESULTS):
        r(
            ["received", count, *([VAL] * i), "loaderResult"],
            ["got", i + 2 if i else "nil", "loaderResult"],
        )
    r(["raise", VAL, "loaderResult", text, PTR], ["raise", 2])
    move(["got", "nil", "loaderResult", text, PTR], ["indexed", 4, 5, "loaderFallback", 4, 5])
    r(["got", "nil", "loaderFallback", text, PTR], ["got", "true", "loaderResult", 4, 5])
    r(["got", VAL, "loaderFallback", text, PTR], ["received", COUNT[2], "preloadOrigin", 2])
    move(
        ["got", VAL, "loaderResult", text, PTR],
        ["writeIndex", 2, 4, 5, "received", COUNT[2], "preloadOrigin", 2],
    )

    # Ordinary tables own individual metatables. For all other Lua
    # types, including heap-backed numbers and ropes, the type selects
    # one state-local slot. A cleared slot must differ from one that has
    # never been initialized (notably for the default string metatable).
    meta = "kind.string"
    basic = [meta, "kind.number", "kind.boolean", "kind.nil", "kind.function", "kind.thread"]
    for fn, suffix in [("getmetatable", ["visibleMeta"]), ("debug.getmetatable", [])]:
        r(["call", COUNT[1], VAL, fn], ["call", COUNT[1], 3, "type", "getTypeMeta", 3, *suffix])
    r(["got", "kind.table", "getTypeMeta", PTR], ["indexed", "metaSlot", 4])
    r(["got", basic, "getTypeMeta", VAL], ["library", 2])
    r(
        ["call", COUNT[2], PTR, VAL, "debug.setmetatable"],
        ["call", COUNT[1], 3, "type", "checkTypeMeta", 3, 4],
    )
    r(["got", "kind.table", "checkTypeMeta", PTR, VAL], ["setTypeMeta", 4, 5])
    r(["got", basic, "checkTypeMeta", PTR, VAL], ["raise", "nil"])
    r(["call", COUNT[2], "nil", VAL, "debug.setmetatable"], ["setTypeMeta", "nil", 4])
    r(["call", COUNT[2], VAL, VAL, "debug.setmetatable"], ["raise", "nil"])
    r(
        ["setTypeMeta", ENV, VAL],
        ["call", COUNT[1], "?", "type", "saveTypeMeta", 2, 3, (3, ref)],
        after=fetch,
    )
    r(["got", "kind.table", "saveTypeMeta", ENV, PTR], ["installMeta", 4, 5])
    # Arithmetic consumes the evaluated operands, in reverse order.
    # Invoke a user-installed handler using the normal closure call path.
    bitops = {
        "bitAnd": "__band",
        "bitOr": "__bor",
        "bitXor": "__bxor",
        "shr": "__shr",
        "shl": "__shl",
    }
    for op, method in bitops.items():
        for right, left in [(STRING, VAL), (VAL, STRING)]:
            r([op, right, left], ["library", meta, "metaOperator", SPELL[method], 2, 3])
    r(
        [
            "post",
            [t for t in TOKENS if t not in ("power", "lp", "ls", "dot", "colon", *METHODS)],
            STRING,
            "complement",
        ],
        ["library", meta, "metaOperator", SPELL["__bnot"], 3, 3],
    )
    for method in [*bitops.values(), "__bnot"]:
        r(["got", PTR, "metaOperator", SPELL[method]], ["indexed", SPELL[method], 2, "bitMethod"])
    r(["got", PTR, "bitMethod", VAL, VAL], ["call", COUNT[2], (2, ref), 4, 5, "?"], after=fetch)
    r(["got", "nil", "bitMethod", VAL, VAL], ["raise", "nil"])
    r(["got", PTR, "initStringMeta"], ["new", 2, "__index", "nil", "moduleList", meta])

    # Allocate wide immutable values on first observation. Fields still
    # exist in the normal chain, including during next() and rawget().
    # The cache uses the same roots as loaded library tables.
    from arithmetic import VALUES

    constants = {
        SPELL["pi"]: 0x3243F6A8885A3,
        SPELL["mininteger"]: -(1 << 63),
        SPELL["maxinteger"]: (1 << 63) - 1,
    }
    for key in constants:
        r(["moduleList", ENV, "numberField", key], ["new", "libraryField", key, 2, "moduleList"])
    r(["got", PTR, "limitField", list(constants)], ["moduleReady", 2, 4])
    r(["got", PTR, "piWord"], ["new", "dyadic", 2, VALUES[-48], "moduleReady", SPELL["pi"]])
    slots = [*constants, *names, *basic, preload, loaded, "randomSlot", "stringAddresses"]
    stored = {p: "library." + p for p in ENV}
    m.hide(list(stored.values()))
    send = m.a.change({v: [v, ref[p]] for p, v in stored.items()})
    m.hide("oldMetaSlot")
    for slot in slots:
        tag = "slot." + slot
        m.hide(tag)
        address = m.a.context(
            [([tag, list(stored.values())], [(1, send)])], visible=[tag, *stored.values()]
        )
        read = m.projection([(["H", tag], [(1, address)])])
        r(["library", slot], ["cached", "?", slot], after=[read, *fetch])
        if slot in basic:
            # Retire the previous tag before installing another association.
            # Its old pointer is then unreachable by the slot projection.
            retire = m.projection([(["H", tag], [(1, m.a.change({tag: "oldMetaSlot"}))])])
            r(
                ["got", slot, "saveTypeMeta", ENV, VAL],
                ["withMeta", tag, (4, stored), "got", 5],
                before=[retire],
            )
        if slot in constants:
            value = constants[slot]
            digits = [NUM[(value >> (6 * i)) & (15 if i == 10 else 63)] for i in range(11)]
            suffix = ["piWord"] if slot == SPELL["pi"] else ["limitField", slot]
            r(["cached", "?", slot], ["packLong", *digits, *suffix])
        elif slot == meta:
            r(["cached", "?", slot], ["library", SPELL["string"], "initStringMeta"])
        elif slot in ["randomSlot", "stringAddresses"]:
            r(["cached", "?", slot], ["moduleList", "nil", slot])
        elif slot in basic:
            r(["cached", "?", slot], ["got", "nil"])
        elif slot not in (package, preload, loaded):
            fields = []
            for fn in MEMBERS:
                lib, field = fn.split(".")
                if names[slot] == lib:
                    fields.extend([fn, SPELL[field]])
            if names[slot] == "math":
                fields.extend(
                    [
                        "positiveInfinity",
                        SPELL["huge"],
                        "numberField",
                        SPELL["pi"],
                        "numberField",
                        SPELL["mininteger"],
                        "numberField",
                        SPELL["maxinteger"],
                    ]
                )
            if names[slot] == "utf8":
                fields.extend(["utf8Pattern", SPELL["charpattern"]])
            r(["cached", "?", slot], ["moduleList", "nil", *fields, slot])
        r(["moduleReady", PTR, slot], [tag, (2, stored), "got", 2])
    r(["cached", ENV, slots], ["got", 2])
    # Build the chain with the same (value,key,next) layout as a Lua
    # constructor, so iteration and subsequent mutations need no special case.
    for name in MEMBERS:
        r(
            ["moduleList", ENV, name, SPELL[name.split(".")[1]]],
            ["new", name, SPELL[name.split(".")[1]], 2, "moduleList"],
        )
    r(
        ["moduleList", ENV, "utf8Pattern", SPELL["charpattern"]],
        ["new", "utf8Pattern", SPELL["charpattern"], 2, "moduleList"],
    )
    r(
        ["moduleList", ENV, "positiveInfinity", SPELL["huge"]],
        ["new", "positiveInfinity", SPELL["huge"], 2, "moduleList"],
    )
    r(["moduleList", ENV, slots], ["new", "table", 2, NUM[0], "moduleReady", 3])
