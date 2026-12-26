"""Cooperative Lua threads. Each suspension parks an actual glyph cursor
and environment. The first implementation can suspend between statements."""

from lex import PC
from machine import bank
from runtime import COUNT, DATA, ENV, PTR, THREAD_SLOTS, VAL


def threads(m, register, env, getenv, callers, getcaller, push, pop, target, get_target):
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
    r(["call", COUNT[1], PTR, "coroutine.resume"], ["read", 3, "awaken", 3])
    r(["awaken", ["busy", "dead"], DATA, DATA, PTR], ["got", "false"])
    for kind, cont in (("thread", "startThread"), ("asleep", "continueThread")):
        r(
            ["awaken", kind, THREAD_SLOTS, ENV, PTR],
            ["replace", "?", "busy", "nil", "nil", cont, 3, 4, (5, target), (5, active)],
            after=get_target,
        )
    r(["awaken", DATA, DATA, DATA, PTR], ["raise", "nil"])
    r(
        ["startThread", THREAD_SLOTS, PTR],
        ["call", COUNT[0], "?", "coFinish", 2, (3, target)],
        after=get_target,
    )
    r(["got", VAL, "coFinish", THREAD_SLOTS], ["finishThread", "?", 2], after=current)
    r(
        ["finishThread", PTR, VAL],
        ["replace", 2, "dead", "nil", "nil", "received", COUNT[2], 3, "true"],
    )
    r(["call", COUNT[0], "coroutine.yield"], ["suspend", "?", "nil"], after=current)
    r(["call", COUNT[1], VAL, "coroutine.yield"], ["suspend", "?", 3], after=current)
    r(["suspend", main, VAL], [active[main], "raise", "nil"])
    for slot, mark in zip(THREAD_SLOTS, bank("parked", len(THREAD_SLOTS))):
        m.hide(mark)
        park = m.projection([(["H", PC], [(1, m.a.change({PC: mark}))])])
        restore = m.projection([(["H", mark], [(1, m.a.change({mark: PC}))])])
        r(
            ["suspend", PTR, VAL, "ignore", "got", "coFinish", slot],
            ["saveThread", 2, "?", 3, slot],
            after=[park, pop, *getenv],
        )
        r(
            ["saveThread", PTR, ENV, VAL, slot],
            ["replace", 2, "asleep", slot, 3, "coCaller", "?", 4],
            after=getcaller,
        )
        r(
            ["continueThread", slot, ENV],
            ["resumeThread", "?", 3, slot],
            after=[push, restore, *getenv],
        )
    r(["coCaller", ENV, VAL], [(2, env), "received", COUNT[2], 3, "true"])
    r(
        ["resumeThread", ENV, ENV, THREAD_SLOTS],
        [(2, callers), (3, env), "stmt", "got", "coFinish", 4],
    )
