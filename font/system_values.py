"""Frozen POSIX clocks for independent file shaping.

The fixture supplies two uint32 second readings. The clock stays fixed for
the run. Each call returns a reference to one of the two immutable values.
"""

from decimal_output import decimal
from machine import group

CLOCKS = ("clock", "time")


def clock_calls(m):
    arrays = [m.array(f"timeBank{i}v", 16) for i in range(16)]
    final = arrays[-1]
    result = []
    for name in CLOCKS:
        call = m.mark(name + "Call")
        ref = m.mark(name + "Value")
        result.append(ref)
        m.lookup(name + "Request", [f"sub kwos k46 kw{name} k40 k41 by {call};"])
        m.lookup(
            name + "Resolve", [f"sub {group(final + [ref])} {call}' by {ref};"], final + [ref, call]
        )
    return result


def display_time(m):
    for j, name in enumerate(CLOCKS):
        # Resolve the reference only at an executed print, retaining the
        # input bank as a source for further uses of the same handle.
        start = m.mark(name + "Start")
        indices = m.array(name + "Index", 8)
        bits = m.array(name + "Digit", 2)
        nums = m.array(name + "Raw", 16)
        end = m.mark(name + "End")
        slot = m.mark(name + "Slot")
        suffix = " execOut46 execOut48" if name == "clock" else ""
        m.lookup(
            name + "Initialize",
            [f"sub execRead{name} by {start} {' '.join(indices)} {bits[0]} {end} {slot}{suffix};"],
        )
        for col, n in enumerate(nums):
            m.lookup(f"{name}Load{col}", [f"sub {group(indices)} by {n};"], feature=None)
        for i, k in enumerate(indices):
            bank = m.array(f"timeBank{8 * j + i}v", 16)
            m.lookup(
                name + "Read" + str(i),
                [f"sub {v} {k}' lookup {name}Load{col};" for col, v in enumerate(bank)],
                [*bank, k],
            )
        m.lookup(
            name + "Bits",
            [
                f"sub {n} by " + " ".join(bits[(v >> i) & 1] for i in range(4)) + ";"
                for v, n in enumerate(nums)
            ],
        )
        sign, end, take = decimal(m, bits, name, slot, start, 10)
        zero = m.mark(name + "LeadingZero")
        m.lookup(name + "Pad", [f"sub [{slot} {zero}] {take[0]}' {group(take)} by {zero};"])
        m.lookup(name + "Output", [f"sub {g} by execOut{i + 48};" for i, g in enumerate(take)])
        m.lookup(
            name + "Erase", [f"sub {g} by NULL;" for g in [slot, zero, *bits, end, sign, start]]
        )
    m.lookup(
        "FreeTime",
        [f"sub {g} by NULL;" for g in m.hidden if g.startswith(("timeBank", "timeHeader"))],
    )
