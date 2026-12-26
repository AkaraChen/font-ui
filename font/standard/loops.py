"""Loop headers are paired in the font. Each iteration gets a fresh
binding chain, so a captured counter survives the back edge."""

from lex import BODY, FOR, INTEGERS, LOOP, NEXT, SIGNED, WHILE
from machine import rename
from runtime import COUNT, ENV, FALSY, NAMES, PTR, STRING, TRUTHY, VAL


def loops(m, look, take, jump, remove, env, getenv, register, promote):
    r = m.rule
    resume = jump(BODY)
    finish = jump(NEXT)
    restart = jump(WHILE)
    next_index = rename(SIGNED[:-1], SIGNED[1:])
    save_name, get_name = register("loopName", NAMES)
    save_outer, get_outer = register("outer", ENV)
    # The loop item is always consumed by this same rewrite. Transfer it
    # first so other reads cannot encounter an outstanding bus mark.
    save_value, get_value = register("target", VAL)
    save_limit, get_limit = register("limit", SIGNED)

    r(["statement", "blockDo"], ["scope", "?"], [take], getenv)
    r(["statement", "endDo", "block", ENV], ["leave", "?", 4], [take], getenv)
    r(["statement", WHILE], ["expr", "whileTest", 2], [take])
    r(["post", BODY, TRUTHY, "whileTest", WHILE], ["scope", "?", "again", 5], [take], getenv)
    for i, w in enumerate(WHILE):
        r(["post", BODY, FALSY, "whileTest", w], ["stmt"], after=[remove, finish[i]])
        r(
            ["statement", NEXT[i], "block", ENV, "again", w],
            ["whileBack", "?", 4, w],
            after=[remove, restart[i], *getenv],
        )
    r(["whileBack", ENV, ENV, WHILE], [(3, env), "expr", "whileTest", 4])

    look(["statement", FOR], ["induction", 2], [take])
    look(["induction", NAMES], ["rangeKind", 2], [take])
    r(["rangeKind", "eq"], ["expr", "from"], [take])
    for stage in ("from", "to", "stride"):
        r(
            ["post", ["comma", *BODY], STRING, stage],
            ["call", COUNT[1], 3, "tonumber", stage],
        )
    r(["post", "comma", SIGNED, "from"], ["expr", "to", 3], [take])
    r(["post", BODY, SIGNED, "to", SIGNED], ["testBounds", INTEGERS[1], 3, 5], [take])
    r(["post", "comma", SIGNED, "to", SIGNED], ["expr", "stride", 3, 5], [take])
    r(["post", BODY, SIGNED, "stride", SIGNED, SIGNED], ["testBounds", 3, 5, 6], [take])
    r(["testBounds", INTEGERS[0], SIGNED, SIGNED, NAMES, FOR], ["raise", "nil"])
    for steps, relation in [(INTEGERS[1:], "le"), (SIGNED[: -len(INTEGERS)], "ge")]:
        r(
            ["testBounds", steps, SIGNED, SIGNED],
            [relation, "?", "?2", "bounded", 2, 3, (3, save_limit), 4, (4, save_limit)],
            after=[*get_limit, promote("?2"), *get_limit],
        )
    r(
        ["got", "true", "bounded", SIGNED, SIGNED, SIGNED, NAMES, FOR],
        ["loopEnter", "?", 4, 5, 6, 7, 8],
        after=getenv,
    )
    r(
        ["loopEnter", ENV, SIGNED, SIGNED, SIGNED, NAMES, FOR],
        [
            "binding",
            2,
            (2, save_outer),
            "?",
            "?2",
            "stmt",
            "block",
            "?3",
            "advance",
            3,
            4,
            5,
            (5, save_value),
            6,
            (6, save_name),
            7,
        ],
        after=[*get_value, promote("?2"), *get_name, promote("?3"), *get_outer],
    )
    r(
        ["increase", INTEGERS[1], SIGNED, SIGNED[:-1]],
        ["testBounds", 2, 3, (4, next_index)],
    )
    r(
        ["increase", SIGNED, SIGNED, SIGNED],
        ["add", 2, "?", "nextInduction", 2, 3, (4, save_limit)],
        after=get_limit,
    )
    r(
        ["got", SIGNED, "nextInduction", SIGNED, SIGNED],
        ["testBounds", (2, save_limit), 4, 5, "?"],
        after=get_limit,
    )

    # ipairs stops at the first missing key. The read uses the very same
    # table and equality continuations as an explicit indexing expression.
    look(["rangeKind", "comma"], ["valueName"], [take])
    look(["rangeKind", "in"], ["iterator", "iterationValue"], [take])
    look(["valueName", NAMES], ["loopIn", 2], [take])
    look(["loopIn", "in"], ["iterator"], [take])
    modes = ["ipairs", "pairs"]
    r(["iterator", NAMES], ["load", 2, "loopFunction"], [take])
    look(["got", modes, "loopFunction"], ["openIterator", 2])
    look(["got", "next", "loopFunction"], ["nextSequence"])
    look(["iterator", modes], ["openIterator", 2], [take])
    look(["iterator", "next"], ["nextSequence"], [take])
    r(["iterator", "string.gmatch"], ["expr", "iterValue"])
    r(["got", PTR, "loopFunction"], ["got", 2, "iterValue"])
    r(["post", BODY, PTR, "iterValue"], ["call", COUNT[0], 3, "yieldFn", 3], [take])
    r(["got", VAL, "yieldFn"], ["received", COUNT[1], 2, "yieldFn"])
    r(["received", COUNT[0], "yieldFn", PTR], ["got", "nil", "yieldItem", INTEGERS[0], 4])
    for n in range(1, len(COUNT)):
        r(
            ["received", COUNT[n], *([VAL] * n), "yieldFn", PTR, NAMES, NAMES, FOR],
            [
                "pairEnter",
                "?",
                1 + n if n > 1 else "nil",
                2 + n,
                4 + n,
                5 + n,
                6 + n,
                7 + n,
                "gmatchLoop",
            ],
            after=getenv,
        )
    r(["nextSequence", "comma"], ["expr", "iteratorSource", "pairs"], [take])
    r(
        ["openIterator", "lb"],
        ["fields", "nil", "table", INTEGERS[0], "iteratorTable"],
        [take],
    )
    look(["got", PTR, "iteratorTable"], ["iteratorSource", 2])
    r(["openIterator", "lp"], ["expr", "sequence"], [take])
    look(["post", "rp", PTR, "sequence"], ["iteratorSource", 3], [take])
    r(["iteratorSource", BODY, PTR, "ipairs"], ["fetchIndex", INTEGERS[1], 3], [take])
    r(["post", BODY, PTR, "iteratorSource", "pairs"], ["fetchNext", "nil", 3], [take])
    r(["iteratorSource", BODY, PTR, "pairs"], ["fetchNext", "nil", 3], [take])
    r(
        ["fetchIndex", INTEGERS, PTR],
        ["indexed", 2, (2, save_limit), 3, "yieldItem", "?", 3],
        after=get_limit,
    )
    r(["fetchNext", VAL, PTR], ["call", COUNT[2], 2, 3, "next", "yieldPair", 3])
    r(
        ["received", COUNT[1], "nil", "yieldPair", PTR],
        ["got", "nil", "yieldItem", INTEGERS[0], 5],
    )
    r(
        ["received", COUNT[2], VAL, VAL, "yieldPair", PTR, NAMES, NAMES, FOR],
        ["pairEnter", "?", 3, 4, 6, 7, 8, 9, "pairs"],
        after=getenv,
    )
    r(
        [
            "got",
            [v for v in VAL if v != "nil"],
            "yieldItem",
            INTEGERS,
            PTR,
            NAMES,
            NAMES,
            FOR,
        ],
        ["pairEnter", "?", 2, 4, 5, 6, 7, 8, "ipairs"],
        after=getenv,
    )
    r(
        ["pairEnter", ENV, VAL, VAL, PTR, NAMES, NAMES, FOR],
        [
            "binding",
            2,
            (2, save_outer),
            (3, save_value),
            4,
            "?2",
            "valueEnter",
            "?3",
            "?",
            4,
            5,
            6,
            7,
            (7, save_name),
            8,
        ],
        after=[*get_value, promote("?2"), *get_name, promote("?3"), *get_outer],
    )
    r(
        ["valueEnter", ENV, VAL, VAL, PTR, NAMES, NAMES, FOR],
        [
            "binding",
            "?",
            (2, save_outer),
            3,
            "?2",
            "stmt",
            "block",
            "?3",
            "stepIndex",
            4,
            5,
            6,
            (6, save_name),
            7,
            8,
        ],
        after=[*getenv, promote("?2"), *get_name, promote("?3"), *get_outer],
    )

    modes = [*modes, "gmatchLoop"]
    for i, f in enumerate(FOR, len(WHILE)):
        r(
            [
                "statement",
                NEXT[i],
                "block",
                ENV,
                "stepIndex",
                VAL,
                PTR,
                NAMES,
                NAMES,
                f,
                "gmatchLoop",
            ],
            ["resetLoop", "?", 4, "call", COUNT[0], 7, "yieldFn", 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
        for mode, pattern in [
            ("bounded", ["false", "bounded", SIGNED, SIGNED, SIGNED, NAMES]),
            ("yieldItem", ["nil", "yieldItem", INTEGERS, PTR, NAMES, NAMES]),
        ]:
            r(["got", *pattern, f], ["stmt"], after=[remove, finish[i]])
        r(
            [
                "statement",
                NEXT[i],
                "block",
                ENV,
                "advance",
                SIGNED,
                SIGNED,
                SIGNED,
                NAMES,
                f,
            ],
            ["resetLoop", "?", 4, "increase", 6, 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
        r(
            [
                "statement",
                NEXT[i],
                "block",
                ENV,
                "stepIndex",
                INTEGERS[:-1],
                PTR,
                NAMES,
                NAMES,
                f,
                "ipairs",
            ],
            ["resetLoop", "?", 4, "fetchIndex", (6, next_index), 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
        r(
            [
                "statement",
                NEXT[i],
                "block",
                ENV,
                "stepIndex",
                VAL,
                PTR,
                NAMES,
                NAMES,
                f,
                "pairs",
            ],
            ["resetLoop", "?", 4, "fetchNext", 6, 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
    r(["resetLoop", ENV, ENV], [(3, env)])
    from lex import REPEAT, TOKENS, UNTIL
    from runtime import OP, RESULTS

    r(["returnTo", [*NEXT, *UNTIL, "endDo"], VAL, "block", ENV], ["unwind", 3])
    for name, tail in [
        ("retry", [REPEAT]),
        ("again", [WHILE]),
        ("advance", [SIGNED, SIGNED, SIGNED, NAMES, FOR]),
        ("stepIndex", [VAL, PTR, NAMES, NAMES, FOR, modes]),
    ]:
        r(["unwind", VAL, name, *tail], ["unwind", 2])
        for i, count in enumerate(RESULTS):
            r(["exitList", count, *([VAL] * i), name, *tail], ["exitList", count, *range(3, 3 + i)])
    r(["statement", "break"], ["escapeLoop"])
    for loop, leave in zip(LOOP, finish):
        for state, tail in (
            [("again", [])]
            if loop in WHILE
            else [
                ("advance", [SIGNED, SIGNED, SIGNED, NAMES]),
                ("stepIndex", [VAL, PTR, NAMES, NAMES]),
            ]
        ):
            r(
                [
                    "escapeLoop",
                    "block",
                    ENV,
                    state,
                    *tail,
                    loop,
                    *([modes] if state == "stepIndex" else []),
                ],
                ["leave", "?", 3],
                after=[remove, leave, *getenv],
            )
    # An until expression has no closing token. Reuse the grammar to
    # consume exactly that expression without running any of its calls.
    # Preserve the enclosing environment until the expression is over.
    for start, skip in zip(REPEAT, jump(UNTIL)):
        r(
            ["escapeLoop", "block", ENV, "retry", start],
            ["checkExpr", "skipUntil", 3],
            after=[remove, skip],
        )
    r(["finishBreak", ENV], ["leave", "?", 2], after=getenv)
    r(["escapeLoop", "block", ENV], ["escapeLoop"])

    # The until expression sees locals from the current repeat body.
    terminal = [t for t in TOKENS if t not in [*OP, "lp", "dot", "ls"]]
    r(["statement", REPEAT], ["scope", "?", "retry", 2], [take], getenv)
    r(["statement", UNTIL, "block", ENV, "retry"], ["expr", "untilTest", 4], [take])
    r(["post", terminal, TRUTHY, "untilTest", ENV, REPEAT], ["leave", "?", 5], after=getenv)
    for start, back in zip(REPEAT, jump(REPEAT)):
        r(
            ["post", terminal, FALSY, "untilTest", ENV, start],
            ["repeatBack", "?", 5, start],
            after=[remove, back, *getenv],
        )
    r(["repeatBack", ENV, ENV, REPEAT], ["scope", 3, "retry", 4])
