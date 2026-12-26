"""Shared Lua tables. Keep an append-only chain of entries and rebind
the table header at its original address. All aliases observe the new head.
"""

from lex import INTEGERS as INT
from lex import METHODS, TOKENS
from machine import rename, reorder
from runtime import DATA, ENV, FIELDS, KEY_STRINGS, NAMES, OP, PTR, STRING, VAL


def assignment_continuations(m, argc, look, register, promote):
    """Resume before the generic statement fetch or exception unwind."""
    r = m.rule
    keys = [*VAL, *NAMES, *FIELDS]
    move = reorder(m, *register("target", DATA), promote)
    # A later _ENV destination conflicts with earlier free names. Save
    # its table while reading the LHS, before a call on the RHS can
    # replace it. Local cells and explicit field targets stay independent.
    for n in range(2, len(argc)):
        r(
            ["got", VAL, "saveLast", argc[n]],
            ["expr", "assignValues", argc[n], "environmentTarget", 2],
        )
        look(["got", VAL, "saveMore", argc[n]], ["targetName", argc[n], "environmentTarget", 2])
    for n in range(1, len(argc)):
        pending = [argc[n], *([VAL] * n)]
        prior = ["remainingSaved", 3, argc[n - 1], *range(6, n + 5)]
        prefix = ["resumeSaved", "remainingSaved", VAL, *pending]
        move([*prefix, "variableTarget", NAMES], ["set", 5, n + 6, *prior])
        move([*prefix, "fieldTarget", keys, PTR], ["metaWrite", 5, n + 6, n + 7, "stmt", *prior])
        move(
            [*prefix, "environmentTarget", VAL],
            ["set", 5, "_ENV", "remainingSaved", n + 6, argc[n - 1], *range(6, n + 5)],
        )
        for fields in (
            ["variableTarget", NAMES],
            ["fieldTarget", keys, PTR],
            ["environmentTarget", VAL],
        ):
            r(
                ["raise", VAL, "remainingAssignments", *pending, *fields],
                ["raise", 2, "remainingAssignments", argc[n - 1], *range(6, n + 5)],
            )
    r(["stmt", "remainingSaved", VAL, argc[0]], ["stmt"])
    r(["stmt", "remainingSaved"], ["resumeSaved", 2])
    r(["raise", VAL, "remainingSaved", VAL], ["raise", 2, "remainingAssignments"])
    for state, missing in [("beginEnvironment", []), ("resolveAlias", ["nil"])]:
        k = len(missing)
        move(
            [state, *missing, "set", VAL, NAMES, "remainingSaved", VAL],
            ["useEnvironment", 6 + k, "set", 3 + k, 4 + k, "remainingSaved", 6 + k],
        )
    r(["stmt", "remainingAssignments", argc[0]], ["stmt"])
    r(["stmt", "remainingAssignments"], ["assignNext"])
    r(["raise", VAL, "remainingAssignments", argc[0]], ["raise", 2])


def tables(m, look, take, register, get_target, target, promote, argc):
    r = m.rule
    terminators = [t for t in TOKENS if t not in (*OP, "lp", "dot", "ls", "colon", *METHODS)]
    kinds = ["table", "Column", "Row"]
    keys = [*VAL, *NAMES, *FIELDS, "metaSlot"]
    successor = rename(INT[:-1], INT[1:])
    position, get_position = register("position", INT)
    next_position = {v: position[w] for v, w in successor.items()}

    # Invalid keys fail at the write, after the value expression has
    # run. A read with the same key can still return nil.
    for k, err in [("nil", "nilIndexError"), ("notANumber", "nanIndexError")]:
        r(["post", terminators, VAL, "field", k, ENV, "table", INT], ["raise", err])
        r(["writeIndex", VAL, k, PTR, "stmt"], ["raise", err])
        r(["call", argc[3], VAL, k, PTR, "rawset"], ["raise", err])

    # Constructor stack carries head, kind and running array index.
    look(["fields", ENV], ["fieldStart", 2])
    r(["fieldStart", "rb", ENV, kinds], ["node", 3, 4], [take])
    for kind in kinds:
        r(["node", ENV, kind, INT], ["new", kind, 2, 4 if kind == "table" else "nil", "got"])
    look(["fieldStart", FIELDS[:-1]], ["fieldEq", 2], [take])
    look(["fieldStart", NAMES], ["maybeKey", 2], [take])
    r(["maybeKey", "eq", NAMES], ["expr", "field", 3], [take])
    r(["maybeKey", TOKENS, NAMES], ["load", 3, "field", "child"])
    r(["fieldStart", "ls"], ["expr", "explicitKey"], [take])
    look(["post", "rs", VAL, "explicitKey"], ["fieldEq", 3], [take])
    r(["fieldEq", "eq", keys], ["expr", "field", 3], [take])
    r(["fieldStart", TOKENS], ["atom", 2, "field", "child"])
    r(
        ["post", terminators, VAL, "field", "child", ENV, "table", INT[:-1]],
        ["new", 3, "?", 6, "fieldsDone", "table", (8, successor), (8, next_position)],
        after=get_position,
    )
    r(["post", terminators, VAL, "field", keys, ENV], ["new", 3, 5, 6, "fieldsDone"])
    look(["fieldsDone", PTR], ["fieldEnd", 2])
    r(["fieldEnd", ["comma", "semi"], PTR], ["fields", 3], [take])
    r(["fieldEnd", "rb", PTR], ["fields", 3])

    # Finish call and index suffixes before reducing unary operators.
    r(["assign", ["ls", "dot"], NAMES], ["load", 3, "lvalue"])
    r(["post", ["ls", "dot"], PTR, ["nestedTarget", "ignore"]], ["post", 2, 3, "lvalue"])
    # Ordinary accesses can stay on the raw path until a metatable
    # actually exists. Only the font inspects this per-state flag.
    redirect = m.projection(
        [
            (
                ["H", ["indexed", "writeIndex"]],
                [(1, m.a.change({"indexed": "metaRead", "writeIndex": "metaWrite"}))],
            )
        ]
    )
    hooks = m.projection([(["H", "withMeta"], [(0, redirect)])])
    look(["post", "dot", PTR], ["named", 3], [take])
    r(["named", NAMES, PTR], ["indexed", 2, 3], [take], after=[hooks])
    r(["post", "ls", PTR], ["expr", "index", 3], [take])
    r(["post", "rs", VAL, "index", PTR], ["indexed", 3, 5], [take], after=[hooks])
    # Preserve the receiver itself, including false and nil. Dot access
    # on an unindexable value stops before consuming the field name.
    r(["post", "ls", VAL], ["expr", "basicKey", 3], [take])
    r(["post", "rs", VAL, "basicKey", VAL], ["basicIndex", 3, 5], [take])
    r(["post", "dot", VAL], ["call", argc[1], 3, "debug.getmetatable", "basicDot", 3])
    r(["basicName", NAMES, PTR, VAL], ["basicIndex", 2, 4], [take])
    look(["indexed", keys, PTR, "lvalue"], ["destination", 2, 3])
    # Keep a reversed list of variable names or evaluated (key, table)
    # pairs below the RHS. In particular, assigning a new value to i or
    # t later in the list cannot redirect an earlier write to t[i].
    look(["assign", "comma", NAMES], ["targetName", argc[1], "variableTarget", 3], [take])
    look(["targetName", NAMES, argc[1:-1]], ["targetSuffix", 2, 3], [take])
    r(
        ["targetSuffix", ["ls", "dot", "lp", "lb", "colon", *STRING], NAMES, argc[1:-1]],
        ["load", 3, "lvalue", 4],
    )
    for n in range(1, len(argc) - 1):
        r(
            ["targetSuffix", "eq", "_ENV", argc[n]],
            ["load", "_ENV", "saveLast", argc[n + 1]],
            [take],
        )
        if n < len(argc) - 2:
            r(
                ["targetSuffix", "comma", "_ENV", argc[n]],
                ["load", "_ENV", "saveMore", argc[n + 1]],
                [take],
            )
        for state, fields, label in [
            ("targetSuffix", [NAMES], "variableTarget"),
            ("destination", [keys, PTR], "fieldTarget"),
        ]:
            descriptor = [label, *range(3, 3 + len(fields))]
            if n < len(argc) - 2:
                look(
                    [state, "comma", *fields, argc[n]],
                    ["targetName", argc[n + 1], *descriptor],
                    [take],
                )
            else:
                r([state, "comma", *fields, argc[n]], ["unsupported.targets"])
            r(
                [state, "eq", *fields, argc[n]],
                ["expr", "assignValues", argc[n + 1], *descriptor],
                [take],
            )
    look(["destination", "comma", keys, PTR], ["targetName", argc[1], "fieldTarget", 3, 4], [take])
    # results.py adjusts the final call's arity and pads missing results.
    # Commit right-to-left. Each write can invoke a Lua metamethod before
    # its predecessor runs. A thrown error discards only pending writes.
    move = reorder(m, *register("target", DATA), promote)
    for n in range(1, len(argc)):
        prior = ["remainingAssignments", argc[n - 1], *range(4, n + 3)]
        pending = [argc[n], *([VAL] * n)]
        move(
            ["assignNext", *pending, "environmentTarget", VAL],
            ["set", 3, "_ENV", "remainingSaved", n + 4, *prior[1:]],
        )
        move(["assignNext", *pending, "variableTarget", NAMES], ["set", 3, n + 4, *prior])
        move(
            ["assignNext", *pending, "fieldTarget", keys, PTR],
            ["metaWrite", 3, n + 4, n + 5, "stmt", *prior],
        )
    r(
        ["destination", ["lp", "lb", "colon", *STRING], keys, PTR],
        ["indexed", 3, 4, "ignore"],
        after=[hooks],
    )
    r(["destination", "eq", keys, PTR], ["expr", "writeValue", 3, 4], [take])
    r(["destination", ["ls", "dot"], keys, PTR], ["indexed", 3, 4, "nestedTarget"], after=[hooks])
    r(
        ["post", terminators, VAL, "writeValue", keys, PTR],
        ["writeIndex", 3, 5, 6, "stmt"],
        after=[hooks],
    )
    r(["indexed", keys, PTR], ["read", "?", "array", 2, (3, target)], after=get_target)
    r(["atom", "length"], ["expr", "lengthOf"], [take])

    for arity, name in [(2, "rawget"), (3, "rawset"), (2, "rawequal"), (1, "rawlen")]:
        for n in range(arity + 1, len(argc)):
            r(
                ["call", argc[n], *([VAL] * n), name],
                ["call", argc[arity], *range(3 + n - arity, 3 + n), name],
            )
    r(["call", argc[2], VAL, PTR, "rawget"], ["indexed", 3, 4])
    r(["call", argc[3], VAL, VAL, PTR, "rawset"], ["writeIndex", 3, 4, 5, "got", 5])
    r(["call", argc[2], VAL, VAL, "rawequal"], ["equal", 3, 4])
    r(["call", argc[0], "rawlen"], ["raise", "nil"])
    r(["call", argc[1], STRING, "rawlen"], ["countBytes", 3])
    r(["call", argc[1], PTR, "rawlen"], ["read", 3, "sizeOf", 3])
    r(["call", argc[1], VAL, "rawlen"], ["raise", "nil"])
    # rawlen does not consult the __len handler.
    r(["sizeOf", "table", ENV, INT, PTR], ["tableLength", 4, 5])
    r(["tableLength", INT[0], PTR], ["got", INT[0]])
    r(
        ["tableLength", INT[1:], PTR],
        ["indexed", 2, "?", "lastIndex", 2, 3, (3, target)],
        after=get_target,
    )
    r(["sizeOf", ["string", "pair"], VAL, VAL, PTR], ["countBytes", 5])
    r(["array", "table", ENV, INT], ["seekEntry", 3])
    r(["seekEntry", "nil", keys], ["got", "nil"])
    r(["seekEntry", PTR], ["read", 2, "entry"])
    # The next link remains on the stack while general value equality
    # (including a string tree comparison) runs.
    key, get_key = register("lookupKey", keys)
    r(
        ["entry", VAL, keys, ENV, keys],
        ["compare", "?", "?2", "matched", 2, (3, key), 4, 5, (5, key)],
        after=[*get_key, promote("?2"), *get_key],
    )
    for name in NAMES + FIELDS + ["metaSlot"]:
        r(["compare", name, name], ["sameValue"])
    names = list(KEY_STRINGS)
    strings = list(KEY_STRINGS.values())
    for name in strings:
        r(["compare", name, name], ["sameValue"])
    r(["compare", strings, strings], ["different"])
    r(["compare", names, [*STRING, *PTR]], ["compare", (2, KEY_STRINGS), 3])
    r(["compare", [*STRING, *PTR], names], ["compare", 2, (3, KEY_STRINGS)])
    r(["compare", "metaSlot", keys], ["different"])
    r(["compare", keys, "metaSlot"], ["different"])
    r(["sameValue", "matched", VAL, ENV, keys], ["got", 3])
    r(["different", "matched", VAL, ENV, keys], ["seekEntry", 4, 5])

    # A non-nil append at the next consecutive integer extends a sequence.
    # Updating an existing field leaves its length and older entries intact.
    r(["call", argc[2], VAL, PTR, "table.insert"], ["writeIndex", 3, "append", 4, "got", "nil"])
    r(
        ["writeIndex", VAL, [*keys, "append"], PTR],
        ["read", "?", "writeHead", 2, 3, 4, (4, target)],
        after=get_target,
    )
    previous, get_previous = register("previous", ENV)
    r(
        ["writeHead", "table", ENV, INT[:-1], VAL, "append", PTR],
        [(3, previous), "addEntry", (4, successor), (4, next_position), 5, "?", 7],
        after=get_position,
    )
    r(
        ["writeHead", "table", ENV, INT[:-1], VAL, keys, PTR],
        [(3, previous), "grow", (4, successor), "?", 4, 5, 6, (6, key), 7],
        after=get_key,
    )
    for n in INT[1:]:
        r(["grow", n, n], ["extend", 2])
    r(["extend", INT, INT], ["addEntry", 2])
    r(["grow", INT, keys, INT], ["addEntry", 4])
    r(
        ["addEntry", INT, VAL, keys, PTR],
        [(2, position), "new", 3, 4, "?", "record", 5],
        after=get_previous,
    )
    r(
        ["record", PTR, PTR],
        ["replace", "?", "table", 2, "?2", (3, target)],
        after=[*get_target, promote("?2"), *get_position],
    )


def concatenate(m, register, promote):
    """Walk actual numeric keys, including ranges and separator values."""
    from lex import SIGNED
    from runtime import COUNT, STRING

    r = m.rule
    one = INT[1]
    empty = "emptyString"
    text = [*STRING, *PTR, *SIGNED]
    ptr, get_ptr = register("target", PTR)
    value, get_value = register("subject", [*STRING, *PTR])
    index, get_index = register("position", INT)
    step = rename(INT[:-1], INT[1:])
    for n, args, rest in [
        (1, [PTR], [one, empty, 3]),
        (2, [text, PTR], [one, 3, 4]),
        (3, [INT, text, PTR], [3, 4, 5]),
    ]:
        r(
            ["call", COUNT[n], *args, "table.concat"],
            ["read", "?", "concatSize", *rest, (n + 2, ptr)],
            after=get_ptr,
        )
    r(["concatSize", "table", ENV, INT], ["concatRange", 4])
    r(["call", COUNT[4], INT, INT, text, PTR, "table.concat"], ["concatRange", 3, 4, 5, 6])
    r(["concatRange", INT, INT], ["le", 2, (2, index), 3, "canConcat", "?", 3], after=get_index)
    r(["got", "false", "canConcat", INT, INT, text, PTR], ["got", empty])
    r(["got", "true", "canConcat"], ["partAdded", empty])
    r(
        ["partAdded", [*STRING, *PTR], INT, INT, text, PTR],
        ["indexed", "?", "?2", "appendPart", 2, 3, 4, (4, index), 5, 6, (6, ptr)],
        after=[*get_index, promote("?2"), *get_ptr],
    )
    from runtime import DATA

    r(["got", PTR, "appendPart"], ["read", 2, "partType", 2])
    r(
        [
            "partType",
            ["pair", "string", "decimalValue", "repetition", "delimited", "identityString"],
            DATA,
            DATA,
            PTR,
        ],
        ["joinPart", 5],
    )
    r(["partType", DATA, DATA, DATA, PTR], ["badPart"])
    r(["got", [*STRING, *SIGNED], "appendPart"], ["joinPart", 2])
    r(["got", VAL, "appendPart"], ["badPart"])
    r(["badPart", [*STRING, *PTR], INT, INT, text, PTR], ["raise", "nil"])
    r(["joinPart", text, [*STRING, *PTR]], ["new", "pair", 2, 3, "endPart"])
    r(
        ["endPart", PTR, INT, INT],
        ["compare", "?", "?2", "moreConcat", 2, 3, (3, index), 4, (4, index)],
        after=[*get_index, promote("?2"), *get_index],
    )
    r(["sameValue", "moreConcat", PTR, INT, INT, text, PTR], ["got", 3])
    r(
        ["different", "moreConcat", PTR, INT, INT[:-1], [*STRING, *PTR], PTR],
        ["new", "pair", "?", 3, "partAdded", 4, (5, step), 6, (6, value), 7],
        after=get_value,
    )


def shift_sequence(m, register, promote):
    """Use a backwards copy for insert and a forwards copy for remove.
    Entries are read through the shared table reference between writes.
    """
    from lex import SIGNED
    from runtime import COUNT

    r = m.rule
    pos, get_pos = register("position", INT)
    ptr, get_ptr = register("target", PTR)
    next_index = rename(INT[:-1], INT[1:])
    prev_index = rename(INT[1:], INT[:-1])
    zero, one = INT[:2]
    r(
        ["call", COUNT[3], VAL, SIGNED, PTR, "table.insert"],
        ["read", "?", "insertSize", 3, 4, 5, (5, ptr)],
        after=get_ptr,
    )
    r(
        ["insertSize", "table", ENV, INT[:-1], VAL, INT[1:], PTR],
        ["le", (4, next_index), "?", "insertOK", (4, next_index), 5, 6, (6, pos), 7],
        after=get_pos,
    )
    r(["insertSize", "table", ENV, INT, VAL, SIGNED, PTR], ["raise", "nil"])
    r(["got", "false", "insertOK", INT, VAL, INT, PTR], ["raise", "nil"])
    r(["got", "true", "insertOK"], ["moveRight"])
    r(
        ["moveRight", INT, VAL, INT],
        ["compare", "?", "?2", "shiftRight", 2, (2, pos), 3, 4, (4, pos)],
        after=[*get_pos, promote("?2"), *get_pos],
    )
    r(["sameValue", "shiftRight", INT, VAL, INT, PTR], ["writeIndex", 4, 5, 6, "got", "nil"])
    r(
        ["different", "shiftRight", INT[1:], VAL, INT, PTR],
        ["indexed", (3, prev_index), "?", "copiedRight", 3, 4, 5, 6, (6, ptr)],
        after=get_ptr,
    )
    r(
        ["got", VAL, "copiedRight", INT[1:], VAL, INT, PTR],
        ["writeIndex", 2, 4, "?", "moveRight", (4, prev_index), 5, 6, 7, (7, ptr)],
        after=get_ptr,
    )

    r(["call", COUNT[1], PTR, "table.remove"], ["read", 3, "removeEnd", 3])
    r(["removeEnd", "table", ENV, INT, PTR], ["removeAt", 4, 4, 5])
    r(
        ["call", COUNT[2], INT, PTR, "table.remove"],
        ["read", "?", "removeSize", 3, 4, (4, ptr)],
        after=get_ptr,
    )
    r(["removeSize", "table", ENV, INT, INT, PTR], ["removeAt", 4, 5, 6])
    r(["removeAt", zero, zero, PTR], ["indexed", zero, 4, "zeroRemove", 4])
    r(
        ["got", VAL, "zeroRemove", PTR],
        ["writeIndex", "nil", zero, "?", "got", 2, (4, ptr)],
        after=get_ptr,
    )
    r(["removeAt", zero, one, PTR], ["got", "nil"])
    r(
        ["removeAt", INT[1:-1], INT[1:], PTR],
        ["le", (2, next_index), "?", "removeOK", 2, 3, (3, pos), 4],
        after=get_pos,
    )
    r(["removeAt", INT, INT, PTR], ["raise", "nil"])
    r(["got", "false", "removeOK", INT, INT, PTR], ["raise", "nil"])
    r(
        ["got", "true", "removeOK", INT[:-1], INT],
        ["compare", (4, next_index), "?", "removable", 4, 5, (5, pos)],
        after=get_pos,
    )
    r(["sameValue", "removable", INT, INT, PTR], ["got", "nil"])
    r(
        ["different", "removable", INT, INT, PTR],
        ["indexed", "?", "?2", "removed", 3, 4, (4, pos), 5, (5, ptr)],
        after=[*get_pos, promote("?2"), *get_ptr],
    )
    # Store the removed value below the loop's stack.
    arg, get_arg = register("arg", VAL)
    r(["got", VAL, "removed", INT, INT, PTR], ["startLeft", (2, arg), 4, 5, 6])
    r(
        ["startLeft", INT, INT],
        ["compare", "?", "?2", "shiftLeft", 2, (2, pos), 3, (3, pos)],
        after=[*get_pos, promote("?2"), *get_pos],
    )
    r(
        ["different", "shiftLeft", INT, INT[:-1], PTR],
        [
            "indexed",
            "?",
            "?2",
            "copiedLeft",
            3,
            4,
            (4, {v: pos[w] for v, w in next_index.items()}),
            5,
            (5, ptr),
        ],
        after=[*get_pos, promote("?2"), *get_ptr],
    )
    r(
        ["got", VAL, "copiedLeft", INT, INT[:-1], PTR],
        ["writeIndex", 2, "?", "?2", "startLeft", 4, (5, next_index), (5, pos), 6, (6, ptr)],
        after=[*get_pos, promote("?2"), *get_ptr],
    )
    r(
        ["sameValue", "shiftLeft", INT, INT, PTR],
        ["writeIndex", "nil", 4, 5, "read", 5, "shrinkList", 5],
    )
    r(
        ["shrinkList", "table", ENV, INT[1:], PTR],
        ["replace", "?", "table", 3, (4, prev_index), (5, ptr), "removedValue"],
        after=get_ptr,
    )
    r(["removedValue"], ["got", "?"], after=get_arg)


def range_move(m, register, promote):
    """Snapshot the source slice on the stack, then commit in index order.

    This preserves values through overlaps, including moves between aliases.
    Holes overwrite existing destination keys just like explicit nil writes.
    """
    from lex import SIGNED
    from runtime import COUNT

    r = m.rule
    bus, get = register("subject", VAL)
    two = [*get, promote("?2"), *get]
    up = rename(SIGNED[:-1], SIGNED[1:])
    down = rename(SIGNED[1:], SIGNED[:-1])
    r(
        ["call", COUNT[4], SIGNED, SIGNED, SIGNED, PTR, "table.move"],
        ["moveSlice", "?", 3, 4, 5, 6, (6, bus)],
        after=get,
    )
    r(
        ["call", COUNT[5], PTR, SIGNED, SIGNED, SIGNED, PTR, "table.move"],
        ["moveSlice", 3, 4, 5, 6, 7],
    )
    r(
        ["moveSlice", PTR, SIGNED, SIGNED, SIGNED, PTR],
        ["le", "?", "?2", "sliceCheck", 2, 3, 4, (4, bus), 5, (5, bus), 6, "sliceEnd"],
        after=two,
    )
    r(
        ["got", "false", "sliceCheck", PTR, SIGNED, SIGNED, SIGNED, PTR, "sliceEnd"],
        ["got", 4],
    )
    r(["got", "true", "sliceCheck"], ["readSlice"])
    r(
        ["readSlice", PTR, SIGNED, SIGNED, SIGNED, PTR],
        ["indexed", "?", "?2", "sliceCell", 2, 3, 4, (4, bus), 5, 6, (6, bus)],
        after=two,
    )
    r(
        ["got", VAL, "sliceCell", PTR, SIGNED, SIGNED, SIGNED, PTR],
        ["saveSlice", (2, bus), 4, 5, 6, 7, 8, "moveField", "?"],
        after=get,
    )
    r(
        ["saveSlice", PTR, SIGNED, SIGNED, SIGNED],
        ["compare", "?", "?2", "atStart", 2, 3, 4, (4, bus), 5, (5, bus)],
        after=two,
    )
    r(
        ["different", "atStart", PTR, SIGNED, SIGNED[1:], SIGNED, PTR],
        ["readSlice", 3, 4, (5, down), 6, 7],
    )
    r(["sameValue", "atStart", PTR, SIGNED, SIGNED, SIGNED, PTR], ["commitSlice", 3, 4])
    r(
        ["commitSlice", PTR, SIGNED, "moveField", VAL],
        ["writeField", "?", 2, 3, (5, bus)],
        after=get,
    )
    r(
        ["writeField", VAL, PTR, SIGNED, "sliceEnd"],
        ["writeIndex", 2, "?", 3, "got", 3, (4, bus)],
        after=get,
    )
    r(
        ["writeField", VAL, PTR, SIGNED[:-1]],
        ["writeIndex", 2, "?", 3, "commitSlice", 3, (4, up), (4, bus)],
        after=get,
    )


def enumerate_table(m, register, promote):
    """Walk the chain in newest-first order. Only the first live binding
    for each key may be yielded. Identify it by its unique predecessor,
    even if two writes stored the same value.
    """
    from runtime import COUNT

    r = m.rule
    bus, get = register("subject", [*VAL, *NAMES, *FIELDS])
    r(["call", COUNT[1], PTR, "pairs"], ["received", COUNT[3], "nil", 3, "next"])
    r(["call", COUNT[1], PTR, "next"], ["read", 3, "pairHead", 3])
    r(["call", COUNT[2], "nil", PTR, "next"], ["read", 4, "pairHead", 4])
    r(["call", COUNT[2], VAL, PTR, "next"], ["indexed", 3, 4, "afterKey", 4])
    r(["sameValue", "matched", VAL, ENV, VAL, "afterKey"], ["scanPair", 4])
    r(["seekEntry", "nil", VAL, "afterKey", PTR], ["raise", "nil"])
    r(["pairHead", "table", ENV, INT], ["scanPair", 3])
    r(["scanPair", "nil", PTR], ["received", COUNT[1], "nil"])
    r(["scanPair", PTR], ["read", 2, "pairCell"])
    r(["pairCell", VAL, "metaSlot", ENV], ["scanPair", 4])
    r(["pairCell", "nil", [*VAL, *NAMES, *FIELDS], ENV], ["scanPair", 4])
    r(["pairCell", VAL, list(KEY_STRINGS), ENV], ["pairCell", 2, (3, KEY_STRINGS), 4])
    r(
        ["pairCell", VAL, VAL, ENV, PTR],
        ["indexed", 3, "?", "liveCell", 4, 5, (5, bus)],
        after=get,
    )
    r(
        ["sameValue", "matched", VAL, ENV, VAL, "liveCell", ENV, PTR],
        ["compare", "?", "?2", "sameEntry", 3, (4, bus), 5, 7, (7, bus), 8],
        after=[*get, promote("?2"), *get],
    )
    r(["sameValue", "sameEntry", VAL, VAL, ENV, PTR], ["received", COUNT[2], 3, 4])
    r(["different", "sameEntry", VAL, VAL, ENV, PTR], ["scanPair", 5, 6])
