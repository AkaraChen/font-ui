"""Simultaneous local declarations with atom and function-valued RHSs.

Mark the whole RHS before linking any subsequent occurrence to a new slot.
Only after ordinary loads (e.g. a previous global write) do we snapshot
each value and dispatch the references, including callable ones.
"""

from string import digits

from machine import group, key

LIMIT = 8
FIELDS = [("string", "format"), ("math", "floor"), ("table", "unpack"), ("io", "write")]
WORDS = ["type", "floor", "table", "unpack", "io", "write"]


def declare(m, head):
    names = [*head, "kwprint", "kwassert", "kwtype", *["kw" + field for _, field in FIELDS]]
    methods = m.array("libraryFn", len(FIELDS))
    m.lookup(
        "FieldFunction",
        [f"sub kw{lib} k46 kw{field} by {g};" for (lib, field), g in zip(FIELDS, methods)],
    )
    functions = ["kwprint", "kwassert", "kwtype", *methods]
    values = ["kwnil", "kwtrue", "kwfalse", *map(key, digits), *functions]
    # A right-hand name can also resolve to an earlier scalar binding.
    inputs = list(dict.fromkeys([*values, *head]))
    start = m.mark("localList")
    equal = m.mark("listEquals")
    valid = m.mark("listMatched")
    lhs = [m.array(f"bind{i}x", len(names)) for i in range(LIMIT)]
    rhs = [m.array(f"source{i}x", len(inputs)) for i in range(LIMIT)]
    m.lookup(
        "ListStart",
        [
            f"ignore sub kwlocal' {group(names)} k44 {group(names)} k61 seedStart;",
            f"sub kwlocal' {group(names)} k44 by {start};",
        ],
    )
    m.lookup("OneList", [f"sub {start} {start}' by bad;"], [start])
    rules = [f"sub {start} {group(names)}' by {group(lhs[0])};"]
    for i in range(1, LIMIT):
        rules += [
            f"sub {group(lhs[i - 1])} k44 {group(names)}' by {group(lhs[i])};",
            f"sub {group(lhs[i])} k61' by {equal};",
        ]
    rules.append(f"sub {equal} {group(inputs)}' by {group(rhs[0])};")
    for i in range(1, LIMIT):
        rules.append(f"sub {group(rhs[i - 1])} k44 {group(inputs)}' by {group(rhs[i])};")
    m.lookup("ListOperands", rules)
    # A short or long list has no execution transition. Multiple returns
    # (randomseed) use their own two-lane path.
    matching = []
    for i in range(1, LIMIT):
        expected = " k44 ".join(map(group, rhs[: i + 1]))
        matching.append(f"sub {group(lhs[i])} {equal}' {expected} by {valid};")
    m.lookup("ListArity", matching)
    slots = m.array("boundSlot", LIMIT)
    for i, slot in enumerate(slots):
        m.lookup(f"Slot{i}", [f"sub {group(names)} by {slot};"], feature=None)
    for n, name in enumerate(names):
        column = [bank[n] for bank in lhs]
        m.lookup(
            f"Alias{n}",
            [f"sub {label} {name}' lookup Slot{i};" for i, label in enumerate(column)],
            [name, *column, "closeDo"],
        )
    # Bound library members are already known values. Resolve those
    # references before parsing local functions that capture them.
    for i, bank in enumerate(rhs):
        m.lookup(
            f"LibraryAlias{i}",
            [f"sub {bank[inputs.index(f)]} {slots[i]}' by {f};" for f in methods],
            [*bank, slots[i]],
        )
    # All RHS occurrences were protected from the link pass. Re-expose
    # them now to the existing global and lexical environment.
    tags = m.array("rhsTag", LIMIT)
    for i, bank in enumerate(rhs):
        m.lookup(f"OldEnv{i}", [f"sub {g} by {tags[i]} {v};" for g, v in zip(bank, inputs)])
    return lhs, tags, slots, values, functions


def resolve(m, layout):
    lhs, tags, slots, values, _ = layout
    for j, value in enumerate(values):
        m.lookup(f"LocalValue{j}", [f"sub {group(slots)} by {value};"], feature=None)
    stored = []
    for i, (tag, slot) in enumerate(zip(tags, slots)):
        bank = m.array(f"rhsCell{i}x", len(values))
        stored.extend(bank)
        m.lookup(f"Snapshot{i}", [f"sub {tag} {group(values)}' by {group(bank)};"])
        m.lookup(
            f"UseSlot{i}",
            [f"sub {g} {slot}' lookup LocalValue{j};" for j, g in enumerate(bank)],
            [*bank, slot],
        )
    m.lookup("FormatSite", [f"sub libraryFn0' k40 by {m.mark('formatSite')};"])
    m.lookup("LimitFormat", ["sub formatSite formatSite' by bad;"], ["formatSite"])
    return [g for bank in lhs for g in bank], tags, stored


def statements(advance, ready, registers):
    labels, tags, stored = registers
    advance(ready, ["localList"], "execList")
    advance(["execList", "execAnother"], labels, "execLhs")
    advance(["execLhs"], ["k44"], "execAnother")
    advance(["execLhs"], ["listMatched"], "execRhs")
    advance(["execRhs", "execMoreRhs"], tags, "execOld")
    advance(["execOld"], stored, "execBound")
    advance(["execBound"], ["k44"], "execMoreRhs")
