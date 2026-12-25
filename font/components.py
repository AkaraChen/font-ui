"""Finite Lua component grammar and register machine for LuaUI GSUB.

Lookups use GDEF mark sets as projections of the same glyph buffer. A binding,
its references, a register and the events addressed to it can be adjacent in
one projection, even though they are far apart in the source.
"""

from string import ascii_letters, digits

from machine import BODY, group, key

SLOTS = range(3)
TICKS = 48
LIMIT = 12
WORDS = ["local", "function", "return", "end", "and", "or", "Column", "Button", "label", "onClick"]
NAMES = [
    "random_x",
    "random_y",
    "leftSeed",
    "rightSeed",
    "usertests",
    "enabled",
    "active",
    "mode",
    "version",
    "expected",
    "actual",
    "flag",
    "Counter",
    "count",
    "step",
    "by",
    "current",
    "value",
    "number",
    "increment",
    "add",
    "total",
    "clicks",
    "hits",
    "score",
    "amount",
    "points",
    "start",
    "delta",
    "inc",
    "bump",
    "size",
    "nextStep",
    "extra",
    "make",
    "makeCounter",
    "Make",
    "Tally",
    "Clicker",
    "Meter",
    "Item",
    "Widget",
    "Vote",
    "Votes",
    "ButtonFactory",
    "first",
    "second",
    "third",
    "left",
    "right",
    "top",
    "bottom",
    "one",
    "two",
    "three",
    "alpha",
    "beta",
    "gamma",
    "foo",
    "bar",
    "sum",
    "state",
    "plus",
    "times",
    "jump",
    "stride",
]


def parse(m):
    """Emit transitions over tokens. Only a complete path reaches accepted."""
    raw = [g for g in m.hidden if g not in m.chars]
    states = {}
    rules = []
    identifiers = [*map(key, ascii_letters + "_"), *["kw" + n for n in NAMES]]
    nums = list(map(key, digits))

    def step(before, token, name=None):
        keys = (
            identifiers
            if token == "id"
            else nums
            if token == "num"
            else [key(token) if len(token) == 1 else "kw" + token if token in WORDS else token]
        )
        name = name or f"p{len(states)}"
        if name not in states:
            states[name] = m.array(name + "_", len(keys)) if len(keys) > 1 else [m.mark(name)]
        # Do not consume a shared "local function" prefix until the
        # component-specific state declaration is visible. Ordinary local
        # functions must still reach the file evaluator with names intact.
        follows = ""
        if before == ["beginRun"]:
            follows = f"kwfunction {group(identifiers)} k40 {group(identifiers)} k41 kwlocal {group(identifiers)} k61"
        rules.append(f"sub {group(before)} {group(keys)}' {follows} by {group(states[name])};")
        return states[name]

    def seq(before, *tokens):
        for token in tokens:
            before = step(before, *token) if isinstance(token, tuple) else step(before, token)
        return before

    def number(before, name):
        first = step(before, "num", name + "First")
        return first + step(first, "num", name + "Next")

    body = seq(
        ["beginRun"],
        "local",
        "function",
        ("id", "factory"),
        "(",
        ("id", "parameter"),
        ")",
        "local",
        ("id", "state"),
        "=",
    )
    render = seq(number(body, "init"), "return", "function", "(", ")")
    # Optional local binding for a value selected anew on each render.
    condition = seq(render, "local", ("id", "alias"), "=", ("id", "compareStep"), "equal")
    alternate = seq(number(condition, "when"), "and", ("num", "bonus"), "or", ("id", "fallback"))
    label = seq(render + alternate, "return", "Button", "{", "label", "=")
    branch = seq(label, "(", ("id", "compareText"), "equal")
    conditional = seq(
        number(branch, "test"),
        "and",
        ("openString", "thenText"),
        "closeString",
        "or",
        ("openString", "elseText"),
        "closeString",
        ")",
    )
    plain = seq(label, ("openString", "normalText"), "closeString")
    bindings = seq(
        plain + conditional,
        "concat",
        ("id", "printValue"),
        ",",
        "onClick",
        "=",
        "function",
        "(",
        ")",
        ("id", "lhs"),
        "=",
        ("id", "rhs"),
        "+",
        ("id", "operand"),
        "end",
        "}",
        "end",
        "end",
        "local",
    )
    names, args = bindings, []
    for i in SLOTS:
        if i:
            names = step(names, ",")
        names = step(names, "id", f"bind{i}")
        args += names
    calls = step(args, "=")
    created = []
    for i in SLOTS:
        if i:
            calls = step(calls, ",")
        calls = seq(calls, ("id", f"create{i}"), "(", ("num", f"step{i}"), ")")
        created += calls
    root = seq(created, "return", "function", "(", ")", "return", "Column", "{")
    rendered = []
    for i in SLOTS:
        if i:
            root = step(root, ",")
        root = seq(root, ("id", f"call{i}"), "(", ")")
        rendered += root
    end = seq(rendered, "}", "end")
    tape = step(end, "tape")
    for i in SLOTS:
        states[f"click{i}"] = [m.mark(f"click{i}")]
    events = [f"click{i}" for i in SLOTS]
    for i in SLOTS:
        step(tape + events, f"raw{i}", f"click{i}")
    step(end + tape + events, "endRun", "accepted")
    # A single forward scan tags tokens with their lexical roles.
    m.lookup("Parse", rules, raw + [g for s in states.values() for g in s])
    # In interactive mode a line comment must never swallow the event tape.
    m.lookup("RequireTape", [f"sub {group(end)} accepted' by bad;"], feature="ss08")
    m.lookup(
        "Bound",
        [
            f"sub beginRun {group(events)}' "
            + " ".join([group(events)] * TICKS)
            + f" by {m.mark('bad')};"
        ],
        ["beginRun", *events],
    )
    return states


def resolve(m, s):
    """Require identity at every read. Instance names bind cells, not rows."""
    rejected = ["rejected", "bad"]
    m.mark("rejected")
    m.mark("resolved")

    def match(a, b, result):
        left, right = s[a], s[b]
        m.lookup(
            "Bind" + a + b,
            [f"sub {x} {y}' by {result};" for x, y in zip(left, right)],
            left + right,
        )

    match("parameter", "state", "rejected")
    match("parameter", "alias", "rejected")
    match("state", "alias", "rejected")
    for read in ("compareText", "compareStep", "printValue", "lhs", "rhs"):
        match("state", read, "resolved")
        rejected += s[read]
    match("parameter", "fallback", "resolved")
    rejected += s["fallback"]
    # Select which variable is allowed as the RHS. A declared local may not
    # silently turn an unrelated addition into a conditional one.
    match("alias", "operand", "resolved")
    m.lookup(
        "WrongOperand",
        [f"sub {group(s['alias'])} {group(s['operand'])}' by rejected;"],
        s["alias"] + s["operand"],
    )
    match("parameter", "operand", "resolved")
    rejected += s["operand"]
    for i in SLOTS:
        bind = s[f"bind{i}"]
        create = s[f"create{i}"]
        for j in range(i):
            match(f"bind{j}", f"bind{i}", "rejected")
        # Parallel declaration and factory call must have equal arity.
        m.lookup(
            f"Arity{i}",
            [
                f"ignore sub {group(bind)}' {group(create)}, {group(bind)} {group(create)}';",
                f"sub {group(bind)}' by rejected;",
                f"sub {group(create)}' by rejected;",
            ],
            bind + create,
        )
        match("factory", f"create{i}", "resolved")
        rejected += create
        for j in SLOTS:
            match(f"bind{i}", f"call{j}", m.mark(f"ref{j}_{i}"))
    for j in SLOTS:
        rejected += s[f"call{j}"] + [f"click{j}"]
        refs = [f"ref{j}_{i}" for i in SLOTS]
        sent = [m.mark(f"sent{j}_{i}") for i in SLOTS]
        m.lookup(
            f"Address{j}",
            [f"sub [{r} {e}] click{j}' by {e};" for r, e in zip(refs, sent)],
            refs + sent + [f"click{j}"],
        )
    m.lookup(
        "Route", [f"sub sent{j}_{i} by {m.mark(f'eventTo{i}')};" for i in SLOTS for j in SLOTS]
    )
    # Normalize 0..99 to a pair of decimal digits without enumerating states.
    for field in ("init", "when", "test"):
        first, second = s[field + "First"], s[field + "Next"]
        tens, ones = m.array(field + "T", 10), m.array(field + "U", 10)
        m.lookup("Pair" + field, [f"sub {group(first)}' {group(second)} by {group(tens)};"])
        m.lookup(
            "Pad" + field,
            [f"sub {g} by {tens[0]} {ones[i]};" for i, g in enumerate(first)]
            + [f"sub {group(second)} by {group(ones)};"],
        )
    return rejected


def strings(m):
    for name in ("normal", "then", "else"):
        chars = m.array(name + "Char", len(BODY))
        m.lookup(
            "Mark" + name,
            [f"sub {group([name + 'Text', *chars])} {group(m.chars)}' by {group(chars)};"],
        )
        m.lookup(
            "Length" + name,
            [f"sub {name}Text' " + " ".join([group(chars)] * (LIMIT + 1)) + " by rejected;"],
        )


def copy(m, name, source, target, dest):
    m.lookup(name, [f"sub {g} {target}' by {v};" for g, v in zip(source, dest)], source + [target])


def registers(m, s, slot):
    """Allocate and update one closed-over cell per factory call."""
    prefix = f"r{slot}"
    event = f"eventTo{slot}"

    def arr(name):
        return m.array(prefix + name, 10)

    wt, wu, extra, h, t, u, step = map(arr, ("wt", "wu", "bonus", "h", "t", "u", "step"))
    off = m.mark(prefix + "off")
    m.lookup(
        prefix + "Alloc",
        [
            f"sub {g} by {off} {wu[0]} {extra[0]} {h[0]} {t[0]} {u[0]} {step[i]};"
            for i, g in enumerate(s[f"step{slot}"])
        ],
    )
    for keyname, dest, first in [
        ("whenT", wt, off),
        ("whenU", wu, wu[0]),
        ("initT", t, t[0]),
        ("initU", u, u[0]),
        ("bonus_", extra, extra[0]),
    ]:
        copy(m, prefix + "Load" + keyname, m.array(keyname, 10), first, dest)
    selected, carry = arr("selected"), arr("carry")
    overflow = m.mark(prefix + "overflow")
    flags = [off, *wt]
    ops = [*extra, *selected]
    visible = flags + wu + ops + h + t + u + carry + step + [overflow, event]

    def routine(name, rules):
        m.lookup(prefix + name, rules, visible, feature=None)

    def sub(a, b):
        return f"sub {group(a)} by {group(b)};"

    # Test the two digits separately before choosing the step.
    routine(
        "EqU",
        [
            f"sub {wu[i]} {group(extra)}' {h[0]} {group(t)} {u[i]} by {group(selected)};"
            for i in range(10)
        ],
    )
    routine(
        "EqT",
        [
            f"sub {wt[i]} {group(wu)} {group(extra)}' lookup {prefix}EqU {h[0]} {t[i]};"
            for i in range(10)
        ],
    )
    for k in range(1, 10):
        routine("Add" + str(k), [sub(u, (u + carry)[k : k + 10])])
    routine("Drop", [f"sub {event} by resolved;"])
    dispatch = []
    for k in range(10):
        op = f" lookup {prefix}Add{k}" if k else ""
        for choice, normal in [(selected[k], group(step)), (group(extra), step[k])]:
            dispatch.append(
                f"sub {choice}' {group(h)}' {group(t)}' {group(u)}'{op} "
                f"{normal}' {event}' lookup {prefix}Drop;"
            )
    routine("Dispatch", dispatch)
    routine("Increment", [sub(t, t[1:] + [overflow]), sub(h[:-1], h[1:])])
    routine("Wrap", [sub(carry, u), f"sub {overflow} by {t[0]};"])
    routine(
        "Ones", [f"sub {group(t)}' lookup {prefix}Increment {group(carry)}' lookup {prefix}Wrap;"]
    )
    routine("Tens", [f"sub {group(h)}' lookup {prefix}Increment {overflow}' lookup {prefix}Wrap;"])
    routine("Reset", [sub(selected, extra)])
    # GSUB executes actions in record order. Normalize carries after dispatch.
    routine("Carry", [f"sub {group(h)}' {group(t + [overflow])}' lookup {prefix}Ones;"])
    routine(
        "Next",
        [
            (
                f"sub {group(flags)}' {group(wu)}' {group(extra)}' lookup {prefix}EqT lookup {prefix}Dispatch "
                f"lookup {prefix}Reset {group(h)}' lookup {prefix}Carry lookup {prefix}Tens;"
            )
        ],
    )
    routine(
        "Cycle",
        [
            f"sub {group(flags)}' lookup {prefix}Next {group(wu)} {group(extra)} {group(h)} {group(t)} {group(u)} {group(step)} {event};"
        ],
    )
    m.lookup(
        prefix + "Run",
        [f"sub {group(flags)}' " + f"lookup {prefix}Cycle " * TICKS + ";"],
        visible,
        feature="liga",
    )
    return h, t, u


def components(m):
    s = parse(m)
    rejected = resolve(m, s)
    strings(m)
    m.lookup(
        "Valid",
        [f"sub beginRun' accepted by {m.mark('valid')};"],
        ["beginRun", "accepted", *rejected],
    )
    output(m, [registers(m, s, i) for i in SLOTS])


def output(m, cells):
    # Commit only after the entire syntax, bindings and event targets checked.
    refs = [f"ref{j}_{i}" for j in SLOTS for i in SLOTS]
    live = m.array("live", len(refs))
    m.lookup(
        "Commit",
        [f"sub {group(['valid', *live])} {group(refs)}' by {group(live)};"],
        ["valid", *refs, *live],
    )
    places = [m.array("out" + k, 10) for k in "htu"]
    m.array("leftCap", len(SLOTS))
    m.mark("rightCap")
    m.mark("normalCopy")
    m.mark("elseCopy")
    m.mark("thenCopy")
    for n, ref in enumerate(live):
        prefix = f"row{n}x"
        local = [m.array(prefix + k + "d", 10) for k in "htu"]
        dest = [m.mark(prefix + k) for k in "htu"]
        ctl = m.mark(prefix + "choice")
        maybe = m.mark(prefix + "maybe")
        m.lookup(
            prefix + "Expand",
            [f"sub {ref} by leftCap{n // len(SLOTS)} {ctl} {' '.join(dest)} rightCap;"],
        )
        for k, register, target, out in zip("htu", cells[n % len(SLOTS)], dest, local):
            copy(m, prefix + k, register, target, out)
        # Compare the two test digits with this row's copy of the cell.
        h, t, u = local
        m.lookup(
            prefix + "High",
            [f"sub testT{i} {ctl}' {h[0]} {t[i]} by {maybe};" for i in range(10)],
            m.array("testT", 10) + [ctl] + h + t,
        )
        m.lookup(
            prefix + "Low",
            [f"sub testU{i} {maybe}' {group(h)} {group(t)} {u[i]} by thenCopy;" for i in range(10)],
            m.array("testU", 10) + [maybe] + h + t + u,
        )
        m.lookup(prefix + "Else", [f"sub {maybe} by elseCopy;", f"sub {ctl} by elseCopy;"])
        m.lookup(
            prefix + "Store", [f"sub {group(a)} by {group(b)};" for a, b in zip(local, places)]
        )
    h, t, u = places
    # The unconditional variant has no alternate string.
    m.lookup(
        "Plain",
        ["sub [normalText normalCopy] elseCopy' by normalCopy;"],
        ["normalText", "normalCopy", "elseCopy"],
    )
    m.lookup("Leading", [f"sub {h[0]} {t[0]}' by resolved;"])
    digits_out = m.array("decimal", 10)
    m.lookup("Zero", [f"sub {h[0]} by resolved;"])
    m.lookup("Format", [f"sub {group(place)} by {group(digits_out)};" for place in places])
    write = m.array("write", len(BODY))
    for variant in ("normal", "then", "else"):
        copy_string(m, variant, write)
    from column import layout

    layout(m, write, digits_out)


def copy_string(m, variant, write):
    """Broadcast the last remaining string byte to all requesting rows."""
    src = m.array(variant + "Char", len(BODY))
    cursor = variant + "Copy"
    chars = m.array(variant + "Pending", len(BODY))
    visible = src + [cursor] + chars
    m.lookup(
        variant + "Read",
        [f"sub [{g} {c}] {cursor}' by {c};" for g, c in zip(src, chars)],
        visible,
        feature=None,
    )
    m.lookup(
        variant + "Emit", [f"sub {c} by {cursor} {w};" for c, w in zip(chars, write)], feature=None
    )
    for i in range(LIMIT):
        prefix = variant + str(i)
        m.lookup(prefix + "ReadByte", [f"sub {cursor}' lookup {variant}Read;"], visible)
        m.lookup(prefix + "Pop", [f"sub {group(src)}' {group(chars)} by resolved;"], visible)
        m.lookup(prefix + "EmitByte", [f"sub {group(chars)}' lookup {variant}Emit;"], visible)
