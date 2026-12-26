"""Resolve jumps without exposing source positions to the transport.

Each name gets its own projection. Only declarations, scope boundaries and
labels of that spelling can change the legality of a jump. Unresolved
cases outside this grammar keep a distinct token for the validator.
"""

from machine import bank, rename

LABELS = bank("labelAt", 96)
JUMPS = bank("jumpTo", len(LABELS))


def resolve(a, names, tokens, once, change, sub):
    from lex import BODY, ELSE, END, FI, FUN, NEXT

    branch = bank("pendingGoto", len(names))
    last = bank("lastLabel", len(names))
    a.join(
        {("colon", "colon", n, "colon", "colon"): label for n, label in zip(names, LABELS)}
        | {("goto", n): jump for n, jump in zip(names, branch)},
        visible=tokens,
    )
    # A label at the end of a block lies outside the intervening
    # declarations. Empty statements and further labels don't change this.
    tail = a.change(rename(LABELS, last))
    once(
        [
            (
                [LABELS],
                [(0, tail)],
                [],
                [*([LABELS] * i), ["eof", "endDo", *NEXT, *ELSE, *FI, *END]],
            )
            for i in range(8)
        ],
        visible=[t for t in tokens if t != "semi"] + branch,
    )
    local = a.change(rename(branch, JUMPS))
    leave = a.change({go: ["jumpOut", dst] for go, dst in zip(branch, JUMPS)})
    invalid = sub([*branch, *LABELS, *last], "badLabel")
    # Backtrack sequences are nearest-first. Identical spellings in an
    # outer block already in scope are not valid new label declarations.
    scopes = ["blockDo", "endDo", "then", "thenElse", *FI, *BODY, *NEXT, *ELSE, *FUN, *END]
    checks = []
    for go, label, end in zip(branch, LABELS, last):
        visible = [go, label, end, *scopes, "local", "global", "eof"]
        tests = []
        for dest in (label, end):
            for mark in (label, end):
                tests.append(([mark], [(0, invalid)], [dest], []))
                tests.append(([mark], [(0, invalid)], ["blockDo", dest], []))
            tests.extend(
                [
                    ([go], [(0, local)], [], [dest]),
                    ([go], [(0, local)], [dest], []),
                    ([go], [(0, leave)], [], ["endDo", dest]),
                    ([go], [(0, leave)], ["then", dest], []),
                    ([go], [(0, leave)], ["thenElse", dest], []),
                    ([go], [(0, invalid)], [], ["blockDo", dest]),
                    ([go], [(0, invalid)], ["endDo", dest], []),
                ]
            )
        for decl in ["local", "global"]:
            tests.extend(
                [([go], [(0, invalid)], [], [decl, label]), ([go], [(0, local)], [], [decl, end])]
            )
        probe = a.context(tests, visible=visible)
        checks.extend([([g], [(0, probe)]) for g in (go, label, end)])
    once(checks)
    once(
        [(["boot", "badLabel"], [(0, sub("boot", "syntax.error.label"))])],
        visible=["boot", "badLabel"],
    )
    change(rename(last, LABELS) | dict.fromkeys(branch, "unresolvedGoto"))
