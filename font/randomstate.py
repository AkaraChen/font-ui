"""64-bit Lua random state. Each bit position is one glyph, LSB first.

The four low bits are the xor/rotate generator lanes. The upper bits
transport entropy and returned values unchanged through the seed warm-up.
See Lua 5.5.1 lmathlib.c nextrand and setseed.
"""

from loadfile import CHARS
from machine import group, key


def selected(array, test):
    return [g for i, g in enumerate(array) if test(i)]


def permute(m, name, source, bit, dest, shift, wrap=False):
    """Flag column i when the source bit in column i-shift is set."""
    # Already visited columns retain their original payload plus one flag.
    yes = group(selected(source, bit) + selected(dest, bit))
    either = group(source + dest)
    src, dst = group(source), group(dest)
    rules = [f"sub {yes} " + (either + " ") * (shift - 1) + f"{src}' by {dst};"]
    if wrap:
        rules.append(f"sub {src}' " + (either + " ") * (63 - shift) + f"{yes} by {dst};")
    m.lookup(name, rules, feature=None)


def warm(m, name, registers):
    """Perform 16 state advances, without any precomputed seeded streams."""
    size = len(registers)
    rotate = m.array(name + "R", size)
    toggle = m.array(name + "X", size * 2)
    permute(m, name + "Rotate", registers, lambda x: (x >> 3 ^ x >> 1) & 1, rotate, 45, True)
    permute(m, name + "Shift", registers + rotate, lambda x: x & 2, toggle, 17)
    transitions = []
    for i, glyph in enumerate(registers + rotate + toggle):
        a, b, c, d = [(i >> k) & 1 for k in range(4)]
        x = i // (2 * size)
        r = (i // size) % 2
        value = (i % size & ~15) | (a ^ d ^ b) | ((b ^ c ^ a) << 1) | ((c ^ a ^ x) << 2) | (r << 3)
        transitions.append(f"sub {glyph} by {registers[value]};")
    m.lookup(name + "Update", transitions, feature=None)
    for i in range(16):
        for op, src in [
            ("Rotate", registers),
            ("Shift", registers + rotate),
            ("Update", registers + rotate + toggle),
        ]:
            m.lookup(f"{name}{op}{i}", [f"sub {group(src)}' lookup {name}{op};"])


def multiply(m, name, bits, shift):
    """Compute x + (x << shift) modulo 2^64. Carry travels left to right."""
    shifted = m.array(name + "Set", 4)
    permute(m, name + "Shift", bits, lambda x: x & 1, shifted, shift)
    m.lookup(name + "Gather", [f"sub {group(bits)}' lookup {name}Shift;"])
    result = m.array(name + "Sum", 8)

    def sums(carry):
        return group(
            result[
                (i & 2)
                | ((i & 1) + (i >> 2) + carry & 1)
                | (((i & 1) + (i >> 2) + carry) >> 1 << 2)
            ]
            for i in range(8)
        )

    m.lookup(
        name + "Add",
        [
            f"sub {group(result[4:])} {group(bits + shifted)}' by {sums(1)};",
            f"sub {group(bits + shifted)}' by {sums(0)};",
        ],
    )
    m.lookup(name + "Wrap", [f"sub {group(result)} by {group(bits * 2)};"])


def entropy_channel(m):
    """Use a single ranged alternate instead of competing for feature masks.

    Keep the input characters and their offsets intact. A temporary mark
    beside each of the first 16 keys receives one nibble of auxiliary data.
    Copy those marks into a prefix bank before lexing the original source.
    """
    header = m.array("auxHead", 16)
    m.lookup("EntropyHeader", [f"sub beginRun by {' '.join(header)} beginRun;"], feature="cv01")
    channel = m.mark("aux")
    m.lookup("EntropyKeys", [f"sub {key(c)} by {key(c)} {channel};" for c in CHARS], feature="cv01")
    raw = m.array("nibble", 16)
    m.lookup("EntropyNibbles", [f"sub {channel} from {group(raw)};"], feature="cv01")
    slots = [m.array(f"aux{i}v", 16) for i in range(16)]
    data = [g for slot in slots for g in slot]
    m.lookup(
        "NumberNibbles",
        [f"sub {group(slots[i - 1])} {group(raw)}' by {group(slots[i])};" for i in range(1, 16)]
        + [f"sub {group(raw)}' by {group(slots[0])};"],
        raw + data,
    )
    for i, slot in enumerate(slots):
        bank = m.array(f"bank{i}v", 16)
        m.lookup(
            f"Save{i}",
            [f"sub {header[i]}' {g} by {v};" for g, v in zip(slot, bank)],
            [header[i], *slot],
        )
    m.lookup("ClearNibbles", [f"sub {g} by NULL;" for g in [channel, *data, *raw]])


def randomseed(m):
    # The file fixture supplies two independent uint32s of system entropy
    # (Lua initialization and randomseed()). The second returned word is
    # computed here from the previous stream, not supplied by the caller.
    call = m.mark("rngCall")
    m.lookup("SeedCall", [f"sub kwmath k46 kwrandomseed k40 k41 by {call};"])
    channels = m.array("entropy", 16)
    a = m.array("startup", 32)
    result = m.array("rngState", 64)
    lo = m.array("lowEntropy", 16)
    hi = m.array("highEntropy", 16)
    m.mark("seedStart")
    m.mark("seedEnd")
    m.lookup(
        "SeedInput",
        [f"sub {call} by seedStart {' '.join(channels)} " + (a[0] + " ") * 32 + "seedEnd;"],
    )
    for i, channel in enumerate(channels):
        bank = m.array(f"bank{i}v", 16)
        m.lookup(
            f"Entropy{i}",
            [f"sub {g} {channel}' by {v};" for g, v in zip(bank, lo if i < 4 else hi)],
            [channel, *bank],
        )
    m.lookup(
        "ClearBank", [f"sub {g} by NULL;" for g in m.hidden if g.startswith(("bank", "auxHead"))]
    )
    # Two bits of each entropy word per feature. Initialize s1 to 0xff.
    unpack = []
    for src, base in [(lo, 2), (hi, 0)]:
        for i, g in enumerate(src):
            pair = [a[base | (i >> j & 1) | ((i >> (2 + j) & 1) << 4)] for j in [0, 1]]
            unpack.append(f"sub {g} by {' '.join(pair)};")
    m.lookup("SeedBits", unpack)
    warm(m, "Startup", a)
    bits = m.array("rngWord", 4)
    m.lookup("Word", [f"sub {g} by {bits[(i >> 1 & 1) | (i >> 3 & 2)]};" for i, g in enumerate(a)])
    multiply(m, "TimesFive", bits, 2)
    rotated = m.array("rotatedWord", 4)
    permute(m, "RotateSeven", bits, lambda x: x & 1, rotated, 7, True)
    m.lookup("GatherWord", [f"sub {group(bits)}' lookup RotateSeven;"])
    m.lookup(
        "OutputWord",
        [f"sub {group(bits + rotated)} by {group(bits[(i & 2) | (i >> 2)] for i in range(8))};"],
    )
    multiply(m, "TimesNine", bits, 3)
    # Keep both returned integers in bits 4 and 5 of the new register.
    # Load them into lanes 0 and 2, and reset lane 1 to 0xff.
    first = m.array("seedLow", 4)
    m.lookup(
        "LowByte",
        [
            "sub seedStart " + (group(first) + " ") * i + f"{group(bits)}' by {group(first)};"
            for i in range(8)
        ],
    )
    init = []
    for i, g in enumerate(bits + first):
        x, y = i >> 1 & 1, i & 1
        val = x | (2 if i >= 4 else 0) | (y << 2) | (x << 4) | (y << 5)
        init.append(f"sub {g} by {result[val]};")
    m.lookup("NewState", init)
    warm(m, "Reseed", result)
    return result
