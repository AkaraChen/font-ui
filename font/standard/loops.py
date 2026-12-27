"""Loop headers are paired in the font. Each iteration gets a fresh
binding chain, so a captured counter survives the back edge."""

from lex import (
    BODY,
    BUILTINS,
    FOR,
    INTEGERS,
    LOOP,
    NEXT,
    SIGNED,
    SINGLE,
    SPELL,
    TOKENS,
    WHILE,
)
from machine import rename, reorder
from runtime import COUNT, DATA, ENV, FALSY, NAMES, PTR, RESULTS, SPECIAL, TRUTHY, VAL

BOUNDS = [*SIGNED, *PTR, *SPECIAL]


def loops(m, look, take, jump, remove, env, getenv, register, promote):
    r = m.rule
    resume = jump(BODY)
    finish = jump(NEXT)
    restart = jump(WHILE)
    next_index = rename(SIGNED[:-1], SIGNED[1:])
    save_name, get_name = register("loopName", NAMES)
    # The loop prologue consumes its scratch pointer before entering the body.
    # No table extension is live while these binding rewrites run.
    save_outer, get_outer = register("previous", ENV)
    # The loop item is always consumed by this same rewrite. Transfer it
    # first so other reads cannot encounter an outstanding bus mark.
    save_value, get_value = register("target", VAL)
    save_limit, get_limit = register("limit", BOUNDS)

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
    # Evaluate all three expressions before checking their types. The
    # compact path still runs entirely in immediate integers.
    move = reorder(m, save_value, get_value, promote)
    r(["post", "comma", VAL, "from"], ["expr", "to", 3], [take])
    for values, target in [(SIGNED, "testBounds"), (VAL, "convertRange")]:
        r(["post", BODY, values, "to", values], [target, INTEGERS[1], 3, 5], [take])
        r(["post", BODY, values, "stride", values, values], [target, 3, 5, 6], [take])
    r(["post", "comma", VAL, "to", VAL], ["expr", "stride", 3, 5], [take])
    zero = INTEGERS[0]
    # On a non-integer path Lua checks the limit before the stride,
    # then the initial value. Retain the original value across tonumber
    # so a conversion error describes the receiver rather than nil.
    r(["convertRange", zero, VAL, SIGNED, NAMES, FOR], ["raise", "zeroStepError"])
    move(["convertRange", VAL, VAL, VAL], ["call", COUNT[1], 3, "tonumber", "limitValue", 3, 2, 4])
    move(["got", BOUNDS, "limitValue", VAL, VAL, VAL], ["rangeNumber", 5, "stepValue", 5, 2, 6])
    move(
        ["got", BOUNDS, "stepValue", VAL, BOUNDS, VAL], ["rangeNumber", 6, "initialValue", 6, 2, 5]
    )
    r(["got", BOUNDS, "initialValue", VAL, BOUNDS, BOUNDS], ["got", 2, "rangeReady", 5, 6])
    errors = {
        "limitValue": "badForLimit",
        "stepValue": "badForStep",
        "initialValue": "badForInitial",
    }
    r(["got", "nil", list(errors), VAL, VAL, VAL, NAMES, FOR], ["rangeType", (3, errors), 4])
    move(["rangeType", list(errors.values()), VAL], ["call", COUNT[1], 3, "type", "rangeError", 2])
    r(["got", VAL, "rangeError", list(errors.values())], ["new", "pair", 2, 4, "rangeErrorEnd"])
    r(["rangeErrorEnd", PTR], ["new", "pair", SINGLE[41], 2, "badCallEndMsg"])
    # String initial values and strides select Lua's floating loop
    # even when tonumber can read the entire text as an integer.
    r(["rangeNumber", SIGNED], ["got", 2])
    r(["rangeNumber", VAL], ["call", COUNT[1], 2, "type", "rangeKindOf", 2])
    r(["got", "kind.string", "rangeKindOf", VAL], ["call", COUNT[1], 4, "tonumber", "rangeFloat"])
    r(["got", VAL, "rangeKindOf", VAL], ["call", COUNT[1], 4, "tonumber"])
    r(["got", "nil", "rangeFloat"], ["got", "nil"])
    r(["got", BOUNDS, "rangeFloat"], ["got", 2, "asFloat"])
    move(["got", BOUNDS, "rangeReady", SIGNED, BOUNDS], ["testBounds", 4, 5, 2])
    move(
        ["got", BOUNDS, "rangeReady", BOUNDS, BOUNDS],
        ["call", COUNT[1], 4, "math.type", "stepType", 4, 5, 2],
    )
    r(["got", "kind.integer", "stepType"], ["testBounds"])
    move(
        ["got", "kind.float", "stepType", BOUNDS, BOUNDS, BOUNDS],
        ["got", 6, "asFloat", "floatInitial", 4, 5],
    )
    move(["got", BOUNDS, "floatInitial", BOUNDS, BOUNDS], ["testBounds", 4, 5, 2])
    r(["testBounds", zero, BOUNDS, BOUNDS, NAMES, FOR], ["raise", "zeroStepError"])
    # Sign and order use ordinary Lua comparisons, including wide integers.
    positive, negative = INTEGERS[1:], SIGNED[: -len(INTEGERS)]
    for steps, relation in [(positive, "le"), (negative, "ge")]:
        r(
            ["testBounds", steps, BOUNDS, BOUNDS],
            [relation, "?", "?2", "bounded", 2, 3, (3, save_limit), 4, (4, save_limit)],
            after=[*get_limit, promote("?2"), *get_limit],
        )
    r(["testBounds", BOUNDS], ["gt", zero, 2, "stepPositive", 2])
    r(["got", "false", "stepPositive", BOUNDS], ["lt", zero, 4, "stepNegative", 4])
    r(
        ["got", "false", "stepNegative", BOUNDS, BOUNDS, BOUNDS, NAMES, FOR],
        ["raise", "zeroStepError"],
    )
    for stage, relation in [("stepPositive", "le"), ("stepNegative", "ge")]:
        move(["got", "true", stage, BOUNDS, BOUNDS, BOUNDS], [relation, 5, 6, "bounded", 4, 5, 6])
    r(
        ["got", "true", "bounded", BOUNDS, BOUNDS, BOUNDS, NAMES, FOR],
        ["loopEnter", "?", 4, 5, 6, 7, 8],
        after=getenv,
    )
    r(
        ["loopEnter", ENV, BOUNDS, BOUNDS, BOUNDS, NAMES, FOR],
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
        ["increase", INTEGERS[1], BOUNDS, SIGNED[:-1]],
        ["testBounds", 2, 3, (4, next_index)],
    )
    move(["increase", SIGNED, BOUNDS, SIGNED], ["add", 2, 4, "nextInduction", 2, 3])
    # Wide modular addition can wrap past either signed endpoint.
    # A wrapped sum is never another iteration, even for an inclusive
    # bound at mininteger or maxinteger.
    move(["increase", BOUNDS, BOUNDS, BOUNDS], ["add", 2, 4, "rangeSum", 2, 3, 4])
    move(
        ["got", BOUNDS, "rangeSum", BOUNDS, BOUNDS, BOUNDS],
        ["gt", zero, 4, "sumDirection", 2, 4, 5, 6],
    )
    for direction, relation in [("true", "ge"), ("false", "le")]:
        move(
            ["got", direction, "sumDirection", BOUNDS, BOUNDS, BOUNDS, BOUNDS],
            [relation, 7, 4, "checkWrap", 5, 6, 4],
        )
    r(["got", "false", "checkWrap"], ["got", "false", "bounded"])
    r(["got", "true", "checkWrap"], ["testBounds"])
    move(["got", BOUNDS, "nextInduction", BOUNDS, BOUNDS], ["testBounds", 4, 5, 2])

    # ipairs stops at the first missing key. The read uses the very same
    # table and equality continuations as an explicit indexing expression.
    look(["rangeKind", "comma"], ["valueName"], [take])
    look(["rangeKind", "in"], ["iterator", "iterationValue"], [take])
    look(["valueName", NAMES], ["loopIn", 2], [take])
    transfer = reorder(m, *register("target", DATA), promote)
    # For three or more targets keep the suffix as a private list of
    # names, in declaration order. The first target is the control
    # variable, independent of any assignment to the remaining locals.
    destinations = [*NAMES, *PTR]
    look(["loopIn", "comma"], ["nextLoopName"], [take])
    look(["nextLoopName", NAMES], ["manyNames", 2], [take])
    look(["manyNames", "comma"], ["nextLoopName"], [take])
    r(["manyNames", "in", NAMES], ["new", 3, "nil", "nil", "got", "chainNames"], [take])
    transfer(["got", PTR, "chainNames", NAMES, NAMES], ["new", 4, 2, "nil", "got", "chainNames", 5])
    look(["got", PTR, "chainNames", NAMES, FOR], ["iterator", 2, 4, 5])
    look(["loopIn", "in"], ["iterator"], [take])
    modes = ["ipairs", "pairs"]
    r(["iterator", NAMES], ["readBinding", 2, "loopFunction"], [take])
    # A previously captured iterator also works with an explicit
    # state and control, or as the three results of a factory.
    look(["got", "SequenceStep", "loopFunction"], ["sequenceStep"])
    r(["sequenceStep", "comma"], ["expr", "stepTable"], [take])
    r(["post", "comma", PTR, "stepTable"], ["expr", "stepFrom", 3], [take])
    r(
        ["post", BODY, INTEGERS[:-1], "stepFrom", PTR],
        ["fetchIndex", (3, rename(INTEGERS[:-1], INTEGERS[1:])), 5],
        [take],
    )
    look(
        ["received", COUNT[3], INTEGERS[0], PTR, "SequenceStep", "iterValue"],
        ["iteratorSource", 4, "ipairs"],
    )
    r(
        ["received", COUNT[4], FALSY, VAL, PTR, ["next", "SequenceStep"], "iterValue"],
        ["received", COUNT[3], 4, 5, 6, "iterValue"],
    )
    look(
        ["received", COUNT[4], VAL, VAL, PTR, "next", "iterValue"],
        ["post", 3, "nextClose", 4, 5],
    )
    look(["received", COUNT[3], VAL, PTR, "next", "iterValue"], ["returnedNext", 3, 4])
    r(["returnedNext", BODY, VAL, PTR], ["fetchNext", 3, 4], [take])
    look(["got", modes, "loopFunction"], ["openIterator", 2])
    look(["got", "next", "loopFunction"], ["nextSequence"])
    look(["iterator", modes], ["openIterator", 2], [take])
    look(["iterator", "next"], ["nextSequence"], [take])
    # Factories are expressions, including a builtin, a function
    # stored under a different name, or a parenthesized expression.
    r(["iterator", TOKENS], ["expr", "iterValue"])
    r(["got", [*BUILTINS, *PTR], "loopFunction"], ["got", 2, "iterValue"])
    # Generic iterator factories can supply state, a control value
    # and a fourth, to-be-closed, result. Keep the cleanup frame below
    # the loop so normal termination, break, return and errors share it.

    for n, c in enumerate(RESULTS[2:], 2):
        frame = [*[VAL] * (n - 1), PTR, "iterValue"]
        look(["received", c, *frame], ["iteratorTuple", c, *range(3, n + 3), "iterValue"])
        r(["iteratorTuple", BODY, c, *frame], ["expandIterator", c, *range(4, n + 4)], [take])
        transfer(
            ["expandIterator", c, *[VAL] * (n - 1), PTR, destinations, NAMES, FOR],
            [
                "startIterator",
                n if n >= 3 else "nil",
                n + 1,
                n + 2,
                n + 3,
                n + 4,
                n + 5,
                "iterState",
                n + 1,
                n - 1 if n >= 4 else "nil",
            ],
        )
    frame = [VAL, VAL, PTR, destinations, NAMES, FOR, "iterState", VAL, VAL]
    r(["startIterator", *frame[:-1], FALSY], ["invokeIterator", *range(2, 10)])
    r(
        ["startIterator", *frame],
        ["call", COUNT[1], "?", "debug.getmetatable", "iterMeta", *range(2, 11), (10, save_value)],
        after=get_value,
    )
    r(["got", PTR, "iterMeta"], ["indexed", SPELL["__close"], 2, "iterCloser"])
    r(["got", "nil", ["iterMeta", "iterCloser"], *frame], ["raise", "missingClose"])
    r(["got", VAL, "iterCloser", *frame], ["invokeIterator", *range(4, 12), "toClose", 12])
    r(
        ["invokeIterator", *frame[:-1]],
        ["call", COUNT[2], 2, 3, 4, "yieldFn", 4, 5, 6, 7, "iterState", 9],
    )
    for stage in ["unwind", "raise"]:
        r([stage, VAL, "iterState", VAL], [stage, 2])
    for n, c in enumerate(RESULTS):
        r(["exitList", c, *[VAL] * n, "iterState", VAL], ["exitList", c, *range(3, n + 3)])
    r(
        [
            "raise",
            VAL,
            "stepIndex",
            VAL,
            PTR,
            destinations,
            NAMES,
            FOR,
            ["gmatchLoop", "pairs", "ipairs"],
        ],
        ["raise", 2],
    )
    r(
        ["continueIterator", VAL, PTR, destinations, NAMES, FOR, "iterState", VAL],
        ["invokeIterator", 2, "?", 3, 4, 5, 6, "iterState", 8, (8, save_value)],
        after=get_value,
    )
    # A bare Lua iterator still gets exactly two arguments, initially
    # nil. Gmatch and codes have internal cursors and no Lua parameters.
    r(["post", BODY, PTR, "iterValue"], ["read", 3, "iteratorKind", 3], [take])
    r(
        ["iteratorKind", ["closure", "wrappedThread"], ENV, DATA, PTR],
        ["expandIterator", RESULTS[3], "nil", "nil", 5],
    )
    r(["iteratorKind", DATA, DATA, DATA, PTR], ["call", COUNT[0], 5, "yieldFn", 5])
    # Explicit state, control and close expressions share the factory
    # result path. Preserve the order and nil slots in the tuple.
    r(["post", "comma", PTR, "iterValue"], ["expr", "loopState", 3], [take])
    # Only the last expression expands. A spilled tuple needs at most
    # four reads, including the iterator itself and the closing object.
    stages = ["loopState", "loopControl"]
    r(
        ["spread", [*SIGNED, *PTR], PTR, ["iterValue", *stages]],
        ["restRead", COUNT[4], COUNT[0], 3, 4],
    )
    for mcount, count in enumerate(RESULTS[2:], 2):
        fields = [VAL] * mcount
        if mcount > 3:
            r(
                ["received", count, *fields, stages],
                ["received", COUNT[3], *range(mcount, mcount + 4)],
            )
            continue
        look(["received", count, *fields, stages], ["iteratorTail", count, *range(3, mcount + 4)])
        for k, stage in enumerate(stages, 1):
            keep = min(4 - k, mcount)
            r(
                ["iteratorTail", BODY, count, *fields, stage, *[VAL] * (k - 1), PTR],
                [
                    "expandIterator",
                    COUNT[k + keep],
                    *range(4 + mcount - keep, 4 + mcount),
                    *range(5 + mcount, 5 + mcount + k),
                ],
                [take],
            )
        r(["iteratorTail", TOKENS, count, *fields, stages], ["post", 2, mcount + 3, mcount + 4])
    for n, stage in enumerate(["loopState", "loopControl", "loopClose"], 2):
        frame = [*[VAL] * (n - 2), PTR]
        r(
            ["post", BODY, VAL, stage, *frame],
            ["expandIterator", RESULTS[n], 3, *range(5, n + 4)],
            [take],
        )
        if n < 4:
            r(
                ["post", "comma", VAL, stage, *frame],
                ["expr", ("loopControl" if n == 2 else "loopClose"), 3, *range(5, n + 4)],
                [take],
            )
        r(["raise", VAL, stage, *frame, destinations, NAMES, FOR], ["raise", 2])
    r(["raise", VAL, "yieldItem", INTEGERS, PTR, destinations, NAMES, FOR], ["raise", 2])
    r(["raise", VAL, "yieldPair", PTR, destinations, NAMES, FOR], ["raise", 2])
    # A long return is a private sparse snapshot. Consume only the
    # declared targets, independent of the number of excess results.
    r(["spread", [*SIGNED, *PTR], PTR, "yieldFn"], ["indexed", INTEGERS[1], 3, "iteratorHead", 3])
    r(["got", "nil", "iteratorHead", PTR, PTR], ["got", "nil", "yieldItem", INTEGERS[0], 5])
    transfer(
        ["got", VAL, "iteratorHead", PTR, PTR, NAMES, NAMES, FOR],
        ["indexed", INTEGERS[2], 4, "iteratorSecond", 2, "yieldFn", 5, 6, 7, 8],
    )
    r(["got", VAL, "iteratorSecond", VAL], ["received", COUNT[2], 2, 4])
    transfer(
        ["got", VAL, "iteratorHead", PTR, PTR, PTR, NAMES, FOR],
        [
            "multiItem",
            2,
            7,
            6,
            "listTargets",
            4,
            INTEGERS[2],
            "stepIndex",
            2,
            5,
            6,
            7,
            8,
            "gmatchLoop",
        ],
    )
    transfer(
        ["loopTarget", NAMES, ENV, "nil", ENV, "listTargets", PTR, INTEGERS[:-1]],
        [
            "indexed",
            8,
            7,
            "iteratorField",
            2,
            3,
            5,
            "listTargets",
            7,
            (8, rename(INTEGERS[:-1], INTEGERS[1:])),
        ],
    )
    r(["got", VAL, "iteratorField"], ["bindTarget", 2])
    r(["loadTarget", "nil", ENV, "listTargets", PTR, INTEGERS], ["stmt", "block", 3])
    r(["got", VAL, "yieldFn"], ["received", COUNT[1], 2, "yieldFn"])
    r(["received", COUNT[0], "yieldFn", PTR], ["got", "nil", "yieldItem", INTEGERS[0], 4])
    for n in range(1, len(RESULTS)):
        r(
            ["received", RESULTS[n], *[VAL] * (n - 1), "nil", "yieldFn", PTR],
            ["got", "nil", "yieldItem", INTEGERS[0], n + 4],
        )
        transfer(
            ["received", RESULTS[n], *([VAL] * n), "yieldFn", PTR, PTR, NAMES, FOR],
            [
                "multiItem",
                n + 2,
                n + 6,
                n + 5,
                *range(n + 1, 2, -1),
                "multiEnd",
                "stepIndex",
                n + 2,
                n + 4,
                n + 5,
                n + 6,
                n + 7,
                "gmatchLoop",
            ],
        )
        r(
            ["received", RESULTS[n], *([VAL] * n), "yieldFn", PTR, NAMES, NAMES, FOR],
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
    r(["post", "comma", PTR, "iteratorSource", "pairs"], ["expr", "nextControl", 3], [take])
    r(["post", BODY, VAL, "nextControl", PTR], ["fetchNext", 3, 5], [take])
    r(["post", "comma", VAL, "nextControl", PTR], ["expr", "nextClose", 3, 5], [take])
    r(["post", BODY, FALSY, "nextClose", VAL, PTR], ["fetchNext", 5, 6], [take])
    r(
        ["post", BODY, VAL, "nextClose", VAL, PTR],
        ["call", COUNT[1], 3, "debug.getmetatable", "nextMeta", 3, 5, 6],
        [take],
    )
    r(["got", PTR, "nextMeta"], ["indexed", SPELL["__close"], 2, "nextCloser"])
    r(
        ["got", "nil", ["nextMeta", "nextCloser"], VAL, VAL, PTR, destinations, NAMES, FOR],
        ["raise", "missingClose"],
    )
    transfer(
        ["got", VAL, "nextCloser", VAL, VAL, PTR, destinations, NAMES, FOR],
        ["fetchNext", 5, 6, 7, 8, 9, "iterState", "nil", "toClose", 4],
    )
    r(["post", BODY, PTR, "iteratorSource", "pairs"], ["fetchNext", "nil", 3], [take])
    r(["iteratorSource", BODY, PTR, "pairs"], ["call", COUNT[1], 3, "pairs", "iterValue"])
    r(
        ["fetchIndex", INTEGERS, PTR],
        ["metaRead", 2, (2, save_limit), 3, "yieldItem", "?", 3],
        after=get_limit,
    )
    r(["fetchNext", VAL, PTR], ["call", COUNT[2], 2, 3, "next", "yieldPair", 3])
    r(
        ["received", COUNT[1], "nil", "yieldPair", PTR],
        ["got", "nil", "yieldItem", INTEGERS[0], 5],
    )
    # Stage values in source order. The end marker pads missing
    # values with nil. Discard excess values after the last target.
    # For both paths slot 4 is the control key, and the final data
    # slot before the iterator marker holds the value.
    for prefix, kind in [
        (["received", COUNT[2], VAL, VAL, "yieldPair"], "pairs"),
        (["got", [v for v in VAL if v != "nil"], "yieldItem", INTEGERS], "ipairs"),
    ]:
        j = len(prefix) + 1
        transfer(
            [*prefix, PTR, PTR, NAMES, FOR],
            [
                "multiItem",
                4,
                j + 2,
                j + 1,
                j - 3,
                "multiEnd",
                "stepIndex",
                4,
                j,
                j + 1,
                j + 2,
                j + 3,
                kind,
            ],
        )
    r(["multiItem"], ["multiOuter", "?"], after=getenv)
    r(
        ["multiOuter", ENV, VAL, NAMES, PTR],
        ["binding", 2, (2, save_outer), 3, 4, "loadTarget", 5, "?"],
        after=get_outer,
    )
    r(["loadTarget", PTR], ["read", 2, "loopTarget"])
    r(
        ["loopTarget", NAMES, ENV, "nil", ENV, "multiEnd"],
        ["bindTarget", "nil", 2, 3, 5, "multiEnd"],
    )
    transfer(["loopTarget", NAMES, ENV, "nil", ENV, VAL], ["bindTarget", 6, 2, 3, 5])
    r(
        ["bindTarget", VAL, NAMES, ENV, ENV],
        ["binding", "?", 2, 3, "loadTarget", 4, 5],
        after=getenv,
    )
    r(["loadTarget", "nil", ENV, VAL], ["loadTarget", "nil", 3])
    r(["loadTarget", "nil", ENV, "multiEnd"], ["stmt", "block", 3])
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
                destinations,
                NAMES,
                f,
                "gmatchLoop",
                "iterState",
            ],
            ["resetLoop", "?", 4, "continueIterator", 6, 7, 8, 9, f, "iterState"],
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
                destinations,
                NAMES,
                f,
                "gmatchLoop",
            ],
            ["resetLoop", "?", 4, "call", COUNT[0], 7, "yieldFn", 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
        for mode, pattern in [
            ("bounded", ["false", "bounded", BOUNDS, BOUNDS, BOUNDS, NAMES]),
            ("yieldItem", ["nil", "yieldItem", INTEGERS, PTR, destinations, NAMES]),
        ]:
            r(["got", *pattern, f], ["stmt"], after=[remove, finish[i]])
        r(
            [
                "statement",
                NEXT[i],
                "block",
                ENV,
                "advance",
                BOUNDS,
                BOUNDS,
                BOUNDS,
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
                destinations,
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
                destinations,
                NAMES,
                f,
                "pairs",
            ],
            ["resetLoop", "?", 4, "fetchNext", 6, 7, 8, 9, f],
            after=[remove, resume[i], *getenv],
        )
    r(["resetLoop", ENV, ENV], [(3, env)])
    from lex import REPEAT, UNTIL
    from runtime import OP

    r(["returnTo", [*NEXT, *UNTIL, "endDo"], VAL, "block", ENV], ["unwind", 3])
    for name, tail in [
        ("retry", [REPEAT]),
        ("again", [WHILE]),
        ("advance", [BOUNDS, BOUNDS, BOUNDS, NAMES, FOR]),
        ("stepIndex", [VAL, PTR, destinations, NAMES, FOR, modes]),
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
                ("advance", [BOUNDS, BOUNDS, BOUNDS, NAMES]),
                ("stepIndex", [VAL, PTR, destinations, NAMES]),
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
