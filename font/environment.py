"""Static string keys in the initial global table, addressed by glyph identity."""

from machine import BODY, group, key

# These are interned spellings, just like NAMES. Every ordinary key starts
# absent. No flag values are set by the test harness.
FIELDS = [
    "ARG",
    "arg",
    "debug",
    "_port",
    "_soft",
    "_nomsg",
    "_U",
    "flag",
    "expected",
    "name",
    "copy",
    "first",
    "second",
    "result",
    "foo",
    "bar",
    "value",
    "x",
    "y",
    "z",
    "T",
]
WORDS = ["rawget", "_G", *[n for n in FIELDS if len(n) > 1]]


def field(n):
    return key(n) if len(n) == 1 else "kw" + n


def environment(m, values, false):
    names = [field(n) for n in FIELDS]
    idx = len(names)
    targets = m.array("gTarget", idx)
    refs = m.array("gField", idx)
    reads = m.array("gRead", idx)
    declared = m.array("gDeclared", idx)
    paths = []
    for n, ident, ref, read in zip(FIELDS, names, refs, reads):
        literal = " ".join(m.chars[BODY.index(c)] for c in n)
        paths += [
            f"sub kw_G k46 {ident} by {ref};",
            f"sub kwrawget k40 kw_G k44 openString {literal} closeString k41 by {read};",
        ]
    m.lookup("Fields", paths)
    m.lookup(
        "Declare",
        [
            f"sub kwglobal {group(names)}' by {group(declared)};",
            f"sub {group(declared)} k44 {group(names)}' by {group(declared)};",
        ],
    )
    # A bare field is writable after an explicit global declaration. Only
    # permit reads in the absence of local shadowing.
    for i, (ident, decl, ref) in enumerate(zip(names, declared, refs)):
        m.lookup(f"Qualify{i}", [f"sub {decl} {ident}' by {ref};"], [decl, ident])
    m.lookup("QualifyArg", [f"sub kwarg by {refs[FIELDS.index('arg')]};"])
    m.lookup("Destinations", [f"sub {group(refs)}' k61 by {group(targets)};"])
    m.lookup("Reads", [f"sub {group(refs)} by {group(reads)};"])
    # Resolve reads before the first assignment and mark the first
    # destination. Only an immediately adjacent self-read sees that same
    # initial value. Later reads must wait for a committed write.
    for i, (n, target, read) in enumerate(zip(FIELDS, targets, reads)):
        first = m.mark("firstWrite" + str(i))
        initial = {"arg": "argvTable", "debug": "debugTable"}.get(n, "kwnil")
        m.lookup(
            f"Initial{i}",
            [f"sub beginRun {read}' by {initial};", f"sub beginRun {target}' by {first};"],
            ["beginRun", target, read, first],
        )
        m.lookup(f"SelfRead{i}", [f"sub {first} k61 {read}' by {initial};"])
        m.lookup(f"Restore{i}", [f"sub {first} by {target};"])
    # In this pass only an actual value may be the operand of 'or'.
    m.lookup(
        "OrValue",
        [f"sub {a} kwor {b} by {b if a in false else a};" for a in values for b in values],
    )
    return declared, targets, reads


def commit(m, values, targets, reads, false):
    # Project assignment effects only into live arms. Unknown conditions
    # still stop the statement cursor. Reject nested control flow.
    storage = []
    m.mark("skipThen")
    m.mark("takeThen")
    m.mark("skipElse")
    m.mark("takeElse")
    m.mark("deadStore")
    m.lookup(
        "Condition",
        [
            f"sub kwif {group(false)} kwthen' by skipThen;",
            f"sub kwif {group([g for g in values if g not in false])} kwthen' by takeThen;",
        ],
    )
    arms = ["skipThen", "takeThen", "skipElse", "takeElse", "kwelse", "kwend", "kwthen"]
    m.lookup(
        "Otherwise",
        ["sub skipThen kwelse' by takeElse;", "sub takeThen kwelse' by skipElse;"],
        arms,
    )
    m.lookup(
        "NoEffect",
        [f"sub [skipThen skipElse deadStore] {group(targets)}' by deadStore;"],
        arms + targets + ["deadStore"],
    )
    m.lookup(
        "RestoreBranches",
        [
            "sub takeThen by kwthen;",
            "sub skipThen by kwthen;",
            "sub skipElse by kwelse;",
            "sub takeElse by kwelse;",
        ],
    )
    # Recompute the first reachable destination after suppressing the
    # effects of inactive writes. A self-read still sees the previous value.
    for i, (target, read) in enumerate(zip(targets, reads)):
        first = m.mark(f"firstLive{i}")
        initial = {"arg": "argvTable", "debug": "debugTable"}.get(FIELDS[i], "kwnil")
        m.lookup(
            f"Live{i}",
            [f"sub beginRun {target}' by {first};", f"sub beginRun {read}' by {initial};"],
            ["beginRun", first, target, read],
        )
        m.lookup(f"Own{i}", [f"sub {first} k61 {read}' by {initial};"])
        m.lookup(f"After{i}", [f"sub {first} by {target};"])

        cells = m.array(f"global{i}c", len(values))
        storage.extend(cells)
        m.lookup(f"PutField{i}", [f"sub {target} k61 {group(values)}' by {group(cells)};"])
        m.lookup(
            f"ReadField{i}",
            [f"sub {c} {read}' by {v};" for c, v in zip(cells, values)],
            [read, *cells],
        )
    return storage
