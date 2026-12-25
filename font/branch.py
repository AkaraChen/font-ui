"""Store and invoke unary conditional returns with unsigned integer comparisons."""

from string import digits

from machine import group, key

WIDTH = 4
OPERATORS = ["k60", "k62", "equal", "unequal"]


def number(m, prefix, start, end):
    """Normalize a one-to-four-digit literal to four big-endian columns."""
    d = list(map(key, digits))
    lead = [m.array(prefix + "Lead" + str(i) + "x", 10) for i in range(WIDTH)]
    m.lookup(
        prefix + "Width",
        [
            f"sub {group(start)} {group(d)}' " + (group(d) + " ") * i + f"{end} by {group(row)};"
            for i, row in enumerate(lead)
        ],
    )
    m.lookup(
        prefix + "Pad",
        [
            f"sub {g} by " + ("k48 " * (WIDTH - i - 1)) + f"{v};"
            for i, row in enumerate(lead)
            for g, v in zip(row, d)
        ],
    )
    columns = [m.array(prefix + "Column" + str(i) + "x", 10) for i in range(WIDTH)]
    m.lookup(
        prefix + "Columns",
        [
            f"sub {group(prev)} {group(d)}' by {group(row)};"
            for prev, row in zip([start, *columns], columns)
        ],
    )
    return columns


def define(m, names, params, heads, atoms):
    begin = m.mark("ifStart")
    variable = m.mark("ifVariable")
    ops = m.array("ifRelation", len(OPERATORS))
    m.lookup("IfStart", [f"sub {group(heads)} kwif' by {begin};"])
    m.lookup(
        "IfVariable",
        [f"sub {p} {begin} {n}' by {variable};" for p, n in zip(params, names)],
        [*params, begin, *names, variable],
    )
    m.lookup(
        "IfRelation", [f"sub {begin} {variable} {op} by {tag};" for op, tag in zip(OPERATORS, ops)]
    )
    threshold = number(m, "Limit", ops, "kwthen")
    then = m.mark("returnThen")
    alt = m.mark("startElse")
    done = m.mark("ifComplete")
    branches = [m.array("arm" + str(i) + "x", len(atoms) + 1) for i in range(2)]
    # Only the tested parameter or a literal may be returned. Keep the
    # identity of the formal when the body also contains a child function.
    m.lookup("ThenIntro", [f"sub {group(threshold[-1])} kwthen' kwreturn by {then};"])
    for i, tag in enumerate([then, alt]):
        m.lookup(
            f"ArmParam{i}",
            [f"sub {p} {tag} {n}' by {branches[i][-1]};" for p, n in zip(params, names)],
            [*params, tag, *names, *atoms, *branches[i]],
        )
        m.lookup(
            f"ArmValues{i}", [f"sub {tag} kwreturn {group(atoms)}' by {group(branches[i][:-1])};"]
        )
        if i == 0:
            m.lookup("ElseIntro", [f"sub {group(branches[0])} kwelse' by {alt};"])
    m.lookup("IfFinish", [f"sub {group(branches[1])} kwend' closeFunction by {done};"])
    m.lookup("IfClose", [f"sub {done} closeFunction by {done};"])
    return ops, threshold, branches


def invoke(m, target, code, atoms):
    ops, threshold, branches = code
    call = m.mark("compareCall")
    m.lookup("IfSite", [f"sub ifComplete {target}' by {call};"], ["ifComplete", target])
    start = m.mark("ifArgument")
    checked = m.mark("integerCall")
    m.lookup(
        "IntegerCall",
        [
            f"sub {call}' k40 " + (group(map(key, digits)) + " ") * n + f"k41 by {checked};"
            for n in range(1, WIDTH + 1)
        ],
    )
    m.lookup("IfOpen", [f"sub {checked} k40 by {start};"])
    points = number(m, "Point", [start], "k41")
    # Compare each column independently, retaining the original argument
    # digit in the low part of every state.
    comp = m.array("compared", 30)
    for i, (bank, values) in enumerate(zip(threshold, points)):
        m.lookup(
            f"CompareColumn{i}",
            [
                f"sub {v} {group(values)}' by {group(comp[10 * ((x > y) + (x >= y)) + x] for x in range(10))};"
                for y, v in enumerate(bank)
            ],
            [*bank, *values],
        )
    # Once the higher digits differ they determine the entire comparison.
    folded = m.array("folded", 30)
    m.lookup(
        "FirstDifference",
        [
            f"sub {group(folded[s : s + 10])} {group(comp)}' by {group(folded[s : s + 10] * 3)};"
            for s in (0, 20)
        ]
        + [f"sub {group(comp)}' by {group(folded)};"],
    )
    sign = m.array("relation", 3)
    m.lookup(
        "TestResult",
        [
            f"sub {start} "
            + (group(folded) + " ") * (WIDTH - 1)
            + f"{group(folded[i * 10 : i * 10 + 10])} k41' by {v};"
            for i, v in enumerate(sign)
        ],
    )
    take = m.array("takeReturn", 2)
    m.lookup(
        "ChooseArm",
        [
            f"sub {op} {group(sign)}' by {group(take[int(s not in yes)] for s in range(3))};"
            for op, yes in zip(ops, [(0,), (2,), (1,), (0, 2)])
        ],
        [*ops, *sign],
    )
    forward = m.mark("identityReturn")
    for i, branch in enumerate(branches):
        m.lookup(
            f"SelectValue{i}",
            [f"sub {arm} {take[i]}' by {v};" for arm, v in zip(branch, atoms + [forward])],
            [*branch, take[i]],
        )
    raw = m.array("forwardDigit", 10)
    m.lookup(
        "ForwardValue", [f"rsub {group(folded)}' {group([forward, *raw])} by {group(raw * 3)};"]
    )
    zero = m.mark("leadingPad")
    m.lookup("Unpad", [f"sub [{start} {zero}] {raw[0]}' {group(raw)} by {zero};"])
    m.lookup("ForwardDigits", [f"sub {group(raw)} by {group(map(key, digits))};"])
    m.lookup("ClearCall", [f"sub {g} by NULL;" for g in [start, forward, zero, *folded]])


def enter(advance, code):
    ops, threshold, branches = code
    advance(["execFnBody", "execChildCode"], ops, "execCondition")
    prev = "execCondition"
    for i, col in enumerate(threshold):
        curr = f"execThreshold{i}"
        advance([prev], col, curr)
        prev = curr
    advance([prev], ["returnThen"], "execIfThen")
    advance(["execIfThen"], ["kwreturn"], "execPositive")
    advance(["execPositive"], branches[0], "execThenValue")
    advance(["execThenValue"], ["startElse"], "execAlternative")
    advance(["execAlternative"], ["kwreturn"], "execNegative")
    advance(["execNegative"], branches[1], "execElseValue")
    advance(["execElseValue"], ["ifComplete"], "execFunction")
