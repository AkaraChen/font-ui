"""Cooperative Lua threads. Each suspension parks an actual glyph cursor
and environment. Suspension saves the pending expression and block stack."""

from lex import INTEGERS, PC, SIGNED
from machine import bank
from runtime import DATA, DEPTH, ENV, PTR, RESULTS, THREAD_SLOTS, VAL


def threads(
    m, register, env, getenv, callers, getcaller, push, pop, target, get_target, args, getarg, clear
):
    r = m.rule
    main = "mainThread"
    thread = [main, *PTR]
    active, current = register("active", thread)
    ids, allocate = register("threadNumber", THREAD_SLOTS)
    m.start.insert(1, active[main])
    m.start.extend(ids.values())
    r(
        ["call", RESULTS[1], PTR, "coroutine.create"],
        ["new", "thread", "?", 3, "got"],
        after=allocate,
    )
    # A wrapper holds a regular resumable thread. The function call
    # path has already parked its arguments, in the same order used
    # for lexical parameters. Restore the vector for resume, preserve
    # nil results and propagate the failure value across the boundary.
    r(
        ["call", RESULTS[1], PTR, "coroutine.wrap"],
        ["call", RESULTS[1], 3, "coroutine.create", "wrapThread"],
    )
    r(["got", PTR, "wrapThread"], ["new", "wrappedThread", 2, "nil", "got"])
    r(["classOf", "wrappedThread", PTR, "nil"], ["got", "kind.function"])
    r(["asText", "wrappedThread", PTR, "nil", PTR], ["objectText", "kind.function", 5])
    r(
        ["invoke", "wrappedThread", PTR, "nil", PTR, "got"],
        ["wrapArgs", "?", RESULTS[0], 3],
        after=getarg,
    )
    for i, c in enumerate(RESULTS[:-1]):
        tail = [VAL] * i
        n = RESULTS[i + 1]
        r(
            ["wrapArgs", "?", c, *tail, PTR],
            ["call", n, *range(4, i + 5), "coroutine.resume", "wrapped"],
        )
        r(["wrapArgs", VAL, c, *tail, PTR], ["wrapArgs", "?", n, 2, *range(4, i + 5)], after=getarg)
        r(["received", n, *tail, "true", "wrapped"], ["received", c, *range(3, i + 3)])
    r(["received", RESULTS[2], VAL, "false", "wrapped"], ["raise", 3])
    r(["got", "false", "wrapped"], ["raise", "nil"])
    r(
        ["raise", VAL, "coFinish", THREAD_SLOTS],
        ["finishThread", "?", RESULTS[2], 2, "false"],
        after=current,
    )
    r(["call", RESULTS[0], "coroutine.running"], ["whichThread", "?"], after=current)
    r(["whichThread", main], [active[main], "received", RESULTS[2], "true", main])
    r(["whichThread", PTR], [(2, active), "received", RESULTS[2], "false", 2])
    r(["call", RESULTS[1], main, "type"], ["got", "kind.thread"])
    # Only the innermost thread's continuations forbid yielding.
    # A nested resume in a comparator can yield back to that comparator.
    barriers = [
        "sortDecision",
        "sortReverse",
        "sortLength",
        "sortRight",
        "sortLeft",
        "sortPlace",
        "sortWalk",
        "handling",
        "fmtString",
        "unpackFrom",
        "unpacking",
        "moveValueForward",
        "moveValueBackward",
        "moveWrittenForward",
        "removeCount",
        "removed",
        "copyLeft",
        "removeStep",
        "appendPart",
        "concatSize",
        "moveWrittenBackward",
        "moveEqual",
        "insertSize",
        "copiedRight",
    ]

    def boundary(test, fail):
        return m.projection(
            [(["H", test, barriers], [(1, m.a.change({test: fail}))])], visible=["coFinish"]
        )

    r(
        ["call", RESULTS[0], "coroutine.isyieldable"],
        ["queryYield"],
        after=[boundary("queryYield", "blockedYield")],
    )
    r(["queryYield"], ["yielding", "?"], after=current)
    r(["blockedYield"], ["got", "false"])
    can_yield = boundary("tryYield", "rejectYield")
    r(["yielding", main], [active[main], "got", "false"])
    r(["yielding", PTR], [(2, active), "got", "true"])
    r(["call", RESULTS[1], main, "coroutine.isyieldable"], ["got", "false"])
    r(["call", RESULTS[1], PTR, "coroutine.isyieldable"], ["read", 3, "yieldable"])
    r(["call", RESULTS[1], main, "coroutine.status"], ["got", "kind.running"])
    r(["call", RESULTS[1], PTR, "coroutine.status"], ["read", 3, "coStatus"])
    kinds = {"thread": "suspended", "asleep": "suspended", "dead": "dead", "busy": "running"}
    r(
        ["yieldable", "busy", DATA, DATA],
        ["queryYield"],
        after=[boundary("queryYield", "blockedYield")],
    )
    for kind, status in kinds.items():
        r(["classOf", kind, DATA, DATA], ["got", "kind.thread"])
        r(["coStatus", kind, DATA, DATA], ["got", "kind." + status])
        r(["yieldable", kind, DATA, DATA], ["got", "true"])
    for state in ("coStatus", "yieldable"):
        r([state, DATA, DATA, DATA], ["raise", "nil"])
    invalid = [v for v in VAL if v not in thread]
    r(
        [
            "call",
            RESULTS[1],
            invalid,
            ["coroutine.status", "coroutine.resume", "coroutine.isyieldable"],
        ],
        ["raise", "nil"],
    )
    r(["call", RESULTS[1], main, "coroutine.resume"], ["got", "false"])
    # Results are stored in reverse order. The shared argument register
    # returns the first value, so prepend each successive value to recover
    # the original stack order. Separate markers keep nil slots intact.
    slots, read_slot = register("startingSlot", THREAD_SLOTS)
    counts, read_count = register("transferCount", RESULTS)
    for i, c in enumerate(RESULTS[:-1]):
        tail = [VAL] * i
        n = RESULTS[i + 1]
        r(
            ["call", n, *tail, PTR, "coroutine.resume"],
            ["read", "?", "awaken", c, *range(3, 3 + i), 3 + i, (3 + i, target)],
            after=get_target,
        )
        for tag, cont in (("thread", "startThread"), ("asleep", "continueThread")):
            r(
                ["awaken", tag, THREAD_SLOTS, PTR, c, *tail, PTR],
                [
                    "replace",
                    "?",
                    "busy",
                    3,
                    "nil",
                    cont,
                    3,
                    4,
                    c,
                    *range(6, 6 + i),
                    (6 + i, target),
                    (6 + i, active),
                ],
                after=get_target,
            )
        r(["awaken", "busy", DATA, DATA, c, *tail, PTR], ["got", "false"])
        r(
            ["awaken", "dead", DATA, DATA, c, *tail, PTR],
            ["received", RESULTS[2], "deadThreadError", "false"],
        )
        r(["awaken", DATA, DATA, DATA, c, *tail, PTR], ["raise", "nil"])
        r(
            ["startThread", THREAD_SLOTS, PTR, c, *tail],
            [(2, slots), (3, target), "call", c, *range(5, 5 + i), "?", "coFinish", "?"],
            after=[*get_target, *read_slot],
        )
        # Keep the completion token underneath the suspended call.
        r(
            ["continueThread", THREAD_SLOTS, PTR, c, *tail],
            [
                "read",
                "?",
                "savedFrame",
                2,
                (3, target),
                counts[c],
                *((j, args) for j in range(5, 5 + i)),
            ],
            after=get_target,
        )
        r(
            ["call", c, *tail, "coroutine.yield"],
            ["tryYield", c, *range(3, i + 3)],
            after=[can_yield],
        )
        r(["rejectYield", c, *tail], ["raise", "yieldBoundary"])
        r(
            ["tryYield", c, *tail],
            ["suspend", "?", counts[c], *((j, args) for j in range(3, 3 + i))],
            after=current,
        )
        r(
            ["received", c, *tail, "coFinish", THREAD_SLOTS],
            ["finishThread", "?", n, *range(3, 3 + i), "true"],
            after=current,
        )
        r(
            ["received", c, *tail, "ret", "got", "coFinish", THREAD_SLOTS],
            ["exitList", c, *range(3, 3 + i), "got", "coFinish", i + 6],
        )
        r(["returnAcross", c, *tail, "endTransfer"], ["received", n, *range(3, 3 + i), "true"])
        r(["resumeAcross", c, *tail, "endTransfer"], ["received", c, *range(3, 3 + i)])
        for k in range(i):
            r(
                ["takeAcross", RESULTS[i - k], *([VAL] * k), "endTransfer"],
                ["takeAcross", RESULTS[i - k - 1], "?", *range(3, 3 + k), "endTransfer"],
                after=getarg,
            )
    r(
        ["got", VAL, "coFinish", THREAD_SLOTS],
        ["finishThread", "?", RESULTS[2], 2, "true"],
        after=current,
    )
    # A long return is already a snapshot, including nil holes. Finish the
    # thread before handing it to the caller. Only resume prepends status.
    snapshot = ["spread", [*SIGNED, *PTR], PTR, "coFinish", THREAD_SLOTS]
    r([*snapshot, "wrapped"], ["finishThread", "?", 2, 3], after=current)
    r(snapshot, ["finishThread", "?", 2, 3, "resumeList"], after=current)
    r(
        ["finishThread", PTR, [*SIGNED, *PTR], PTR, "resumeList"],
        ["replace", 2, "dead", "nil", "nil", "prepend", 3, 4, "spread", RESULTS[1], "true"],
    )
    r(
        ["finishThread", PTR, [*SIGNED, *PTR], PTR],
        ["replace", 2, "dead", "nil", "nil", "spread", 3, 4],
    )
    r(["finishThread", PTR], ["replace", 2, "dead", "nil", "nil", "received"])
    r(["suspend", main], [active[main], "raise", "nil"])
    r(["suspend", PTR], [(2, active), "read", 2, "pauseThread"])
    # A yield from a nested function parks every return cursor up to
    # the thread boundary. The last field of each saved record identifies
    # a frame (integer) or an ordinary continuation field (nil).
    depth = len(DEPTH) - 1
    codes = INTEGERS[: depth * len(THREAD_SLOTS)]
    first = dict(zip(THREAD_SLOTS, codes[::depth]))
    r(["pauseThread", "busy", THREAD_SLOTS, "nil"], ["freeze", "nil", (3, first)])
    # Save the visible stack as a linked list, stopping at this call's
    # completion marker. Hidden registers stay in their own projections.
    for slot, mark in zip(THREAD_SLOTS, bank("parked", len(THREAD_SLOTS))):
        m.hide(mark)
        park = m.projection([(["H", PC], [(1, m.a.change({PC: mark}))])])
        restore = m.projection([(["H", mark], [(1, m.a.change({mark: PC}))])])
        r(
            ["freeze", ENV, codes, "got", "coFinish", slot],
            ["new", "?", 2, "nil", "parkFrame", slot],
            after=[clear, park, pop, *getenv],
        )
        r(
            ["savedFrame", ENV, ENV, "nil", slot],
            ["restoreFrame", "?", 2, 3, slot],
            after=[push, restore, *getenv],
        )
    bus, fetch = register("target", DATA)
    # Restore uses one shared substitution. The surrounding
    # projection identifies the unique slot and nesting depth.
    returns = bank("parkedReturn", len(codes))
    unpark = m.a.change({v: PC for i, v in enumerate(returns) if (i + 1) % depth})
    slots_by_depth = bank("returnSlot", len(THREAD_SLOTS))
    select_slot = [m.a.change({PC: g}) for g in slots_by_depth]
    select_depth = [
        m.a.change(dict(zip(slots_by_depth, returns[j::depth]))) for j in range(depth - 1)
    ]
    for i, mark in enumerate(returns):
        slot, level = divmod(i, depth)
        if level == depth - 1:
            continue
        m.hide(mark)
        park = m.projection([(["H", PC], [(1, select_slot[slot]), (1, select_depth[level])])])
        restore = m.projection([(["H", mark], [(1, unpark)])])
        r(
            ["freeze", ENV, codes[i], "got"],
            ["parkNested", "?", 2, 3],
            after=[clear, park, pop, *getenv],
        )
        r(["savedCell", ENV, ENV, codes[i]], ["thawed", "?", 2, 3], after=[push, restore, *getenv])
    r(
        ["parkNested", ENV, ENV, codes],
        ["new", "?", 2, (3, bus), 4, "upFrame", (4, dict(zip(codes, INTEGERS[1:])))],
        after=fetch,
    )
    r(["upFrame", PTR, codes], ["outerFrame", "?", 2, 3], after=getcaller)
    r(["outerFrame", ENV, PTR, codes], [(2, env), "freeze", 3, 4])
    r(["thawed", ENV, ENV, ENV], [(2, callers), "thaw", 3, (4, env), "got"])
    r(["freeze", ENV, codes, DATA], ["new", 2, "?", "nil", "moreFreeze", 3, (4, bus)], after=fetch)
    r(["moreFreeze", PTR, codes], ["freeze", 2, 3])
    r(["parkFrame", PTR, THREAD_SLOTS], ["slept", "?", 2, 3], after=current)
    r(
        ["slept", PTR, PTR, THREAD_SLOTS],
        ["replace", 2, "asleep", "?", 3, (4, {g: "bus." + g for g in THREAD_SLOTS}), "coCaller"],
        after=get_target,
    )
    r(["coCaller"], ["callerThread", "?"], after=getcaller)
    r(["callerThread", ENV], [(2, env), "cross", "?", "returnAcross"], after=read_count)
    r(
        ["restoreFrame", ENV, ENV, ENV, THREAD_SLOTS],
        [(2, callers), (3, env), "thaw", 4, "got", "coFinish", 5],
    )
    r(["thaw", PTR], ["read", 2, "savedCell"])
    r(["savedCell", ENV, DATA, "nil"], ["thaw", 2, 3])
    r(["thaw", "nil"], ["cross", "?", "resumeAcross"], after=read_count)
    for c in RESULTS[:-1]:
        for mode in ["resumeAcross", "returnAcross"]:
            r(["cross", c, mode], ["takeAcross", c, "endTransfer", mode, c])
            i = RESULTS.index(c)
            r(
                ["takeAcross", RESULTS[0], *([VAL] * i), "endTransfer", mode, c],
                [mode, c, *range(3, 3 + i), "endTransfer"],
            )
