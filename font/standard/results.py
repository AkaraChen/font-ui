"""Preserve multiple results until the caller selects its arity."""

from lex import ELSE, END, FI, NEXT, TOKENS, UNTIL
from runtime import COUNT, ENV, NAMES, OP, PTR, RESULTS, VAL


def results(m, look, take, env, getenv, getcaller, register, remove, pop):
    r = m.rule
    names, read_name = register("resultName", NAMES)
    widths = ["pairEq", "tripleEq", "quadEq", "fiveEq", "sixEq", "sevenEq", "eightEq"]
    for n, stage in enumerate(widths, 2):
        if 3 <= n <= len(widths):
            look([stage, "comma"], ["extraLocal" + str(n)], [take])
            look(["extraLocal" + str(n), NAMES], [widths[n - 1], 2], [take])
        r(
            [stage, [t for t in TOKENS if t not in ("eq", "comma", "lt")], *([NAMES] * n)],
            [
                "installResults",
                *(["nil"] * n),
                "endResults",
                *((j, names) for j in range(3, n + 3)),
            ],
        )
    # Keep one full argument vector of destinations. Evaluate surplus
    # calls for effects even though their results will be discarded.
    assignments = ["assignValues", *("assignMore." + n for n in COUNT[2:])]
    for i, stage in enumerate(assignments, 1):
        next_stage = assignments[i] if i < len(assignments) else "assignExtra"
        r(["post", "comma", VAL, stage], ["expr", next_stage, 3], [take])
        r(["post", TOKENS, VAL, stage], ["writeValues", COUNT[i], 3])
    r(["post", "comma", VAL, "assignExtra"], ["expr", "assignExtra"], [take])
    r(["post", TOKENS, VAL, "assignExtra"], ["writeValues", COUNT[-1]])
    r(["post", "comma", VAL, "ret"], ["expr", "returnMore", COUNT[1], 3], [take])
    look(["pairEq", "comma", NAMES, NAMES], ["thirdName", 3, 4], [take])
    look(["thirdName", NAMES, NAMES, NAMES], ["tripleEq", 2, 3, 4], [take])
    for stage in widths[1:]:
        r([stage, "eq"], ["expr", "tripleInit"], [take])
    terminal = [t for t in TOKENS if t not in [*OP, "lp", "dot", "ls", "comma"]]
    stages = ["tripleInit", *(f"init{i}" for i in range(2, len(COUNT)))]
    for i, stage in enumerate(stages, 1):
        if i < len(stages):
            r(["post", "comma", VAL, stage], ["expr", stages[i], 3], [take])
        r(["post", terminal, VAL, stage], ["deliver", COUNT[i], 3])
    # Expand only the last expression of a list. A tail call can
    # transfer all results, including nils, across multiple callers.
    from lex import INTEGERS as U

    slots, _ = register("arg", VAL)
    closing = ["semi", *END, *ELSE, *FI, *NEXT, *UNTIL, "endDo", "eof"]
    for i, count in enumerate(RESULTS):
        tail = [VAL] * i
        values = list(range(3, i + 3))
        look(["received", count, *tail, stages[1:]], ["initializerEnd", count, *values, i + 3])
        for j, stage in enumerate(stages[1:], 1):
            keep = min(len(COUNT) - 1 - j, i)
            r(
                ["initializerEnd", terminal, count, *tail, stage],
                ["deliver", COUNT[j + keep], *range(4 + i - keep, 4 + i)],
            )
        r(
            ["initializerEnd", TOKENS, count, *tail, stages[1:]],
            ["post", 2, "nil" if i == 0 else i + 3, i + 4],
        )
        if i + 1 < len(RESULTS):
            r(
                ["received", count, *tail, "protected"],
                ["received", RESULTS[i + 1], *values, "true"],
            )
        else:
            r(
                ["received", count, *tail, "protected"],
                [
                    "collectPack",
                    "nil",
                    U[0],
                    *[(k, slots) for k in values],
                    "packedProtected",
                    U[i],
                ],
            )
        look(
            ["received", count, *tail, "arg", RESULTS],
            ["lastArguments", count, *values, i + 4],
        )
        for j, prior in enumerate(COUNT[: max(0, len(COUNT) - i)]):
            r(
                ["lastArguments", "rp", count, *tail, prior],
                ["call", COUNT[i + j], *range(4, i + 4)],
                [take],
            )
        # Pass the entire ordered vector when the receiver can consume
        # it in place. Other library calls still use the sparse path.
        for j in range(max(0, len(COUNT) - i), len(RESULTS) - i):
            direct = [*PTR, "pcall", "xpcall", "select", "assert", "table.pack"]
            r(
                ["lastArguments", "rp", count, *tail, RESULTS[j], *[VAL] * j, direct],
                ["call", RESULTS[i + j], *range(4, i + 4), *range(i + 5, i + 6 + j)],
                [take],
            )
        if i:
            r(
                [
                    "lastArguments",
                    "rp",
                    count,
                    *tail,
                    RESULTS[max(0, len(COUNT) - i) :],
                ],
                [
                    "collectPack",
                    "nil",
                    U[0],
                    *[(k, slots) for k in range(4, i + 4)],
                    "packedArgs",
                    U[i],
                    i + 4,
                ],
            )
        r(
            ["lastArguments", [t for t in TOKENS if t != "rp"], count, *tail, RESULTS],
            ["post", 2, "nil" if i == 0 else i + 3, "arg", i + 4],
        )
        # A non-final call supplies just one value. For the last
        # expression concatenate its results with the earlier operands.
        look(["received", count, *tail, assignments], ["assignTail", count, *values, i + 3])
        r(
            ["assignTail", ["comma", *OP, "lp", "ls", "dot", "colon"], count, *tail, assignments],
            ["post", 2, i + 3 if i else "nil", i + 4],
        )
        for before, assignment in enumerate(assignments):
            kept = min(len(assignments) - before, i)
            supplied = before + kept
            r(
                ["assignTail", TOKENS, count, *tail, assignment],
                [
                    "writeValues",
                    COUNT[supplied or 1],
                    *range(4 + i - kept, 4 + i),
                    *([] if supplied else ["nil"]),
                ],
            )
        # In a final call, the values and the previously accumulated
        # prefix are already contiguous in reverse order. Remove the
        # intervening count without discarding nils or inventing one
        # when the callee falls through.
        look(["received", count, *tail, "ret"], ["maybeTail", count, *values])
        r(["maybeTail", closing, count, *tail], ["exitList", count, *range(4, 4 + i)])
        scalar = i + 3 if i else "nil"
        r(["maybeTail", TOKENS, count, *tail], ["post", 2, scalar, "ret"])
        look(
            ["received", count, *tail, "returnMore", RESULTS],
            ["lastResults", count, *values, i + 4],
        )
        for j in range(1, len(RESULTS) - i):
            r(
                ["lastResults", closing, count, *tail, RESULTS[j]],
                ["exitList", RESULTS[i + j], *range(4, 4 + i)],
            )
        if i and len(RESULTS) - i < len(COUNT):
            r(
                ["lastResults", closing, count, *tail, COUNT[len(RESULTS) - i :]],
                [
                    "collectPack",
                    "nil",
                    U[0],
                    *[(k, slots) for k in range(4, i + 4)],
                    "packedReturn",
                    U[i],
                    i + 4,
                ],
            )
        r(
            ["lastResults", [t for t in TOKENS if t not in closing], count, *tail, RESULTS],
            ["post", 2, scalar, "returnMore", i + 4],
        )
    r(["exitList", COUNT[0], "main"], ["chunk.done"])
    for i, count in enumerate(RESULTS):
        tail = [VAL] * i
        pattern = ["exitList", count, *tail]
        # Stack order is last result first. Keep the arity to distinguish
        # a missing value from an explicit nil at either end.
        if i:
            r([*pattern, "main"], ["chunk.done", count, *range(3, 3 + i)])
        r([*pattern, "block", ENV], pattern[:2] + list(range(3, 3 + i)))
        r(
            [*pattern, "got"],
            ["discardList", "?", count, *range(3, 3 + i)],
            after=[remove, pop, *getenv],
        )
        if i >= len(COUNT):
            # The first eight values suffice for local declarations.
            for destination in ("firstValue", "tripleInit"):
                r(
                    ["received", count, *tail, destination],
                    ["received", COUNT[-1], *range(i - 5, 3 + i), destination],
                )
            r(["received", count, *tail], ["got", 2 + i])
    for cont, state in [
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
                    closing,
                    VAL,
                    "returnMore",
                    COUNT[i],
                    *tail,
                ],
                ["exitList", COUNT[i + 1], 3, *values],
            )
        r(["received", COUNT[i], *tail, "firstValue"], ["deliver", COUNT[i], *range(3, 3 + i)])
        r(["received", COUNT[i], *tail, "tripleInit"], ["deliver", COUNT[i], *range(3, 3 + i)])
        r(["received", COUNT[i], *tail], ["got", 2 + i])
        r(
            ["deliver", COUNT[i], *tail, NAMES, "globalTargets"],
            ["globalResults", 2 + i, "endResults", "globalTargets", (3 + i, names)],
        )
        for n in range(2, len(COUNT)):
            r(
                ["writeValues", COUNT[i], *tail, COUNT[n]],
                [
                    "assignNext",
                    COUNT[n],
                    *(["nil"] * max(0, n - i)),
                    *range(3 + max(0, i - n), 3 + i),
                ],
            )
        for n in range(len(COUNT) - 1, 1, -1):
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
    from lex import INTEGERS as U
    from lex import SIGNED, SPELL
    from machine import rename, reorder
    from runtime import DATA
    from words32 import D, Z

    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    num = [*SIGNED, *PTR]
    bound = ["nil", *num]
    # Expanding ... is a raw read of n and slots 1..n. A vararg
    # table can have holes, trailing nils and user-defined methods.
    # Lua 5.5 checks the current n against INT_MAX / 2.
    r(["got", PTR, "expandArgs"], ["indexed", "n", 2, "varargCount", 2])
    r(
        ["got", U[: len(RESULTS)], "varargCount"],
        ["restRead", (2, rename(U[: len(RESULTS)], RESULTS)), COUNT[0]],
    )
    r(["got", U, "varargCount"], ["snapshot", 2])
    r(["got", PTR, "varargCount"], ["read", 2, "varargKind", 2])
    r(
        ["varargKind", ["wideNumber", "longBits"], DATA, DATA, PTR],
        ["expandBits", 5, "restLimit", 5],
    )
    r(["bits", *[D] * 5, *[Z] * 6, "restLimit", PTR, PTR], ["snapshot", 14, 15])
    r(["bits", *[D] * 11, "restLimit", PTR, PTR], ["raise", "varargError"])
    r(["varargKind", DATA, DATA, DATA, PTR, PTR], ["raise", "varargError"])
    r(["got", VAL, "varargCount", PTR], ["raise", "varargError"])
    r(["restRead", COUNT[0], RESULTS, PTR], ["received", 3])
    move(
        ["restRead", RESULTS[1:], RESULTS[:-1], PTR],
        [
            "indexed",
            (3, rename(RESULTS[:-1], U[1 : len(RESULTS)])),
            4,
            "restPick",
            (2, rename(RESULTS[1:], RESULTS[:-1])),
            (3, rename(RESULTS[:-1], RESULTS[1:])),
            4,
        ],
    )
    move(["got", VAL, "restPick", RESULTS, RESULTS, PTR], ["restRead", 4, 5, 6, 2])
    # The length method runs even with both explicit bounds.
    for n in range(1, len(COUNT)):
        tail = [VAL] * max(0, n - 3)
        r(
            ["call", COUNT[n], *tail, *([bound] * min(n - 1, 2)), VAL, "table.unpack"],
            ["unpackLength", n if n >= 3 else "nil", n + 1 if n >= 2 else "nil", n + 2],
        )
    args = [bound, bound, VAL]
    # table.unpack requires a table or the corresponding read operations.
    # Check that contract before invoking the ordinary length path.
    move(["unpackLength", bound, bound, PTR], ["read", 4, "unpackObject", 4, "unpackFrom", 2, 3, 4])
    r(["unpackObject", "table", DATA, DATA, PTR], ["unaryReceiver", 2, 3, 4, SPELL["__len"], 5])
    r(
        ["unpackObject", DATA, DATA, DATA, PTR],
        ["call", COUNT[1], 5, "debug.getmetatable", "unpackMeta", 5],
    )
    move(
        ["unpackLength", *args],
        ["call", COUNT[1], 4, "debug.getmetatable", "unpackMeta", 4, "unpackFrom", 2, 3, 4],
    )
    r(["got", PTR, "unpackMeta"], ["indexed", "__index", 2, "unpackIndex", 2])
    r(["got", "nil", "unpackMeta", VAL, "unpackFrom", *args], ["raise", "tableExpected"])
    r(["got", "nil", "unpackIndex", PTR, VAL, "unpackFrom", *args], ["raise", "tableExpected"])
    # As in Lua 5.5 checktab(TAB_R | TAB_L), strings still need
    # __index, but always use their own byte length, even with __len.
    move(
        ["got", VAL, "unpackIndex", PTR, VAL], ["call", COUNT[1], 5, "type", "unpackReceiver", 4, 5]
    )
    r(["got", "kind.string", "unpackReceiver", PTR, VAL], ["call", COUNT[1], 5, "string.len"])
    r(["got", VAL, "unpackReceiver", PTR, VAL], ["indexed", SPELL["__len"], 4, "unpackLen", 5])
    r(["got", "nil", "unpackLen", VAL, "unpackFrom", *args], ["raise", "tableExpected"])
    r(["got", VAL, "unpackLen"], ["got", 2, "unaryMethod", SPELL["__len"]])
    r(["got", SIGNED, "unpackFrom", "nil"], ["unpackStart", 2])
    r(["got", SIGNED, "unpackFrom", num], ["unpackStart", 4])
    r(["got", PTR, "unpackFrom"], ["call", COUNT[1], 2, "math.tointeger", "unpackSize"])
    r(["got", num, "unpackSize", "nil"], ["unpackStart", 2])
    r(["got", num, "unpackSize", num], ["unpackStart", 4])
    r(["got", VAL, ["unpackFrom", "unpackSize"], *args], ["raise", "invalidLength"])
    r(["raise", VAL, "unpackFrom", *args], ["raise", 2])
    r(["unpackStart", num, "nil"], ["unpackStart", 2, U[1]])
    frame = [num, num, VAL]
    move(["unpackStart", *frame], ["le", 2, 3, "rangeCheck", 2, 3, 4])
    r(["got", "false", "rangeCheck", *frame], ["received", COUNT[0]])
    r(["got", "true", "rangeCheck", SIGNED, SIGNED, VAL], ["readRange", 4, 5, 6, COUNT[0]])
    move(["got", "true", "rangeCheck", *frame], ["sub", 5, 4, "rangeWidth", 4, 5, 6])
    r(["got", U, "rangeWidth", *frame], ["readRange", 4, 5, 6, COUNT[0]])
    r(["got", SIGNED, "rangeWidth", *frame], ["raise", "excessResults"])
    r(["got", PTR, "rangeWidth"], ["expandBits", 2, "rangeWide"])
    # Reject ranges which cannot fit even on an empty default Lua stack.
    # Snapshot ordinary sequences, including implicit nils. A table
    # with a metatable must preserve the order of its __index calls.
    limit = 1_000_000 - 1
    for i in reversed(range(11)):
        v = (limit >> (i * 6)) & 63
        if v:
            high = [D[(limit >> (j * 6)) & 63] for j in range(i + 1, 11)]
            r(["bits", *[D] * i, D[:v], *high, "rangeWide"], ["largeRange"])
    r(["bits", *[D] * 11, "rangeWide", *frame], ["raise", "excessResults"])
    move(["largeRange", PTR, U[1], PTR], ["indexed", "metaSlot", 4, "rangeMeta", 2, 4])
    r(["got", "nil", "rangeMeta", PTR, PTR], ["snapshot", 4, 5])
    r(["got", VAL, "rangeMeta"], ["unsupported.unpackWidth"])
    r(["largeRange", *frame], ["unsupported.unpackWidth"])
    move(["readRange", num, num, PTR], ["metaRead", 3, 4, "unpacking", 2, 3, 4])
    move(["readRange", *frame], ["basicIndex", 3, 4, "unpacking", 2, 3, 4])
    move(["got", VAL, "unpacking", *frame], ["compare", 4, 5, "moreResults", 2, 4, 5, 6])
    grow = rename(RESULTS[:-1], RESULTS[1:])
    move(["sameValue", "moreResults", VAL, *frame, RESULTS[:-1]], ["received", (7, grow), 3])
    step = rename(SIGNED[:-1], SIGNED[1:])
    move(
        ["different", "moreResults", VAL, num, SIGNED[:-1], VAL, RESULTS[:-2]],
        ["readRange", 4, (5, step), 6, (7, grow), 3],
    )
    move(
        ["different", "moreResults", VAL, *frame, RESULTS[:-2]],
        ["add", U[1], 5, "unpackNext", 4, 6, (7, grow), 3],
    )
    r(["got", num, "unpackNext", num], ["unpackReady", 2, 4])
    move(["unpackReady", num, num], ["readRange", 3, 2])
    # Spill an open result to a private table, retaining the already
    # read prefix. Never re-read a key whose __index has run.
    slots, _ = register("arg", VAL)
    offset = len(RESULTS) - 1
    r(
        [
            "different",
            "moreResults",
            VAL,
            num,
            SIGNED[:-1],
            PTR,
            RESULTS[-2],
            *[VAL] * (offset - 1),
        ],
        [
            "collectPack",
            "nil",
            Z,
            (3, slots),
            "spill",
            4,
            (5, step),
            6,
            *[(i, slots) for i in range(8, 8 + offset - 1)],
        ],
    )
    move(["got", PTR, "spill", *frame], ["readMore", 4, 5, 6, 2, U[offset + 1]])
    packet = [*frame, PTR, U]
    move(["readMore", *packet], ["metaRead", 3, 4, "extraEntry", 2, 3, 4, 5, 6])
    r(["raise", VAL, "extraEntry", *packet], ["raise", 2])
    move(["got", VAL, "extraEntry", *packet], ["writeIndex", 2, 8, 7, "checkSpill", 4, 5, 6, 7, 8])
    move(["checkSpill", *packet], ["compare", 2, 3, "spillEnd", 2, 3, 4, 5, 6])
    move(["sameValue", "spillEnd", *packet], ["writeIndex", 7, "n", 6, "spread", 7, 6])
    r(
        ["different", "spillEnd", num, SIGNED[:-1], VAL, PTR, U[:-1]],
        ["readMore", 3, (4, step), 5, 6, (7, step)],
    )
    for n, count in enumerate(RESULTS):
        r(["raise", VAL, "unpacking", *frame, count, *([VAL] * n)], ["raise", 2])


def variadic(m, look, take, args, getarg, getenv, copy):
    """Keep the original count, including trailing nils. A named vararg
    and the implicit expansion refer to the same table in this activation.
    """
    from lex import INTEGERS as nums
    from lex import SIGNED, SINGLE
    from machine import rename
    from words32 import D

    r = m.rule
    hidden = "varargsRef"
    look(["formal", "varargs"], ["restName"], [take])
    look(["restName", NAMES], ["restClose", 2], [take])
    r(["restName", "rp"], ["restClose", "rp", hidden])
    r(
        ["restClose", "rp", [hidden, *NAMES], "wideParams", nums, [*nums, *PTR], PTR],
        ["sliceArgs", 3, 5, 6, 7],
        [take],
    )
    r(["restClose", "rp"], ["collectRest", "nil", nums[0]], [take])
    # table.pack and the vararg table both retain the explicit count.
    for i, c in enumerate(RESULTS):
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
    r(["atom", "varargs"], ["readBinding", hidden, "expandArgs"], [take])
    # The last argument of a call and last list entry of a constructor
    # expand all results. Elsewhere only one value is consumed.
    for i, c in enumerate(RESULTS):
        tail = [VAL] * i
        positions = list(range(3, i + 3))
        look(
            ["received", c, *tail, "field", "child", ENV, "table"],
            ["listTail", c, *positions, i + 5],
        )
        # A trailing comma or semicolon still leaves this expression
        # last. Inspect the following token before choosing its arity.
        look(
            ["listTail", ["comma", "semi"], c, *tail, ENV],
            ["afterSeparator", c, *range(4, i + 4), i + 4],
            [take],
        )
        for stage in ("listTail", "afterSeparator"):
            r(
                [stage, "rb", c, *tail, ENV],
                ["collectList", *((j, args) for j in range(4, i + 4)), i + 4],
                [take],
            )
        scalar = i + 3 if i else "nil"
        r(
            ["afterSeparator", TOKENS, c, *tail, ENV, nums[:-1]],
            [
                "new",
                scalar,
                "?",
                i + 4,
                "nextField",
                (i + 5, rename(nums[:-1], nums[1:])),
                (i + 5, rename(nums[:-1], ["bus." + n for n in nums[1:]])),
            ],
            after=copy,
        )
        r(
            ["listTail", TOKENS, c, *tail, ENV],
            ["post", 2, scalar, "field", "child", i + 4, "table"],
        )
        if 0 < i < len(RESULTS):
            r(
                ["call", c, *([VAL] * (i - 1)), SINGLE[35], "select"],
                ["got", nums[i - 1]],
            )
            rest = [VAL] * (i - 1)
            r(["call", c, *rest, nums[i:], "select"], ["received", COUNT[0]])
            r(
                ["call", c, *rest, [nums[0], *SIGNED[: 1 - i - len(nums)]], "select"],
                ["raise", "nil"],
            )

            for start in range(1, i):
                r(
                    [
                        "call",
                        c,
                        *([VAL] * (i - 1)),
                        [nums[start], "negative" + str(i - start - 1)],
                        "select",
                    ],
                    ["received", RESULTS[i - start], *range(3, i - start + 3)],
                )
    # Non-immediate integers are outside the argument vector. Lua
    # accepts a large positive index, but rejects a negative one.
    r(["bits", *[D] * 10, D[:8], "indexSign"], ["received", COUNT[0]])
    r(["bits", *[D] * 10, D[8:16], "indexSign"], ["raise", "nil"])
    r(["nextField", PTR], ["fields", 2, "table"])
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
    # Spill an explicit return list when the compact argument vector
    # fills up. Only evaluated operands enter the private linked list.
    # Record the arity separately, even for an all-nil suffix.
    close = ["semi", *END, *ELSE, *FI, *NEXT, *UNTIL, "endDo", "eof"]
    full = ["returnMore", COUNT[-1], *[VAL] * (len(COUNT) - 1)]
    for stop, cont, actions in [("comma", "moreReturn", [take]), (close, "endReturn", [])]:
        r(
            ["post", stop, VAL, *full],
            [
                "collectList",
                (3, args),
                *[(j, args) for j in range(6, len(COUNT) + 5)],
                "nil",
                nums[0],
                cont,
            ],
            actions,
        )
        r(
            ["post", stop, VAL, "longReturn", ENV, nums],
            ["collectList", (3, args), 5, 6, cont],
            actions,
        )
    for i, c in enumerate(RESULTS):
        tail = [VAL] * i
        look(["received", c, *tail, "longReturn"], ["returnSuffix", c, *range(3, i + 3)])
        r(
            ["returnSuffix", close, c, *tail, ENV, nums],
            ["collectList", *[(j, args) for j in range(4, 4 + i)], 4 + i, 5 + i, "endReturn"],
        )
        r(["returnSuffix", TOKENS, c, *tail], ["post", 2, 3 + i if i else "nil", "longReturn"])
    r(["listValue", "?", ENV, nums, "moreReturn"], ["expr", "longReturn", 3, 4])
    r(
        ["listValue", "?", ENV, nums, "endReturn"],
        ["new", "table", 3, 4, "returnTable", 4],
    )
    # When a comma guarantees another actual, spill the completed
    # compact vector. Keep select's index outside its value list.
    previous = len(RESULTS) - 2
    for target, keep in [(["select", "pcall", "assert"], 1), ("xpcall", 2), (VAL, 0)]:
        r(
            ["post", "comma", VAL, "arg", RESULTS[-2], *[VAL] * previous, target],
            [
                "collectList",
                (3, args),
                *[(j, args) for j in range(6, 6 + previous - keep)],
                "nil",
                nums[0],
                "moreActual",
                COUNT[keep],
                *range(6 + previous - keep, 7 + previous),
            ],
            [take],
        )
    for stop, cont, actions in [
        ("comma", "moreActual", [take]),
        ("rp", "endActual", []),
    ]:
        r(
            ["post", stop, VAL, "longActual", ENV, nums],
            ["collectList", (3, args), 5, 6, cont],
            actions,
        )
    for i, c in enumerate(RESULTS):
        tail = [VAL] * i
        look(["received", c, *tail, "longActual"], ["actualSuffix", c, *range(3, i + 3)])
        r(
            ["actualSuffix", "rp", c, *tail, ENV, nums],
            [
                "collectList",
                *[(j, args) for j in range(4, 4 + i)],
                4 + i,
                5 + i,
                "endActual",
            ],
        )
        r(
            ["actualSuffix", TOKENS, c, *tail],
            ["post", 2, 3 + i if i else "nil", "longActual"],
        )
    r(["listValue", "?", ENV, nums, "moreActual"], ["expr", "longActual", 3, 4])
    r(
        ["listValue", "?", ENV, nums, "endActual"],
        ["new", "table", 3, 4, "got", "argumentTable", 4],
    )
    r(["listValue", "?", ENV, nums], ["new", "table", 3, 4, "got"])


def sparse_results(m, look, take, env, getenv, getcaller, register, remove, pop, promote):
    """Large open lists are kept as sparse tables rather than a glyph per nil.

    Snapshot the raw integer entries in 1..n before the frame unwinds.
    Prepending explicit values builds a fresh sequence and shifts the
    keys by the prefix arity. The n field always counts holes.
    """
    from lex import INTEGERS as U
    from lex import SIGNED, SINGLE
    from machine import rename, reorder
    from runtime import DATA

    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    n = [*SIGNED, *PTR]
    block = [n, PTR]
    # select tests the leading byte of a string, independent of how
    # the string was built. Preserve the argument vector until an index
    # or the count selector has been obtained.
    from runtime import STRING

    indirect = [x for x in [*STRING, *PTR] if x != SINGLE[35]]
    r(["selectIndex", indirect], ["call", COUNT[1], 2, "type", "selectKind", 2])
    r(
        ["got", "kind.string", "selectKind", indirect],
        ["call", COUNT[1], 4, "string.byte", "selectByte", 4],
    )
    r(["received", COUNT[1], U[35], "selectByte", indirect], ["selector", SINGLE[35]])
    r(["received", COUNT[1], U, "selectByte", indirect], ["selectNumber", 5])
    r(["received", COUNT[0], "selectByte", indirect], ["selector", "nil"])
    r(["got", "kind.number", "selectKind", PTR], ["selectNumber", 4])
    r(["got", VAL, "selectKind", indirect], ["selector", "nil"])
    r(["selectNumber", indirect], ["call", COUNT[1], 2, "math.tointeger", "selectIntegral"])
    r(["got", VAL, "selectIntegral"], ["selector", 2])
    valid = [*SIGNED, SINGLE[35]]
    # Explicit calls and a final open result list both use RESULTS.
    # Count the selector itself when preserving arguments for conversion.
    for size, c in enumerate(RESULTS[1:]):
        rest = [VAL] * size
        move(
            ["call", c, *rest, indirect, "select"],
            ["selectIndex", size + 3, c, *range(3, size + 3)],
        )
        move(["selector", valid, c, *rest], ["call", c, *range(4, size + 4), 2, "select"])
        r(["selector", "nil", c, *rest], ["raise", "nil"])
        r(["selector", PTR, c, *rest], ["expandBits", 2, "indexSign"])
    move(
        ["restArgs", "rp", *block, COUNT[1], indirect, "select"],
        ["selectIndex", 6, "selectList", 3, 4],
    )
    move(["selector", valid, "selectList", *block], ["restArgs", "rp", 4, 5, COUNT[1], 2, "select"])
    r(["selector", "nil", "selectList", *block], ["raise", "nil"])
    r(["selector", PTR, "selectList", U, PTR], ["expandBits", 2, "indexSign"], [take])
    done = [
        "packWide",
        "spread",
        "wideExit",
        "arrayWide",
        "wideRest",
        "wideCall",
        "wideChars",
        "widePrint",
        "wideActual",
    ]
    r(["snapshot", *block], ["prepend", 2, 3, "spread", COUNT[0]])
    for i, c in enumerate(RESULTS):
        move(
            ["prepend", *block, done, c, *[VAL] * i],
            ["call", c, *range(6, i + 6), "table.pack", "wideStart", 2, 3, U[i], 4],
        )
    # When a sparse list is passed to a Lua closure, leave its snapshot
    # on the frame and read formal arguments lazily. Move the remaining
    # integer keys onto the named vararg table, shifted past the formals.
    # Propagate the original exception from a later argument before a
    # protected callee becomes active. Only the private prefix is dead.
    from runtime import FALSY, TRUTHY

    for i, c in enumerate(COUNT[:3]):
        r(["raise", VAL, "longActual", ENV, U, c, *[VAL] * i, VAL], ["raise", 2])
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * (i - 1), TRUTHY, "assert"],
            ["assert.pass", "prepend", 3, 4, "spread", c, *range(6, i + 6)],
            [take],
        )
    # When all actuals came from the snapshot the first slot is also
    # the argument of assert or select. Read it without mutating the
    # caller's varargs and keep indices relative to the original table.
    param_bus, param_read = register("target", PTR)
    for func in ("assert", "select"):
        r(
            ["restArgs", "rp", U[1:], PTR, COUNT[0], func],
            ["indexed", U[1], "?", "firstActual", 3, 4, func, (4, param_bus)],
            [take],
            param_read,
        )
    r(["got", TRUTHY, "firstActual", U, PTR, "assert"], ["assert.pass", "spread", 4, 5])
    r(["got", FALSY, "firstActual", U, PTR, "assert"], ["indexed", U[2], 5, "assertError"])
    r(
        ["restArgs", "rp", *block, COUNT[1], FALSY, "assert"],
        ["indexed", U[1], 4, "assertError"],
        [take],
    )
    for i, c in enumerate(RESULTS[2:], 2):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * (i - 1), FALSY, "assert"],
            ["failedAssertion", 4 + i],
            [take],
        )
    r(["got", VAL, "assertError"], ["failedAssertion", 2])
    r(
        ["got", indirect, "firstActual", U, PTR, "select"],
        ["selectIndex", 2, "firstActual", 4, 5, "select"],
    )
    r(["got", VAL, "firstActual", U, PTR, "select"], ["selector", 2, "firstActual", 4, 5, "select"])
    r(
        ["selector", SINGLE[35], "firstActual", U[1:], PTR, "select"],
        ["got", (4, rename(U[1:], U[:-1]))],
    )
    move(
        ["selector", U[1:-1], "firstActual", U, PTR, "select"],
        ["wideSelect", 4, 5, (2, rename(U[1:-1], U[2:]))],
    )
    negative = SIGNED[: -len(U)]
    move(
        ["selector", negative, "firstActual", U, PTR, "select"],
        ["add", 2, 4, "relativeSelection", 4, 5],
    )
    move(
        ["got", U[1:-1], "relativeSelection", U, PTR],
        ["wideSelect", 4, 5, (2, rename(U[1:-1], U[2:]))],
    )
    r(["got", SIGNED, "relativeSelection", U, PTR], ["raise", "nil"])
    r(["selector", U[-1], "firstActual", U, PTR, "select"], ["received", COUNT[0]])
    r(["selector", VAL, "firstActual", U, PTR, "select"], ["raise", "nil"])
    param = ["wideParams", U, *block]
    from lex import BUILTINS

    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, "pcall"],
            ["restArgs", "rp", 3, 4, RESULTS[i - 1], *range(6, 6 + i), "protected"],
        )
    for i, c in enumerate(RESULTS[2:], 2):
        move(
            [
                "restArgs",
                "rp",
                *block,
                c,
                *[VAL] * (i - 2),
                [*BUILTINS, *PTR],
                [*BUILTINS, *PTR],
                "xpcall",
            ],
            ["restArgs", "rp", 3, 4, RESULTS[i - 2], *range(6, i + 4), i + 5, "xprotected", i + 4],
        )
    r(["restArgs", "rp", *block, COUNT[0], PTR], ["wideInvoke", 3, 4, 6], [take])
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, PTR],
            ["prepend", 3, 4, "wideCall", c, *range(6, i + 7)],
            [take],
        )
    for i, c in enumerate(RESULTS[2:], 2):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, "select"],
            [
                "prepend",
                3,
                4,
                "wideActual",
                RESULTS[i - 1],
                *range(6, 5 + i),
                COUNT[1],
                5 + i,
                "select",
            ],
        )
    r(["wideResult", "wideCall", *block], ["wideInvoke", 3, 4])
    move(["wideInvoke", *block, PTR], ["read", 4, "invoke", 4, "wideParams", U[1], 2, 3, "got"])
    for q in ["formal", "formalSep"]:
        r([q, "rp", *param], ["stmt"], [take])
    r(["formal", NAMES, *param], ["getParam", 2, 4, 5, 6], [take])
    move(
        ["getParam", NAMES, U[:-1], *block],
        ["indexed", 3, 5, "boundWide", 2, (3, rename(U[:-1], U[1:])), 4, 5],
    )
    r(["got", VAL, "boundWide", NAMES, U, *block], ["param", 2, 4, "wideParams", 5, 6, 7])
    vararg = ["varargsRef", *NAMES]
    move(["sliceArgs", vararg, U[1], *block], ["restTable", 5, 2])
    offset = {v: SIGNED[len(U) - i] for i, v in enumerate(U) if i >= 2}
    move(
        ["sliceArgs", vararg, U[2:], *block],
        ["call", COUNT[0], "table.pack", "wideStart", 4, 5, (3, offset), "wideRest", 2],
    )
    r(["wideResult", "wideRest", n, PTR], ["restTable", 4])
    # Each step calls raw next. Stale values, nil deletions and
    # non-sequence fields (including the old n) must not leak out.
    state = [*block, PTR, SIGNED, done]
    move(["got", PTR, "wideStart", *block, SIGNED, done], ["wideNext", "nil", 4, 5, 2, 6, 7])
    move(["wideNext", VAL, *state], ["call", COUNT[2], 2, 4, "next", "wideItem", 3, 4, 5, 6, 7])
    move(
        ["received", COUNT[2], VAL, VAL, "wideItem", *state],
        ["call", COUNT[1], 4, "math.type", "wideType", 3, 4, *range(6, 11)],
    )
    move(
        ["got", "kind.integer", "wideType", VAL, n, *state],
        ["le", 5, U[1], "widePositive", 4, 5, *range(6, 11)],
    )
    r(["got", VAL, "wideType", VAL, VAL], ["wideNext", 5])
    move(
        ["got", "true", "widePositive", VAL, n, *state],
        ["le", 6, 5, "wideInside", 4, 5, *range(6, 11)],
    )
    for tag in ["widePositive", "wideInside"]:
        r(["got", "false", tag, VAL, n], ["wideNext", 5])
    move(
        ["got", "true", "wideInside", VAL, n, *state],
        ["add", 9, 5, "wideSlot", 4, 5, *range(6, 11)],
    )
    r(["got", SIGNED[: len(U)], "wideSlot", VAL, n], ["wideNext", 5])
    move(
        ["got", n, "wideSlot", VAL, n, *state],
        ["writeIndex", 4, 2, 8, "wideNext", 5, *range(6, 11)],
    )
    r(["received", COUNT[1], "nil", "wideItem", *block, PTR, U, "arrayWide"], ["got", 7])
    move(["received", COUNT[1], "nil", "wideItem", *state], ["add", 8, 5, "wideDone", 7, 9])
    r(
        ["got", SIGNED[: -len(U)], "wideDone", PTR, "wideRest"],
        ["got", U[0], "wideDone", 4, "wideRest"],
    )
    move(["got", n, "wideDone", PTR, done], ["writeIndex", 2, "n", 4, "wideResult", 5, 2, 4])
    r(["wideResult", "packWide", n, PTR], ["got", 4])
    for tag in ["spread", "wideExit"]:
        r(["wideResult", tag, *block], [tag, 3, 4])
    closing = ["semi", *END, *ELSE, *FI, *NEXT, *UNTIL, "endDo", "eof"]
    move(["got", PTR, "packedProtected", U], ["spread", 4, 2, "protected"])
    move(["got", PTR, "packedReturn", U], ["prepend", 4, 2, "wideExit"])
    # An error handler is only consumed after successful return.
    # Preserve nils and the full result count for both kinds of boundary.
    r(["spread", *block, "xprotected", VAL], ["prepend", 2, 3, "spread", COUNT[1], "true"])
    r(
        ["received", RESULTS[-1], *[VAL] * (len(RESULTS) - 1), "xprotected", VAL],
        ["received", RESULTS[-1], *range(3, len(RESULTS) + 2), "protected"],
    )
    r(["spread", *block, "protected"], ["prepend", 2, 3, "spread", COUNT[1], "true"])
    look(["spread", *block, "ret"], ["restTail", 2, 3])
    # Once the prefix has spilled, it is still a private chain of
    # entries. Reuse it as the destination of the shifted tail. Only
    # the final expression may contribute more than one result.
    look(["spread", *block, "longReturn"], ["restLong", 2, 3])
    move(
        ["restLong", closing, *block, ENV, U],
        ["new", "table", 5, 6, "got", "wideStart", 3, 4, 6, "wideExit"],
    )
    r(["restLong", TOKENS, *block], ["indexed", U[1], 4, "longReturn"])
    look(["spread", *block, "returnMore"], ["restPrepend", 2, 3])
    r(["restTail", closing, *block], ["wideExit", 3, 4])
    # Consecutive callers may each prepend a scalar to an open
    # tail. Share the untouched snapshot and collect the prefixes
    # in order. Materialize once, at the first other continuation.
    prefix = [PTR, U, *block]
    advance = rename(U[:-1], U[1:])
    move(
        ["restPrepend", closing, *block, COUNT[1], VAL],
        ["new", 6, "nil", "nil", "packedPrefix", U[1], 3, 4],
    )
    r(["packedPrefix", *prefix, "block", ENV], ["packedPrefix", 2, 3, 4, 5])
    r(
        ["packedPrefix", *prefix, "got"],
        ["prefixDiscard", "?", 2, 3, 4, 5],
        after=[remove, pop, *getenv],
    )
    r(["prefixDiscard", ENV], ["prefixRestore", "?"], after=getcaller)
    r(["prefixRestore", ENV], [(2, env), "linkedResult"])
    look(
        ["linkedResult", *prefix, "returnMore", COUNT[1]],
        ["morePrefix", 2, 3, 4, 5, "returnMore", COUNT[1]],
    )
    move(
        ["morePrefix", closing, PTR, U[:-1], *block, "returnMore", COUNT[1], VAL],
        ["new", 9, 3, "nil", "packedPrefix", (4, advance), 5, 6],
    )
    r(["morePrefix", TOKENS, *prefix], ["prefixOutput", 3, 4, 5, 6, "spread"])
    # Consumers that only walk forward need no intermediate table.
    # Require the closing parenthesis before expanding the tail.
    # Visit integer slots in argument order, even when a nil hole
    # has no corresponding table entry. Write tabs only between values.
    r(["restArgs", "rp", U[1:], PTR, COUNT[0], "print"], ["logArgs", U[1], 3, 4], [take])
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, "print"],
            ["prepend", 3, 4, "widePrint", c, *range(6, i + 6)],
            [take],
        )
    r(["wideResult", "widePrint", U[1:], PTR], ["logArgs", U[1], 3, 4])
    move(["logArgs", U, U, PTR], ["indexed", 2, 4, "logArg", 2, 3, 4])
    r(["got", VAL, "logArg", U[1]], ["call", COUNT[1], 2, "tostring", "logPiece", "logNext", 4])
    r(["got", VAL, "logArg"], ["call", COUNT[1], 2, "tostring", "logField", "logNext"])
    r(["raise", VAL, ["logPiece", "logField"], "logNext", U, U, PTR], ["raise", 2])
    move(["logByte", "close", "logNext", U, U, PTR], ["compare", 4, 5, "logCheck", 4, 5, 6])
    r(["sameValue", "logCheck", U, U, PTR], ["call", COUNT[0], "print"])
    r(
        ["different", "logCheck", U[:-1], U, PTR],
        ["logArgs", (3, rename(U[:-1], U[1:])), 4, 5],
    )
    converters = ["string.char", "utf8.char"]
    look(["linkedResult", *prefix, "arg", COUNT[0], converters], ["prefixChars", 2, 3, 4, 5, 8])
    r(
        ["prefixChars", "rp", PTR, U, U, PTR, converters],
        ["read", 3, "prefixByte", 5, 6, "emptyString", 7],
        [take],
    )
    r(
        ["prefixChars", TOKENS, *prefix, converters],
        ["prefixOutput", 3, 4, 5, 6, "spread", "arg", COUNT[0], 7],
    )
    tail = [U, PTR, [*STRING, *PTR], converters]
    move(
        ["prefixByte", VAL, ENV, "nil", *tail],
        ["call", COUNT[1], 2, 8, "prefixConverted", 3, 5, 6, 7, 8],
    )
    r(["raise", VAL, "prefixConverted", ENV, *tail], ["raise", 2])
    move(
        ["got", [*STRING, *PTR], "prefixConverted", ENV, *tail],
        ["new", "pair", 2, 7, "prefixCharNext", 4, 5, 6, 8],
    )
    move(["prefixCharNext", PTR, PTR, U, PTR, converters], ["read", 3, "prefixByte", 4, 5, 2, 6])
    r(["prefixCharNext", PTR, "nil", U[0], PTR, converters], ["got", 2])
    move(["prefixCharNext", PTR, "nil", U[1:], PTR, converters], ["charRun", U[1], 4, 5, 2, 6])
    look(
        ["linkedResult", *prefix, "arg", COUNT[1], SINGLE[35], "select"],
        ["linkedCount", 2, 3, 4, 5],
    )
    r(["linkedCount", "rp", PTR, U, U, PTR], ["add", 4, 5], [take])
    r(
        ["linkedCount", TOKENS, *prefix],
        ["prefixOutput", 3, 4, 5, 6, "spread", "arg", COUNT[1], SINGLE[35], "select"],
    )
    r(["linkedResult", *prefix], ["prefixOutput", 2, 3, 4, 5, "spread"])
    r(["packedPrefix", *prefix], ["prefixOutput", 2, 3, 4, 5, "wideExit"])
    # The next link is live on the stack, so collection can safely
    # release a consumed prefix cell before a new table entry is added.
    r(["prefixOutput", PTR], ["read", 2, "prefixPart", "nil", U[1]])
    move(
        ["prefixPart", VAL, ENV, "nil", ENV, U[:-1]],
        ["new", 2, 6, 5, "prefixNext", 3, (6, advance)],
    )
    move(["prefixNext", PTR, PTR, U], ["read", 3, "prefixPart", 2, 4])
    move(
        ["prefixNext", PTR, "nil", U, U, *block],
        ["new", "table", 2, 5, "got", "wideStart", 6, 7, 5],
    )
    r(["restPrepend", closing, *block], ["prepend", 3, 4, "wideExit"])
    r(["restTail", TOKENS, *block], ["indexed", U[1], 4, "ret"])
    r(["restPrepend", TOKENS, *block], ["indexed", U[1], 4, "returnMore"])
    # A fresh explicit return list has no aliases and no "n" field.
    # A constructor containing only that list can take ownership of
    # the complete table. For an open argument list, include the count
    # before passing it on, even if its final positions are nil.
    r(["returnTable", PTR, U, "block", ENV], ["returnTable", 2, 3])
    r(["returnTable", PTR, U, "got"], ["freshDiscard", "?", 2, 3], after=[remove, pop, *getenv])
    r(["freshDiscard", ENV], ["freshRestore", "?"], after=getcaller)
    r(["freshRestore", ENV], [(2, env), "freshList"])
    look(["freshList", PTR, U, "field", "child", "nil", "table", U[0]], ["freshConstructor", 2, 3])
    r(["freshConstructor", "rb", PTR, U], ["got", 3], [take])
    r(
        ["freshConstructor", TOKENS, PTR, U],
        ["freshArgs", 3, 4, "field", "child", "nil", "table", U[0]],
    )
    r(["freshList", PTR, U], ["freshArgs", 2, 3])
    move(["freshArgs", PTR, U], ["writeIndex", 3, "n", 2, "spread", 3, 2])
    move(["returnTable", PTR, U], ["wideExit", 3, 2])
    r(["wideExit", *block, "block", ENV], ["wideExit", 2, 3])
    r(["wideExit", *block, "got"], ["wideDiscard", "?", 2, 3], after=[remove, pop, *getenv])
    r(["wideDiscard", ENV], ["wideRestore", "?"], after=getcaller)
    r(["wideRestore", ENV], [(2, env), "spread"])
    r(["wideExit", *block, "main"], ["chunk.done", "openResults", 2, 3])
    look(["spread", *block, "field", "child", ENV, "table", U], ["wideField", 2, 3, 6, 8])
    look(["wideField", ["comma", "semi"], *block, ENV, U], ["wideSep", 3, 4, 5, 6], [take])
    for step in ["wideField", "wideSep"]:
        r([step, "rb", *block, ENV, U], ["wideList", 3, 4, 5, 6], [take])
    # next() may yield a dense suffix in descending order. Reserve
    # the complete index range before copying. The ordinary length
    # operator still searches back over any trailing nil positions.
    move(["wideList", U, PTR, ENV, U], ["add", 2, 5, "arrayHint", 2, 3, 4, 5])
    move(
        ["got", U[:-1], "arrayHint", U, PTR, ENV, U],
        ["new", "table", 6, 2, "got", "wideStart", 4, 5, 7, "arrayWide"],
    )
    move(["got", n, "arrayHint", U, PTR, ENV, U], ["sparseList", 4, 5, 6, 7])
    r(["wideList", *block, ENV, U], ["sparseList", 2, 3, 4, 5])
    move(
        ["sparseList", *block, ENV, U],
        ["new", "table", 4, 5, "got", "wideStart", 2, 3, 5, "arrayWide"],
    )
    r(["wideField", TOKENS, *block, ENV, U], ["indexed", U[1], 4, "field", "child", 5, "table", 6])
    r(["wideSep", TOKENS, *block, ENV, U], ["indexed", U[1], 4, "wideSingle", 5, 6])
    look(["got", VAL, "wideSingle", ENV, U], ["afterSeparator", COUNT[1], 2, 4, 5])
    move(
        ["got", PTR, "argumentTable", U],
        ["writeIndex", 4, "n", 2, "restArgs", "rp", 4, 2],
    )
    look(["spread", *block, "longActual"], ["tailActual", 2, 3])
    move(
        ["tailActual", "rp", *block, ENV, U],
        ["new", "table", 5, 6, "got", "wideStart", 3, 4, 6, "wideActual"],
    )
    r(["tailActual", TOKENS, *block], ["indexed", U[1], 4, "longActual"])
    r(["wideResult", "wideActual", *block], ["restArgs", "rp", 3, 4])
    look(["spread", *block, "arg", RESULTS], ["restArgs", 2, 3, 5])
    move(["got", PTR, "packedArgs", U, RESULTS], ["restArgs", "rp", 4, 2, 5])
    r(
        ["restArgs", "rp", U, PTR, COUNT[1], U[1:], "select"],
        ["wideSelect", 3, 4, 6],
        [take],
    )
    negative = SIGNED[: -len(U)]
    r(["restArgs", "rp", U, PTR, COUNT[1], U[0], "select"], ["raise", "nil"], [take])
    r(["restArgs", "rp", U, PTR, COUNT[1], negative, "select"], ["fromEnd", 3, 4, 6], [take])
    move(["fromEnd", U, PTR, negative], ["add", 4, 2, "selectedIndex", 2, 3])
    r(["got", negative, "selectedIndex", U, PTR], ["raise", "nil"])
    move(["got", U[:-1], "selectedIndex", U, PTR], ["wideSelect", 4, 5, (2, rename(U[:-1], U[1:]))])
    move(["wideSelect", U, PTR, U], ["call", COUNT[3], 2, 4, 3, "table.unpack"])
    addr, get_addr = register("target", PTR)
    for func in ["math.max", "math.min"]:
        r(
            ["restArgs", "rp", U[1:], PTR, COUNT[0], func],
            ["indexed", U[1], "?", "foldRange", U[1], 3, 4, (4, addr), func],
            [take],
            get_addr,
        )
        for i, c in enumerate(RESULTS[1:], 1):
            r(
                ["restArgs", "rp", U[1:], PTR, c, *[VAL] * i, func],
                ["wideExtremum", 3, 4, c, *range(6, i + 6), func],
                [take],
            )
            move(
                ["wideExtremum", U, PTR, c, *[VAL] * i, func],
                ["call", c, *range(5, 5 + i), func, "foldEndItem", 2, 3, func],
            )
    move(
        ["got", VAL, "foldEndItem", U, PTR, ["math.min", "math.max"]],
        ["indexed", U[1], 5, "foldItem", 2, U[1], 4, 5, 6],
    )
    fold = [U, U, PTR, ["math.min", "math.max"]]
    move(["got", VAL, "foldRange", *fold], ["compare", 4, 5, "foldEnd", 2, 4, 5, 6, 7])
    r(["sameValue", "foldEnd", VAL, *fold], ["got", 3])
    move(
        ["different", "foldEnd", VAL, U[:-1], *fold[1:]],
        [
            "indexed",
            (4, rename(U[:-1], U[1:])),
            6,
            "foldItem",
            3,
            (4, rename(U[:-1], U[1:])),
            5,
            6,
            7,
        ],
    )
    move(["got", VAL, "foldItem", VAL, *fold], ["call", COUNT[2], 2, 4, 8, "foldRange", 5, 6, 7, 8])
    converters = ["string.char", "utf8.char"]
    r(
        ["restArgs", "rp", U, PTR, COUNT[0], converters],
        ["charRun", U[1], 3, 4, "emptyString", 6],
        [take],
    )
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, converters],
            ["prepend", 3, 4, "wideChars", c, *range(6, i + 7)],
            [take],
        )
    r(["wideResult", "wideChars", U, PTR], ["charRun", U[1], 3, 4, "emptyString"])
    r(["restArgs", "rp", *block, COUNT[0], "table.pack"], ["got", 4], [take])
    for i, c in enumerate(RESULTS[1:], 1):
        r(
            ["restArgs", "rp", *block, c, *[VAL] * i, "table.pack"],
            ["prepend", 3, 4, "packWide", c, *range(6, 6 + i)],
            [take],
        )
    r(["restArgs", "rp", *block, COUNT[1], SINGLE[35], "select"], ["got", 3], [take])
    r(["restArgs", [t for t in TOKENS if t != "rp"], *block], ["indexed", U[1], 4, "arg"])
    r(
        [
            "spread",
            *block,
            ["firstValue", "tripleInit", *(f"init{i}" for i in range(2, len(COUNT)))],
        ],
        ["restRead", COUNT[-1], COUNT[0], 3, 4],
    )
    r(["spread", *block], ["indexed", U[1], 3])
