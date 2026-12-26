"""Preserve multiple results until the caller selects its arity."""

from lex import ELSE, END, FI, NEXT, TOKENS
from runtime import COUNT, ENV, NAMES, OP, PTR, VAL


def results(m, look, take, env, getenv, getcaller, register, remove, pop):
    r = m.rule
    names, read_name = register("resultName", NAMES)
    for n, stage in [(2, "pairEq"), (3, "tripleEq"), (4, "quadEq"), (5, "fiveEq")]:
        if 3 <= n < 5:
            look([stage, "comma"], ["extraLocal" + str(n)], [take])
            look(["extraLocal" + str(n), NAMES], ["quadEq" if n == 3 else "fiveEq", 2], [take])
        r(
            [stage, [t for t in TOKENS if t not in ("eq", "comma", "lt")], *([NAMES] * n)],
            [
                "installResults",
                *(["nil"] * n),
                "endResults",
                *((j, names) for j in range(3, n + 3)),
            ],
        )
    look(["assign", "comma", NAMES], ["target2", 3], [take])
    look(["target2", NAMES, NAMES], ["targets", 2, 3], [take])
    for n in (4, 5):
        old = [NAMES] * (n - 1)
        look(["targets", "comma", *old], ["target" + str(n), *range(3, n + 2)], [take])
        look(["target" + str(n), NAMES, *old], ["targets", *range(2, n + 2)], [take])
    look(["targets", "comma", NAMES, NAMES], ["target3", 3, 4], [take])
    look(["target3", NAMES, NAMES, NAMES], ["targets", 2, 3, 4], [take])
    r(["targets", "eq"], ["expr", "assignValues"], [take])
    r(["post", "comma", VAL, "assignValues"], ["expr", "assignPair", 3], [take])
    r(["post", "comma", VAL, "assignPair", VAL], ["expr", "assignTriple", 3, 5], [take])
    for i, stage in enumerate(["assignValues", "assignPair", "assignTriple"], 1):
        r(["post", TOKENS, VAL, stage], ["writeValues", COUNT[i], 3])
    r(["post", "comma", VAL, "ret"], ["expr", "returnMore", COUNT[1], 3], [take])
    look(["pairEq", "comma", NAMES, NAMES], ["thirdName", 3, 4], [take])
    look(["thirdName", NAMES, NAMES, NAMES], ["tripleEq", 2, 3, 4], [take])
    for stage in ("tripleEq", "quadEq", "fiveEq"):
        r([stage, "eq"], ["expr", "tripleInit"], [take])
    terminal = [t for t in TOKENS if t not in [*OP, "lp", "dot", "ls", "comma"]]
    stages = ["tripleInit", "init2", "init3", "init4", "init5"]
    for i, stage in enumerate(stages, 1):
        if i < len(stages):
            r(["post", "comma", VAL, stage], ["expr", stages[i], 3], [take])
        r(["post", terminal, VAL, stage], ["deliver", COUNT[i], 3])
    # Expand only the last expression of a list. A tail call can
    # transfer all results, including nils, across multiple callers.
    closing = ["semi", *END, *ELSE, *FI, *NEXT, "endDo"]
    for i, count in enumerate(COUNT):
        tail = [VAL] * i
        values = list(range(3, i + 3))
        first = 2 + i if i else "nil"
        if i + 1 < len(COUNT):
            r(["received", count, *tail, "protected"], ["received", COUNT[i + 1], *values, "true"])
        look(["received", count, *tail, "arg", COUNT], ["lastArguments", count, *values, i + 4])
        for j, prior in enumerate(COUNT[: len(COUNT) - i]):
            r(
                ["lastArguments", "rp", count, *tail, prior],
                ["call", COUNT[i + j], *range(4, i + 4)],
                [take],
            )
        r(
            ["lastArguments", TOKENS, count, *tail, COUNT],
            ["post", 2, "nil" if i == 0 else i + 3, "arg", i + 4],
        )
        if i > 0:
            look(["received", count, *tail, "ret"], ["maybeTail", count, *values])
            r(["maybeTail", closing, count, *tail], ["exitList", count, *range(4, 4 + i)])
            r(["maybeTail", TOKENS, count, *tail], ["post", 2, first + 1, "ret"])
    for cont, state in [
        ("assignValues", "writeValues"),
        ("firstValue", "deliver"),
        ("tripleInit", "deliver"),
    ]:
        r(["received", COUNT[0], cont], [state, COUNT[1], "nil"])
    r(["received", COUNT[0]], ["got", "nil"])
    for n in range(1, 6):
        r(
            ["installResults", *([VAL] * n), "endResults", "globalTargets"],
            ["globalResults", *range(2, n + 2), "endResults", "globalTargets"],
        )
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
        r(
            ["received", COUNT[i], *tail, "assignValues"],
            ["writeValues", COUNT[i], *range(3, 3 + i)],
        )
        r(["received", COUNT[i], *tail, "firstValue"], ["deliver", COUNT[i], *range(3, 3 + i)])
        r(["received", COUNT[i], *tail, "tripleInit"], ["deliver", COUNT[i], *range(3, 3 + i)])
        r(["received", COUNT[i], *tail], ["got", 2 + i])
        r(
            ["deliver", COUNT[i], *tail, NAMES, "globalTargets"],
            ["globalResults", 2 + i, "endResults", "globalTargets", (3 + i, names)],
        )
        for n in [5, 4, 3, 2]:
            r(
                ["writeValues", COUNT[i], *tail, *([NAMES] * n)],
                [
                    "assignNext",
                    *(["nil"] * max(0, n - i)),
                    *range(3 + max(0, i - n), 3 + i),
                    "assigned",
                    *((j, names) for j in range(3 + i, 3 + i + n)),
                ],
            )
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


def unpack(m, register, promote):
    """Expand actual numeric keys, including absent keys and signed ranges."""
    from lex import INTEGERS, SIGNED
    from machine import rename

    r = m.rule
    value, fetch = register("subject", VAL)
    both = [*fetch, promote("?2"), *fetch]
    step = rename(SIGNED[:-1], SIGNED[1:])
    r(
        ["call", COUNT[3], "nil", SIGNED, PTR, "table.unpack"],
        ["call", COUNT[2], 4, 5, "table.unpack"],
    )
    r(["call", COUNT[1], PTR, "table.unpack"], ["read", 3, "unpack", INTEGERS[1], 3])
    r(
        ["call", COUNT[2], SIGNED, PTR, "table.unpack"],
        ["read", "?", "unpack", 3, 4, (4, value)],
        after=fetch,
    )
    r(["unpack", "table", ENV, INTEGERS], ["unpackRange", 4])
    r(["call", COUNT[3], SIGNED, SIGNED, PTR, "table.unpack"], ["unpackRange", 3, 4, 5])
    r(
        ["unpackRange", SIGNED, SIGNED, PTR],
        ["le", "?", "?2", "rangeCheck", 2, (2, value), 3, (3, value), 4, COUNT[0]],
        after=both,
    )
    r(
        ["got", "false", "rangeCheck", SIGNED, SIGNED, PTR, COUNT[0]],
        ["received", COUNT[0]],
    )
    r(["got", "true", "rangeCheck"], ["readRange"])
    r(
        ["readRange", SIGNED, SIGNED, PTR],
        ["indexed", "?", "?2", "unpacking", 2, 3, (3, value), 4, (4, value)],
        after=both,
    )
    r(
        ["got", VAL, "unpacking", SIGNED, SIGNED],
        ["compare", "?", "?2", "moreResults", 2, 4, (4, value), 5, (5, value)],
        after=both,
    )
    grow = rename(COUNT[:-1], COUNT[1:])
    r(
        ["sameValue", "moreResults", VAL, SIGNED, SIGNED, PTR, COUNT[:-1]],
        ["received", "?", 3, (7, {k: "bus." + v for k, v in grow.items()})],
        after=fetch,
    )
    r(
        ["different", "moreResults", VAL, SIGNED, SIGNED[:-1], PTR, COUNT[:-2]],
        [
            "readRange",
            (3, value),
            4,
            (5, step),
            6,
            (7, grow),
            "?",
        ],
        after=fetch,
    )


def variadic(m, look, take, args, getarg, getenv, copy):
    """Keep the original count, including trailing nils. A named vararg
    and the implicit expansion refer to the same table in this activation.
    """
    from lex import INTEGERS as nums
    from lex import SINGLE
    from machine import rename

    r = m.rule
    hidden = "varargsRef"
    look(["formal", "varargs"], ["restName"], [take])
    look(["restName", NAMES], ["restClose", 2], [take])
    r(["restName", "rp"], ["restClose", "rp", hidden])
    r(["restClose", "rp"], ["collectRest", "nil", nums[0]], [take])
    # table.pack and the vararg table both retain the explicit count.
    for i, c in enumerate(COUNT):
        r(
            ["call", c, *([VAL] * i), "table.pack"],
            ["collectPack", "nil", nums[0], *((j, args) for j in range(3, i + 3))],
        )
    for state, receive, done in [
        ("collectRest", "restValue", "restHead"),
        ("collectPack", "packValue", "packFields"),
    ]:
        r([state, ENV], [receive, "?", 2], after=getarg)
        r(
            [receive, VAL, ENV, nums[:-1]],
            [
                "new",
                2,
                "?",
                3,
                state,
                (4, rename(nums[:-1], nums[1:])),
                (4, rename(nums[:-1], ["bus." + n for n in nums[1:]])),
            ],
            after=copy,
        )
        r(
            [receive, "?", ENV, nums],
            ["new", "?", "n", 3, done, 4, (4, {n: "bus." + n for n in nums})],
            after=copy,
        )
    r(["packFields", PTR, nums], ["new", "table", 2, 3, "got"])
    r(["restHead", PTR, nums], ["new", "table", 2, 3, "restTable"])
    r(["restTable", PTR, hidden], ["let", 2, hidden])
    r(["restTable", PTR, NAMES], ["binding", "?", 2, hidden, "let", 2, 3], after=getenv)
    r(["atom", "varargs"], ["load", hidden, "expandArgs"], [take])
    r(["got", PTR, "expandArgs"], ["call", COUNT[1], 2, "table.unpack"])
    # The last argument of a call and last list entry of a constructor
    # expand all results. Elsewhere only one value is consumed.
    for i, c in enumerate(COUNT):
        tail = [VAL] * i
        positions = list(range(3, i + 3))
        look(
            ["received", c, *tail, "field", "child", ENV, "table"],
            ["listTail", c, *positions, i + 5],
        )
        r(
            ["listTail", "rb", c, *tail, ENV],
            ["collectList", *((j, args) for j in range(4, i + 4)), i + 4],
            [take],
        )
        r(
            ["listTail", TOKENS, c, *tail, ENV],
            ["post", 2, i + 3 if i else "nil", "field", "child", i + 4, "table"],
        )
        if i:
            r(["call", c, *([VAL] * (i - 1)), SINGLE[35], "select"], ["got", nums[i - 1]])
            for start in range(1, i):
                r(
                    ["call", c, *([VAL] * (i - 1)), nums[start], "select"],
                    ["received", COUNT[i - start], *range(3, i - start + 3)],
                )
    r(["collectList", ENV], ["listValue", "?", 2], after=getarg)
    r(
        ["listValue", VAL, ENV, nums[:-1]],
        [
            "new",
            2,
            "?",
            3,
            "collectList",
            (4, rename(nums[:-1], nums[1:])),
            (4, rename(nums[:-1], ["bus." + n for n in nums[1:]])),
        ],
        after=copy,
    )
    r(["listValue", "?", ENV, nums], ["new", "table", 3, 4, "got"])
