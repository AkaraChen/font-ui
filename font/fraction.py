"""Nonnegative fixed-point addition with %.1f in a unary function.

An integral argument translates the decimal point by a whole number, so
the rounding direction is independent of that argument away from ties.
Reject exact half-way inputs: binary64 representation matters there.
"""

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
    whole = m.array("offsetInt", 10)
    tenth = m.array("tenth", 10)
    # Track below / at / above one half of a tenth while scanning the
    # remaining digits, supporting one through five fractional positions.
    scan = [
        f"sub {plus} {group(d)}' k46 by {group(whole)};",
        f"sub {group(whole)} k46 {group(d)}' by {group(tenth)};",
    ]
    residue = [m.array(f"residue{i}x", 3) for i in range(4)]
    for i, parts in enumerate(residue):
        prev = [tenth] if i == 0 else [[g] for g in residue[i - 1]]
        for j, src in enumerate(prev):
            lookup = [
                parts[(k > 5) + (k >= 5) if i == 0 else j + int(j == 1 and k != 0)]
                for k in range(10)
            ]
            scan.append(f"sub {group(src)} {group(d)}' by {group(lookup)};")
    m.lookup("FractionDigits", scan)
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
    rest = group(g for r in residue for g in r)
    discard = m.mark("oldResidue")
    m.lookup("LastResidue", [f"sub {rest}' {rest} by {discard};"])
    m.lookup("DropResidue", [f"sub {discard} by NULL;"])
    intercept = m.array("intercept", 100)
    code = m.array("fixedChild", 101)
    m.lookup(
        "JoinTenths",
        [
            f"sub {plus} {a} k46 {b} by {intercept[i * 10 + j]};"
            for i, a in enumerate(whole)
            for j, b in enumerate(tenth)
        ],
    )
    # Keep ties unresolved. At this scale any other residue is at least
    # 1e-5 away from the boundary across the entire supported input range.
    m.lookup(
        "RoundTenths",
        [f"sub {v} {done} by {code[i]};" for i, v in enumerate(intercept)]
        + [
            f"sub {v} {s} {done} by {code[i + carry]};"
            for i, v in enumerate(intercept)
            for carry in range(2)
            for s in [group(r[2 * carry] for r in residue)]
        ],
    )
    return code


def apply_offset(m, instructions):
    # Split the operand into integer part and tenths. The argument
    # contributes only to the whole-number addition.
    base = m.array("offsetBase", 11)
    tail = m.array("offsetTail", 10)
    sums = m.array("fixedSum", 20)
    m.lookup(
        "OffsetCall",
        [f"sub {v} by {tail[i % 10]} {base[i // 10]};" for i, v in enumerate(instructions)],
    )
    m.lookup(
        "ApplyOffset",
        [
            f"sub {a} k40 {key(b)} k41 by {sums[i + int(b)]};"
            for i, a in enumerate(base)
            for b in digits
        ],
    )
    result = m.array("fixedText", 200)
    m.lookup(
        "GatherDecimal",
        [
            f"sub {frac} {s} by {result[10 * i + j]};"
            for i, s in enumerate(sums)
            for j, frac in enumerate(tail)
        ],
    )
    m.lookup(
        "FixedText",
        [
            f"sub {v} by openString "
            + " ".join(m.chars[BODY.index(c)] for c in f"{i // 10}.{i % 10}")
            + " closeString;"
            for i, v in enumerate(result)
        ],
    )
