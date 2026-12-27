"""Cooperative Lua threads. Each suspension parks an actual glyph cursor
and environment. Suspension saves the pending expression and block stack."""

from lex import BUILTINS, INTEGERS, PC, SIGNED
from machine import bank
from runtime import DATA, DEPTH, ENV, PTR, RESULTS, THREAD_SLOTS, VAL


def threads(
    m,
    register,
    env,
    getenv,
    callers,
    getcaller,
    push,
    pop,
    target,
    get_target,
    args,
    getarg,
    clear,
    remove,
):
    r = m.rule
    main = "mainThread"
    thread = [main, *PTR]
    active, current = register("active", thread)
    ids, allocate = register("threadNumber", THREAD_SLOTS)
    m.start.insert(1, active[main])
    m.start.extend(ids.values())
    functions = [*PTR, *BUILTINS]
    function_bus, fetch_function = register("target", functions)
    r(["call", RESULTS[1], PTR, "coroutine.create"], ["read", 3, "canStart", 3])
    r(
        ["canStart", ["closure", "wrappedThread", "iterFirst", "iterNext"], DATA, DATA, PTR],
        ["makeThread", 5],
    )
    r(["canStart", DATA, DATA, DATA, PTR], ["raise", "handlerExpected"])
    r(["call", RESULTS[1], BUILTINS, "coroutine.create"], ["makeThread", 3])
    r(["call", RESULTS[1], VAL, "coroutine.create"], ["raise", "handlerExpected"])
    # A new thread owns no cursor. Reserve one on its first resume,
    # keep it while suspended and return it only on termination.
    r(["makeThread", functions], ["new", "thread", "nil", 2, "got"])
    r(["awaken", "thread", "nil", functions], ["reserveThread", "?", 4], after=allocate)
    r(["reserveThread", THREAD_SLOTS], ["awaken", "thread", 2])
    # A wrapper holds a regular resumable thread. The function call
    # path has already parked its arguments, in the same order used
    # for lexical parameters. Restore the vector for resume, preserve
    # nil results and propagate the failure value across the boundary.
    r(
        ["call", RESULTS[1], VAL, "coroutine.wrap"],
        ["call", RESULTS[1], 3, "coroutine.create", "wrapThread"],
    )
    r(["raise", VAL, "wrapThread"], ["raise", 2])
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
        ["finishThread", "?", RESULTS[2], 2, "false", (4, ids)],
        after=current,
    )
    r(["call", RESULTS[0], "coroutine.running"], ["whichThread", "?"], after=current)
    r(["whichThread", main], [active[main], "received", RESULTS[2], "true", main])
    r(["whichThread", PTR], [(2, active), "received", RESULTS[2], "false", 2])
    r(["call", RESULTS[1], main, "type"], ["got", "kind.thread"])
    # Only the innermost thread's continuations forbid yielding.
    # A nested resume in a comparator can yield back to that comparator.
    barriers = [
        "drainThread",
        "subResult",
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
    r(["call", RESULTS[1], main, "coroutine.status"], ["activeMain", "?"], after=current)
    r(["activeMain", main], [active[main], "got", "kind.running"])
    r(["activeMain", PTR], [(2, active), "got", "kind.normal"])
    r(["call", RESULTS[1], PTR, "coroutine.status"], ["read", 3, "coStatus", 3])
    r(["coStatus", "busy", DATA, DATA, PTR], ["coActive", "?", 5], after=current)
    r(["coActive", thread, PTR], [(2, active), "compare", 2, 3, "activeStatus"])
    r(["sameValue", "activeStatus"], ["got", "kind.running"])
    r(["different", "activeStatus"], ["got", "kind.normal"])
    kinds = {"thread": "suspended", "asleep": "suspended", "dead": "dead", "busy": "running"}
    # A failed resume preserves the error object until the first close.
    # A saved stack requires a separate unwind. Never discard such a stack.
    r(["call", RESULTS[1], PTR, "coroutine.close"], ["read", 3, "closeStatus", 3])
    for c in RESULTS[1:]:
        r(
            ["call", c, *([VAL] * (RESULTS.index(c) - 1)), main, "coroutine.close"],
            ["closingMain", "?"],
            after=current,
        )
    r(["closingMain", main], [active[main], "raise", "closeMain"])
    r(["closingMain", PTR], [(2, active), "raise", "closeNormal"])
    r(["call", RESULTS[1], VAL, "coroutine.close"], ["raise", "nil"])
    r(["call", RESULTS[0], "coroutine.close"], ["closingSelf", "?"], after=current)
    r(["closingSelf", main], [active[main], "raise", "closeMain"])
    r(["closingSelf", PTR], [(2, active), "drainThread", "nil", "true"])

    r(["closeStatus", "busy", DATA, DATA, PTR], ["closingActive", "?", 5], after=current)
    r(["closingActive", thread, PTR], [(2, active), "compare", 2, 3, "closeWhich"])
    r(["sameValue", "closeWhich"], ["drainThread", "nil", "true"])
    r(["different", "closeWhich"], ["raise", "closeNormal"])
    r(
        ["closeStatus", "dead", "false", VAL, PTR],
        ["replace", "?", "dead", "nil", "nil", "received", RESULTS[2], 4, "false", (5, target)],
        after=get_target,
    )
    r(
        ["closeStatus", ["thread", "dead"], DATA, DATA, PTR],
        ["replace", 5, "dead", "nil", "nil", "got", "true"],
    )
    r(["closeStatus", "asleep"], ["parentClose", "?"], after=current)
    r(["parentClose", thread], [(2, active), "closeSleeping"])
    r(
        ["closeSleeping", THREAD_SLOTS, PTR, PTR],
        ["replace", "?", "busy", 2, "true", "beginClose", 2, 3, (4, target), (4, active)],
        after=get_target,
    )
    r(["closeStatus", [d for d in DATA if d not in kinds], DATA, DATA, PTR], ["raise", "nil"])
    r(
        ["yieldable", "busy", DATA, DATA],
        ["queryYield"],
        after=[boundary("queryYield", "blockedYield")],
    )
    for kind, status in kinds.items():
        r(["classOf", kind, DATA, DATA], ["got", "kind.thread"])
        if kind != "busy":
            r(["coStatus", kind, DATA, DATA, PTR], ["got", "kind." + status])
        r(["yieldable", kind, DATA, DATA], ["got", "true"])
    r(["coStatus", DATA, DATA, DATA, PTR], ["raise", "nil"])
    r(["yieldable", DATA, DATA, DATA], ["raise", "nil"])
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

    # Results are stored in reverse order. The shared argument register
    # returns the first value, so prepend each successive value to recover
    # the original stack order. Separate markers keep nil slots intact.
    slots, read_slot = register("startingSlot", THREAD_SLOTS)
    counts, read_count = register("transferCount", [*RESULTS, "closeSaved"])
    # The current marker can be on either side of the stack after a
    # status query. Move it before this frame before pushing the child.
    r(["awaken", ["thread", "asleep"]], ["parentThread", "?", 2], after=current)
    r(["parentThread", thread], [(2, active), "readyToRun"])
    for i, c in enumerate(RESULTS[:-1]):
        tail = [VAL] * i
        n = RESULTS[i + 1]
        r(
            ["reserveThread", "?", functions, c, *tail, PTR],
            ["received", RESULTS[2], "stackOverflow", "false"],
        )
        r(
            ["call", n, *tail, PTR, "coroutine.resume"],
            ["read", "?", "awaken", c, *range(3, 3 + i), 3 + i, (3 + i, target)],
            after=get_target,
        )
        for tag, cont in (("thread", "startThread"), ("asleep", "continueThread")):
            r(
                [
                    "readyToRun",
                    tag,
                    THREAD_SLOTS,
                    functions if tag == "thread" else PTR,
                    c,
                    *tail,
                    PTR,
                ],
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
        for key in (
            ["awaken", "busy", DATA, DATA, c, *tail, PTR],
            ["call", n, *tail, main, "coroutine.resume"],
        ):
            r(key, ["received", RESULTS[2], "busyThreadError", "false"])
        r(
            ["awaken", "dead", DATA, DATA, c, *tail, PTR],
            ["received", RESULTS[2], "deadThreadError", "false"],
        )
        r(["awaken", DATA, DATA, DATA, c, *tail, PTR], ["raise", "nil"])
        r(
            ["startThread", THREAD_SLOTS, functions, c, *tail],
            [(2, slots), (3, function_bus), "call", c, *range(5, 5 + i), "?", "coFinish", "?"],
            after=[*fetch_function, *read_slot],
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
            ["finishThread", "?", n, *range(3, 3 + i), "true", (i + 4, ids)],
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
        ["finishThread", "?", RESULTS[2], 2, "true", (4, ids)],
        after=current,
    )
    # A long return is already a snapshot, including nil holes. Finish the
    # thread before handing it to the caller. Only resume prepends status.
    snapshot = ["spread", [*SIGNED, *PTR], PTR, "coFinish", THREAD_SLOTS]
    r([*snapshot, "wrapped"], ["finishThread", "?", 2, 3, (5, ids)], after=current)
    r(snapshot, ["finishThread", "?", 2, 3, "resumeList", (5, ids)], after=current)
    r(
        ["finishThread", PTR, [*SIGNED, *PTR], PTR, "resumeList"],
        ["replace", 2, "dead", "nil", "nil", "prepend", 3, 4, "spread", RESULTS[1], "true"],
    )
    r(
        ["finishThread", PTR, [*SIGNED, *PTR], PTR],
        ["replace", 2, "dead", "nil", "nil", "spread", 3, 4],
    )
    r(
        ["finishThread", PTR, RESULTS[2], VAL, "false"],
        ["replace", 2, "dead", "false", 4, "received", RESULTS[2], 4, "false"],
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
    # A native entry (including pcall) has no Lua source cursor of its
    # own. Nested Lua calls have already restored the resumer's context.
    r(
        ["freeze", ENV, codes, "coFinish", THREAD_SLOTS],
        ["new", "nil", 2, "true", "parkFrame", 5, "nativeCaller"],
    )
    r(["savedFrame", "nil", ENV, "true", THREAD_SLOTS], ["thaw", 3, "coFinish", 5])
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
    r(["coCaller", "nativeCaller"], ["cross", "?", "returnAcross"], after=read_count)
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

    # Restore a suspended stack through the same continuation reader used
    # by resume. The transfer kind then selects an unwind, never a Lua
    # statement. Locals in the unwound frames remain alive for __close.
    r(
        ["beginClose", THREAD_SLOTS, PTR],
        ["read", "?", "savedFrame", 2, (3, target), counts["closeSaved"]],
        after=get_target,
    )
    r(["cross", "closeSaved", "resumeAcross"], ["drainThread", "nil", "true"])
    status = ["false", "true"]
    r(
        ["drainThread", VAL, status, "toClose", VAL],
        ["callClose", "?", 2, "drainThread", 2, 3, (5, bus)],
        after=fetch,
    )
    r(["raise", VAL, "afterClose", "drainThread", VAL, status], ["drainThread", 2, "false"])
    r(
        ["drainThread", VAL, status, "got"],
        ["drainedFrame", "?", 2, 3],
        after=[remove, pop, *getenv],
    )
    r(["drainedFrame", ENV, VAL, status], ["drainedCaller", "?", 3, 4], after=getcaller)
    r(["drainedCaller", ENV, VAL, status], [(2, env), "drainThread", 3, 4])
    r(
        ["drainThread", VAL, status, "coFinish", THREAD_SLOTS],
        ["drained", "?", 2, 3, (5, ids)],
        after=current,
    )
    r(["drainThread", VAL, status, "afterClose", "drainThread", VAL, status], ["drainThread", 2, 3])
    r(
        ["drained", PTR, VAL, "true", "wrapped"],
        ["replace", 2, "dead", "nil", "nil", "received", RESULTS[0]],
    )
    r(["drained", PTR, VAL, "true"], ["replace", 2, "dead", "nil", "nil", "got", "true"])
    r(
        ["drained", PTR, VAL, "false"],
        ["replace", 2, "dead", "nil", "nil", "received", RESULTS[2], 3, "false"],
    )
    r(["drainThread", VAL, status, DATA], ["drainThread", 2, 3])
