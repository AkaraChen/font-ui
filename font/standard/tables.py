"""Shared Lua tables. Keep an append-only chain of entries and rebind
the table header at its original address. All aliases observe the new head.
"""

from lex import INTEGERS as INT
from lex import TOKENS
from machine import rename
from runtime import ENV, FIELDS, NAMES, OP, PTR, VAL


def tables(m, look, take, register, get_target, target, promote, argc):
    r = m.rule
    terminators = [t for t in TOKENS if t not in OP]
    kinds = ["table", "Column", "Row"]
    keys = [*VAL, *NAMES, *FIELDS, "metaSlot"]
    successor = rename(INT[:-1], INT[1:])
    position, get_position = register("position", INT)
    next_position = {v: position[w] for v, w in successor.items()}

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
    r(["post", ["ls", "dot"], PTR, "nestedTarget"], ["post", 2, 3, "lvalue"])
    look(["post", "dot", PTR], ["named", 3], [take])
    r(["named", NAMES, PTR], ["indexed", 2, 3], [take])
    r(["post", "ls", PTR], ["expr", "index", 3], [take])
    r(["post", "rs", VAL, "index", PTR], ["indexed", 3, 5], [take])
    look(["indexed", keys, PTR, "lvalue"], ["destination", 2, 3])
    r(["destination", "eq", keys, PTR], ["expr", "writeValue", 3, 4], [take])
    r(["destination", ["ls", "dot"], keys, PTR], ["indexed", 3, 4, "nestedTarget"])
    r(["post", terminators, VAL, "writeValue", keys, PTR], ["writeIndex", 3, 5, 6, "stmt"])
    r(["indexed", keys, PTR], ["read", "?", "array", 2, (3, target)], after=get_target)
    r(["atom", "length"], ["expr", "lengthOf"], [take])
    r(["post", TOKENS, PTR, "lengthOf"], ["read", 3, "sizeOf", 3])
    r(["call", argc[2], VAL, PTR, "rawget"], ["indexed", 3, 4])
    r(["call", argc[3], VAL, VAL, PTR, "rawset"], ["writeIndex", 3, 4, 5, "got", 5])
    r(["call", argc[2], VAL, VAL, "rawequal"], ["equal", 3, 4])
    r(["call", argc[1], PTR, "rawlen"], ["read", 3, "sizeOf", 3])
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
