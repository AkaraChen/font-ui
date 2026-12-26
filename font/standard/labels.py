"""Resolve jumps without exposing source positions to the transport.

Each name gets its own projection. Only declarations, scope boundaries and
labels of that spelling can change the legality of a jump. Unresolved
cases outside this grammar keep a distinct token for the validator.
"""

from machine import bank, rename

NAME_COUNT = 112
LABELS = bank("labelAt", NAME_COUNT)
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
    # A complete intervening function with no jumps or labels cannot
    # affect a jump in its enclosing function. Hide its scope markers
    # only in this projection, then put the exact tokens back. Never
    # resolve a jump into or out of a function using this simplification.
    fn, finish = bank("jumpFn", len(FUN)), bank("jumpEnd", len(END))
    once(
        [([FUN, END], [(0, a.change(rename(FUN, fn))), (1, a.change(rename(END, finish)))])],
        visible=[*FUN, *END, *branch, *LABELS, *last],
    )
    internal = [*scopes, "local", "global"]
    hidden = ["jumpInner." + s for s in internal]
    once(
        [([internal], [(0, a.change(rename(internal, hidden)))], [fn], [])],
        visible=[*fn, *finish, *internal],
    )
    # Each simple local crossed on a backward edge contributes exactly
    # one environment cell. A list declaration needs a separate count.
    single = "singleLocal"
    once(
        [
            (["local", names, "comma"], []),
            (["local", names, "lt"], []),
            (["local", names], [(0, sub("local", single))]),
        ],
        visible=[*tokens, *branch, *last],
    )
    rewind = {
        (exit, n): a.change(
            {
                go: [*(["jumpOut"] if exit else []), *(["jumpLocal"] * n), dst]
                for go, dst in zip(branch, JUMPS)
            }
        )
        for exit in (False, True)
        for n in range(1, 5)
    }
    checks = []
    for go, label, end in zip(branch, LABELS, last):
        visible = [go, label, end, *scopes, single, "local", "global", "eof"]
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
        for n in range(1, 5):
            decls = [single] * n
            tests.extend(
                [
                    ([go], [(0, rewind[False, n])], [*decls, label], []),
                    ([go], [(0, invalid)], [], [*decls, label]),
                    ([go], [(0, local)], [], [*decls, end]),
                    ([go], [(0, invalid)], [], ["endDo", *decls, label]),
                ]
            )
            for opening in ["then", "thenElse", "blockDo"]:
                tests.append(([go], [(0, rewind[True, n])], [opening, *decls, label], []))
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
    change(
        rename(last, LABELS)
        | dict.fromkeys(branch, "unresolvedGoto")
        | rename(fn, FUN)
        | rename(finish, END)
        | rename(hidden, internal)
        | {single: "local"}
    )
