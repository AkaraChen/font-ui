"""Frozen POSIX clocks for independent file shaping.

The fixture supplies two uint32 second readings. The clock stays fixed for
the run. Each call returns a reference to one of the two immutable values.
"""

from decimal_output import decimal
from loadfile import CHARS
from machine import group, key

CLOCKS = ("clock", "time")


def channel(m):
    # First 16 input clusters carry 8 little-endian nibbles per clock.
    header = m.array("timeHeader", 16)
    m.lookup("TimeHeader", [f"sub beginRun by {' '.join(header)} beginRun;"], feature="cv02")
    channel = m.mark("timeInput")
    m.lookup("TimeInput", [f"sub {key(c)} by {key(c)} {channel};" for c in CHARS], feature="cv02")
    raw = m.array("timeNibble", 16)
    m.lookup("TimeValue", [f"sub {channel} from {group(raw)};"], feature="cv02")
    slots = [m.array(f"timeSlot{i}v", 16) for i in range(16)]
    data = [g for slot in slots for g in slot]
    m.lookup(
        "TimeIndex",
        [f"sub {group(slots[i - 1])} {group(raw)}' by {group(slots[i])};" for i in range(1, 16)]
        + [f"sub {group(raw)}' by {group(slots[0])};"],
        raw + data,
    )
    for i, slot in enumerate(slots):
        bank = m.array(f"timeBank{i}v", 16)
        m.lookup(
            f"KeepTime{i}",
            [f"sub {header[i]}' {g} by {v};" for g, v in zip(slot, bank)],
            [header[i], *slot],
        )
    m.lookup("TimeCleanup", [f"sub {g} by NULL;" for g in [channel, *data, *raw]])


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
        for i, k in enumerate(indices):
            bank = m.array(f"timeBank{8 * j + i}v", 16)
            m.lookup(
                name + "Read" + str(i),
                [f"sub {v} {k}' by {n};" for v, n in zip(bank, nums)],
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
