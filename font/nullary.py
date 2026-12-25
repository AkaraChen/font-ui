"""One branch-assigned zero-argument local function.

Keep the target and call sites out of ordinary scalar propagation. A saved
constant or immutable arm-local is only returned at an actual invocation.
"""

from string import digits

from machine import group, key


def bind(m, names):
    decl = m.array("zeroDeclared", len(names))
    dest = m.array("zeroTarget", len(names))
    head = m.mark("zeroBody")
    use = m.mark("zeroUse")
    values = ["kwnil", "kwfalse", "kwtrue", *map(key, digits)]
    code = m.array("zeroReturn", len(values))
    m.lookup("EmptyParams", [f"sub k61 openFunction k40 k41 by {head};"])
    m.lookup("ZeroDeclaration", [f"sub kwlocal {group(names)}' k61 kwnil by {group(decl)};"])
    # The slot must have a nil initializer in this chunk. Only lock the
    # name on an assignment, not on unrelated reads of the nil binding.
    candidate = m.array("zeroCandidate", len(names))
    m.lookup("ZeroCandidate", [f"sub {group(names)}' {head} by {group(candidate)};"])
    m.lookup("ZeroLink", [f"sub {group(candidate)} by {group(dest)};"], feature=None)
    m.lookup("ZeroRead", [f"sub {group(names)} by {use};"], feature=None)
    for i, (ident, declared, target, keyname) in enumerate(zip(names, decl, dest, candidate)):
        m.lookup(
            f"ZeroBind{i}",
            [
                f"sub [{declared} {target}] {keyname}' lookup ZeroLink;",
                f"sub {target} {ident}' lookup ZeroRead;",
            ],
            [ident, declared, target, keyname, "closeDo"],
        )
    m.lookup("RestoreNil", [f"sub {group(decl)} by {group(names)};"])
    m.lookup(
        "ZeroSlot",
        [
            *[f"ignore sub {d} {d}';" for d in dest],
            f"sub {group(dest)} {group(dest)}' by {m.mark('zeroConflict')};",
        ],
        dest,
    )
    capture = m.mark("zeroCapture")
    m.lookup("ZeroReturn", [f"sub {head} kwreturn' {group(values)} closeFunction by {capture};"])
    m.lookup(
        "ZeroCapture", [f"sub {capture} {v} closeFunction by {g};" for v, g in zip(values, code)]
    )
    return dest, code, values


def choose(m, arms, code):
    # The ordinary branch condition has now resolved. Only live stores
    # get to supply a return value to users after the join.
    cells = code[1]
    dead = m.mark("zeroInactive")
    m.lookup(
        "SkipClosure",
        [f"sub [skipThen skipElse] {group(cells)}' by {dead};"],
        [*arms, *cells, dead],
    )
    m.lookup(
        "CallZero",
        [f"sub {g} zeroUse' by {out};" for g, out in zip(cells, m.array("zeroInvoke", len(cells)))],
        [*cells, "zeroUse"],
    )
    m.lookup("ZeroResult", [f"sub zeroInvoke{i} k40 k41 by {v};" for i, v in enumerate(code[2])])


def enter(advance, code):
    advance(["execThen", "execArmAssert"], code[0], "execClosure")
    advance(["execClosure"], ["zeroBody"], "execClosureBody")
    advance(["execClosureBody"], code[1], "execThen")
