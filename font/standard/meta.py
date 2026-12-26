"""Metatable storage belongs to the table identity, not to an alias."""

from lex import BUILTINS, CONSTANTS, INTEGERS, SIGNED
from runtime import COUNT, DATA, ENV, FALSY, PTR, VAL


def meta(m, register):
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
    r(["installMeta", ENV, PTR], ["writeIndex", 2, "metaSlot", 3, "got", 3])
    r(["call", COUNT[1], PTR, "getmetatable"], ["indexed", "metaSlot", 3, "visibleMeta"])
    r(["call", COUNT[1], [*SIGNED, *CONSTANTS], "getmetatable"], ["got", "nil"])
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
    r(["got", "nil", ["stringMeta", "convertByMeta"], PTR], ["objectText", "kind.table", 4])
    r(["asText", DATA, DATA, DATA, PTR], ["new", "string", 5, "nil", "got"])
    r(["got", PTR, "stringMeta"], ["indexed", "__tostring", 2, "convertByMeta"])
    r(["got", PTR, "convertByMeta", PTR], ["call", COUNT[1], "?", 2, (4, pointer)], after=fetch)

    # Protected calls use the same call and result paths. Only failures
    # explicitly raised by the machine may become a false result.
    for i, c in enumerate(COUNT[1:], 1):
        r(["call", c, *([VAL] * i), "pcall"], ["call", COUNT[i - 1], *range(3, i + 3), "protected"])
    r(["got", VAL, "protected"], ["received", COUNT[2], 2, "true"])
    r(["call", COUNT[0], "type"], ["raise", "nil"])
    r(["call", COUNT[1], VAL, "error"], ["raise", 3])
    r(["call", COUNT[1], FALSY, "assert", "protected"], ["raise", "nil", "protected"])
    r(["raise", VAL, "protected"], ["received", COUNT[2], 2, "false"])
    r(["raise", VAL], ["runtime.error.raised", 2])
