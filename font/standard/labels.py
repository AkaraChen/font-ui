"""Resolve jumps without exposing source positions to the transport.

Each name gets its own projection. Only declarations, scope boundaries and
labels of that spelling can change the legality of a jump. The validator
checks forward targets in source order, preserving shadowed labels.
"""

from machine import bank, rename

NAME_COUNT = 112
LABELS = bank("labelAt", NAME_COUNT)
JUMPS = bank("jumpTo", len(LABELS))


def resolve(a, names, tokens, once, change, sub):
    from lex import BODY, ELSE, END, FI, FUN, NEXT, SPELL

    # All temporary markers are restored before the heap exists.
    # Share its address bank, but give each simultaneous set distinct
    # indices (the post table also has a 16-bit name index).
    from runtime import PTR

    cells = iter(bank("cell", len(PTR)))

    def scratch(markers):
        return [next(cells) for _ in markers]

    branch = scratch(names)
    last = scratch(names)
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
    forward = a.change({go: ["forwardGoto", dst] for go, dst in zip(branch, JUMPS)})
    invalid = sub([*branch, *LABELS, *last], "badLabel")
    # Backtrack sequences are nearest-first. Identical spellings in an
    # outer block already in scope are not valid new label declarations.
    scopes = ["blockDo", "endDo", "then", "thenElse", *FI, *BODY, *NEXT, *ELSE, *FUN, *END]
    # A complete intervening function with no jumps or labels cannot
    # affect a jump in its enclosing function. Hide its scope markers
    # only in this projection, then put the exact tokens back. Never
    # resolve a jump into or out of a function using this simplification.
    beginnings, endings = [*FUN, *BODY], [*END, *NEXT]
    fn, finish = scratch(beginnings), scratch(endings)
    once(
        [
            (
                [beginnings, endings],
                [(0, a.change(rename(beginnings, fn))), (1, a.change(rename(endings, finish)))],
            )
        ],
        visible=[*beginnings, *endings, *branch, *LABELS, *last],
    )
    internal = [*scopes, "local", "global"]
    hidden = scratch(internal)
    once(
        [([internal], [(0, a.change(rename(internal, hidden)))], [fn], [])],
        visible=[*fn, *finish, *internal],
    )
    # Each simple local crossed on a backward edge contributes exactly
    # one environment cell. A list declaration needs a separate count.
    single = "singleLocal"
    closing = "singleClosing"
    declarations = [single, closing]
    steps = scratch(range(4))
    once(
        [
            (["local", names, "comma"], []),
            (["local", names, "lt", [SPELL["close"], SPELL["const"]], "gt", "comma"], []),
            (["local", names, "lt", SPELL["close"], "gt"], [(0, sub("local", closing))]),
            (["local", names, "lt", SPELL["const"], "gt"], [(0, sub("local", single))]),
            (["local", names, "lt"], []),
            (["local", names], [(0, sub("local", single))]),
        ],
        visible=[*tokens, *branch, *last],
    )
    # On a backward exit only locals *outside* the innermost
    # crossed blocks must be removed individually. Block frames will
    # restore the others. Never fold across a label or pending jump.
    inner = "scopedLocal"
    openings = ["then", "thenElse", "blockDo", *BODY]
    once(
        [([declarations], [(0, sub(declarations, inner))], [openings], [])],
        visible=[*branch, *LABELS, *last, *scopes, *declarations, "local", "global"],
    )
    rewind = {
        (depth, n): a.change(
            {go: [*(["jumpOut"] * depth), *steps[:n], dst] for go, dst in zip(branch, JUMPS)}
        )
        for depth in range(5)
        for n in range(5)
        if depth or n
    }
    # Paths are walked nearest-first. A complete intervening sibling
    # scope has zero net depth. Its closing token must match its opener.
    paths = []
    for depth in range(1, 5):
        path = [openings] * depth
        paths.append((depth, path))
        for index in range(depth + 1):
            paths.append((depth, [*path[:index], [*FI, "endDo"], openings, *path[index:]]))
    checks = []
    for go, label, end in zip(branch, LABELS, last):
        visible = [go, label, end, *scopes, *declarations, "local", "global", "eof"]
        tests = []
        for dest in (label, end):
            for mark in (label, end):
                tests.append(([mark], [(0, invalid)], [dest], []))
                tests.append(([mark], [(0, invalid)], ["blockDo", dest], []))
            tests.extend(
                [
                    ([go], [(0, forward)], [], [dest]),
                    ([go], [(0, local)], [dest], []),
                    ([go], [(0, forward)], [], ["endDo", dest]),
                    ([go], [(0, leave)], ["then", dest], []),
                    ([go], [(0, leave)], ["thenElse", dest], []),
                ]
            )
        for n in range(1, 5):
            decls = [declarations] * n
            tests.extend(
                [
                    ([go], [(0, rewind[0, n])], [*decls, label], []),
                    ([go], [(0, invalid)], [], [*decls, label]),
                    ([go], [(0, forward)], [], [*decls, end]),
                    ([go], [(0, invalid)], [], ["endDo", *decls, label]),
                ]
            )
        for depth, path in paths:
            for n in range(5):
                tests.append(
                    ([[go]], [(0, rewind[depth, n])], [*path, *([declarations] * n), label], [])
                )
        # A completed sibling conditional can separate local declarations.
        # Count on both sides when computing the backward unwind.
        for depth in range(1, 5):
            for n in range(1, 5):
                for recent in range(1, n + 1):
                    prefix = [
                        *[openings] * depth,
                        *[declarations] * recent,
                        FI,
                        ["then", "thenElse"],
                        *[declarations] * (n - recent),
                        label,
                    ]
                    tests.append(([[go]], [(0, rewind[depth, n])], prefix, []))
        for decl in ["local", "global"]:
            tests.extend(
                [([go], [(0, invalid)], [], [decl, label]), ([go], [(0, forward)], [], [decl, end])]
            )
        probe = a.context(tests, visible=visible)
        checks.extend([([g], [(0, probe)]) for g in (go, label, end)])
    once(checks)
    # A backward edge leaves bindings from newest to oldest. Resolve
    # each drop against its own declaration, ignoring unrelated jumps.
    # A closer must finish before the lexical environment is popped.
    for i, step in enumerate(steps):
        once(
            [
                (
                    [step],
                    [(0, sub(step, ["jumpClose", "jumpLocal"]))],
                    [*([declarations] * i), closing],
                    [],
                ),
                ([step], [(0, sub(step, "jumpLocal"))]),
            ],
            visible=[*declarations, step],
        )
    once(
        [(["boot", "badLabel"], [(0, sub("boot", "syntax.error.label"))])],
        visible=["boot", "badLabel"],
    )
    change(
        rename(last, LABELS)
        | {g: ["forwardGoto", j] for g, j in zip(branch, JUMPS)}
        | rename(fn, beginnings)
        | rename(finish, endings)
        | rename(hidden, internal)
        | {single: "local", inner: "local", closing: "local"}
    )


def loaded_names():
    """Names available in the second lexer, including predefined library keys."""
    from lex import DYNAMIC, SPELL

    return list(
        dict.fromkeys(
            [
                *DYNAMIC,
                "global",
                *SPELL.values(),
                "_VERSION",
                "_G",
                "_ENV",
                "__metatable",
                "__tostring",
                "__index",
                "__newindex",
                "self",
                "n",
            ]
        )
    )


def forward_jumps(m, look, take, remove, jump, env, getenv):
    """Check a nonlocal forward edge using the same scope walk as execution.

    The first pass saves the cursor just after the operand. The validator
    resumes there and still checks every statement bypassed at runtime.
    A sibling arm is never an enclosing block, even if it has a label
    with the same spelling as a subsequent outer declaration.
    """
    from lex import (
        ELSE,
        END,
        FI,
        FOR,
        FUN,
        IF,
        LOOP,
        NEXT,
        PC,
        REPEAT,
        SINGLE,
        TOKENS,
        UNTIL,
        WHILE,
    )
    from loops import BOUNDS
    from runtime import ENV, KEY_STRINGS, NAMES, PTR, VAL

    r = m.rule
    m.hide("jumpOrigin")
    save = m.projection([(["H", PC], [(1, m.a.change({PC: ["jumpOrigin", PC]}))])])
    restore = m.projection([(["H", "jumpOrigin"], [(1, m.a.change({"jumpOrigin": PC}))])])
    for state, mode in [("checkStmt", "checkJump"), ("statement", "takeJump")]:
        look([state, "forwardGoto"], [mode], [take])
        r([mode, JUMPS], ["searchJump", 2, mode], [take], [save] if mode == "checkJump" else [])

    dynamic = loaded_names()
    targets = [*JUMPS, *dynamic]
    r(["restoreMarkers", "checkForward", dynamic], ["searchJump", 3, "checkJump"], after=[save])
    r(["takeJump", dynamic], ["searchJump", 2, "takeJump"], [take])
    look(["searchJump", targets], ["jumpToken", 2])
    # Loaded source has ordinary fences and names, not numbered labels.
    look(["jumpToken", "labelFence", dynamic], ["jumpName", 3], [take])
    # Resolve spelling at the stack. Only the result needs to cross
    # the hidden heap to advance the source cursor.
    for key in dynamic:
        r(["jumpName", key, key], ["sameLabel"])
    r(["jumpName", dynamic, dynamic], ["otherLabel", 3])
    r(["jumpName", TOKENS], ["badLabel"])
    r(["badLabel"], ["syntax.error.delimiter"], after=[remove, restore])
    look(["sameLabel"], ["jumpDestination"], [take])
    look(["otherLabel", dynamic], ["otherFence", 2], [take])
    r(["jumpDestination", "labelFence"], ["reachJump"], [take])
    r(["otherFence", "labelFence", dynamic], ["searchJump", 3], [take])
    for state in ("jumpDestination", "otherFence"):
        r([state, TOKENS], ["syntax.error.delimiter"], after=[remove, restore])
    for crossed in ([], ["crossedLocal", [*KEY_STRINGS.values(), SINGLE[42]]]):
        r(
            ["jumpToken", [*END, "eof"], dynamic, *crossed, "checkJump"],
            ["syntax.error.invisible", (3, KEY_STRINGS)],
            after=[remove, restore],
        )
    for branch, label in zip(JUMPS, LABELS):
        r(["jumpToken", label, branch], ["reachJump"], [take])
    r(["reachJump", "checkJump"], ["validate"], after=[remove, restore])
    r(["reachJump", "takeJump"], ["stmt"])
    # Do not enter intervening functions, loops or conditionals.
    for starts, stops in [(IF, FI), (LOOP, NEXT), (FUN, END), (REPEAT, UNTIL)]:
        for start, skip in zip(starts, jump(stops)):
            r(["jumpToken", start], ["searchJump"], after=[remove, skip])
    for alt, skip in zip(ELSE, jump(FI)):
        r(["jumpToken", alt], ["leaveJump"], after=[remove, skip])
    r(["jumpToken", ["endDo", *FI, *NEXT, *UNTIL]], ["leaveJump"], [take])
    r(["jumpToken", [*END, "eof"]], ["syntax.error.label"])
    r(["jumpToken", "blockDo"], ["skipDo", "outerDo"], [take])
    look(["skipDo"], ["skipDoToken"])
    r(["skipDoToken", "blockDo"], ["skipDo", "innerDo"], [take])
    r(["skipDoToken", "endDo", "innerDo"], ["skipDo"], [take])
    r(["skipDoToken", "endDo", "outerDo"], ["searchJump"], [take])
    r(["skipDoToken", "eof"], ["syntax.error.label"])
    r(["skipDoToken", TOKENS], ["skipDo"], [take])
    # Crossing a declaration in this block restricts the target to a
    # final label. Restore the ordinary rule when leaving that block.
    decls = ["local", "global"]
    r(["jumpToken", decls, JUMPS, "crossedLocal"], ["searchJump", 3, 4], [take])
    r(["jumpToken", decls, JUMPS], ["searchJump", 3, "crossedLocal"], [take])
    scope_names = [*KEY_STRINGS.values(), SINGLE[42]]
    r(["jumpToken", decls, dynamic, "crossedLocal"], ["searchJump", 3, 4], [take])
    look(["jumpToken", decls, dynamic], ["jumpDecl", 3], [take])
    r(["jumpDecl", [*FUN, "lt"], dynamic], ["jumpModifier", 3])
    look(["jumpModifier", dynamic], ["jumpDecl", 2], [take])
    for name in dynamic:
        r(["jumpDecl", name, dynamic], ["searchJump", 3, "crossedLocal", KEY_STRINGS[name]])
    r(["jumpDecl", "mul", dynamic], ["searchJump", 3, "crossedLocal", SINGLE[42]])
    r(["jumpDecl", TOKENS, dynamic], ["searchJump", 3, "crossedLocal", SINGLE[42]])
    look(["reachJump", "crossedLocal", scope_names], ["checkFinal", 3])
    look(["checkFinal", "semi", scope_names], ["checkFinal", 3], [take])
    look(["checkFinal", "labelFence", scope_names], ["tailName", 3], [take])
    look(["tailName", dynamic, scope_names], ["tailFence", 3], [take])
    look(["tailFence", "labelFence", scope_names], ["checkFinal", 3], [take])
    r(["checkFinal", ["eof", "endDo", *FI, *ELSE, *END, *NEXT], scope_names], ["reachJump"])
    r(
        ["checkFinal", TOKENS, scope_names, "checkJump"],
        ["syntax.error.jumpScope", 3],
        after=[remove, restore],
    )
    r(["leaveJump", dynamic, "crossedLocal", scope_names], ["leaveJump", 2])
    look(["reachJump", "crossedLocal"], ["finalToken"])
    look(["finalLabel"], ["finalToken"])
    r(["finalToken", ["semi", *LABELS]], ["finalLabel"], [take])
    r(["finalToken", ["eof", "endDo", *FI, *ELSE, *END, *NEXT]], ["reachJump"])
    r(["finalToken", TOKENS], ["syntax.error.label"])
    r(["leaveJump", JUMPS, "crossedLocal"], ["leaveJump", 2])
    r(["jumpToken", TOKENS], ["searchJump"], [take])
    r(["leaveJump", targets, "checkJump"], ["searchJump", 2, 3])
    r(["leaveJump", targets, "takeJump", "block", ENV], ["jumpRestore", "?", 2, 5], after=getenv)
    r(["jumpRestore", ENV, targets, ENV], ["jumpResume", 3, (4, env)])
    r(["statement", "jumpOut", "block", ENV], ["leaveBack", "?", 4], [take], getenv)
    for name, tail in [
        ("again", [WHILE]),
        ("retry", [REPEAT]),
        ("advance", [BOUNDS, BOUNDS, BOUNDS, NAMES, FOR]),
        ("stepIndex", [VAL, PTR, [*NAMES, *PTR], NAMES, FOR, ["ipairs", "pairs", "gmatchLoop"]]),
    ]:
        r(["leaveBack", ENV, ENV, name, *tail], [(3, env), "stmt"])
        r(["jumpResume", targets, name, *tail], ["searchJump", 2, "takeJump"])
    r(["leaveBack", ENV, ENV], [(3, env), "stmt"])
    r(["jumpResume", targets], ["searchJump", 2, "takeJump"])
