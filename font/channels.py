"""Receive a pair of raw system words in 16 ranged alternates."""

from loadfile import CHARS
from machine import group, key


def channel(m, tag, name, header_name, bank_name):
    # Keep every original character. Carry one auxiliary nibble on a
    # temporary mark beside each of the first sixteen input clusters.
    header = m.array(header_name, 16)
    m.lookup(name + "Header", [f"sub beginRun by {' '.join(header)} beginRun;"], feature=tag)
    aux = m.mark(name + "Input")
    m.lookup(name + "Keys", [f"sub {key(c)} by {key(c)} {aux};" for c in CHARS], feature=tag)
    raw = m.array(name + "Nibble", 16)
    m.lookup(name + "Value", [f"sub {aux} from {group(raw)};"], feature=tag)
    slots = [m.array(f"{name}Slot{i}v", 16) for i in range(16)]
    data = [g for slot in slots for g in slot]
    m.lookup(
        name + "Index",
        [f"sub {group(slots[i - 1])} {group(raw)}' by {group(slots[i])};" for i in range(1, 16)]
        + [f"sub {group(raw)}' by {group(slots[0])};"],
        raw + data,
    )
    banks = [m.array(f"{bank_name}{i}v", 16) for i in range(16)]
    # Share one substitution per column across all 16 positions. Separate
    # substitutions per (position, value) exhaust 16-bit lookup offsets.
    for j in range(16):
        m.lookup(
            f"{name}Write{j}",
            [f"sub {group(header)} by {group(b[j] for b in banks)};"],
            feature=None,
        )
    for i, slot in enumerate(slots):
        m.lookup(
            f"{name}Save{i}",
            [f"sub {header[i]}' lookup {name}Write{j} {g};" for j, g in enumerate(slot)],
            [header[i], *slot],
        )
    m.lookup(name + "Cleanup", [f"sub {g} by NULL;" for g in [aux, *data, *raw]])
