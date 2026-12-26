"""One lazily initialized table per open library in this Lua state.

The registry is separate from lexical bindings. Its pointers are stable
across calls, even if a local variable hides the global library name.
"""

from lex import LIBRARIES, MEMBERS, METHODS, NUM, SIGNED, SPELL, TOKENS
from runtime import COUNT, DATA, ENV, KEY_STRINGS, PTR, STRING, VAL


def modules(m, register):
    r = m.rule
    names = {SPELL[s]: s for s in LIBRARIES}
    r(["defaultValue", list(names)], ["library", 2])
    text = [*STRING, *PTR]
    ref, fetch = register("target", [*VAL])
    # The argument can be calculated at run time, so use the same byte
    # comparator as ==. Keep it until a module name has matched.
    r(["call", COUNT[1], text, "require"], ["requireFrom", 3, *names])
    r(
        ["requireFrom", text, list(names)],
        ["compare", 2, "?", "testedModule", 2, 3, (3, {k: ref[KEY_STRINGS[k]] for k in names})],
        after=fetch,
    )
    for i, name in enumerate(names):
        r(["sameValue", "testedModule", text, name, *list(names)[i + 1 :]], ["library", name])
    r(["different", "testedModule", text, list(names)], ["requireFrom", 3])
    r(["requireFrom", text], ["unsupported.module", 2])

    # The string metatable belongs to the type, independently of any
    # specific string. Its __index field refers to the same module.
    meta = "stringMetatable"
    r(["call", COUNT[1], STRING, "getmetatable"], ["library", meta, "visibleMeta"])
    r(["call", COUNT[1], STRING, "debug.getmetatable"], ["library", meta])
    r(["call", COUNT[1], [*SIGNED, "true", "false", "nil"], "debug.getmetatable"], ["got", "nil"])
    for fn, suffix in [("getmetatable", ["visibleMeta"]), ("debug.getmetatable", [])]:
        r(["call", COUNT[1], PTR, fn], ["read", 3, "metaReceiver", 3, *suffix])
    r(["metaReceiver", "table", ENV, DATA, PTR], ["indexed", "metaSlot", 5])
    ropes = ["string", "pair", "repetition", "identityString", "delimited"]
    r(["metaReceiver", ropes, DATA, DATA, PTR], ["library", meta])
    r(["metaReceiver", DATA, DATA, DATA, PTR], ["got", "nil"])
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
    r(["call", COUNT[2], ENV, PTR, "debug.setmetatable"], ["installMeta", 3, 4])
    r(["got", PTR, "initStringMeta"], ["new", 2, "__index", "nil", "moduleList", meta])

    slots = [*names, meta]
    stored = {p: "library." + p for p in PTR}
    m.hide(list(stored.values()))
    send = m.a.change({v: [v, ref[p]] for p, v in stored.items()})
    for slot in slots:
        tag = "slot." + slot
        m.hide(tag)
        address = m.a.context(
            [([tag, list(stored.values())], [(1, send)])], visible=[tag, *stored.values()]
        )
        read = m.projection([(["H", tag], [(1, address)])])
        r(["library", slot], ["cached", "?", slot], after=[read, *fetch])
        if slot == meta:
            r(["cached", "?", slot], ["library", SPELL["string"], "initStringMeta"])
        else:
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
                        "minLimit",
                        SPELL["mininteger"],
                        "maxLimit",
                        SPELL["maxinteger"],
                    ]
                )
            if names[slot] == "utf8":
                fields.extend(["utf8Pattern", SPELL["charpattern"]])
            r(["cached", "?", slot], ["moduleList", "nil", *fields, slot])
        r(["moduleReady", PTR, slot], [tag, (2, stored), "got", 2])
    r(["cached", PTR, slots], ["got", 2])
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
    for token, value in [("minLimit", -(1 << 63)), ("maxLimit", (1 << 63) - 1)]:
        digits = [NUM[(value >> (6 * i)) & (15 if i == 10 else 63)] for i in range(11)]
        r(["moduleList", ENV, token], ["packLong", *digits, "limitField", 2])
    for key in [SPELL["mininteger"], SPELL["maxinteger"]]:
        r(["got", PTR, "limitField", ENV, key], ["new", 2, key, 4, "moduleList"])
    r(["moduleList", ENV, slots], ["new", "table", 2, NUM[0], "moduleReady", 3])
