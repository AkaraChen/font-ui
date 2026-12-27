"""Binary normalization and hexadecimal floating point rendering."""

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
    scales = [VALUES[i] for i in range(-10, 11)]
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
