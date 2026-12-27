"""Lua gsub on the pattern VM. A substitution retains the two immutable
lists, the first uncopied byte, the search offset and the last match end.
Empty matches must advance without dropping the skipped subject byte.
"""

from lex import BUILTINS, BYTES, SIGNED, SINGLE
from lex import INTEGERS as U
from machine import rename, reorder
from runtime import COUNT, DATA, ENV, FALSY, PTR, STRING, VAL
from strings import EMPTY
from strings import STRINGLIKE as S


def substitute(m, bus, fetch, promote, text, read_text, flags):
    r = m.rule
    move = reorder(m, bus, fetch, promote)
    zero, one = U[:2]
    neg = SIGNED[: -len(U)]
    inc = rename(U[:-1], U[1:])
    dec = rename(U[1:], U[:-1])
    replacement = [*S, *SIGNED, *BUILTINS]
    gsub = "string.gsub"
    # Compile a computed pattern just once for all matches.
    r(["call", COUNT[3], replacement, S, S, gsub], ["call", COUNT[4], U[-1], 3, 4, 5, gsub])
    r(["call", COUNT[4], [zero, *neg], replacement, S, S, gsub], ["received", COUNT[2], zero, 6])
    move(["call", COUNT[4], U[1:], replacement, S, S, gsub], ["rxStart", gsub, one, 5, 6, 3, 4])
    state = [PTR, ENV, flags, S, U, U, SIGNED, U, U, replacement, S]
    r(
        ["rxList", PTR, "rxCut", ENV, flags, gsub, one, S],
        ["subLoop", 2, 4, 5, 8, one, one, neg[-1], zero],
    )
    # Seed with an empty result after the replacement value.
    r(["subLoop", *state[:-1]], ["subSearch", *range(2, 12), EMPTY, "false"])
    r(["subSearch", *state[:8], zero], ["subEnd", *range(2, 10), zero])
    move(
        ["subSearch", *state],
        ["rxSkip", 2, 3, 7, zero, 4, "string.find", 5, "subMatch", *range(2, 13)],
    )
    # For a capture-free match that consumed the first uncopied byte
    # and no others, the matcher's cursor already has that byte. Avoid
    # two complete string.sub traversals. Fall back for empty matches,
    # nonadjacent runs and spans longer than one byte.
    move(
        [
            "rxDone",
            U,
            "nil",
            "nil",
            "rxRoot",
            PTR,
            ENV,
            U[:-1],
            flags,
            "string.find",
            S,
            "subMatch",
            *state,
        ],
        ["compare", 2, (8, inc), "subSingle", 2, (8, inc), 6, *range(13, 24)],
    )
    move(
        ["sameValue", "subSingle", U, U, PTR, *state],
        ["compare", 3, 10, "subAdjacent", 3, 4, 5, *range(6, 17)],
    )
    for tag in ("subSingle", "subAdjacent"):
        r(["different", tag, U, U, PTR], ["received", COUNT[2], 3, 4, "subMatch"])
    r(["sameValue", "subAdjacent", U, U, PTR], ["read", "?", "subChar", 3, (5, bus)], after=fetch)
    move(
        ["subChar", SINGLE, SINGLE, ENV, U, *state],
        ["subReplace", 15, COUNT[0], 2, 16, "subNext", 5, *range(6, 16)],
    )
    r(["got", "nil", "subMatch"], ["subEnd"])
    # Count matches separately from actual replacements. A table miss
    # or a nil/false function result keeps the old string object, even
    # after traversing the entire subject. A successful replacement
    # counts as a change even when its bytes are identical.
    changed = ["true", "false"]
    move(["subEnd", *state, "false"], ["received", COUNT[2], 9, 5])
    move(["subEnd", *state, "true"], ["call", COUNT[2], 6, 5, "string.sub", "subSuffix", 9, 12])
    move(["got", S, "subSuffix", U, S], ["new", "pair", 2, 5, "subReturn", 4])
    move(["subReturn", PTR, U], ["received", COUNT[2], 3, 2])

    failures = ["subInvalid", *(f"rxIndex{n}" for n in range(10))]
    percent = BYTES[ord("%")]
    to_char = rename(BYTES, SINGLE)
    r(["subEmit"], ["subByte", "?"], after=read_text)
    r(["subByte", percent], ["subEscape", "?"], after=read_text)
    r(["subEscape", percent], ["subLiteral", SINGLE[ord("%")]])
    r(["subByte", BYTES], ["subLiteral", (2, to_char)])
    r(["subLiteral", SINGLE, S], ["new", "pair", 2, 3, "subJoin"])
    r(["subJoin", PTR], ["subEmit", 2])
    r(["subReplace", PTR], ["read", 2, "subKind", 2])
    r(["subKind", "closure", DATA, DATA], ["subCall"])
    r(["subKind", "table", DATA, DATA], ["subTable"])
    r(
        ["subKind", ["pair", "string", "delimited", "repetition", "identityString"], DATA, DATA],
        ["subTemplate"],
    )
    r(["subReplace", [*STRING, *SIGNED]], ["subTemplate", 2])
    r(["subReplace", BUILTINS], ["subCall", 2])
    r(["subTemplate", S + SIGNED], ["print", 2, text["close"], "subEmit", EMPTY])
    # Captures arrive in the same right-to-left order as return values.
    for n in range(len(COUNT) - 2):
        caps = [VAL] * n
        c = COUNT[n]
        s = 6 + n
        move(
            ["received", COUNT[n + 2], *caps, U, U, "subMatch", *state],
            [
                "compare",
                3 + n,
                s + 6,
                "subCheck",
                3 + n,
                4 + n,
                c,
                *range(3, 3 + n),
                *range(s, s + 11),
            ],
        )
        r(["sameValue", "subCheck", U, U, c, *caps], ["subAdvance"])
        # Copy the unmatched prefix before evaluating the replacement.
        move(
            ["different", "subCheck", U, U[1:], c, *caps, *state],
            [
                "call",
                COUNT[3],
                (4, dec),
                s + 4,
                s + 3,
                "string.sub",
                "subPrefix",
                s + 10,
                3,
                4,
                c,
                *range(6, s),
                *range(s, s + 10),
            ],
        )
        r(
            ["got", S, "subPrefix", S, U, U, c, *caps],
            ["new", "pair", 2, 4, "subWhole", 5, 6, c, *range(8, 8 + n)],
        )
        s = 6 + n
        move(
            ["subWhole", PTR, U, U, c, *caps, *state[:-1]],
            [
                "call",
                COUNT[3],
                3,
                4,
                s + 3,
                "string.sub",
                "subValue",
                s + 9,
                2,
                3,
                c,
                *range(6, s),
                *range(s, s + 10),
            ],
        )
        move(
            ["got", S, "subValue", replacement, PTR, U, c, *caps],
            ["subReplace", 4, c, *range(8, 8 + n), 2, 5, "subNext", 6],
        )
        # %0 is always the whole match. With no explicit capture, %1,
        # table lookup and a replacement function all use that same value.
        for index in range(max(n, 1) + 1):
            arg = 5 + n if not index else (5 + n - index if n else 5)
            move(
                ["subEscape", BYTES[ord(str(index))], S, c, *caps, S],
                ["new", "pair", arg, 3, "subJoin", c, *range(5, 6 + n)],
            )
        r(["subByte", "close", S, c, *caps, S, S], ["new", "pair", 3, 6 + n, "subJoined"])
        args = list(range(4, 4 + n)) or [4]
        move(
            ["subCall", [*PTR, *BUILTINS], c, *caps, S],
            ["call", COUNT[len(args)], *args, 2, "subResult", 4 + n],
        )
        move(["subTable", PTR, c, *caps, S], ["metaRead", args[-1], 2, "subResult", 4 + n])
        r(
            ["subError", list(failures), S, c, *caps, S, S, "subNext", U, *state[:-1], changed],
            ["raise", 2],
        )
    for n in range(10):
        r(["subEscape", BYTES[48 + n]], ["drainHaystack", "subError", f"rxIndex{n}"])
    r(["subEscape", "close"], ["subError", "subInvalid"])
    r(["subEscape", BYTES], ["drainHaystack", "subError", "subInvalid"])
    r(
        [
            "rxBad",
            list(failures),
            "rxRoot",
            ENV,
            ENV,
            U,
            flags,
            "string.find",
            S,
            "subMatch",
            *state,
            changed,
        ],
        ["raise", 2],
    )
    r(["subAdvance", *state[:5], U[:-1]], ["subSearch", 2, 3, 4, 5, 6, (7, inc)])
    # Replacement functions execute below a native boundary. Discard
    # precisely this substitution's pending state on an error or close.
    saved = ["subResult", S, S, "subNext", U, *state[:-1], changed]
    r(["raise", VAL, *saved], ["raise", 2])
    r(["drainThread", VAL, ["true", "false"], *saved], ["drainThread", 2, 3])
    r(["got", FALSY, "subResult", S, S], ["new", "pair", 4, 5, "subKept"])
    r(["got", PTR, "subResult", S, S], ["read", 2, "subCheckValue", 2, 5])
    r(
        ["subCheckValue", "table", DATA, DATA, PTR, S, "subNext", U, *state[:-1], changed],
        ["raise", "subTableError"],
    )
    r(["subCheckValue", DATA, DATA, DATA, PTR, S], ["new", "pair", 5, 6, "subJoined"])
    r(["got", [*STRING, *SIGNED], "subResult", S, S], ["new", "pair", 2, 5, "subJoined"])
    # The anchor restricts the search to one attempt. Reaching the
    # replacement limit copies the tail without another pattern search.
    for flag, target in zip(flags, ["subEnd", "subSearch"]):
        for commit in ("subJoined", "subKept"):
            move(
                [
                    commit,
                    PTR,
                    "subNext",
                    U[:-1],
                    PTR,
                    ENV,
                    flag,
                    S,
                    U,
                    U,
                    SIGNED,
                    U[:-1],
                    U[1:],
                    replacement,
                    changed,
                ],
                [
                    target,
                    5,
                    6,
                    flag,
                    8,
                    (4, inc),
                    (4, inc),
                    4,
                    (12, inc),
                    (13, dec),
                    14,
                    2,
                    "true" if commit == "subJoined" else 15,
                ],
            )


def iterator(m, bus, fetch, promote, flags):
    """Keep immutable pattern and subject lists behind a mutable cursor.
    An alias of the returned function shares its next position."""
    r = m.rule
    move = reorder(m, bus, fetch, promote)
    zero, one = U[:2]
    inc = rename(U[:-1], U[1:])
    fn = "string.gmatch"
    tags = ["iterFirst", "iterNext"]
    r(["call", COUNT[2], S, S, fn], ["rxStart", fn, one, 3, 4])
    r(["call", COUNT[3], SIGNED, S, S, fn], ["rxStart", fn, 3, 4, 5])
    # Unlike find and gsub, the iterator treats an initial ^ literally.
    r(["rxFirst", BYTES[94], fn], ["rxScan", "rxOnce", SINGLE[94], "rxFree", fn])
    move(["rxList", PTR, "rxCut", ENV, flags, fn, U, S], ["new", 2, 4, 8, "newIterator", 7])
    r(["newIterator", PTR, U], ["new", "iterFirst", 2, 3, "got"])
    r(["classOf", tags, PTR, U], ["got", "kind.function"])
    move(["invoke", tags, PTR, U, PTR, "got"], ["read", 3, "iterState", 2, 3, 4, 5])
    r(["iterState", PTR, ENV, S, tags, PTR, U, PTR], ["iterSearch", 2, 3, 4, 5, 6, 7, 8])
    state = [PTR, ENV, S, tags, PTR, U, PTR]
    move(
        ["iterSearch", *state],
        ["rxSkip", 2, 3, 7, zero, "rxFree", "string.find", 4, "iterHit", *range(2, 9)],
    )
    r(["got", "nil", "iterHit", *state], ["received", COUNT[0]])
    for n in range(len(COUNT) - 2):
        caps = [VAL] * n
        c = COUNT[n]
        s = 6 + n
        # A previous success already consumed the empty match at its end.
        move(
            ["received", COUNT[n + 2], *caps, U[:-1], U, "iterHit", *state],
            [
                "compare",
                (n + 3, inc),
                s + 5,
                "iterCheck",
                s + 3,
                n + 3,
                n + 4,
                c,
                *range(3, n + 3),
                *range(s, s + 7),
            ],
        )
        r(
            ["sameValue", "iterCheck", "iterNext", U, U, c, *caps, PTR, ENV, S, tags, PTR, U[:-1]],
            ["iterSearch", 7 + n, 8 + n, 9 + n, "iterFirst", 11 + n, (12 + n, inc)],
        )
        # Commit the cursor before handing control to user code.
        rest = ["received", c, *range(7, 7 + n)] if n else ["call", COUNT[3], 4, 5, 9, "string.sub"]
        for outcome in ("sameValue", "different"):
            move(
                [outcome, "iterCheck", tags, U[:-1], U, c, *caps, *state],
                ["replace", 13 + n, "iterNext", 11 + n, (4, inc), *rest],
            )
