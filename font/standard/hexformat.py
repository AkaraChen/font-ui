"""Binary normalization and hexadecimal floating point rendering."""

from math import gcd

from arithmetic import VALUES
from lex import INTEGERS as U
from lex import SIGNED
from machine import rename
from runtime import COUNT, PTR, SPECIAL, VAL


def hex_format(m, register, move, ch, opts, text):
    r = m.rule
    align, sign, alt, width, precision = opts
    letters = [ch("a"), ch("A")]
    zero, one = U[:2]
    neg = SIGNED[: -len(U)]
    inv = {v: VALUES[abs(n)] for n, v in VALUES.items()}
    signs = [*sign, ch("-")]
    empty = sign[0]
    # The first argument is on top of the untouched format frame.
    for c, inf, nan in zip(letters, ["hexInf", "hexINF"], ["hexNan", "hexNAN"]):
        for v, label in zip(SPECIAL, [inf, inf, nan]):
            mode = rename(align, [align[0], align[1], align[0]])
            move(
                ["fmtApply", c, v, "fmtRender", c, *opts],
                ["fmtPart", label, "fmtPrefix", ch("-") if v == SPECIAL[1] else 7, (6, mode), 9],
            )
    move(
        ["fmtApply", letters, VAL, "fmtRender", letters, *opts],
        ["call", COUNT[1], 3, "tonumber", "hexIn", 7, 5, 10, 8, 6, 9],
    )
    r(
        ["got", "nil", "hexIn", sign, letters, precision, alt, align, width],
        ["fmtError", "integerFormat"],
    )
    r(["got", PTR, "hexIn"], ["read", 2, "hexValue"])
    r(["got", SIGNED, "hexIn"], ["hexNumber", zero, 2])
    r(["hexValue", "negativeZero", zero, zero, sign], ["hexNumber", zero, zero, ch("-")])
    r(["hexValue", "decimalValue", SIGNED, SIGNED], ["hexNumber", 3, 4])
    for f, w in [(neg, SIGNED), (zero, neg)]:
        r(["hexNumber", f, w, sign], ["hexNumber", (2, inv), (3, inv), ch("-")])
    move(["hexNumber", U, U, signs], ["hexSplit", 3, 2, 4])
    # Expand an integer limb into binary digits. A fractional limb is
    # expressed in thousandths. Keep guard and sticky bits beyond the
    # 53rd significant bit even for the smallest non-zero limb.
    bit = ["bit0", "bit1"]

    def binary(x, n):
        return [bit[(x >> i) & 1] for i in reversed(range(n))]

    whole = {u: binary(i, 11) for i, u in enumerate(U)}
    # Limit each nested MultipleSubst expansion to 32 coefficient bits.
    # Split off the low bits first, keeping the fraction limb available
    # for the high word.
    frac_low = {
        u: [u, *binary((i << 64) // 1000, 32), bit[int(bool((i << 64) % 1000))]]
        for i, u in enumerate(U[:1000])
    }
    frac_high = {u: binary((i << 32) // 1000, 32) for i, u in enumerate(U[:1000])}
    nib = U[:16]
    send, fetch = register("sigNibble", nib)
    down = rename(SIGNED[1:], SIGNED[:-1])
    scales = SIGNED
    # Compare unlike representations by normalizing each to the same
    # precision used for rendering. Preserve signs and scale separately.
    integer = [*SIGNED, *PTR]
    pairs = [("decimalValue", SIGNED), ("ratio", U[1:])]
    for k, last in pairs:
        move(
            ["ratioRight", k, SIGNED, last, integer, neg],
            ["hexValue", k, 3, 4, empty, "hexMeet", 5, 6],
        )
    move(
        ["ratioRight", "dyadic", integer, neg, SIGNED, U[1:]],
        ["hexValue", "ratio", 5, 6, empty, "hexMeet", 3, 4],
    )
    move(
        ["decimalTail", "dyadic", integer, neg, SIGNED, SIGNED, "compare"],
        ["hexValue", "decimalValue", 5, 6, empty, "hexMeet", 3, 4],
    )
    # A fraction of a unit on the fixed decimal grid has a small
    # reduced denominator. The two cross-products fit in 22 bits.
    # Comparing them directly also avoids expanding recurring binary
    # digits when the rational numbers are plainly different.

    reduced = {
        VALUES[i]: [VALUES[i // gcd(i, 1000)], U[1000 // gcd(i, 1000)]] for i in range(-999, 1000)
    }
    r(
        ["ratioRight", "decimalValue", list(reduced), zero, SIGNED, U[1:]],
        ["ratioRight", "ratio", (3, reduced), 5, 6],
    )
    r(
        ["decimalTail", "ratio", SIGNED, U[1:], list(reduced), zero, "compare"],
        ["ratioRight", "ratio", 3, 4, (5, reduced)],
    )
    # Compare ratios with positive denominators by cross multiplication.
    # Stack operands are right to left. Reading a peer or multiplying
    # the second pair last reverses the order once.
    from arithmetic import ORDERS

    inverse = rename(ORDERS, ["gt", "lt", "ge", "le"])
    save, restore = register("limit", integer)
    r(
        ["decimalHead", "ratio", SIGNED, U[1:], PTR, PTR, ORDERS],
        ["read", "?", "orderPeer", 3, 4, (6, save), 7],
        after=restore,
    )
    r(
        ["decimalHead", "ratio", SIGNED, U[1:], PTR, SIGNED, ORDERS],
        ["ratioOrder", 3, 4, 6, one, 7],
    )
    r(
        ["decimalTail", "ratio", SIGNED, U[1:], zero, SIGNED, ORDERS],
        ["ratioOrder", 3, 4, 6, one, 7],
    )
    r(
        ["decimalTail", "ratio", SIGNED, U[1:], list(reduced), zero, ORDERS],
        ["ratioOrder", 3, 4, (5, reduced), 7],
    )
    r(
        ["orderPeer", "ratio", SIGNED, U[1:], SIGNED, U[1:], ORDERS],
        ["ratioOrder", 3, 4, 5, 6, (7, inverse)],
    )
    r(
        ["orderPeer", "decimalValue", zero, SIGNED, SIGNED, U[1:], ORDERS],
        ["ratioOrder", 4, one, 5, 6, (7, inverse)],
    )
    r(
        ["orderPeer", "decimalValue", list(reduced), zero, SIGNED, U[1:], ORDERS],
        ["ratioOrder", (3, reduced), 5, 6, (7, inverse)],
    )
    r(
        ["ratioOrder", SIGNED, U[1:], SIGNED, U[1:], ORDERS],
        ["mul", 2, "?", "orderProduct", 3, 4, (5, save), 6],
        after=restore,
    )
    r(
        ["got", integer, "orderProduct", SIGNED, SIGNED, ORDERS],
        [(2, save), "mul", 4, 5, "orderEnd", "?", (6, inverse)],
        after=restore,
    )
    move(["got", integer, "orderEnd", integer, ORDERS], [5, 2, 4])
    # A terminating binary fraction can also arrive as a ratio,
    # for example when a wide coefficient is repeatedly halved.
    # Normalize both orders at binary64 precision before comparison.
    move(
        ["ratioRight", "decimalValue", SIGNED, SIGNED, SIGNED, U[1:]],
        ["hexValue", "ratio", 5, 6, empty, "hexMeetDecimal", 3, 4],
    )
    move(
        ["decimalTail", "ratio", SIGNED, U[1:], SIGNED, SIGNED, "compare"],
        ["hexValue", "ratio", 3, 4, empty, "hexMeetDecimal", 5, 6],
    )
    for target, domain in [("scaledRight", U), ("ratioRight", neg)]:
        move(
            [target, "scientific", SIGNED, SIGNED, integer, domain],
            ["hexValue", "scientific", 3, 4, empty, "hexMeet", 5, 6],
        )
    move(
        ["scaledRight", "shiftedFloat", integer, U, integer, U],
        ["hexValue", "dyadic", 3, 4, empty, "hexMeet", 5, 6],
    )
    move(
        ["scientificOther", ["dyadic", "shiftedFloat"], integer, SIGNED, SIGNED, SIGNED, "compare"],
        ["hexValue", "scientific", 5, 6, empty, "hexMeet", 3, 4],
    )
    r(["hexValue", "shiftedFloat", integer, U], ["hexValue", "dyadic", 3, 4])
    # Cached powers of ten, independent of input. The binary expansion
    # of 10^(e-2) is normalized to a 96-bit integer before multiplying
    # by the three decimal significand digits. The runtime multiplier
    # propagates carry from the least significant digit.
    power, pop = register("powerNibble", nib)
    table = {}
    for e in range(-307, 308):
        a, b = 10 ** max(e - 2, 0), 10 ** max(2 - e, 0)
        k = a.bit_length() - b.bit_length()
        if a << max(-k, 0) < b << max(k, 0):
            k -= 1
        q = (a << max(95 - k, 0)) // (b << max(k - 95, 0))
        assert q.bit_length() == 96
        table[VALUES[e]] = [VALUES[k + 12]] + [
            power[U[(q >> (4 * i)) & 15]] for i in reversed(range(27))
        ]
    ms = U[100:1000]
    r(
        ["hexValue", "scientific", SIGNED, neg, sign],
        ["hexValue", "scientific", 3, (4, inv), ch("-")],
    )
    move(["hexValue", "scientific", list(table), ms], ["sciStart", 4, 3])
    r(["sciStart", ms, list(table)], ["sciMul", zero, 2, U[27], (3, table)])
    r(["sciMul", U, ms, U[1:28]], ["sciDigit", "?", 2, 3, (4, down)], after=pop)
    for i, v in enumerate(nib):
        lo = {g: U[(x * i) % 16] for x, g in enumerate(ms, 100)}
        hi = {g: U[(x * i) // 16] for x, g in enumerate(ms, 100)}
        r(["sciDigit", v, U, ms], ["add", 3, (4, lo), "sciCarry", (4, hi), 4])
    shift = {v: U[i // 16] for i, v in enumerate(U)}
    mask = {v: U[i % 16] for i, v in enumerate(U)}
    move(
        ["got", U, "sciCarry", U, ms, U[:27], SIGNED],
        ["add", (2, shift), 4, "sciMul", 5, 6, 7, (2, mask)],
    )
    r(["got", U, "sciMul"], ["sciMul", 2])
    bits4 = {v: binary(i, 4) for i, v in enumerate(nib)}
    r(
        ["sciMul", zero, ms, zero, SIGNED, *[nib] * 27],
        ["sciLo", 5, *range(6, 24), *[(j, bits4) for j in range(24, 33)]],
    )
    r(
        ["sciLo", SIGNED, *[nib] * 18],
        ["sciHi", 2, *range(3, 12), *[(j, bits4) for j in range(12, 21)]],
    )
    r(["sciHi", SIGNED, *[nib] * 9], ["hexNorm", 2, *[(j, bits4) for j in range(3, 12)]])
    from words32 import D

    move(["hexValue", "dyadic", integer, SIGNED], ["expandBits", 3, "hexWord", 4, 3])
    move(["hexValue", "decimalValue", zero, PTR], ["expandBits", 4, "hexWord", zero, 4])
    move(
        ["bits", *[D] * 10, D[8:16], "hexWord", SIGNED, integer, sign],
        ["sub", 15, zero, "hexAbs", 14, ch("-")],
    )
    r(["got", integer, "hexAbs", SIGNED], ["expandBits", 2, "hexAbsolute", 4])
    move(
        ["bits", *[D] * 11, "hexWord", SIGNED, integer], ["bits", *range(2, 13), "hexAbsolute", 14]
    )
    # Unpack low-first sextets. Give even a one-bit coefficient enough
    # zero padding for the mantissa, guard and sticky positions.
    move(
        ["bits", *[D] * 11, "hexAbsolute", SIGNED],
        ["add", 14, U[65], "hexInput", *range(12, 1, -1)],
    )
    chunk = {v: binary(i, 6) for i, v in enumerate(D)}
    # Bound total expansion per contextual call, including zero padding.
    r(["got", SIGNED, "hexInput", *[D] * 11], ["hexZeros", 2, *range(4, 15), *[bit[0]] * 27])
    r(
        ["hexZeros", SIGNED, *[D] * 11],
        ["hexLowBits", 2, *range(3, 11), *[(j, chunk) for j in range(11, 14)], *[bit[0]] * 27],
    )
    r(["hexLowBits", SIGNED, *[D] * 8], ["hexNorm", 2, *[(j, chunk) for j in range(3, 11)]])
    r(["hexSplit", zero, zero], ["hexReady", zero, *[zero] * 14])
    r(["hexSplit", U, U[:1000]], ["hexTop", 2, (3, frac_low)])
    r(["hexTop", U, U[:1000]], ["hexNorm", U[10], (2, whole), (3, frac_high)])
    # Ratios use long division. Keep the denominator, remainder and
    # a leading 1 as a delimiter for each partial hexadecimal digit.
    # Computing r - (d - r) avoids an oversized intermediate 2*r.
    r(["hexValue", "ratio", neg, U[1:], sign], ["hexRatio", (3, inv), 4, zero, ch("-")])
    r(["hexValue", "ratio", U, U[1:]], ["hexRatio", 3, 4, zero])
    r(["hexRatio", zero, U, SIGNED], ["hexSplit", zero, zero])
    move(["hexRatio", U[1:], U[1:]], ["sub", 3, 2, "hexCompare", 2, 3])
    twice = rename(U[:640], U[:1280:2])
    r(["got", neg, "hexCompare", U[1:640], U, scales[1:]], ["hexRatio", (4, twice), 5, (6, down)])
    move(["got", U, "hexCompare", U, U], ["sub", 5, 2, "hexCheck", 2, 4, 5])
    up = rename(SIGNED[:-1], SIGNED[1:])
    r(["got", U, "hexCheck", U, U, U[:640], scales[:-1]], ["hexRatio", 5, (6, twice), (7, up)])
    r(["got", neg, "hexCheck", U, U, U, SIGNED], ["hexDiv", send[one], 4, 6, one, U[13], 7])
    digitMap = {g: send[U[i]] for i, g in enumerate(U[16:32])}
    r(
        ["hexDiv", U, U, U[16:32], U[1:14], SIGNED],
        ["hexDiv", 2, 3, (4, digitMap), one, (5, down), 6],
    )
    move(["hexDiv", U, U], ["sub", 2, 3, "hexHalf", 2, 3])
    r(["got", U, "hexHalf", U, U], ["sub", 2, 4, "hexStep", 5])
    r(["got", zero, "hexStep", U, U, zero], ["hexGuard", "nil"])
    r(["got", neg, "hexStep", U, U, zero], ["hexGuard", "false"])
    r(["got", U, "hexStep", U, U, zero], ["hexGuard", "true"])
    r(["got", neg, "hexStep", U, nib], ["add", 2, 4, "hexLow", 4, (5, twice)])
    r(["got", U, "hexLow", U, U], ["hexDiv", 2, 4, 5])
    r(["got", U, "hexStep", U, nib], ["hexDiv", 2, 4, (5, rename(nib, U[1:32:2]))])
    r(["hexNorm", scales[1:], bit[0]], ["hexNorm", (2, down)])
    r(["hexNorm", scales, bit[1]], ["hexGroup", U[13], 2, send[one]])
    for i in range(16):
        r(["hexGroup", U[1:14], scales, *binary(i, 4)], ["hexGroup", (2, down), 3, send[U[i]]])
    r(["hexGroup", zero, scales, bit[0]], ["hexGuard", "false", 3])
    r(["hexGroup", zero, scales, bit[1]], ["hexGuard", "nil", 3])
    carry = ["true", "false", "nil"]
    r(["hexGuard", "nil", scales, bit[1]], ["hexGuard", "true", 3])
    r(["hexGuard", carry, scales, bit], ["hexGuard", 2, 3])
    move(["hexGuard", carry, scales], ["hexRound", U[14], 2, 3])
    # Round to nearest, ties to even. Place the rounded digits back
    # on the stack, then separately apply the requested printf precision.
    r(["hexRound", zero, carry, scales], ["hexReady", 4])
    r(["hexRound", U[1:15], carry, scales], ["hexRounding", "?", (2, down), 3, 4], after=fetch)
    inc = rename(nib[:-1], nib[1:])
    for how, items in [("true", nib), ("nil", nib[1::2]), ("false", nib), ("nil", nib[::2])]:
        if how == "true" or how == "nil" and items[0] == one:
            r(["hexRounding", U[15], U, how, scales], ["hexRound", 3, "true", 5, zero])
            items = items[:-1]
            move(["hexRounding", items, U, how, scales], ["hexRound", 3, "false", 5, (2, inc)])
        else:
            move(["hexRounding", items, U, how, scales], ["hexRound", 3, "false", 5, 2])
    mantissa = [*[nib] * 14, signs]
    move(
        ["hexReady", scales, *mantissa, "hexMeetDecimal", SIGNED, SIGNED],
        ["hexValue", "decimalValue", 19, 20, empty, "hexEqual", 2, *range(3, 18)],
    )
    move(
        ["hexReady", scales, *mantissa, "hexMeet", integer, SIGNED],
        ["hexValue", "dyadic", 19, 20, empty, "hexEqual", 2, *range(3, 18)],
    )
    move(
        ["hexReady", scales, *mantissa, "hexEqual", scales],
        ["compare", 2, 19, "mantissaEqual", *range(3, 18)],
    )
    for i in range(15):
        suffix = mantissa[i:]
        move(
            ["sameValue", "mantissaEqual", *suffix, suffix[0]],
            ["compare", 3, 3 + len(suffix), "mantissaEqual", *range(4, 3 + len(suffix))],
        )
        r(["different", "mantissaEqual", *suffix, *suffix], ["different"])
    r(["sameValue", "mantissaEqual"], ["sameValue"])
    r(["different", "mantissaEqual"], ["different"])
    r(["hexReady", scales, nib], ["hexReady", 2, (3, send)])
    frame = [signs, letters, precision, alt, align, width]
    for e, sgn in [(neg, ch("-")), (U, ch("+"))]:
        move(
            ["hexReady", e, *frame],
            ["call", COUNT[1], (2, inv), "tostring", "hexExponent", sgn, 4, 5, 6, 3, 7, 8],
        )
    r(["got", text, "hexExponent", signs], ["concat", 2, 4, "hexMarker"])
    r(
        ["got", text, "hexMarker", letters],
        ["concat", 2, (4, rename(letters, [ch("p"), ch("P")])), "hexSize", 4],
    )
    extra = rename(U[14:100], U[1:87])
    move(
        ["got", text, "hexSize", letters, U[14:100]],
        ["call", COUNT[2], (5, extra), ch("0"), "string.rep", "hexExtra", 2, 4],
    )
    move(["got", text, "hexExtra", text, letters], ["concat", 4, 2, "hexSize", 5, U[13]])
    # Discard low nibbles before generating the mantissa. Carry through
    # a string of f's, and retain the low bit for an exact tie.
    skip = {"nil": zero, **{u: U[13 - i] for i, u in enumerate(U[:14])}}
    move(
        ["got", text, "hexSize", letters, list(skip)],
        ["hexSkip", (5, skip), "false", U[13], 2, 4, 5],
    )
    r(["hexSkip", U[1:14], carry, U], ["hexDropped", "?", (2, down), 3, (4, down)], after=fetch)
    r(["hexDropped", nib[1:], U[1:], carry], ["hexSkip", 3, "true"])
    r(["hexDropped", zero, U[1:], carry], ["hexSkip", 3, 4])
    r(["hexDropped", U[8], zero, "false"], ["hexSkip", zero, "nil"])
    r(["hexDropped", nib[8:], zero, carry], ["hexSkip", zero, "true"])
    r(["hexDropped", nib[:8], zero, carry], ["hexSkip", zero, "false"])
    r(["hexSkip", zero, carry, U], ["hexNext", 3, 4])
    r(["hexNext", carry, zero, text, letters, ["nil", zero], "false"], ["hexLead", 2, 3, 4, 5])
    move(
        ["hexNext", carry, zero, text, letters, precision, alt],
        ["concat", 4, ch("."), "hexDot", 2, 5],
    )
    move(["got", text, "hexDot", carry, letters], ["hexLead", 4, zero, 2, 5])
    r(["hexLead", carry, zero], ["hexPick", "?", 2, zero], after=fetch)
    r(["hexNext", carry, U[1:14]], ["hexPick", "?", 2, 3], after=fetch)
    r(["hexPick", U[15], ["true", "nil"]], ["hexEmit", zero, "true"])
    r(["hexPick", nib[1:-1:2], "nil"], ["hexEmit", (2, inc), "false"])
    r(["hexPick", nib[:-1], "true"], ["hexEmit", (2, inc), "false"])
    r(["hexPick", nib, carry], ["hexEmit", 2, "false"])
    r(
        ["hexEmit", zero, "false", U[1:14], text, letters, "nil", "false"],
        ["hexNext", "false", (4, down), 5, 6, "nil", "false"],
    )
    for c, prefix, digits in zip(
        letters, ["smallHex", "largeHex"], ["0123456789abcdef", "0123456789ABCDEF"]
    ):
        output = rename(nib, [ch(k) for k in digits])
        move(
            ["hexEmit", nib, carry, U[1:14], text, c, precision, alt],
            ["concat", 5, (2, output), "hexDigit", 3, (4, down), c, U[1], 8],
        )
        move(
            ["hexEmit", nib, carry, zero, text, c], ["concat", 5, (2, output), "hexPrefix", prefix]
        )
    move(["got", text, "hexDigit", carry, U], ["hexNext", 4, 5, 2])
    # Put width zeroes after both sign and radix prefix.
    for pref, sz in [([empty], 2), (signs[1:], 3)]:
        shrink = {g: U[max(0, i - sz)] for i, g in enumerate(U[:100])}
        move(
            ["got", text, "hexPrefix", ["smallHex", "largeHex"], pref, "zeroPad", U[:100]],
            ["fmtPad", 2, "zeroPad", (7, shrink), "hexPadded", 4, 5],
        )
    r(
        ["fmtPart", text, "hexPadded", ["smallHex", "largeHex"], signs],
        ["concat", 2, 4, "hexSigned", 5, "rightPad", zero],
    )
    r(["got", text, "hexPrefix", ["smallHex", "largeHex"]], ["concat", 2, 4, "hexSigned"])
    r(["got", text, "hexSigned", signs, align, width], ["fmtMagnitude", 2, 4, 5, 6, "nil"])
