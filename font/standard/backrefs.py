"""Pattern captures live on the branch stack until that choice succeeds.

Each reference reads the two subject cursors of its capture. Following
the existing links avoids copying bytes into a second pattern or changing
the active cursor if a tentative match later fails.
"""

from lex import BYTES, SINGLE
from lex import INTEGERS as U
from machine import bank, rename, reorder

OPEN = bank("rxUnpaired", 9)
START = bank("rxStartGroup", 9)
END = bank("rxEndGroup", 9)
REF = bank("rxBackref", 9)
OPERATIONS = [*OPEN, *START, *END, *REF]
DIAGNOSTICS = {f"rxIndex{n}": f"invalid capture index %{n}" for n in range(10)}


def references(m, bus, fetch, promote):
    from runtime import ENV, PTR

    r = m.rule
    move = reorder(m, bus, fetch, promote)
    a = m.a
    # Number each opening parenthesis by counting earlier starts, including
    # position captures. Pair a close with the nearest unmatched start.
    starts = [*OPEN, *START, "rxPosition"]
    number = m.projection(
        [
            (["H", "rxNew", *([starts] * n)], [(1, a.change({"rxNew": OPEN[n]}))])
            for n in reversed(range(9))
        ]
    )
    pair = m.projection(
        [
            (["H", "rxClose", op], [(1, a.change({"rxClose": end})), (2, a.change({op: start}))])
            for op, start, end in zip(OPEN, START, END)
        ]
    )
    r(["rxIn", BYTES[40]], ["rxScan", "rxOnce", "rxNew"], after=[number])
    r(["rxIn", BYTES[41], "rxOnce", OPEN], ["rxScan", "rxOnce", "rxPosition"])
    r(["rxIn", BYTES[41]], ["rxScan", "rxOnce", "rxClose"], after=[pair])
    r(["rxEscape", BYTES[48]], ["drainHaystack", "rxInvalid", "rxIndex0"])
    r(["rxOp", "rxOnce", OPEN], ["rxOp", "rxOnce", "rxOpen"])
    # Reading a mark leaves the frame intact for further backtracking.
    send = a.change({p: [p, bus[p]] for p in PTR})

    def cursor(tag):
        at = a.context([([tag, PTR], [(1, send)])], visible=[tag, *PTR])
        return m.projection([(["H", tag], [(1, at)])])

    for n, (start, end, ref) in enumerate(zip(START, END, REF), 1):
        err = f"rxIndex{n}"
        r(["rxEscape", BYTES[48 + n]], ["rxScan", "rxOnce", ref])
        for mark in [start, end]:
            move(["rxOp", "rxOnce", mark, ENV, PTR, PTR, U], ["rxTry", 5, 4, 7, mark, 5, 7])
        r(
            ["rxOp", "rxOnce", ref, ENV, PTR, PTR, U],
            ["rxReference", "?", "?2", err, 4, 5, 7],
            after=[cursor(start), *fetch, promote("?2"), cursor(end), *fetch],
        )
    errors = list(DIAGNOSTICS)
    r(["rxReference", "?", ["?", *PTR], errors, ENV, PTR, U], ["rxBad", 4])
    r(["rxReference", PTR, "?", errors, ENV, PTR, U], ["rxBad", 4])
    r(["rxReference", PTR, PTR, errors], ["rxCompare", 2, 3])
    move(["rxCompare", PTR, PTR], ["compare", 2, 3, "rxRangeEq", 2, 3])
    move(["sameValue", "rxRangeEq", PTR, PTR, ENV, PTR, U], ["rxTry", 6, 5, 7])
    r(["different", "rxRangeEq", PTR, PTR], ["read", 3, "rxCompareLeft", 4])
    move(
        ["rxCompareLeft", SINGLE, SINGLE, PTR, PTR, ENV, PTR, U],
        ["read", 7, "rxCompareRight", 2, 4, 5, 6, 8],
    )
    r(["rxCompareRight", "nil", SINGLE, "nil", SINGLE, PTR, PTR, ENV, U], ["rxFail"])
    move(
        ["rxCompareRight", SINGLE, SINGLE, PTR, SINGLE, PTR, PTR, ENV, U[:-1]],
        ["compare", 2, 5, "rxBytesEq", 6, 7, 8, 4, (9, rename(U[:-1], U[1:]))],
    )
    r(["sameValue", "rxBytesEq"], ["rxCompare"])
    r(["different", "rxBytesEq", PTR, PTR, ENV, PTR, U], ["rxFail"])
    for marks, kind in [(START, "rxOpen"), (END, "rxClose")]:
        r(["rxDone", U, ENV, ENV, marks, PTR, U], ["rxDone", 2, 3, 4, kind, 7])
        r(["rxFail", marks, PTR, U], ["rxFail"])
        r(["rxBad", errors, marks, PTR, U], ["rxBad", 2])
