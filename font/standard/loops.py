"""Loop headers are paired in the font. Each iteration gets a fresh
binding chain, so a captured counter survives the back edge."""

from lex import BODY, FOR, INTEGERS, LOOP, NEXT, SIGNED, WHILE
from machine import rename
from runtime import ENV, FALSY, NAMES, PTR, TRUTHY, VAL


def loops(m, look, take, jump, remove, env, getenv, register, promote):
    r = m.rule
    resume = jump(BODY)
    finish = jump(NEXT)
    restart = jump(WHILE)
    next_index = rename(SIGNED[:-1], SIGNED[1:])
    save_name, get_name = register("loopName", NAMES)
    save_outer, get_outer = register("outer", ENV)
    save_value, get_value = register("loopValue", VAL)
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
    r(["post", "comma", SIGNED, "from"], ["expr", "to", 3], [take])
    r(["post", BODY, SIGNED, "to", SIGNED], ["testBounds", 3, 5], [take])
    r(
        ["testBounds", SIGNED, SIGNED],
        ["le", 2, (2, save_limit), 3, "bounded", "?", 3],
        after=get_limit,
    )
    r(
        ["got", "true", "bounded", SIGNED, SIGNED, NAMES, FOR],
        ["loopEnter", "?", 4, 5, 6, 7],
        after=getenv,
    )
    r(
        ["loopEnter", ENV, SIGNED, SIGNED, NAMES, FOR],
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
            (4, save_value),
            5,
            (5, save_name),
            6,
        ],
        after=[*get_value, promote("?2"), *get_name, promote("?3"), *get_outer],
    )

    # ipairs stops at the first missing key. The read uses the very same
    # table and equality continuations as an explicit indexing expression.
    look(["rangeKind", "comma"], ["valueName"], [take])
    look(["valueName", NAMES], ["loopIn", 2], [take])
    look(["loopIn", "in"], ["iterator"], [take])
    look(["iterator", "ipairs"], ["openIterator"], [take])
    r(["openIterator", "lp"], ["expr", "sequence"], [take])
    look(["post", "rp", PTR, "sequence"], ["iteratorBody", 3], [take])
    r(["iteratorBody", BODY, PTR], ["fetchIndex", INTEGERS[1], 3], [take])
    r(
        ["fetchIndex", INTEGERS, PTR],
        ["indexed", 2, (2, save_limit), 3, "yieldItem", "?", 3],
        after=get_limit,
    )
    r(
        ["got", [v for v in VAL if v != "nil"], "yieldItem", INTEGERS, PTR, NAMES, NAMES, FOR],
        ["pairEnter", "?", 2, 4, 5, 6, 7, 8],
        after=getenv,
    )
    r(
        ["pairEnter", ENV, VAL, INTEGERS, PTR, NAMES, NAMES, FOR],
        [
            "binding",
            2,
            (2, save_outer),
            (3, save_value),
            4,
            "?",
            "valueEnter",
            "?2",
            "?3",
            4,
            5,
            6,
            7,
            (7, save_name),
            8,
        ],
        after=[*get_name, promote("?2"), *get_outer, promote("?3"), *get_value],
    )
    r(
        ["valueEnter", ENV, VAL, INTEGERS, PTR, NAMES, NAMES, FOR],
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

    for i, f in enumerate(FOR, len(WHILE)):
        for mode, pattern in [
            ("bounded", ["false", "bounded", SIGNED, SIGNED, NAMES]),
            ("yieldItem", ["nil", "yieldItem", INTEGERS, PTR, NAMES, NAMES]),
        ]:
            r(["got", *pattern, f], ["stmt"], after=[remove, finish[i]])
        r(
            ["statement", NEXT[i], "block", ENV, "advance", SIGNED, SIGNED[:-1], NAMES, f],
            ["resetLoop", "?", 4, "testBounds", 6, (7, next_index), 8, f],
            after=[remove, resume[i], *getenv],
        )
        r(
            ["statement", NEXT[i], "block", ENV, "stepIndex", INTEGERS[:-1], PTR, NAMES, NAMES, f],
            ["resetLoop", "?", 4, "fetchIndex", (6, next_index), 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
    r(["resetLoop", ENV, ENV], [(3, env)])
    r(["returnTo", [*NEXT, "endDo"], VAL, "block", ENV], ["unwind", 3])
    for name, tail in [
        ("again", [WHILE]),
        ("advance", [SIGNED, SIGNED, NAMES, FOR]),
        ("stepIndex", [INTEGERS, PTR, NAMES, NAMES, FOR]),
    ]:
        r(["unwind", VAL, name, *tail], ["unwind", 2])
    r(["statement", "break"], ["escapeLoop"])
    for loop, leave in zip(LOOP, finish):
        for state, tail in (
            [("again", [])]
            if loop in WHILE
            else [
                ("advance", [SIGNED, SIGNED, NAMES]),
                ("stepIndex", [INTEGERS, PTR, NAMES, NAMES]),
            ]
        ):
            r(
                ["escapeLoop", "block", ENV, state, *tail, loop],
                ["leave", "?", 3],
                after=[remove, leave, *getenv],
            )
    r(["escapeLoop", "block", ENV], ["escapeLoop"])

    # The until expression sees locals from the current repeat body.
    from lex import REPEAT, TOKENS, UNTIL
    from runtime import OP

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
