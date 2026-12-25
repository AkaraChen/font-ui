"""Conditional unary functions with unsigned decimal arguments.

Keep the argument digit in each comparison state. A selected branch can
return the original argument, a literal, or continue with a rescaled copy.
"""

from string import digits
from typing import NamedTuple

import suffix
from machine import group, key

WIDTH = 7
OPERATORS = ["k60", "k62", "equal", "unequal"]
DECIMAL = list(map(key, digits))
PLACES = 3


class Condition(NamedTuple):
    prefix: str
    ops: list
    threshold: list
    branches: list


def number(m, prefix, start, end):
    """Normalize a literal to WIDTH big-endian columns."""
    d = DECIMAL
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


def condition(m, names, params, heads, atoms, prefix, inner=None):
    records = []
    begin = m.mark(prefix + "Start")
    variable = m.mark(prefix + "Variable")
    ops = m.array(prefix + "Relation", len(OPERATORS))
    m.lookup(prefix + "Start", [f"sub {group(heads)} kwif' by {begin};"])
    m.lookup(
        prefix + "Variable",
        [f"sub {p} {begin} {n}' by {variable};" for p, n in zip(params, names)],
        [*params, begin, *names, variable],
    )
    m.lookup(
        prefix + "Relation",
        [f"sub {begin} {variable} {op} by {tag};" for op, tag in zip(OPERATORS, ops)],
    )
    threshold = number(m, prefix + "Limit", ops, "kwthen")
    then = m.mark(prefix + "Then")
    alt = m.mark(prefix + "Else")
    branches = [m.array(prefix + "Arm" + str(i) + "x", len(atoms) + 1) for i in range(2)]
    m.lookup(prefix + "ThenIntro", [f"sub {group(threshold[-1])} kwthen' kwreturn by {then};"])
    for i, tag in enumerate([then, alt]):
        ret = m.mark(prefix + "Return" + str(i))
        m.lookup(prefix + "Return" + str(i), [f"sub {tag} kwreturn' by {ret};"])
        m.lookup(
            f"{prefix}ArmParam{i}",
            [f"sub {p} {ret} {n}' by {branches[i][-1]};" for p, n in zip(params, names)],
            [*params, ret, *names, *atoms, *branches[i]],
        )
        m.lookup(
            f"{prefix}ArmValues{i}", [f"sub {ret} {group(atoms)}' by {group(branches[i][:-1])};"]
        )
        ends = list(branches[i])
        if inner:
            records.append(suffix.define(m, i, ret, names, inner, params, PLACES))
            ends.append(f"Label{i}End")
        if i == 0:
            m.lookup(prefix + "ElseIntro", [f"sub {group(ends)} kwelse' by {alt};"])
    return Condition(prefix, ops, threshold, branches), records


def define(m, names, params, heads, atoms, children):
    outer, _ = condition(m, names, params, heads, atoms, "outerIf")
    # Require both reads and writes to refer to the same formal.
    dest = m.mark("divideParameter")
    m.lookup(
        "DivideBinding",
        [f"sub {p} outerIfElse {n}' k61 {n} k47 by {dest};" for p, n in zip(params, names)],
        [*params, "outerIfElse", *names, "k61", "k47", dest],
    )
    powers = m.array("divideByPower", PLACES)
    m.lookup(
        "DivideLiteral",
        [
            f"sub {dest} k61 {group(names)} k47 k49 " + "k48 " * i + f"by {power};"
            for i, power in enumerate(powers, 1)
        ],
    )
    tail = m.mark("divideReturn")
    done = m.mark("ifComplete")
    identity = m.mark("quotientReturn")
    m.lookup("DivideReturn", [f"sub {group(powers)} kwreturn' by {tail};"])
    m.lookup(
        "ReturnFormal",
        [f"sub {p} {tail} {n}' by {identity};" for p, n in zip(params, names)],
        [*params, tail, *names, *atoms, identity],
    )
    inner, records = condition(m, names, params, powers, atoms, "innerIf", children)
    m.lookup(
        "InnerClose",
        [
            f"sub {group(inner.branches[1] + ['Label1End'])} kwend' kwend closeFunction by {m.mark('innerComplete')};"
        ],
    )
    m.lookup(
        "IfFinish",
        [
            f"sub {group([*outer.branches[1], identity, 'innerComplete'])} kwend' closeFunction by {done};"
        ],
    )
    m.lookup("IfClose", [f"sub {done} closeFunction by {done};"])
    return outer, powers, inner, records


def compare(m, condition, points, end):
    prefix, ops, threshold, _ = condition
    # Compare each column independently, retaining the original argument
    # digit in the low part of every state. Treat the fractional part of
    # an integer threshold as all zeroes.
    comp = m.array(prefix + "Compared", 30)
    for i, (bank, values) in enumerate(zip(threshold, points)):
        m.lookup(
            f"{prefix}CompareColumn{i}",
            [
                f"sub {v} {group(values)}' by {group(comp[10 * ((x > y) + (x >= y)) + x] for x in range(10))};"
                for y, v in enumerate(bank)
            ],
            [*bank, *values],
        )
    if len(points) > WIDTH:
        m.lookup(
            prefix + "FractionSign",
            [f"sub {group(row)} by {group([comp[10], *comp[21:]])};" for row in points[WIDTH:]],
        )
    # Once the higher digits differ they determine the entire comparison.
    folded = m.array(prefix + "Folded", 30)
    m.lookup(
        prefix + "FirstDifference",
        [
            f"sub {group(folded[s : s + 10])} {group(comp)}' by {group(folded[s : s + 10] * 3)};"
            for s in (0, 20)
        ]
        + [f"sub {group(comp)}' by {group(folded)};"],
    )
    sign = m.array(prefix + "Sign", 3)
    m.lookup(
        prefix + "TestResult",
        [
            "sub "
            + (group(folded) + " ") * (len(points) - 1)
            + f"{group(folded[i * 10 : i * 10 + 10])} {end}' by {v};"
            for i, v in enumerate(sign)
        ],
    )
    take = m.array(prefix + "Take", 2)
    m.lookup(
        prefix + "ChooseArm",
        [
            f"sub {op} {group(sign)}' by {group(take[int(s not in yes)] for s in range(3))};"
            for op, yes in zip(ops, [(0,), (2,), (1,), (0, 2)])
        ],
        [*ops, *sign],
    )
    return folded, take


def select(m, condition, take, atoms, forward):
    for i, branch in enumerate(condition.branches):
        m.lookup(
            f"{condition.prefix}SelectValue{i}",
            [f"sub {arm} {take[i]}' by {v};" for arm, v in zip(branch, atoms + [forward])],
            [*branch, take[i]],
        )


def shift(m, prefix, start, digits, size, shifts, end):
    """Shift the decimal point without throwing away any low digits.

    Work from right to left, using the divisor exponent to choose the
    column of the last digit. Fill any empty columns with zero.
    """
    padded = m.mark(prefix + "Head")
    pad = m.mark(prefix + "Pad")
    columns = [m.array(prefix + "Place" + str(i) + "x", 10) for i in range(size + PLACES)]
    m.lookup(prefix + "Zeros", [f"sub {start} by {padded} " + (pad + " ") * PLACES + ";"])
    rules = []
    for i, row in enumerate(columns):
        after = columns[i + 1] if i + 1 < len(columns) else []
        if i >= size - 1:
            after = [*after, shifts[i - size + 1]]
        rules.append(
            f"rsub {group([*digits, pad])}' {group(after)} by {group(row * (len(digits) // 10) + [row[0]])};"
        )
    m.lookup(prefix + "Position", rules)
    m.lookup(prefix + "DropPad", [f"sub {pad} by NULL;"])
    m.lookup(
        prefix + "Tail",
        [
            f"sub {v} by " + " ".join([*(r[0] for r in columns[size + i :]), end]) + ";"
            for i, v in enumerate(shifts)
        ],
    )
    return padded, columns


def invoke(m, target, code, atoms):
    outer, powers, inner, records = code
    call = m.mark("compareCall")
    m.lookup("IfSite", [f"sub ifComplete {target}' by {call};"], ["ifComplete", target])
    start = m.mark("ifArgument")
    checked = m.mark("integerCall")
    m.lookup(
        "IntegerCall",
        [
            f"sub {call}' k40 " + (group(DECIMAL) + " ") * n + f"k41 by {checked};"
            for n in range(1, WIDTH + 1)
        ],
    )
    m.lookup("IfOpen", [f"sub {checked} k40 by {start};"])
    points = number(m, "Point", [start], "k41")
    folded, take = compare(m, outer, points, "k41")
    forward = m.mark("identityReturn")
    select(m, outer, take, atoms, forward)
    raw = m.array("forwardDigit", 10)
    m.lookup(
        "ForwardValue", [f"rsub {group(folded)}' {group([forward, *raw])} by {group(raw * 3)};"]
    )
    zero = m.mark("leadingPad")
    m.lookup("Unpad", [f"sub [{start} {zero}] {raw[0]}' {group(raw)} by {zero};"])
    m.lookup("ForwardDigits", [f"sub {group(raw)} by {group(DECIMAL)};"])
    shifts = m.array("scaleBy", PLACES + 1)
    m.lookup(
        "SelectPower",
        [f"sub {p} {take[1]}' by {s};" for p, s in zip(powers, shifts[1:])],
        powers + [take[1]],
    )
    end = m.mark("quotientEnd")
    padded, columns = shift(m, "Divide", start, folded, WIDTH, shifts, end)
    m.lookup("ClearCall", [f"sub {g} by NULL;" for g in [forward, zero, *folded]])
    # The same scaled argument is returned directly, or tested again.
    plain = m.mark("plainQuotient")
    m.lookup("DirectQuotient", [f"sub quotientReturn {end}' by {plain};"], ["quotientReturn", end])
    direct = m.array("quotientDigit", 10)
    m.lookup(
        "SaveQuotient",
        [f"rsub {group(row)}' {group([plain, *direct])} by {group(direct)};" for row in columns],
    )
    nested, arms = compare(m, inner, columns, end)
    select(m, inner, arms, atoms, plain)
    m.lookup(
        "KeepQuotient", [f"rsub {group(nested)}' {group([plain, *direct])} by {group(direct * 3)};"]
    )
    rescale = m.array("scaledBy", PLACES + 1)
    suffix.select(m, arms, records, rescale)
    stop = m.mark("displayEnd")
    padded, scaled = shift(m, "Rescale", padded, nested, WIDTH + PLACES, rescale, stop)
    display = m.mark("displayStart")
    m.lookup("Display", [f"sub {padded}' {group(scaled[0])} by {display};"])
    m.lookup("ClearTest", [f"sub {v} by NULL;" for v in nested])
    # Print the shortest exact decimal with at least one fractional digit.
    # A separate token prevents numeric returns becoming string operands.
    point = m.mark("printFloat")
    m.lookup(
        "DecimalPoint",
        [f"sub {group(direct)}' {group(direct)} {group(direct)} {plain} by {group(raw)};"],
    )
    m.lookup("InsertPoint", [f"sub {v} by {point} {g};" for v, g in zip(raw, direct)])
    m.lookup("ShortenWhole", [f"sub [{padded} {zero}] {direct[0]}' {group(direct)} by {zero};"])
    m.lookup("ShortenFraction", [f"rsub {group(direct)} {direct[0]}' [{plain} {zero}] by {zero};"])
    m.lookup("ClearDecimal", [f"sub {g} by NULL;" for g in [padded, plain, zero]])
    m.lookup("DecimalDigits", [f"sub {group(direct)} by {group(DECIMAL)};"])

    return display, scaled, stop


def enter(advance, code):
    outer, powers, inner, records = code
    for cond, start, prefix in [
        (outer, ["execFnBody", "execChildCode"], "exec"),
        (inner, ["execDivide"], "execInner"),
    ]:
        key = cond.prefix
        advance(start, cond.ops, prefix + "Condition")
        prev = prefix + "Condition"
        for i, col in enumerate(cond.threshold):
            curr = f"{prefix}Threshold{i}"
            advance([prev], col, curr)
            prev = curr
        advance([prev], [key + "Then"], prefix + "IfThen")
        advance([prefix + "IfThen"], [key + "Return0"], prefix + "Positive")
        advance([prefix + "Positive"], cond.branches[0], prefix + "ThenValue")
        advance([prefix + "ThenValue"], [key + "Else"], prefix + "Alternative")
        advance([prefix + "Alternative"], [key + "Return1"], prefix + "Negative")
        advance([prefix + "Negative"], cond.branches[1], prefix + "ElseValue")
    suffix.enter(advance, records)
    advance(["execAlternative"], powers, "execDivide")
    advance(["execDivide"], ["divideReturn"], "execDivideReturn")
    advance(["execDivideReturn"], ["quotientReturn"], "execElseValue")
    advance(["execInnerElseValue"], ["innerComplete"], "execElseValue")
    advance(["execElseValue"], ["ifComplete"], "execFunction")
