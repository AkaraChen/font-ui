"""Xoshiro256** using the VM's unsigned words and per-state registry."""

from lex import INTEGERS as U
from lex import SIGNED
from machine import rename, reorder
from runtime import COUNT, DATA, PTR, VAL
from words32 import D, Z


def random_words(m, register, promote):
    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    N = [*SIGNED, *PTR]
    seed = "math.randomseed"
    draw = "math.random"
    # Arg conversion is done before saving. Record the seeds and defer
    # the sixteen discarded transitions until the state is first read.
    r(["call", COUNT[0], seed], ["library", "randomSlot", "getRandom", "drawSeed"])
    r(["call", COUNT[1], VAL, seed], ["seedArg", 3, Z])
    for i, c in enumerate(COUNT[2:], 2):
        move(["call", c, *[VAL] * i, seed], ["seedArg", i + 2, i + 1])
    r(["seedArg", VAL, "nil"], ["seedArg", 2, Z])
    r(["seedArg", VAL, VAL], ["call", COUNT[1], 2, "math.tointeger", "seedX", 3])
    r(["got", "nil", "seedX", VAL], ["raise", "integerFormat"])
    move(["got", N, "seedX", VAL], ["call", COUNT[1], 4, "math.tointeger", "seedY", 2])
    r(["got", "nil", "seedY", N], ["raise", "integerFormat"])
    r(["got", N, "seedY", N], ["library", "randomSlot", "writeSeed", 2, 4])
    move(
        ["got", PTR, "writeSeed", N, N], ["replace", 2, "rndSeed", 5, 4, "received", COUNT[2], 4, 5]
    )
    # Stateless shaping has no clock or OS entropy. Start the private
    # sequence from a fixed nonzero state and take the next pair from
    # its first state word and the next output on an argumentless seed.
    r(["got", PTR, "getRandom"], ["read", 2, "readRandom", 2])
    # Before the first draw there is no ambient entropy or earlier state.
    # Return the default deterministic seed, or expand it on a direct draw.
    r(["readRandom", "table", "nil", Z, PTR, "drawSeed"], ["got", 5, "writeSeed", Z, Z])
    r(["readRandom", "table", "nil", Z], ["step256", Z, U[255], Z, Z, "warm", U[16]])
    r(["readRandom", "rndSeed", N, N], ["step256", 3, U[255], 4, Z, "warm", U[16]])
    r(["readRandom", "rndState", PTR, PTR], ["read", 3, "rndFirst", 4])
    move(["rndFirst", "rndPair", N, N, PTR], ["read", 5, "rndSecond", 3, 4])
    move(["rndSecond", "rndPair", N, N, N, N], ["drawState", 5, 6, 3, 4])
    # s2 ^= s0, s3 ^= s1, s0 ^= s3, s1 ^= s2,
    # s2 ^= old_s1 << 17, s3 = rotl(s3,45).
    # Keep expanded state across all discarded rounds. Packing words
    # after each XOR would allocate over 800 records per seeded draw.
    staged, read = register("bitResult", D)
    other, fetch = register("bitOperand", D)
    bus, transfer = register("quotientDigit", D)
    word = [D] * 11
    cells = ["?"] * 11
    # Expand in reverse order, prepending each word to its successors.
    move(["step256", N, N, N, N], ["expandBits", 5, "grow3", 2, 3, 4])
    for n in range(3, 0, -1):
        move(
            ["bits", *word, "grow" + str(n), *[N] * n],
            ["expandBits", 13 + n, "grow" + str(n - 1), *range(14, 14 + n - 1), *range(2, 13)],
        )
    r(["bits", *word, "grow0"], ["round256", *range(2, 13)])
    # In one pass pair A with C and B with D, retaining A and B
    # in the second register bank for the subsequent three XORs.
    # When a register is to the right of multiple pending slots, expose
    # one placeholder at a time. The bus can only target the first one.
    show = promote("?2")
    take = [show, *fetch]
    late = ["?2"] * 11
    pairAB = [k for i in range(2, 24) for k in (i, (i, staged), "?2")]
    r(
        ["round256", *word * 4],
        ["takeAB", *range(2, 24), *[(i, other) for i in range(24, 46)], "firstMix"],
    )
    r(["takeAB", *word * 2], ["takeA", *range(2, 13), *pairAB[33:]])
    r(["takeA", *word], ["xorDigits", *pairAB[:33]], after=take * 22)
    for i, v in enumerate(D):
        r(["xorDigits", v, D], [(3, {x: other[D[j ^ i]] for j, x in enumerate(D)}), "xorDigits"])
    r(["xorDigits", "firstMix"], ["split256", *cells * 4], after=read * 22 + fetch * 22)
    clone = [
        k for i in range(2, 46) for k in ([i, (i, other)] if i in range(13, 24) or i >= 35 else [i])
    ]
    r(["split256", *word * 4], ["liftB", *range(2, 35), *clone[-22:]])
    r(["liftB", *word * 2], ["shiftB", *late, "turnD", *late, *clone[:33]], after=take * 22)
    # Once both projections are staged, the three operands are Y,
    # X, B<<17. The last eleven cells receive rotl(Y,45) directly.
    pairABC = [k for i in range(2, 35) for k in ([i, (i, bus), "?2"] if i >= 24 else [i, "?2"])]
    r(
        ["foldRotation", "mix256", *word * 4],
        ["mixX", *range(3, 36), *[(i, other) for i in range(36, 47)], "finalMix", *late],
    )
    r(["mixX", *word * 3], ["mixB", *range(2, 24), *pairABC[-33:]])
    r(
        ["mixB", *word * 2],
        ["xorDigits", *pairABC[:44]],
        after=take * 11 + [show, *transfer] * 11 + [show, *read] * 22,
    )
    r(["xorDigits", "finalMix"], ["end256", *cells * 3], after=fetch * 33)
    r(
        ["end256", *word * 4, "warm", U[2:17]],
        ["round256", *range(2, 46), "warm", (47, rename(U[2:17], U[1:16]))],
    )
    r(
        ["end256", *word * 4, "warm", U[1]],
        ["packLong", *range(2, 13), "finish1", *range(13, 46), "drawSeeded"],
    )
    r(["end256", *word * 4], ["packLong", *range(2, 13), "finish1", *range(13, 46)])
    for i in range(1, 4):
        move(
            ["got", N, "finish" + str(i), *[N] * (i - 1), *word],
            ["packLong", *range(3 + i, 14 + i), "finish" + str(i + 1), 2, *range(4, 3 + i)],
        )
    move(["got", N, "finish4", N, N, N, "drawSeeded"], ["drawState", 6, 5, 4, 2])
    move(["got", N, "finish4", N, N, N], ["stepped", 6, 5, 4, 2])
    variants = set()
    for distance in (7, 45, 17):
        tag = "rot" + str(distance)
        if distance == 7:
            r([tag, N], ["expandBits", 2, tag + "bits"])
        dest = []
        for start in range(0, 64, 6):
            by_source = {}
            for bit in range(start, min(64, start + 6)):
                old = bit - distance
                if old < 0 and distance == 17:
                    continue
                old %= 64
                by_source.setdefault(old // 6, []).append((bit - start, old % 6))
            parts = []
            for j, spec in by_source.items():
                values = [sum(((v >> i) & 1) << k for k, i in spec) for v in range(64)]
                parts.append((len(spec), (2 + j, rename(D, [D[v] for v in values])), set(values)))
            assert len(parts) <= 2
            while len(parts) < 2:
                parts.append((0, Z, {0}))
            parts.sort(key=lambda t: t[0])
            variants.update(parts[0][2])
            dest.extend(x[1] for x in parts)
        if distance == 7:
            move(["bits", *[D] * 11, tag + "bits"], ["foldRotation", *dest, "endRotation"])
        if distance == 17:
            move(["shiftB", *word], ["foldRotation", *dest, "nextRotation"])
        if distance == 45:
            move(["turnD", *word], ["foldRotation", *dest, "mix256"])
    r(["foldRotation", "nextRotation"], [])
    for value in sorted(variants):
        r(
            ["foldRotation", D[value], D],
            [(3, {v: staged[D[i | value]] for i, v in enumerate(D)}), "foldRotation"],
        )
    r(["foldRotation", "endRotation"], ["packLong", *["?"] * 11], after=read * 11)
    # output = rotl(s1 * 5, 7) * 9. Use shifts and additions to
    # avoid a full-width multiplication by a sparse multiplier.
    move(["drawState", N, N, N, N], ["shl", U[2], 3, "timesFive", 2, 3, 4, 5])
    move(["got", N, "timesFive", N, N], ["add", 2, 5, "five", 4, 5])
    r(["got", N, "five"], ["rot7", 2, "timesNine"])
    r(["got", N, "timesNine"], ["shl", U[3], 2, "nine", 2])
    r(["got", N, "nine", N], ["add", 2, 4, "sample"])
    move(["got", N, "sample", N, N, N, N, PTR, "drawSeed"], ["got", 8, "writeSeed", 2, 4])
    move(
        ["got", N, "sample", N, N, N, N, PTR, "drawWord"],
        ["step256", 4, 5, 6, 7, "saveState", 8, 2],
    )
    r(["stepped", N, N, N, N, "saveState", PTR, N], ["new", "rndPair", 2, 3, "rndLeft", 4, 5, 7, 8])
    move(["rndLeft", PTR, N, N, PTR, N], ["new", "rndPair", 3, 4, "rndRight", 2, 5, 6])
    move(["rndRight", PTR, PTR, PTR, N], ["replace", 4, "rndState", 3, 2, "randomResult", 5])
    r(["call", COUNT[0], draw], ["library", "randomSlot", "getRandom", "drawWord", "unitFloat"])
    r(["call", COUNT[1], Z, draw], ["library", "randomSlot", "getRandom", "drawWord", "rawWord"])
    r(["randomResult", N, "rawWord"], ["got", 2])
    r(["randomResult", N, "unitFloat"], ["shr", U[11], 2, "unitBits"])
    # Keep the significant 53 bits of each draw. Reuse the same
    # reduction as binary literals to give equal draws identical values.
    from arithmetic import VALUES

    r(["got", N, "unitBits"], ["got", VALUES[-53], "binaryScale", 2])
    # next advances even for invalid intervals. Project a full-width
    # value to the smallest covering power of two and reject the
    # excess codes. Reduction modulo the range would bias the sample.
    r(
        ["call", COUNT[1], VAL, draw],
        ["library", "randomSlot", "getRandom", "drawWord", "upperBound", 3],
    )
    r(
        ["call", COUNT[2], VAL, VAL, draw],
        ["library", "randomSlot", "getRandom", "drawWord", "bothBounds", 3, 4],
    )
    for i, c in enumerate(COUNT[3:], 3):
        r(
            ["call", c, *[VAL] * i, draw],
            ["library", "randomSlot", "getRandom", "drawWord", "badArity"],
        )
    r(["randomResult", N, "badArity"], ["raise", "randomArity"])
    move(
        ["randomResult", N, "upperBound", VAL],
        ["call", COUNT[1], 4, "math.tointeger", "upperInt", 2],
    )
    r(["got", Z, "upperInt", N], ["got", 4])
    r(["got", "nil", "upperInt", N], ["raise", "integerFormat"])
    r(["got", N, "upperInt", N], ["rndBounds", 2, U[1], 4])
    move(
        ["randomResult", N, "bothBounds", VAL, VAL],
        ["call", COUNT[1], 5, "math.tointeger", "lowerInt", 4, 2],
    )
    r(["got", "nil", "lowerInt", VAL, N], ["raise", "integerFormat"])
    move(
        ["got", N, "lowerInt", VAL, N], ["call", COUNT[1], 4, "math.tointeger", "otherBound", 2, 5]
    )
    r(["got", "nil", "otherBound", N, N], ["raise", "integerFormat"])
    r(["got", N, "otherBound", N, N], ["rndBounds", 2, 4, 5])
    move(["rndBounds", N, N, N], ["le", 2, 3, "validRange", 2, 3, 4])
    r(["got", "false", "validRange", N, N, N], ["raise", "emptyInterval"])
    move(["got", "true", "validRange", N, N, N], ["sub", 5, 4, "rangeSpan", 5, 6])
    r(["got", N, "rangeSpan", N, N], ["expandBits", 2, "rangeMask", 2, 4, 5])
    high = {d: D[(1 << i.bit_length()) - 1] for i, d in enumerate(D)}
    for k in range(10, -1, -1):
        r(
            ["bits", *[D] * k, D[1:] if k else D, *[Z] * (10 - k), "rangeMask"],
            ["packLong", *[D[63]] * k, (k + 2, high), *[Z] * (10 - k), "maskReady"],
        )
    move(["got", N, "maskReady", N, N, N], ["projectWord", 6, 2, 4, 5])
    r(["randomResult", N, "retryRange"], ["projectWord", 2])
    r(["projectWord", N, N, N, N], ["bitAnd", 2, 3, "checkRange", 3, 4, 5])
    move(
        ["got", N, "checkRange", N, N, N],
        ["call", COUNT[2], 2, 5, "math.ult", "outside", 2, 4, 5, 6],
    )
    r(
        ["got", "true", "outside", N],
        ["library", "randomSlot", "getRandom", "drawWord", "retryRange"],
    )
    r(["got", "false", "outside", N, N, N, N], ["add", 4, 7])
