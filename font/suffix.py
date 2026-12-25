"""Store a literal suffix per arm and copy it only on a selected call."""

from itertools import chain

from machine import group

LIMIT = 8


def define(m, index, ret, names, inner, params, places):
    prefix = f"Label{index}"
    call = m.mark(prefix + "Call")
    arg = m.mark(prefix + "Arg")
    m.lookup(
        prefix + "Function",
        [f"sub {f} fixedChild {ret} {v}' by {call};" for f, v in zip(inner, names)],
        [*inner, "fixedChild", ret, *names, call],
    )
    m.lookup(
        prefix + "Argument",
        [f"sub {p} {call} {v}' by {arg};" for p, v in zip(params, names)],
        [*params, call, *names, arg],
    )
    # Keep the second exponent independent from the assignment divisor.
    exponents = m.array(prefix + "Exponent", places + 1)
    m.lookup(
        prefix + "Power",
        [
            f"sub {call} k40 {arg} " + ("k47 k49 " + "k48 " * i if i else "") + f"k41 by {v};"
            for i, v in enumerate(exponents)
        ],
    )
    begin = m.mark(prefix + "Start")
    end = m.mark(prefix + "End")
    m.lookup(prefix + "Start", [f"sub {group(exponents)} concat' openString by {begin};"])
    m.lookup(prefix + "Open", [f"sub {begin} openString by {begin};"])
    letters = m.chars + m.esc
    banks = [m.array(prefix + f"Char{i}x", len(letters)) for i in range(LIMIT)]
    m.lookup(
        prefix + "Contents",
        [
            f"sub {group(prev)} {group(letters)}' by {group(row)};"
            for prev, row in zip([[begin], *banks], banks)
        ],
    )
    m.lookup(
        prefix + "Close",
        [f"sub {group([begin, *chain.from_iterable(banks)])} closeString' by {end};"],
    )
    return exponents, banks


def select(m, arms, records, shifts):
    """Emit the shift marker followed by the chosen arm's text slots."""
    slots = [m.array(f"suffix{i}x", LIMIT) for i in range(len(arms))]
    for i, (arm, (exponents, _)) in enumerate(zip(arms, records)):
        choose = m.array(f"selected{i}x", len(exponents))
        m.lookup(
            f"ReadExponent{i}",
            [f"sub {e} {arm}' by {s};" for e, s in zip(exponents, choose)],
            [*exponents, arm],
        )
        m.lookup(
            f"BeginLabel{i}",
            [
                f"sub {s} by {shift} concat openString " + " ".join(slots[i]) + " closeString;"
                for s, shift in zip(choose, shifts)
            ],
        )
    # The letter substitutions are shared between columns and arms.
    letters = m.chars + m.esc
    for j, c in enumerate(letters):
        m.lookup(
            f"CopySuffix{j}", [f"sub {group(chain.from_iterable(slots))} by {c};"], feature=None
        )
    for i, (_, banks) in enumerate(records):
        for j, (bank, slot) in enumerate(zip(banks, slots[i])):
            m.lookup(
                f"Suffix{i}x{j}",
                [f"sub {g} {slot}' lookup CopySuffix{k};" for k, g in enumerate(bank)],
                [*bank, slot],
            )
    m.lookup("TailPadding", [f"sub {slot} by NULL;" for slot in chain.from_iterable(slots)])


def enter(advance, records):
    for i, (exponents, banks) in enumerate(records):
        prev = "execInner" + ("Positive" if i == 0 else "Negative")
        prefix = f"Label{i}"
        state = "exec" + prefix
        advance([prev], exponents, state + "Call")
        advance([state + "Call"], [prefix + "Start"], state + "String")
        advance([state + "String"], chain.from_iterable(banks), state + "String")
        advance(
            [state + "String"],
            [prefix + "End"],
            "execInner" + ("ThenValue" if i == 0 else "ElseValue"),
        )
