"""Preserve multiple results until the caller selects its arity."""

from lex import ELSE, END, FI, NEXT, TOKENS
from runtime import COUNT, ENV, NAMES, OP, PTR, VAL


def results(m, look, take, env, getenv, getcaller, register, remove, pop):
    r = m.rule
    names, read_name = register("resultName", NAMES)
    r(["post", "comma", VAL, "ret"], ["expr", "returnMore", COUNT[1], 3], [take])
    look(["pairEq", "comma", NAMES, NAMES], ["thirdName", 3, 4], [take])
    look(["thirdName", NAMES, NAMES, NAMES], ["tripleEq", 2, 3, 4], [take])
    r(["tripleEq", "eq"], ["expr", "tripleInit"], [take])
    r(["post", "comma", VAL, "tripleInit"], ["expr", "twoOfThree", 3], [take])
    r(["post", "comma", VAL, "twoOfThree", VAL], ["expr", "threeOfThree", 3, 5], [take])
    terminal = [t for t in TOKENS if t not in [*OP, "lp", "dot", "ls", "comma"]]
    r(["post", terminal, VAL, "threeOfThree"], ["deliver", COUNT[3], 3])
    look(["received", COUNT[0], "arg", COUNT[0]], ["emptyArgs"])
    r(["emptyArgs", "rp"], ["call", COUNT[0]], [take])
    r(["emptyArgs", TOKENS], ["post", 2, "nil", "arg", COUNT[0]])
    r(["received", COUNT[0]], ["got", "nil"])
    for i in range(1, len(COUNT)):
        tail = [VAL] * i
        values = list(range(6, 6 + i))
        if i + 1 < len(COUNT):
            r(
                ["post", "comma", VAL, "returnMore", COUNT[i], *tail],
                ["expr", "returnMore", COUNT[i + 1], 3, *values],
                [take],
            )
            r(
                [
                    "post",
                    ["semi", *END, *ELSE, *FI, *NEXT, "endDo"],
                    VAL,
                    "returnMore",
                    COUNT[i],
                    *tail,
                ],
                ["exitList", COUNT[i + 1], 3, *values],
            )
        pattern = ["exitList", COUNT[i], *tail]
        r([*pattern, "block", ENV], pattern[:2] + list(range(3, 3 + i)))
        r(
            [*pattern, "got"],
            ["discardList", "?", COUNT[i], *range(3, 3 + i)],
            after=[remove, pop, *getenv],
        )
        r(["received", COUNT[i], *tail, "firstValue"], ["deliver", COUNT[i], *range(3, 3 + i)])
        r(["received", COUNT[i], *tail, "tripleInit"], ["deliver", COUNT[i], *range(3, 3 + i)])
        look(["received", COUNT[i], *tail, "arg", COUNT[0]], ["lastArguments", 2, *range(3, 3 + i)])
        r(["lastArguments", "rp", COUNT[i], *tail], ["call", 3, *range(4, 4 + i)], [take])
        r(["lastArguments", TOKENS, COUNT[i], *tail], ["post", 2, 3 + i, "arg", COUNT[0]])
        r(["received", COUNT[i], *tail], ["got", 2 + i])
        for n in [3, 2]:
            # The declaration names and results are both in reverse order.
            # Ignore excess values and pad missing slots with nil.
            r(
                ["deliver", COUNT[i], *tail, *([NAMES] * n)],
                [
                    "installResults",
                    *(["nil"] * max(0, n - i)),
                    *range(3 + max(0, i - n), 3 + i),
                    "endResults",
                    *((j, names) for j in range(3 + i, 3 + i + n)),
                ],
            )
    r(["discardList", ENV], ["restoreList", "?"], after=getcaller)
    r(["restoreList", ENV], [(2, env), "received"])
    r(["installResults", VAL], ["installValue", "?", 2], after=getenv)
    r(["installValue", ENV, VAL], ["binding", 2, 3, "?", "installResults"], after=read_name)
    r(["installResults", "endResults"], ["stmt"])


def unpack(m, target, read_target):
    from lex import INTEGERS

    r = m.rule
    r(["call", COUNT[1], PTR, "table.unpack"], ["read", 3, "unpack", 3])
    r(["unpack", "table", ENV, INTEGERS[0], PTR], ["got", "nil"])
    for n in range(1, len(COUNT)):
        r(
            ["unpack", "table", ENV, INTEGERS[n], PTR],
            ["indexed", INTEGERS[1], 5, "unpacking", COUNT[n], COUNT[1], 5],
        )
        for j in range(1, n + 1):
            prev = list(range(6, 5 + j))
            table = 5 + j
            step = ["got", VAL, "unpacking", COUNT[n], COUNT[j], *([VAL] * (j - 1)), PTR]
            if j < n:
                r(
                    step,
                    [
                        "indexed",
                        INTEGERS[j + 1],
                        "?",
                        "unpacking",
                        COUNT[n],
                        COUNT[j + 1],
                        2,
                        *prev,
                        table,
                        (table, target),
                    ],
                    after=read_target,
                )
            else:
                r(step, ["received", COUNT[n], 2, *prev])
