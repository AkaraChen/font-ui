"""Generate the optional event interpreter before Portable UI's style pass.

One print instruction = three decimal places, a vector of ADD operands
indexed by button, then the unfiltered tape. See web/lua/transport.js.
"""

SLOTS = 4
TICKS = 64
INPUTS = {
    "hundreds": 0x2540,
    "tens": 0x2550,
    "units": 0x2560,
    "add": 0x2570,
    "event": 0x2580,
}


def controls():
    for name, base in INPUTS.items():
        for i in range(SLOTS if name == "event" else 10):
            yield f"{name}{i}", base + i
    for name in ("carry", "overflow"):
        for i in range(10 if name == "carry" else 1):
            yield f"{name}{i}", None


def rules():
    def group(name, n=10):
        return "[" + " ".join(f"{name}{i}" for i in range(n)) + "]"

    for name in INPUTS:
        yield f"@{name} = {group(name, SLOTS if name == 'event' else 10)};"
    yield f"@carry = {group('carry')};"
    yield "lookup Pop {"
    for i in range(SLOTS):
        yield f"  sub event{i} by NULL;"
    yield "} Pop;"

    # One decimal adder. Excess over nine is a carry, not a second table of sums.
    for step in range(1, 10):
        sums = [
            f"units{i}" if i < 10 else f"carry{i - 10}" for i in range(step, step + 10)
        ]
        yield f"lookup Plus{step} {{ sub @units by [{' '.join(sums)}]; }} Plus{step};"
    yield "lookup Dispatch {"
    for slot in range(SLOTS):
        for step in range(1, 10):
            vector = ["@add'"] * SLOTS
            vector[slot] = f"add{step}'"
            yield (
                f"  sub @hundreds' @tens' @units' lookup Plus{step} "
                f"{' '.join(vector)} event{slot}' lookup Pop;"
            )
    # A zero operand still consumes the event.
    yield "  sub @hundreds' @tens' @units' " + "@add' " * SLOTS + "@event' lookup Pop;"
    yield "} Dispatch;"

    yield "lookup Inc {"
    for place in ("tens", "hundreds"):
        for i in range(9):
            yield f"  sub {place}{i} by {place}{i + 1};"
    yield "  sub tens9 by overflow0;"
    yield "} Inc;"
    yield "lookup Wrap { sub @carry by @units; sub overflow0 by tens0; } Wrap;"
    yield "lookup CarryOne { sub @hundreds' @tens' lookup Inc @carry' lookup Wrap; } CarryOne;"
    yield "lookup CarryTen { sub @hundreds' lookup Inc overflow0' lookup Wrap; } CarryTen;"
    yield "lookup Tick { sub @hundreds' lookup Dispatch lookup CarryOne lookup CarryTen; } Tick;"
    yield "feature ss01 {"
    yield "  sub @hundreds' " + "lookup Tick " * TICKS + ";"
    yield "} ss01;"

    # Keep printing enabled in the ss01=0 control. Only the initial value survives.
    yield "lookup Drop { sub tens0 by NULL; } Drop;"
    yield "feature calt {"
    yield "  sub hundreds0 tens0' lookup Drop;"
    yield "  lookup Cleanup {"
    for name, length in [("hundreds", 1), ("add", 10), ("event", SLOTS)]:
        for i in range(length):
            yield f"    sub {name}{i} by NULL;"
    yield "  } Cleanup;"
    for place in ("hundreds", "tens", "units"):
        yield (
            f"  sub @{place} by ["
            + " ".join(f"u{48 + i:04X}" for i in range(10))
            + "];"
        )
    yield "} calt;"
