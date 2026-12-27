"""Shared Lua tables. Keep an append-only chain of entries and rebind
the table header at its original address. All aliases observe the new head.
"""

from lex import INTEGERS as INT
from lex import METHODS, TOKENS
from machine import rename, reorder
from runtime import (
    DATA,
    ENV,
    FIELDS,
    KEY_STRINGS,
    MEMBER_NAMES,
    NAMES,
    OP,
    PTR,
    STRING,
    VAL,
)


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
    move(
        ["beginEnvironment", "set", VAL, NAMES, "remainingSaved", VAL],
        ["useEnvironment", 6, "set", 3, 4, "remainingSaved", 6],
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
    r(["maybeKey", TOKENS, NAMES], ["readBinding", 3, "field", "child"])
    r(["fieldStart", "ls"], ["expr", "explicitKey"], [take])
    # Integral floats have the same table identity as integers and
    # are yielded as integers by next. Canonicalize both write paths.
    from lex import SIGNED

    r(["post", "rs", PTR, "explicitKey"], ["read", 3, "keyLiteral", 3], [take])
    look(["keyLiteral", "decimalValue", INT[0], [*SIGNED, *PTR], PTR], ["fieldEq", 4])
    look(["keyLiteral", DATA, DATA, DATA, PTR], ["fieldEq", 5])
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
    r(["assign", ["ls", "dot"], NAMES], ["readBinding", 3, "lvalue"])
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
    r(["named", MEMBER_NAMES, PTR], ["indexed", 2, 3], [take], after=[hooks])
    r(["post", "ls", PTR], ["expr", "index", 3], [take])
    r(["post", "rs", VAL, "index", PTR], ["indexed", 3, 5], [take], after=[hooks])
    # Preserve the receiver itself, including false and nil. Dot access
    # on an unindexable value stops before consuming the field name.
    r(["post", "ls", VAL], ["expr", "basicKey", 3], [take])
    r(["post", "rs", VAL, "basicKey", VAL], ["basicIndex", 3, 5], [take])
    r(["post", "dot", VAL], ["call", argc[1], 3, "debug.getmetatable", "basicDot", 3])
    r(["basicName", MEMBER_NAMES, PTR, VAL], ["basicIndex", 2, 4], [take])
    look(["indexed", keys, PTR, "lvalue"], ["destination", 2, 3])
    # Keep a reversed list of variable names or evaluated (key, table)
    # pairs below the RHS. In particular, assigning a new value to i or
    # t later in the list cannot redirect an earlier write to t[i].
    look(["assign", "comma", NAMES], ["targetName", argc[1], "variableTarget", 3], [take])
    look(["targetName", NAMES, argc[1:-1]], ["targetSuffix", 2, 3], [take])
    r(
        ["targetSuffix", ["ls", "dot", "lp", "lb", "colon", *STRING], NAMES, argc[1:-1]],
        ["readBinding", 3, "lvalue", 4],
    )
    for n in range(1, len(argc) - 1):
        r(
            ["targetSuffix", "eq", "_ENV", argc[n]],
            ["readBinding", "_ENV", "saveLast", argc[n + 1]],
            [take],
        )
        if n < len(argc) - 2:
            r(
                ["targetSuffix", "comma", "_ENV", argc[n]],
                ["readBinding", "_ENV", "saveMore", argc[n + 1]],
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
    # Nonnegative lengths are search hints. A negative heap length
    # encodes an exact border as -(n+1), established only for a fresh
    # table and retained across consecutive non-nil appends. Ordinary
    # writes that may introduce holes or old suffixes drop this proof.
    exact = list(reversed(SIGNED[: -len(INT)]))
    hint = rename(exact, INT[:-1])
    r(["sizeOf", "table", ENV, exact, PTR], ["got", (4, hint)])
    r(["sizeOf", "table", ENV, INT, PTR], ["tableLength", 4, 5])
    # The cached length is a hint, not necessarily a border. A later
    # out-of-order insertion can connect an existing suffix. Use raw
    # lookups in both directions, including stored false values.
    r(["tableLength", exact, PTR], ["got", (2, hint)])
    r(["tableLength", INT[0], PTR], ["borderAbove", INT[0], 3])
    r(
        ["borderAbove", INT[:-1], PTR],
        ["indexed", (2, successor), "?", "checkBorder", 2, 3, (3, target)],
        after=get_target,
    )
    r(["borderAbove", INT[-1], PTR], ["got", 2])
    r(
        ["tableLength", INT[1:], PTR],
        ["indexed", 2, "?", "lastIndex", 2, 3, (3, target)],
        after=get_target,
    )
    # A concatenation may share either child with other strings. When
    # both links refer to the same immutable subtree, evaluate its byte
    # length once and multiply by two, using the ordinary wide ALU.
    r(["sizeOf", "pair", PTR, PTR, PTR], ["compare", 3, 4, "sharedLength", 4, 5])
    r(["sameValue", "sharedLength", PTR, PTR], ["read", 3, "sizeOf", 3, "multiplyLength", INT[2]])
    r(["sizeOf", ["string", "pair"], VAL, VAL, PTR], ["countBytes", 5])
    r(
        ["sizeOf", DATA, DATA, DATA, PTR, "multiplyLength", INT],
        ["countBytes", 5, "multiplyLength", 7],
    )
    r(["array", "table", PTR, SIGNED], ["read", 3, "entry"])
    r(["array", "table", "nil", INT], ["seekEntry", 3])
    r(["seekEntry", "nil", keys], ["got", "nil"])
    r(["seekEntry", PTR], ["read", 2, "entry"])
    # The next link remains on the stack while general value equality
    # (including a string tree comparison) runs.
    # Interned source names are equal exactly when their glyphs agree.
    # Preserve the match continuation for next(), including shadowed
    # entries. Dynamically loaded names keep the byte comparison path.
    from lex import DYNAMIC

    interned = [n for n in NAMES if n not in DYNAMIC]
    for name in interned:
        r(["entry", VAL, name, ENV, name], ["sameValue", "matched", 2, 4, 5])
    r(["entry", VAL, interned, PTR, interned], ["read", 4, "entry", 5])
    r(["entry", VAL, interned, "nil", interned], ["seekEntry", 4, 5])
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
    dynamic_keys = [KEY_STRINGS[n] for n in DYNAMIC]
    static_keys = [k for k in strings if k not in dynamic_keys]
    other_names = [k for k in names if k not in DYNAMIC]
    r(["compare", DYNAMIC, other_names], ["strings", (2, KEY_STRINGS), (3, KEY_STRINGS)])
    r(["compare", other_names, DYNAMIC], ["strings", (2, KEY_STRINGS), (3, KEY_STRINGS)])
    r(["compare", dynamic_keys, static_keys], ["strings", 2, 3])
    r(["compare", static_keys, dynamic_keys], ["strings", 2, 3])
    r(["compare", strings, strings], ["different"])
    r(["compare", names, [*STRING, *PTR]], ["compare", (2, KEY_STRINGS), 3])
    r(["compare", [*STRING, *PTR], names], ["compare", 2, (3, KEY_STRINGS)])
    r(["compare", "metaSlot", keys], ["different"])
    r(["compare", keys, "metaSlot"], ["different"])
    r(["sameValue", "matched", VAL, ENV, keys], ["got", 3])
    r(["different", "matched", VAL, PTR, keys], ["read", 4, "entry", 5])
    r(["different", "matched", VAL, "nil", keys], ["seekEntry", 4, 5])

    # A non-nil append at the next consecutive integer extends a sequence.
    # Updating an existing field leaves its length and older entries intact.

    r(
        ["writeIndex", VAL, PTR, PTR],
        ["read", "?", "keyStore", 2, 3, (3, target), 4],
        after=get_target,
    )
    r(
        ["keyStore", "decimalValue", INT[0], [*SIGNED, *PTR], VAL, PTR, PTR],
        ["storeKey", "?", 4, (5, register("subject", VAL)[0]), 7],
        after=register("subject", VAL)[1],
    )
    r(["keyStore", DATA, DATA, DATA, VAL, PTR, PTR], ["storeKey", 5, 6, 7])
    r(
        ["storeKey", VAL, keys, PTR],
        ["read", "?", "writeHead", 2, 3, 4, (4, target)],
        after=get_target,
    )
    r(
        ["writeIndex", VAL, [*keys, "append"], PTR],
        ["read", "?", "writeHead", 2, 3, 4, (4, target)],
        after=get_target,
    )
    previous, get_previous = register("previous", ENV)
    # Integral floats have already been canonicalized by keyStore.
    # No string, boolean or reference key can connect a numeric suffix.
    numeric = set(INT[1:])
    named = [k for k in keys if k not in numeric]
    other = {*STRING, "nil"}
    fresh = [v for v in VAL if v not in other]
    for values, candidates in [(VAL, named), (fresh, INT[1:])]:
        r(
            ["writeHead", "table", "nil", INT[0], values, candidates],
            ["writeHead", "table", "nil", exact[0], 5, 6],
        )
    r(["writeHead", "table", ENV, exact, VAL, named, PTR], [(3, previous), "addEntry", 4, 5, 6, 7])
    r(
        ["writeHead", "table", ENV, exact[:-1], fresh, INT[1:], PTR],
        [(3, previous), "grow", (4, rename(exact, INT[1:])), "?", 4, 5, 6, (6, key), 7],
        after=get_key,
    )
    r(["writeHead", "table", ENV, exact], ["writeHead", "table", 3, (4, hint)])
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
    r(["extend", INT, exact[:-1]], ["addEntry", (3, rename(exact[:-1], exact[1:]))])
    r(["grow", INT, keys, exact], ["addEntry", (4, hint)])
    r(["extend", INT, INT], ["addEntry", 2])
    r(["grow", INT, keys, INT], ["addEntry", 4])
    # Keep the new length in the continuation across allocation. This
    # also leaves the shared position register free for the collector.
    r(["addEntry", SIGNED, VAL, keys, PTR], ["entryFields", "?", 2, 3, 4, 5], after=get_previous)
    move(["entryFields", ENV, SIGNED, VAL, keys, PTR], ["new", 4, 5, 2, "record", 6, 3])
    r(["record", PTR, PTR, SIGNED], ["replace", "?", "table", 2, (3, target), 4], after=get_target)


def concatenate(m, register, promote):
    """Walk actual numeric keys, including ranges and separator values."""
    from lex import SIGNED, SPELL, TYPES
    from runtime import COUNT, STRING

    r = m.rule
    one = INT[1]
    empty = "emptyString"
    text = [*STRING, *PTR, *SIGNED]
    ptr, get_ptr = register("target", PTR)
    value, get_value = register("subject", [*STRING, *PTR])
    num = [*SIGNED, *PTR]
    index, get_index = register("target", num)
    step = rename(INT[:-1], INT[1:])
    # Reuse the dense-join path until a table acquires a metatable.
    # Otherwise ask the receiver for its length before indexing it.
    redirect = m.projection(
        [(["H", "read", PTR, "concatSize"], [(3, m.a.change({"concatSize": "concatMeta"}))])]
    )
    hooks = m.projection([(["H", "withMeta"], [(0, redirect)])])
    for n, args, rest in [
        (1, [PTR], [one, empty, 3]),
        (2, [text, PTR], [one, 3, 4]),
        (3, [num, text, PTR], [3, 4, 5]),
    ]:
        r(
            ["call", COUNT[n], *args, "table.concat"],
            ["read", "?", "concatSize", *rest, (n + 2, ptr)],
            after=[*get_ptr, hooks],
        )
    r(
        ["concatSize", "table", ENV, SIGNED, num, text, PTR],
        ["tableLength", 4, "?", "concatSize", 5, 6, 7, (7, ptr)],
        after=get_ptr,
    )
    r(
        ["concatMeta", "table", ENV, SIGNED, num, text, PTR],
        [
            "indexed",
            "metaSlot",
            "?",
            "unaryMeta",
            SPELL["__len"],
            "?2",
            "concatSize",
            5,
            6,
            7,
            (7, ptr),
            (7, ptr),
        ],
        after=[*get_ptr, promote("?2"), *get_ptr],
    )
    for n in range(1, 5):
        r(
            [
                "call",
                COUNT[n],
                *([VAL] * (n - 1)),
                [g for g in VAL if g not in PTR],
                "table.concat",
            ],
            ["raise", "tableExpected"],
        )
    r(["got", num, "concatSize"], ["concatRange", 2])
    r(["call", COUNT[4], num, num, text, PTR, "table.concat"], ["concatRange", 3, 4, 5, 6])
    r(["concatRange", num, num], ["le", 2, (2, index), 3, "canConcat", "?", 3], after=get_index)
    r(["got", "false", "canConcat", num, num, text, PTR], ["got", empty])
    r(["got", "true", "canConcat"], ["partAdded", empty])
    r(
        ["partAdded", [*STRING, *PTR], num, num, text, PTR],
        ["metaRead", "?", "?2", "appendPart", 2, 3, 4, (4, index), 5, 6, (6, ptr)],
        after=[*get_index, promote("?2"), *get_ptr],
    )
    from runtime import DATA

    r(["got", PTR, "appendPart"], ["read", 2, "partType", 2])
    r(
        [
            "partType",
            [
                "pair",
                "string",
                "decimalValue",
                "wideNumber",
                "longBits",
                "repetition",
                "delimited",
                "identityString",
            ],
            DATA,
            DATA,
            PTR,
        ],
        ["joinPart", 5],
    )
    r(["partType", DATA, DATA, DATA, PTR], ["badPart", 5])
    r(["got", [*STRING, *SIGNED], "appendPart"], ["joinPart", 2])
    r(["got", VAL, "appendPart"], ["badPart", 2])
    # Report the actual element type and the current (possibly signed
    # or machine-width) index. Keep the error as an ordinary Lua string.
    r(
        ["badPart", VAL, [*STRING, *PTR], num, num, text, PTR],
        ["call", COUNT[1], 2, "type", "badPartType", 5],
    )
    r(["got", TYPES, "badPartType", num], ["new", "pair", 2, "badConcatPart", "badPartAt", 4])
    r(["badPartAt", PTR, num], ["new", "pair", "badConcatIndex", 2, "badPartIndex", 3])
    r(
        ["badPartIndex", PTR, num],
        ["call", COUNT[1], "?", "tostring", "badPartValue", 2, (3, index)],
        after=get_index,
    )
    r(["got", text, "badPartValue", PTR], ["new", "pair", 2, 4, "badPartTail"])
    r(["badPartTail", PTR], ["new", "pair", "badConcatEnd", 2, "badPartError"])
    r(["badPartError", PTR], ["raise", 2])
    r(["joinPart", text, [*STRING, *PTR]], ["new", "pair", 2, 3, "endPart"])
    r(
        ["endPart", PTR, num, num],
        ["compare", "?", "?2", "moreConcat", 2, 3, (3, index), 4, (4, index)],
        after=[*get_index, promote("?2"), *get_index],
    )
    r(["sameValue", "moreConcat", PTR, num, num, text, PTR], ["got", 3])
    r(
        ["different", "moreConcat", PTR, num, INT[:-1], [*STRING, *PTR], PTR],
        ["new", "pair", "?", 3, "partAdded", 4, (5, step), 6, (6, value), 7],
        after=get_value,
    )

    # Test the endpoint before incrementing to avoid wrapping maxinteger.
    r(
        ["different", "moreConcat", PTR, num, num, [*STRING, *PTR], PTR],
        ["add", one, "?", "nextConcat", 3, 4, (5, index), 6, 7],
        after=get_index,
    )
    move = reorder(m, *register("target", DATA), promote)
    move(
        ["got", num, "nextConcat", PTR, num, [*STRING, *PTR], PTR],
        ["new", "pair", 6, 4, "partAdded", 5, 2, 6, 7],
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
    from lex import SPELL

    move = reorder(m, *register("target", DATA), promote)
    # Size hints have no effect on length. Storage in our table chain
    # is allocated on demand. Check both arguments as signed C ints
    # before creating the shared, initially empty header.
    from words32 import D, Z

    create = "table.create"
    r(["call", COUNT[0], create], ["raise", "integerFormat"])
    r(["call", COUNT[1], VAL, create], ["sizeHints", 3, Z])
    for n, c in enumerate(COUNT[2:], 2):
        move(["call", c, *[VAL] * n, create], ["sizeHints", n + 2, n + 1])
    r(["sizeHints", VAL, "nil"], ["sizeHints", 2, Z])
    r(["sizeHints", VAL, VAL], ["call", COUNT[1], 2, "math.tointeger", "createArray", 3])
    # The array limit is INT_MAX. The hash part is rounded up to
    # a power of two, so the largest legal hash hint is 2**30.
    r(["bits", *[Z] * 5, D[1], *[Z] * 5, "createHash"], ["got", Z, "createHash"])
    r(["bits", *[D] * 5, D[1], *[Z] * 5, "createHash"], ["raise", "tableOverflow"])
    for tag, tail in [("createArray", [VAL]), ("createHash", [])]:
        r(["got", "nil", tag, *tail], ["raise", "integerFormat"])
        r(["got", PTR, tag], ["expandBits", 2, tag])
        r(["bits", *[D] * 5, D[:2], *[Z] * 5, tag], ["got", Z, tag])
        r(["bits", *[D] * 11, tag, *tail], ["raise", "charRangeError"])
        r(["got", [v for v in SIGNED if v not in INT], tag, *tail], ["raise", "charRangeError"])
    r(["got", INT, "createArray", VAL], ["call", COUNT[1], 4, "math.tointeger", "createHash"])
    r(["got", INT, "createHash"], ["new", "table", "nil", Z, "got"])

    for n, c in enumerate(COUNT):
        if n not in (2, 3):
            r(["call", c, *([VAL] * n), "table.insert"], ["raise", "wrongInsert"])
    r(["call", COUNT[2], VAL, PTR, "table.insert"], ["insertList", 3, "append", 4])
    r(["call", COUNT[3], VAL, SIGNED, PTR, "table.insert"], ["insertList", 3, 4, 5])
    for n in (2, 3):
        r(
            [
                "call",
                COUNT[n],
                *([VAL] * (n - 1)),
                [g for g in VAL if g not in PTR],
                "table.insert",
            ],
            ["raise", "tableExpected"],
        )
    for n in (1, 2):
        r(
            [
                "call",
                COUNT[n],
                *([VAL] * (n - 1)),
                [g for g in VAL if g not in PTR],
                "table.remove",
            ],
            ["raise", "tableExpected"],
        )
    at = [*SIGNED, "append"]
    move(
        ["insertList", VAL, at, PTR],
        ["read", 4, "unaryReceiver", SPELL["__len"], 4, "insertSize", 2, 3, 4],
    )
    move(
        ["got", INT[:-1], "insertSize", VAL, "append", PTR],
        ["metaWrite", 4, (2, next_index), 6, "received", COUNT[0]],
    )
    move(
        ["got", INT[:-1], "insertSize", VAL, INT[1:], PTR],
        ["le", (2, next_index), 5, "insertOK", (2, next_index), 4, 5, 6],
    )
    r(["got", INT, "insertSize", VAL, SIGNED, PTR], ["raise", "boundsExpected"])
    r(["got", PTR, "insertSize"], ["call", COUNT[1], 2, "math.tointeger", "insertLength"])
    r(["got", INT, "insertLength"], ["got", 2, "insertSize"])
    r(["got", PTR, "insertLength", VAL, "append", PTR], ["add", one, 2, "appendAt", 4, 6])
    move(
        ["got", [*SIGNED, *PTR], "appendAt", VAL, PTR], ["metaWrite", 4, 2, 5, "received", COUNT[0]]
    )
    r(["got", PTR, "insertLength"], ["unsupported.insertSize"])
    r(["got", VAL, ["insertSize", "insertLength"], VAL, at, PTR], ["raise", "invalidLength"])
    r(["got", "false", "insertOK", INT, VAL, INT, PTR], ["raise", "boundsExpected"])
    r(["got", "true", "insertOK"], ["moveRight"])
    r(
        ["moveRight", INT, VAL, INT],
        ["compare", "?", "?2", "shiftRight", 2, (2, pos), 3, 4, (4, pos)],
        after=[*get_pos, promote("?2"), *get_pos],
    )
    r(["sameValue", "shiftRight", INT, VAL, INT, PTR], ["metaWrite", 4, 5, 6, "received", COUNT[0]])
    r(
        ["different", "shiftRight", INT[1:], VAL, INT, PTR],
        ["metaRead", (3, prev_index), "?", "copiedRight", 3, 4, 5, 6, (6, ptr)],
        after=get_ptr,
    )
    r(
        ["got", VAL, "copiedRight", INT[1:], VAL, INT, PTR],
        ["metaWrite", 2, 4, "?", "moveRight", (4, prev_index), 5, 6, 7, (7, ptr)],
        after=get_ptr,
    )

    # Use the visible length and accessors on the receiver. The saved
    # value stays on the stack, including across nested method calls.
    r(["call", COUNT[1], PTR, "table.remove"], ["removeList", "nil", 3])
    r(["call", COUNT[2], ["nil", *SIGNED], PTR, "table.remove"], ["removeList", 3, 4])
    opt = ["nil", *SIGNED]
    move(
        ["removeList", opt, PTR],
        ["read", 3, "unaryReceiver", SPELL["__len"], 3, "removeCount", 2, 3],
    )
    r(["got", INT, "removeCount", "nil", PTR], ["removeStart", 2, 2, 5])
    r(["got", zero, "removeCount", zero, PTR], ["removeStart", zero, zero, 5])
    move(
        ["got", INT[:-1], "removeCount", INT[1:], PTR],
        ["le", (2, next_index), 4, "removeAllowed", 2, 4, 5],
    )
    r(["got", INT, "removeCount", SIGNED, PTR], ["raise", "boundsExpected"])
    r(["got", "false", "removeAllowed", INT, INT, PTR], ["raise", "boundsExpected"])
    r(["got", "true", "removeAllowed"], ["removeStart"])
    move(["removeStart", INT, INT, PTR], ["metaRead", 3, 4, "removed", 2, 3, 4])
    frame = [VAL, INT, INT, PTR]
    r(["got", VAL, "removed"], ["removeStep", 2])
    move(["removeStep", *frame], ["lt", 3, 4, "removeMore", 2, 3, 4, 5])
    move(["got", "false", "removeMore", *frame], ["metaWrite", "nil", 6, 7, "got", 4])
    move(
        ["got", "true", "removeMore", VAL, INT, INT[:-1], PTR],
        ["metaRead", (6, next_index), 7, "copyLeft", 4, 5, 6, 7],
    )
    move(
        ["got", VAL, "copyLeft", VAL, INT, INT[:-1], PTR],
        ["metaWrite", 2, 6, 7, "removeStep", 4, 5, (6, next_index), 7],
    )
    r(["raise", VAL, "removeCount", opt, PTR], ["raise", 2])
    r(["raise", VAL, "removed", INT, INT, PTR], ["raise", 2])
    r(["raise", VAL, ["copyLeft", "removeStep"], *frame], ["raise", 2])


def range_move(m, register, promote, route):
    """Interleave indexed accesses in the same direction as Lua's tmove.
    Validate both endpoints before a user metamethod can see any copy.
    """
    from lex import SIGNED
    from runtime import COUNT

    r = m.rule
    move = reorder(m, *register("target", DATA), promote)
    num = [*SIGNED, *PTR]
    zero, one = INT[:2]
    frame = [PTR, num, num, num, PTR]  # dest, target, last, first, source
    move(["call", COUNT[4], num, num, num, PTR, "table.move"], ["moveSlice", 6, 3, 4, 5, 6])
    move(["call", COUNT[5], "nil", num, num, num, PTR, "table.move"], ["moveSlice", 7, 4, 5, 6, 7])
    r(["call", COUNT[5], *frame, "table.move"], ["moveSlice", 3, 4, 5, 6, 7])
    r(
        ["call", COUNT[5], [v for v in VAL if v not in ENV], num, num, num, PTR, "table.move"],
        ["raise", "tableExpected"],
    )
    for n in (4, 5):
        r(
            ["call", COUNT[n], *([VAL] * (n - 1)), [g for g in VAL if g not in PTR], "table.move"],
            ["raise", "tableExpected"],
        )
    move(["moveSlice", *frame], ["le", 4, 5, "sliceCheck", 2, 3, 4, 5, 6])
    r(["got", "false", "sliceCheck", *frame], ["got", 4])
    move(["got", "true", "sliceCheck", *frame], ["sub", 7, 6, "moveDelta", 4, 5, 6, 7, 8])
    # last - first can be a wrapped 64-bit value here. With last >= first
    # a non-positive signed count (delta+1) implies an unrepresentable size.
    move(["got", num, "moveDelta", *frame], ["add", one, 2, "moveCount", 2, 4, 5, 6, 7, 8])
    r(["got", num, "moveCount"], ["lt", 2, zero, "moveFits"])
    r(["got", "false", "moveFits", num, *frame], ["raise", "tooManyMove"])
    move(["got", "true", "moveFits", num, *frame], ["add", 4, 6, "moveBound", 5, 6, 7, 8, 9])
    move(["got", num, "moveBound", *frame], ["lt", 5, 2, "moveWrap", 2, 4, 5, 6, 7, 8])
    r(["got", "true", "moveWrap", num, *frame], ["raise", "moveWrapError"])
    move(["got", "false", "moveWrap", num, *frame], ["le", 7, 6, "moveBeforeEnd", 4, 5, 6, 7, 8, 9])
    move(
        ["got", "true", "moveBeforeEnd", num, *frame],
        ["lt", 6, 8, "moveAfterStart", 4, 5, 6, 7, 8, 9],
    )
    move(
        ["got", "true", "moveAfterStart", num, *frame],
        ["moveAlias", 9, 5, "moveEqual", 4, 5, 6, 7, 8, 9],
    )
    r(["moveAlias", PTR, PTR], ["equal", 2, 3], after=[route])
    move(
        ["got", "false", ["moveBeforeEnd", "moveAfterStart", "moveEqual"], num, *frame],
        ["moveForward", 8, 7, 6, 9, 5],
    )
    move(["got", "true", "moveEqual", num, *frame], ["moveBackward", 7, 8, 4, 9, 5])
    state = [num, num, num, PTR, PTR]  # current, final, target, source, dest
    for direction, op in [("Forward", "add"), ("Backward", "sub")]:

        def mark(s, direction=direction):
            return "move" + s + direction

        move([mark(""), *state], ["metaRead", 2, 5, mark("Value"), 2, 3, 4, 5, 6])
        move(
            ["got", VAL, mark("Value"), *state],
            ["metaWrite", 2, 6, 8, mark("Written"), 4, 5, 6, 7, 8],
        )
        move([mark("Written"), *state], ["compare", 2, 3, mark("Done"), 2, 3, 4, 5, 6])
        r(["sameValue", mark("Done"), *state], ["got", 7])
        r(["different", mark("Done"), num], [op, one, 3, mark("Shift")])
        move(["got", num, mark("Shift"), num, num], [op, one, 5, mark("Step"), 2, 4])
        move(["got", num, mark("Step"), num, num], [mark(""), 4, 5, 2])
        r(["raise", VAL, [mark("Value"), mark("Written")], *state], ["raise", 2])
    r(["raise", VAL, "moveEqual", num, *frame], ["raise", 2])


def enumerate_table(m, register, promote):
    """Walk the chain in newest-first order. Only the first live binding
    for each key may be yielded. Identify it by its unique predecessor,
    even if two writes stored the same value.
    """
    from runtime import COUNT, RESULTS

    r = m.rule
    bus, get = register("subject", [*VAL, *NAMES, *FIELDS])
    from lex import SIGNED

    # Expose an ordinary first-class iterator triple outside a for
    # header. The initial index is 0 and the iterator object is shared.
    r(["call", COUNT[0], ["pairs", "ipairs"]], ["raise", "missingIteratorArg"])
    # Resolve __pairs only when this execution has installed a
    # metatable. Calling next directly always bypasses the hook.
    from lex import SPELL

    route = m.projection([(["H", "plainPairs"], [(1, m.a.change({"plainPairs": "customPairs"}))])])
    enabled = m.projection([(["H", "withMeta"], [(0, route)])])
    # Lua 5.5 adjusts both ordinary and custom pairs() to four
    # results. Generic for consumes the last one as its close value.
    r(["plainPairs", VAL], ["received", COUNT[4], "nil", "nil", 2, "next"])
    r(["customPairs", PTR], ["indexed", "metaSlot", 2, "pairMeta", 2])
    r(["got", PTR, "pairMeta", PTR], ["indexed", SPELL["__pairs"], 2, "pairMethod", 4])
    r(["got", "nil", ["pairMeta", "pairMethod"], PTR], ["plainPairs", 4])
    r(
        ["got", VAL, "pairMethod", PTR],
        ["call", COUNT[1], "?", 2, "pairsResults", (4, bus)],
        after=get,
    )
    r(["got", VAL, "pairsResults"], ["received", COUNT[4], "nil", "nil", "nil", 2])
    r(["raise", VAL, "pairsResults"], ["raise", 2])
    for n, c in enumerate(RESULTS):
        first = max(3, n - 1)
        r(
            ["received", c, *[VAL] * n, "pairsResults"],
            ["received", COUNT[4], *(["nil"] * (4 - n)), *range(first, n + 3)],
        )
    for n, c in enumerate(RESULTS[1:], 1):
        tail = [VAL] * (n - 1)
        r(["call", c, *tail, VAL, "ipairs"], ["received", COUNT[3], INT[0], n + 2, "SequenceStep"])
        r(["call", c, *tail, PTR, "pairs"], ["plainPairs", n + 2], after=[enabled])
        r(["call", c, *tail, VAL, "pairs"], ["plainPairs", n + 2])
    ix = [*SIGNED, *PTR]
    r(["call", COUNT[2], ix, PTR, "SequenceStep"], ["add", INT[1], 3, "sequenceLookup", 4])
    move = reorder(m, *register("target", DATA), promote)
    move(["got", ix, "sequenceLookup", PTR], ["metaRead", 2, 4, "sequenceFound", 2])
    r(["got", "nil", "sequenceFound", ix], ["received", COUNT[1], "nil"])
    r(["got", VAL, "sequenceFound", ix], ["received", COUNT[2], 2, 4])
    r(["raise", VAL, "sequenceFound", ix], ["raise", 2])
    r(
        ["call", COUNT[2], ["false", "true", "nil"], PTR, "SequenceStep"],
        ["raise", "indexExpected"],
    )
    # As in a normal fixed-arity Lua call, surplus values from a
    # final expression do not change the first two arguments.
    for i, c in enumerate(RESULTS[3:], 3):
        r(["call", c, *[VAL] * (i - 1), PTR, "next"], ["call", COUNT[2], i + 1, i + 2, "next"])
    r(["call", COUNT[1], PTR, "next"], ["read", 3, "pairHead", 3])
    r(["call", COUNT[2], "nil", PTR, "next"], ["read", 4, "pairHead", 4])
    r(["call", COUNT[2], VAL, PTR, "next"], ["indexed", 3, 4, "afterKey", 4])
    r(["sameValue", "matched", VAL, ENV, VAL, "afterKey"], ["scanPair", 4])
    r(["seekEntry", "nil", VAL, "afterKey", PTR], ["raise", "invalidNextKey"])
    r(["pairHead", "table", ENV, SIGNED], ["scanPair", 3])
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
