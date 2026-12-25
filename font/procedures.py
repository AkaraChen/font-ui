"""One global single-argument procedure in the file evaluator.

Keep the lexical tokens of an uncalled function inert. Clone them at every
call site before executing statements. Bind parameters only in those copies.
"""

from string import digits

from machine import group, key

MAX_BODY = 48


def procedures(m, names):
    start = m.mark("procedure")
    end = m.mark("endProcedure")
    decl = m.array("declProcedure", len(names))
    formal = m.array("formal", len(names))
    param = m.mark("parameter")
    m.lookup("DeclareProcedure", [f"sub kwglobal openFunction by {start};"])
    m.lookup("OneProcedure", [f"sub {start} {start}' by bad;"], [start])
    m.lookup("ProcName", [f"sub {start} {group(names)}' k40 by {group(decl)};"])
    m.lookup("ProcFormal", [f"sub {group(decl)} k40 {group(names)}' k41 by {group(formal)};"])
    paren = m.mark("procParen")
    entry = m.mark("procEntry")
    m.lookup(
        "ProcHeader",
        [
            f"sub {group(decl)} k40' {group(formal)} by {paren};",
            f"sub {group(formal)} k41' by {entry};",
        ],
    )
    m.lookup("LinkParam", [f"sub {group(names)} by {param};"], feature=None)
    for i, (ident, arg) in enumerate(zip(names, formal)):
        m.lookup(
            f"BindParam{i}",
            [f"sub {arg} {ident}' lookup LinkParam;"],
            [arg, ident, "closeFunction"],
        )
    alphabet, saved = quote(m, names, entry, end, param)
    ref = m.mark("procedureValue")
    m.lookup("LinkProc", [f"sub {group(names)} by {ref};"], feature=None)
    for i, (ident, d) in enumerate(zip(names, decl)):
        m.lookup(f"LinkProcedure{i}", [f"sub {d} {ident}' lookup LinkProc;"], [d, ident])
    # Copies resolve free names in the lexical scope of their declaration.
    # Refuse to inline across a new local scope until we can keep a separate
    # upvalue cell there. Otherwise shadowing silently changes the binding.
    m.lookup(
        "ProcScope", [f"sub [kwlocal closeDo] {ref}' by bad;"], [end, "kwlocal", "closeDo", ref]
    )
    args = ["kwtrue", "kwfalse", "kwnil", *map(key, digits)]
    calls = m.array("argValue", len(args))
    m.lookup("Invoke", [f"sub {ref} k40 {v} k41 by {call};" for v, call in zip(args, calls)])
    cursor = m.mark("callSite")
    m.lookup("ExpandCall", [f"sub {v} by {v} {cursor};" for v in calls])
    # Each iteration prepends one lexical token at every invocation. Use
    # shared lookups to keep the lookup list addressable with 16-bit offsets.
    moving = m.array("movingToken", len(alphabet))
    archived = m.array("codeToken", len(alphabet))
    emit = m.array("insertToken", len(alphabet))
    m.lookup(
        "TakeToken",
        [f"sub {group(saved)}' {group([end, *archived])} by {group(moving)};"],
        feature=None,
    )
    m.lookup(
        "DispatchToken",
        [f"sub {v} {cursor}' by {g};" for v, g in zip(moving, emit)],
        moving + [cursor],
        feature=None,
    )
    m.lookup(
        "InsertToken", [f"sub {v} by {cursor} {g};" for v, g in zip(emit, alphabet)], feature=None
    )
    m.lookup("ArchiveToken", [f"sub {group(moving)} by {group(archived)};"], feature=None)
    for i in range(MAX_BODY):
        m.lookup(f"TakeToken{i}", [f"sub {group(saved)}' lookup TakeToken;"])
        m.lookup(f"DispatchToken{i}", [f"sub {cursor}' lookup DispatchToken;"])
        m.lookup(f"InsertToken{i}", [f"sub {group(emit)}' lookup InsertToken;"])
        m.lookup(f"ArchiveToken{i}", [f"sub {group(moving)}' lookup ArchiveToken;"])
    m.lookup(
        "ApplyArgument",
        [f"sub {call} {param}' by {v};" for call, v in zip(calls, args)],
        [*calls, param],
    )
    m.lookup(
        "ReleaseArgument", [f"sub {g} by NULL;" for g in [*calls, cursor, paren, *formal, entry]]
    )
    # Preserve the linked name and the body on the executed trace.
    body = decl + archived
    return ref, body


def quote(m, names, entry, end, param):
    """Recognize the body while saving individual tokens for later use.

    A deferred body can contain simple calls, a conditional, and indexed
    assignment. Unrecognized syntax interrupts the declaration itself.
    """
    refs = [*names, param, "kw_nomsg", "kw_port", "kw_soft"]
    atoms = [*refs, *map(key, digits), "kwtrue", "kwfalse", "kwnil"]
    infix = ["equal", "unequal", "kwand", "kwor", key("+"), key("-")]
    codes = {}

    def state(name, inputs):
        codes[name] = dict(zip(inputs, m.array("quoted" + name, len(inputs))))
        return list(codes[name].values())

    call = state("Call", ["kwprint", "kwassert"])
    left = state("Left", ["k40"])
    right = state("Right", ["k41"])
    condition = state("If", ["kwif"])
    clause = state("Clause", ["kwthen", "kwelse"])
    join = state("End", ["kwend"])
    target = state("Target", names)
    bracket = state("Bracket", ["k91"])
    close = state("Close", ["k93"])
    assign = state("Assign", ["k61"])
    library = state("Library", ["kwstring", "kwmath"])
    dot = state("Dot", ["k46"])
    member = state("Member", ["kwsub", "kwformat"])
    statements = [entry, *right, *clause, *join]
    transitions = []

    def accept(prev, dest, subset=None):
        d = codes[dest]
        keys = list(d) if subset is None else subset
        transitions.append(f"sub {group(prev)} {group(keys)}' by {group(d[k] for k in keys)};")

    accept(statements, "Call")
    accept(statements, "If")
    accept(statements, "Target")
    accept(target, "Bracket")
    accept(close, "Assign")
    accept(assign, "Library")
    accept(library, "Dot")
    accept(dot, "Member")
    accept(call + member, "Left")
    accept(right, "Clause", ["kwelse"])
    accept(right + join, "End")
    for kind, before, after in [
        ("Condition", condition, "Clause"),
        ("Index", bracket, "Close"),
        ("Value", left, "Right"),
    ]:
        unary = state(kind + "Unary", ["kwnot", "k35", "k45"])
        op = state(kind + "Op", infix + (["k44"] if kind == "Value" else []))
        value = state(kind + "Atom", atoms)
        start = before + unary + op
        accept(start, kind + "Unary")
        accept(start, kind + "Atom")
        accept(value, kind + "Op")
        accept(value, after, ["kwthen"] if kind == "Condition" else None)
    transitions.append(f"sub {group([entry, *right, *join])} closeFunction' by {end};")
    m.lookup("QuoteProcedure", transitions)
    alphabet = list(dict.fromkeys(g for d in codes.values() for g in d))
    saved = m.array("savedToken", len(alphabet))
    m.lookup(
        "FoldQuote",
        [
            f"sub {group(d.values())} by {group(saved[alphabet.index(g)] for g in d)};"
            for d in codes.values()
        ],
    )
    return alphabet, saved
