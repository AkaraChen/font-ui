"""Cooperative Lua threads. Each suspension parks an actual glyph cursor
and environment. Suspension saves the pending expression and block stack."""

from lex import PC
from machine import bank
from runtime import COUNT, DATA, ENV, PTR, THREAD_SLOTS, VAL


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
    r(["call", COUNT[1], PTR, "coroutine.create"], ["new", "thread", "?", 3, "got"], after=allocate)
    r(["call", COUNT[0], "coroutine.running"], ["whichThread", "?"], after=current)
    r(["whichThread", main], [active[main], "received", COUNT[2], "true", main])
    r(["whichThread", PTR], [(2, active), "received", COUNT[2], "false", 2])
    r(["call", COUNT[1], main, "type"], ["got", "kind.thread"])
    r(["call", COUNT[0], "coroutine.isyieldable"], ["yielding", "?"], after=current)
    r(["yielding", main], [active[main], "got", "false"])
    r(["yielding", PTR], [(2, active), "got", "true"])
    r(["call", COUNT[1], main, "coroutine.isyieldable"], ["got", "false"])
    r(["call", COUNT[1], PTR, "coroutine.isyieldable"], ["read", 3, "yieldable"])
    r(["call", COUNT[1], main, "coroutine.status"], ["got", "kind.running"])
    r(["call", COUNT[1], PTR, "coroutine.status"], ["read", 3, "coStatus"])
    kinds = {"thread": "suspended", "asleep": "suspended", "dead": "dead", "busy": "running"}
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
            COUNT[1],
            invalid,
            ["coroutine.status", "coroutine.resume", "coroutine.isyieldable"],
        ],
        ["raise", "nil"],
    )
    r(["call", COUNT[1], main, "coroutine.resume"], ["got", "false"])
    # Results are stored in reverse order. The shared argument register
    # returns the first value, so prepend each successive value to recover
    # the original stack order. Separate markers keep nil slots intact.
    slots, read_slot = register("startingSlot", THREAD_SLOTS)
    counts, read_count = register("transferCount", COUNT)
    for i, c in enumerate(COUNT[:-1]):
        tail = [VAL] * i
        n = COUNT[i + 1]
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
                    "nil",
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
            ["received", COUNT[2], "kind.dead", "false"],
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
                ["takeAcross", COUNT[i - k], *([VAL] * k), "endTransfer"],
                ["takeAcross", COUNT[i - k - 1], "?", *range(3, 3 + k), "endTransfer"],
                after=getarg,
            )
    r(
        ["got", VAL, "coFinish", THREAD_SLOTS],
        ["finishThread", "?", COUNT[2], 2, "true"],
        after=current,
    )
    r(["finishThread", PTR], ["replace", 2, "dead", "nil", "nil", "received"])
    r(["suspend", main], [active[main], "raise", "nil"])
    r(["suspend", PTR], [(2, active), "freeze", "nil"])
    # Save the visible stack as a linked list, stopping at this call's
    # completion marker. Hidden registers stay in their own projections.
    for slot, mark in zip(THREAD_SLOTS, bank("parked", len(THREAD_SLOTS))):
        m.hide(mark)
        park = m.projection([(["H", PC], [(1, m.a.change({PC: mark}))])])
        restore = m.projection([(["H", mark], [(1, m.a.change({mark: PC}))])])
        r(
            ["freeze", ENV, "got", "coFinish", slot],
            ["new", "?", 2, "nil", "parkFrame", slot],
            after=[clear, park, pop, *getenv],
        )
        r(
            ["savedFrame", ENV, ENV, "nil", slot],
            ["restoreFrame", "?", 2, 3, slot],
            after=[push, restore, *getenv],
        )
    r(["freeze", ENV, DATA], ["new", 2, 3, "nil", "freeze"])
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
    for c in COUNT[:-1]:
        for mode in ["resumeAcross", "returnAcross"]:
            r(["cross", c, mode], ["takeAcross", c, "endTransfer", mode, c])
            i = COUNT.index(c)
            r(
                ["takeAcross", COUNT[0], *([VAL] * i), "endTransfer", mode, c],
                [mode, c, *range(3, 3 + i), "endTransfer"],
            )
