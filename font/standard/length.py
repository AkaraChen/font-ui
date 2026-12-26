"""Count UTF-8 characters while retaining the first byte of a bad sequence."""

from lex import BYTES
from lex import INTEGERS as U
from machine import rename
from runtime import COUNT, PTR, STRING


def length(m, text, fetch):
    r = m.rule
    for flags, mode in [
        ([], "strict"),
        (["true", "nil", "nil"], "lax"),
        (["false", "nil", "nil"], "strict"),
    ]:
        r(
            ["call", COUNT[1 + len(flags)], *flags, [*STRING, *PTR], "utf8.len"],
            ["print", 3 + len(flags), text["close"], "scanLength", U[1], U[0], mode],
        )
    modes = ["strict", "lax"]
    r(["scanLength"], ["lengthHead", "?"], after=fetch)
    r(["lengthHead", "close", U, U, modes], ["got", 4])
    r(["lengthHead", BYTES[:128]], ["lengthStep1"])
    cont = BYTES[128:192]
    for width, start, end in [
        (2, 194, 224),
        (3, 224, 240),
        (4, 240, 248),
        (5, 248, 252),
        (6, 252, 254),
    ]:
        for mode in ["strict", "lax"] if width <= 4 else ["lax"]:
            # The first continuation distinguishes the overlong, surrogate
            # and out-of-range forms. Subsequent bytes use the full range.
            groups = {}
            for lead in range(start, end):
                if mode == "strict" and lead > 244:
                    continue
                low = {224: 160, 240: 144, 248: 136, 252: 132}.get(lead, 128)
                high = {237: 160, 244: 144}.get(lead, 192) if mode == "strict" else 192
                groups.setdefault((low, high), []).append(BYTES[lead])
            for (low, high), leads in groups.items():
                state = f"lengthFirst{width}_{low}_{high}"
                r(["lengthHead", leads, U, U, mode], [state, "?", 3, 4, mode], after=fetch)
                if width == 2:
                    r([state, BYTES[low:high]], ["lengthStep2"])
                else:
                    r([state, BYTES[low:high]], [f"continue{width}_2", "?"], after=fetch)
                r([state, [*BYTES, "close"]], ["invalidRune", 2])
        for i in range(2, width):
            head = f"continue{width}_{i}"
            if i + 1 == width:
                r([head, cont], [f"lengthStep{width}"])
            else:
                r([head, cont], [f"continue{width}_{i + 1}", "?"], after=fetch)
            r([head, [*BYTES, "close"]], ["invalidRune", 2])
    for width in range(1, 7):
        r(
            [f"lengthStep{width}", U[:-width], U[:-1]],
            ["scanLength", (2, rename(U[:-width], U[width:])), (3, rename(U[:-1], U[1:]))],
        )
    r(["lengthHead", BYTES], ["invalidRune", 2])
    r(["invalidRune", BYTES], ["invalidRune", "?"], after=fetch)
    r(["invalidRune", "close", U, U, modes], ["received", COUNT[2], 3, "nil"])
