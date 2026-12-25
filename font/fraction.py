"""Nonnegative fixed-point addition with %.1f in a unary function.

Keep all six operand digits until invocation. A scaled argument may cross
a rounding boundary, so rounding the literal alone would lose information.
"""

from itertools import pairwise
from string import digits

from machine import BODY, group, key


def offset(m, names, formals):
    d = list(map(key, digits))
    match = m.mark("updateParameter")
    plus = m.mark("addFraction")
    m.lookup(
        "SelfAdd",
        [f"sub {p} childHead {v}' k61 {v} k43 by {match};" for p, v in zip(formals, names)],
    )
    m.lookup("Plus", [f"sub {match} k61 {group(names)} k43 by {plus};"])
    columns = [m.array(f"offset{i}x", 10) for i in range(6)]
    m.lookup("OffsetPoint", [f"sub {plus} {a} k46 by {b};" for a, b in zip(d, columns[0])])
    m.lookup(
        "FractionDigits",
        [f"sub {group(prev)} {group(d)}' by {group(row)};" for prev, row in pairwise(columns)],
    )
    fmt = m.mark("returnFixed")
    tail = m.mark("returnParameter")
    done = m.mark("endOffset")
    spec = " ".join(m.chars[BODY.index(c)] for c in "%.1f")
    m.lookup(
        "FixedSpec", [f"sub kwreturn libraryFn0 k40 openString {spec} closeString k44 by {fmt};"]
    )
    m.lookup(
        "FixedBinding",
        [f"sub {p} {fmt} {v}' by {tail};" for p, v in zip(formals, names)],
        [*formals, fmt, tail, "closeFunction", *names],
    )
    m.lookup("FixedClose", [f"sub {fmt} {tail} k41 closeFunction by {done};"])
    pad = m.array("offsetPadding", 5)
    m.lookup(
        "OffsetWidth", [f"sub {group(bank)} {done}' by {g};" for bank, g in zip(columns[1:], pad)]
    )
    m.lookup(
        "OffsetPad",
        [
            f"sub {g} by "
            + " ".join([*(r[0] for r in columns[i + 2 :]), m.mark("fixedChild")])
            + ";"
            for i, g in enumerate(pad)
        ],
    )
    return columns


def carry(m, prefix, values, stops):
    """Propagate a carry from low to high, retaining the decimal digit."""
    result = m.array(prefix + "Result", 20)
    m.lookup(
        prefix + "Carry",
        [
            f"rsub {group(values)}' {group(stops[bit] + result[10 * bit : 10 * bit + 10])} by {group(result[bit : bit + len(values)])};"
            for bit in (0, 1)
        ],
    )
    out = m.array(prefix + "Digit", 10)
    m.lookup(prefix + "Keep", [f"sub {group(result)} by {group(out * 2)};"])
    return out


def apply_offset(m, instruction, offset, scaled):
    start, columns, end = scaled
    # A direct unscaled call shares the exact same adder as a divided
    # argument. Six fractional and seven integral places cover both paths.
    unit = len(columns) - 7
    direct = m.array("fixedInput", 10)
    m.lookup(
        "OffsetCall",
        [f"sub {instruction} k40 {key(str(i))} k41 by {g};" for i, g in enumerate(direct)],
    )
    m.lookup(
        "OffsetArgument",
        [
            f"sub {direct[i]} by {start} "
            + " ".join(r[i if j == unit else 0] for j, r in enumerate(columns))
            + f" {end};"
            for i in range(10)
        ],
    )
    sums = m.array("columnSum", 19)
    for i, bank in enumerate(offset):
        row = columns[unit + i]
        m.lookup(
            f"AddCoefficient{i}",
            [f"sub {g} {group(row)}' by {group(sums[k : k + 10])};" for k, g in enumerate(bank)],
            [*bank, *row],
        )
    m.lookup(
        "NoCoefficient",
        [f"sub {group(row)} by {group(sums[:10])};" for row in [*columns[:unit], columns[-1]]],
    )
    decimal = carry(m, "Offset", sums, [[end], []])
    # Round once, after addition. A binary64 half-way result cannot
    # generally be inferred from its base-ten spelling. Reject the tie.
    lower = m.mark("roundDown")
    higher = m.mark("roundUp")
    tail = (group(decimal) + " ") * 4 + end
    m.lookup(
        "GuardDigit",
        [
            f"sub {decimal[5]}' " + (decimal[0] + " ") * 4 + f"{end} by bad;",
            f"sub {group(decimal[:5])}' {tail} by {lower};",
            f"sub {group(decimal[5:])}' {tail} by {higher};",
        ],
    )
    rounded = carry(m, "Rounded", decimal, [[lower], [higher]])
    m.lookup("ClearGuard", [f"sub {guard} by NULL;" for guard in [lower, higher, *decimal]])
    pad = m.mark("fixedLeading")
    m.lookup(
        "FixedLeading",
        [f"sub [{start} {pad}] {rounded[0]}' {group(rounded)} {group(rounded)} by {pad};"],
    )
    tenth = m.array("lastTenth", 10)
    m.lookup("FinalTenth", [f"sub {group(rounded)}' {end} by {group(tenth)};"])
    nums = [m.chars[BODY.index(c)] for c in digits]
    m.lookup(
        "FixedText",
        [
            f"sub {start} by openString;",
            f"sub {pad} by NULL;",
            f"sub {end} by closeString;",
            *[f"sub {g} by {v};" for g, v in zip(rounded, nums)],
            *[f"sub {g} by {m.chars[BODY.index('.')]} {v};" for g, v in zip(tenth, nums)],
        ],
    )


def enter(advance, offset):
    prev = "execChildBody"
    for i, bank in enumerate(offset):
        curr = f"execOffset{i}"
        advance([prev], bank, curr)
        prev = curr
    advance([prev], ["fixedChild"], "execChildCode")
    advance([prev], ["fixedCode"], "execFunction")
