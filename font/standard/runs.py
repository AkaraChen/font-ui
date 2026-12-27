"""Lossless runs for consecutive identical entries and separated strings.

Only coalesce a dense prefix written at consecutive positive indices.
Any overwrite or hole keeps the ordinary newest-first table lookup.
The logical values retain their types, and joining reads a snapshot.
"""

from lex import INTEGERS as U
from machine import rename
from runtime import COUNT, DATA, ENV, PTR, STRING, VAL


def runs(m, register, promote):
    r = m.rule
    one = U[1]
    pred = rename(U[1:], U[:-1])
    pos, read_pos = register("position", U)
    ptr, get = register("target", PTR)
    text = [*STRING, *PTR]
    val, fetch = register("subject", VAL)
    # A run is the oldest entry in the chain, so a miss can stop here.
    r(
        ["entry", STRING, U, "uniform", U[1:]],
        ["le", "?", "?2", "inRun", 2, (3, pos), (5, pos)],
        after=[*read_pos, promote("?2"), *read_pos],
    )
    r(["got", "true", "inRun", STRING], ["got", 4])
    r(["got", "false", "inRun", STRING], ["got", "nil"])
    r(["entry", STRING, U, "uniform", DATA], ["got", "nil"])

    previous, get_previous = register("previous", ENV)
    r(["extend", one, U[0], STRING, one, PTR], ["startRun", "?", 4, 6], after=get_previous)
    r(["startRun", "nil", STRING, PTR], ["new", 3, one, "uniform", "record", 4, one])
    r(["startRun", PTR, STRING, PTR], [(2, previous), "addEntry", one, 3, one, 4])
    r(
        ["extend", U[2:], U[1:], STRING, U[2:], PTR],
        ["runHead", "?", 2, 4, 5, 6],
        after=get_previous,
    )
    r(["runHead", PTR, U, STRING, U, PTR], ["read", 2, "tryRun", 2, 3, 4, 5, 6])
    # When reading the old head, retain the pointer for reuse or for
    # linking a divergent entry. No value equality metamethod is invoked.
    # grow already checked that the key equals the new length. Keep
    # that length on the stack, so only copies of the head pointer
    # cross the bus before the table record is replaced.
    for s in STRING:
        r(
            ["tryRun", s, U, "uniform", PTR, U, s, U, PTR],
            ["replace", "?", 2, (5, ptr), (5, ptr), 6, "uniform", "runLength", "?2", 8, 9],
            after=[*get, promote("?2"), *get],
        )
    r(["runLength", PTR, U, PTR], ["replace", "?", "table", 2, 3, (4, ptr)], after=get)
    r(["tryRun", DATA, DATA, DATA, PTR, U, STRING, U, PTR], [(5, previous), "addEntry", 6, 7, 8, 9])
    # Full dense joins can keep a single unit. A slice or nonuniform
    # sequence still uses normal numeric indexing.
    r(["concatSize", "table", PTR, U[1:], one, STRING, PTR], ["read", 3, "joinHead", 4, 6, 7])
    r(
        ["joinHead", STRING, U, "uniform", U, STRING, PTR],
        ["new", "pair", "?", 2, "delimiterUnit", 5, (6, val)],
        after=fetch,
    )
    r(
        ["joinHead", DATA, DATA, DATA, U, STRING, PTR],
        ["tableLength", 5, "?", "concatSize", one, 6, 7, (7, ptr)],
        after=get,
    )
    # Store a separated repetition as a count and a (word, separator)
    # pair. Flatten only when a consumer actually requests its bytes.
    r(
        ["call", COUNT[3], text, U[2:], text, "string.rep"],
        ["new", "pair", 3, "?", "delimiterUnit", 4, (5, val)],
        after=fetch,
    )
    r(["delimiterUnit", PTR, U], ["new", "delimited", "?", 2, (3, pos), "got"], after=read_pos)
    r(["classOf", "delimited", U, PTR], ["got", "kind.string"])
    r(["sizeOf", "delimited", U, PTR, PTR], ["countBytes", 5])
    r(["printed", "delimited", U[1:], PTR, PTR], ["printGroups", (3, pred), 4])
    r(["printGroups", U[0], PTR], ["read", 3, "printFirst"])
    r(["printFirst", "pair", text, text], ["print", 4])
    r(["printGroups", U[1:], PTR], ["print", "?", "printGroups", (2, pred), 3, (3, ptr)], after=get)
    # Adding a final separator completes the last unit. This is safe
    # only if the actual suffix compares equal, including its length.
    r(["concat", STRING, PTR], ["read", "?", "suffixType", 2, 3, (3, ptr)], after=get)
    r(
        ["suffixType", "delimited", U, PTR, STRING, PTR],
        ["read", "?", "joinSuffix", 3, 4, (4, ptr), 5, 6],
        after=get,
    )
    r(["suffixType", DATA, DATA, DATA, STRING, PTR], ["new", "pair", 5, 6, "got"])
    r(
        ["joinSuffix", "pair", text, text, U, PTR, STRING, PTR],
        ["compare", 3, "?", "matchesSuffix", 5, 6, 7, (7, val), 8],
        after=fetch,
    )
    r(["sameValue", "matchesSuffix", U, PTR, STRING, PTR], ["new", "repetition", 3, 4, "got"])
    r(["different", "matchesSuffix", U, PTR, STRING, PTR], ["new", "pair", 5, 6, "got"])
    # x^n == y^n iff x == y for n positive. With unequal counts the
    # smaller repeating period may differ, so use the bytewise fallback.
    r(
        ["classify", "repetition", U[1:], text, PTR, PTR],
        ["read", "?", "otherRepeat", 3, 4, 5, 6, (6, ptr)],
        after=get,
    )
    r(
        ["otherRepeat", "repetition", U[1:], text, U, text, PTR, PTR],
        ["compare", 3, "?", "sameCount", 4, (5, pos), 6, 7, 8],
        after=read_pos,
    )
    r(["sameValue", "sameCount", text, text, PTR, PTR], ["compare", 3, 4])
    r(["different", "sameCount", text, text, PTR, PTR], ["strings", 5, 6])
    r(["otherRepeat", DATA, DATA, DATA, U, text, PTR, PTR], ["other", 7, 8])
