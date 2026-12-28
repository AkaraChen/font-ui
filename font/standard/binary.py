"""Binary string library. The execution target uses 8-bit bytes, little
endian integers, a four-byte C int and eight-byte Lua integer and number.
"""

from lex import BYTES, SIGNED, SINGLE
from lex import INTEGERS as U
from runtime import COUNT, PTR, STRING
from words32 import D, Z


def size(m, text, fetch, register):
    r = m.rule
    end = [*BYTES, "close"]
    zero, one = U[:2]
    modes = ["aligned", "normal"]
    fixed = {"bB": 1, "hH": 2, "f": 4, "lLjJTdn": 8, "x": 1}
    r(
        ["call", COUNT[1], [*STRING, *PTR], "string.packsize"],
        ["print", 3, text["close"], "scanSize", one, zero],
    )
    r(["scanSize"], ["sizeByte", "?", "normal"], after=fetch)
    r(["sizeByte", "close", "normal", U, U], ["got", 5])
    r(["sizeByte", [BYTES[ord(c)] for c in " <>="], "normal"], ["scanSize"])
    r(["sizeByte", BYTES[88], "normal"], ["sizeByte", "?", "aligned"], after=fetch)
    for choices, n in fixed.items():
        r(["sizeByte", [BYTES[ord(c)] for c in choices]], ["applySize", "?", U[n]], after=fetch)
    for choices, kind in [("iI", "integerSize"), ("!", "setAlignment"), ("c", "fixedString")]:
        r(["sizeByte", [BYTES[ord(c)] for c in choices]], ["maybeSize", "?", kind], after=fetch)
    digits = BYTES[48:58]
    r(["maybeSize", digits], ["readSize", "?", (2, dict(zip(digits, U)))], after=fetch)
    r(["maybeSize", end, "integerSize"], ["applySize", 2, U[4]])
    r(["maybeSize", end, "setAlignment", "normal", U], ["sizeByte", 2, "normal", U[8]])
    for n, g in enumerate(digits):
        r(["readSize", g, U[:128]], ["readSize", "?", (3, dict(zip(U, U[n::10])))], after=fetch)
    r(["readSize", end, U[1:17], "integerSize"], ["applySize", 2, 3])
    alignments = (1, 2, 4, 8, 16)
    align = [U[n] for n in alignments]
    r(["readSize", end, align, "setAlignment", "normal", U], ["sizeByte", 2, "normal", 3])
    # cN has byte alignment and does not inherit the natural integer
    # alignment for its field length.
    hold, restore = register("target", [*U, *end])
    align_reg, restore_align = register("sizeLimit", U[:17])
    for limit in alignments:
        for i in range(1, 17):
            a = min(i, limit)
            if a & (a - 1):
                continue
            for mode in modes:
                inc = i if mode == "normal" else 0
                total = {
                    v: U[(n + a - 1) // a * a + inc]
                    for n, v in enumerate(U)
                    if (n + a - 1) // a * a + inc < len(U)
                }
                r(
                    ["applySize", end, U[i], mode, U[limit], list(total)],
                    ["sizeByte", 2, "normal", U[limit], (6, total)],
                )
    # Keep one byte of lookahead after a variable length.
    r(
        ["readSize", end, U, "fixedString", "normal", align, U],
        [(2, hold), "add", 3, (6, align_reg), 7, "sized", "?"],
        after=restore,
    )
    r(["got", U, "sized", end], [(2, hold), "readySize", 4, "?"], after=restore)
    r(["readySize", end, U], ["sizeByte", 2, "normal", "?", 3], after=restore_align)
    for state, tail in [
        ("sizeByte", [modes, align, U]),
        ("maybeSize", ["fixedString", modes, align, U]),
        ("readSize", [U, ["fixedString", "integerSize", "setAlignment"], modes, align, U]),
        ("applySize", [U, modes, align, U]),
    ]:
        r([state, end, *tail], ["skipBadFormat", 2])
    r(["skipBadFormat", BYTES], ["skipBadFormat", "?"], after=fetch)
    r(["skipBadFormat", "close"], ["raise", "nil"])


def integers(m, register):
    r = m.rule
    text, fetch = register("text", [*BYTES, "close"])
    packed, take = register("packedByte", SINGLE)
    size(m, text, fetch, register)
    numbers = [*PTR, *SIGNED]
    sizes = {1: "bB", 2: "hH", 4: "iI", 8: "ljLJT"}
    # A format letter chooses a width, not a string or a specific
    # integer. Check all unused bits before emitting little endian bytes.
    for n, letters in sizes.items():
        for signed in (True, False):
            fmts = [SINGLE[ord(c)] for c in letters if c.islower() == signed]
            sign = "signed" if signed else "unsigned"
            r(
                ["call", COUNT[2], numbers, fmts, "string.pack"],
                ["expandBits", 3, "toBinary", U[n], sign],
            )
            top, offset = divmod(8 * n - int(signed), 6)
            for bit in range(2 if signed else 1):
                mask = 15 if top == 10 else 63
                values = D[mask + 1 - (1 << offset) : mask + 1] if bit else D[: 1 << offset]
                extension = [D[15 if j == 10 else 63] if bit else Z for j in range(top + 1, 11)]
                r(
                    ["bits", *[D] * top, values, *extension, "toBinary", U[n], sign],
                    ["extract1", *range(2, 13), U[n]],
                )
            r(["bits", *[D] * 11, "toBinary", U[n], sign], ["raise", "nil"])
            r(
                ["call", COUNT[2], [*STRING, *PTR], fmts, "string.unpack"],
                ["print", 3, text["close"], "unpackNumber", U[n], sign],
            )
            r(["unpackNumber", U[n], sign], ["getPacked" + str(n), "?", U[n], sign], after=fetch)
    # Each byte spans two adjacent 6-bit limbs. The high part is taken
    # from the low bits of the next limb. The packedByte projection
    # visits the rightmost byte first, reversing physical limb order for
    # the constructor (whose inputs are also in reverse stack order).
    for n in range(1, 9):
        j, offset = divmod(8 * (n - 1), 6)
        for carry in range(1 << (2 + offset)):
            digits = [D] * 11
            digits[j + 1] = D[carry :: 1 << (2 + offset)]
            bits = {
                g: packed[SINGLE[(k >> offset) + (carry << (6 - offset))]] for k, g in enumerate(D)
            }
            r(
                ["extract" + str(n), *digits, U[n:9]],
                ["extract" + str(n + 1), *range(2, j + 2), (j + 2, bits), *range(j + 2, 14)],
            )
    for n in sizes:
        r(
            ["extract" + str(n + 1), *[D] * 11, U[n]],
            ["packedString", "emptyString", U[n]],
        )
    # Transfer one octet per allocation. Keeping a large number of
    # temporary slots live can exceed the nested lookup limit.
    r(
        ["packedString", ["emptyString", *PTR], U[1:9]],
        ["new", "pair", 2, "?", "packedString", (3, dict(zip(U[1:9], U)))],
        after=take,
    )
    r(["packedString", PTR, U[0]], ["got", 2])
    # Accumulate from the high byte using a logical shift and OR. Retain
    # signedness only on the high octet. Return the next byte index too.
    from arithmetic import VALUES

    width, read_width = register("readWidth", U[:9])
    for n in range(8, 0, -1):
        for flag, convert in [
            ("unsigned", dict(zip(BYTES, U))),
            ("signed", {g: VALUES[i if i < 128 else i - 256] for i, g in enumerate(BYTES)}),
        ]:
            r(["getPacked" + str(n), "close", U[:9], flag], ["raise", "nil"])
            if n > 1:
                r(
                    ["getPacked" + str(n), BYTES, U[:9], flag],
                    [
                        "getPacked" + str(n - 1),
                        "?",
                        "?",
                        flag,
                        (2, dict(zip(BYTES, U))),
                        (3, width),
                    ],
                    after=[*fetch, *read_width],
                )
            else:
                r(["getPacked1", BYTES, U, flag], ["endBinary", "?", (2, convert), 3], after=fetch)
    r(["endBinary", BYTES], ["endBinary", "?"], after=fetch)
    for n in sizes:
        r(["endBinary", "close", numbers, U[n]], ["combine" + str(n), 3, U[n + 1]])
    hold, get = register("subject", numbers)
    for n in range(8, 1, -1):
        r(["combine" + str(n), numbers, U, U[:256]], ["shl", U[8], 2, "lowByte" + str(n), 3, 4])
        r(
            ["got", numbers, "lowByte" + str(n), U, U[:256]],
            ["bitOr", 2, "?", "finishByte" + str(n), 4, (5, hold)],
            after=get,
        )
        r(["got", numbers, "finishByte" + str(n)], ["combine" + str(n - 1), 2])
    r(["combine1", numbers, U], ["received", COUNT[2], "?", 2, (3, hold)], after=get)
