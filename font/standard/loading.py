"""Feed an in-memory text chunk to the regular source cursor."""

from lex import BUILTINS, ENTRIES, LIT, PC, SINGLE, SYMS
from lex import BYTES as B
from lex import INTEGERS as U
from machine import bank, rename, reorder
from runtime import COUNT, DATA, ENV, PTR, STRING, VAL


def loader(
    m, register, promote, take, push, pop, remove, getenv, registry, copy, drop, invalidate_outer
):
    a = m.a
    r = m.rule
    proj = m.projection
    move = reorder(m, *register("target", [*DATA, *B, "close"]), promote)
    S = [*STRING, *PTR]
    stream = [*B, "close"]
    text, _ = register("text", stream)
    unlexed, get = register("chunkByte", stream)
    labels = bank("chunkStart", len(ENTRIES) - 1)
    slots = bank("chunkSlot", len(ENTRIES))
    # A rejected load never creates a callable object. Use one provisional
    # cursor during lexing and syntax checking, then commit a permanent
    # label only for a successfully validated chunk. The text reader
    # finishes before this marker is created, so nested loads are safe.
    pending = "checkingChunk"
    m.hide(labels, slots, pending, "discardedChunk")
    m.start.append(slots[0])
    from lex import (
        BODY,
        ELSE,
        END,
        FI,
        FOR,
        FUN,
        IF,
        LOADED_LOOPS,
        LOOP,
        NEXT,
        REPEAT,
        SOURCE,
        UNTIL,
        WHILE,
    )

    functions = FUN[-6:]
    fslots = bank("dynamicFunction", len(functions) + 1)
    m.hide(fslots, "sourceBoundary")
    m.start.append(fslots[0])
    # On a failed compilation the provisional entry remains in the source.
    # Roll back its paired labels before the next load. Keep both the outer
    # program and labels of earlier closures outside the scan.
    cond, branches, done = IF[-4:], ELSE[-4:], FI[-4:]
    marks = bank("chunkCondition", len(cond))
    remaining = bank("dynamicIf", len(cond) + 1)
    loops = {
        name: heads[-LOADED_LOOPS[name] :]
        for name, heads in [("for", FOR), ("while", WHILE), ("repeat", REPEAT)]
    }

    def forms(names):
        return [prefix + g for g in names for prefix in ("src.", "peek.")]

    starts = [(forms(functions), fslots), (forms(cond), remaining)]
    other = forms([*END[-len(functions) :], *branches, *done]) + marks
    for name, heads in loops.items():
        starts.append((forms(heads), bank("chunkLoop" + name, len(heads) + 1)))
        if name == "repeat":
            other.extend(forms(UNTIL[-len(heads) :]))
        else:
            for head in heads:
                i = LOOP.index(head)
                other.extend(forms([BODY[i], NEXT[i]]))
    labels_used = [*other, *[g for first, _ in starts for g in first]]
    retire = a.change({g: "discardedChunk" for g in labels_used + [pending]})
    cleanup = [([pending, other], [(1, retire)])]
    for first, slots_used in starts:
        rewind = a.change(rename(slots_used[1:], slots_used[:-1]))
        give_back = a.context(
            [([pending, slots_used[1:]], [(1, rewind)])], visible=[pending, *slots_used]
        )
        cleanup.append(([pending, first], [(1, retire), (0, give_back)]))
    clean = a.context(cleanup, visible=[pending, "sourceBoundary", *labels_used])
    limit = (
        2 * len(functions)
        + 4 * len(cond)
        + sum((2 if k == "repeat" else 3) * len(v) for k, v in loops.items())
    )
    clear = proj([(["H", pending], [(1, clean)] * limit + [(1, retire)])])
    validate = proj([(["H", pending], [(1, a.change({pending: [pending, PC]}))])])
    select = proj(
        [
            (
                ["H", pending, "assignEntry", slot],
                [
                    (3, a.change({slot: dest})),
                    (2, a.change({"assignEntry": ["createLoaded", entry]})),
                    (1, a.change({pending: label})),
                ],
            )
            for label, entry, slot, dest in zip(labels, ENTRIES, slots, slots[1:])
        ]
    )
    from runtime import RESULTS

    r(
        ["call", COUNT[4], VAL, [*S, "nil"], [*S, "nil"], VAL, "load"],
        ["new", "nil", 3, "_ENV", "withEnv", 4, 6],
    )
    r(["withEnv", PTR, [*S, "nil"], VAL], ["loadMode", 2, 3, 4])
    r(["call", COUNT[3], [*S, "nil"], [*S, "nil"], VAL, "load"], ["loadMode", "nil", 3, 5])
    r(["call", COUNT[2], [*S, "nil"], VAL, "load"], ["loadInput", "nil", 4])
    # The one-argument form already has the source first. A string
    # value needs neither a reader type check nor stack reordering.
    r(["call", COUNT[1], STRING, "load"], ["compileString", 3, "nil"])
    r(["call", COUNT[1], VAL, "load"], ["loadType", 3, "nil"])
    r(["loadMode", ENV, "nil", VAL], ["loadInput", 2, 4])
    move(
        ["loadMode", ENV, S, VAL],
        ["call", COUNT[2], SINGLE[116], 3, "string.find", "textMode", 2, 4],
    )
    r(["received", COUNT[2], U, U, "textMode", ENV, VAL], ["loadInput", 6, 7])
    r(["got", U, "textMode", ENV, VAL], ["loadInput", 4, 5])
    r(["got", "nil", "textMode", ENV, VAL], ["received", COUNT[2], "textDenied", "nil"])
    move(["loadInput", ENV, VAL], ["loadType", 3, 2])
    r(["loadType", VAL], ["call", COUNT[1], 2, "type", "readerType", 2])
    r(["got", "kind.function", "readerType", VAL], ["readerBody", 4, "emptyString"])
    r(["got", ["kind.string", "kind.number"], "readerType", VAL], ["compileString", 4])
    r(["got", VAL, "readerType", VAL, ENV], ["raise", "stringExpected"])
    r(["readerBody", VAL], ["call", COUNT[0], 2, "readerPiece", 2])
    for n, c in enumerate(RESULTS):
        r(["received", c, *[VAL] * n, "readerPiece"], ["got", n + 2 if n else "nil", "readerPiece"])
    r(["raise", VAL, "readerPiece", VAL, S, ENV], ["received", COUNT[2], 2, "nil"])
    r(["got", ["nil", "emptyString"], "readerPiece", VAL, S], ["compileString", 5])
    r(["got", VAL, "readerPiece"], ["call", COUNT[1], 2, "type", "pieceType", 2])
    move(
        ["got", ["kind.string", "kind.number"], "pieceType", VAL, VAL, S],
        ["new", "pair", 4, 6, "readerConcat", 5],
    )
    move(["readerConcat", PTR, VAL], ["readerBody", 3, 2])
    r(["got", VAL, "pieceType", VAL, VAL, S, ENV], ["received", COUNT[2], "readerError", "nil"])
    # For a source literal the bytes already live in the token stream.
    # Clone them into the private input register alongside the original
    # bytes. The literal may be used again by a different invocation.
    r(
        ["compileString", LIT],
        ["print", 2, "prepareLiteral"],
        before=[clear, invalidate_outer],
    )
    r(["letters", "prepareLiteral"], ["cloneLiteral"])
    duplicate = a.change({v: [v, unlexed[v]] for v in B})
    advance = a.change({v: [v, unlexed[v], "letter"] for v in B})
    # Follow the same letter cursor as print(), without touching its
    # output buffer. Match the longest available prefix and substitute
    # from right to left so later positions remain valid.
    clone = a.context(
        [
            (
                ["letter", *[B] * n],
                [
                    (n, advance),
                    *[(i, duplicate) for i in range(n - 1, 0, -1)],
                    (0, a.change({"letter": []})),
                ],
            )
            for n in (16, 8, 4, 2, 1)
        ]
        + [(["letter", "close"], [(0, a.change({"letter": unlexed["close"]}))])],
        visible=["letter", *B, "close"],
    )
    scan_literal = proj([(["H", "letter"], [(1, clone)])])
    end_literal = proj(
        [
            (
                ["H", "cloneLiteral", unlexed["close"]],
                [
                    (
                        1,
                        a.change(
                            {
                                "cloneLiteral": [
                                    pending,
                                    "chunkNext",
                                    "sourceBoundary",
                                    "compileFrame",
                                ]
                            }
                        ),
                    )
                ],
            )
        ]
    )
    r(["cloneLiteral"], ["cloneLiteral"], after=[scan_literal, end_literal])
    r(
        ["compileString", VAL],
        ["print", 2, text["close"], "collectSource"],
        before=[clear, invalidate_outer],
    )
    # Transfer the byte stream to a private register before number or
    # string conversions can reuse the output port.
    copyText = a.change({text[v]: unlexed[v] for v in stream})
    finish = a.change({"collectSource": [pending, "chunkNext", "sourceBoundary", "compileFrame"]})
    rows = [
        (["H", *[[text[v] for v in B]] * n], [(i, copyText) for i in range(1, n + 1)])
        for n in (16, 8, 4, 2, 1)
    ]
    rows.append((["H", text["close"], "collectSource"], [(1, copyText), (2, finish)]))
    transfer = proj(rows)
    r(["collectSource"], ["collectSource"], after=[transfer])
    r(["chunkNext"], ["chunkIn", "?"], after=get)
    r(["chunkIn", "close"], ["src.eof", "chunkCheck"])
    from runtime import NAMES

    named = ["src." + n for n in NAMES]
    # Bind local functions before constructing the closure, so the
    # body can refer to its own lexical cell. Plain "local f = function"
    # retains the usual initializer scope. A colon declaration gains
    # a self parameter, including the empty parameter-list case.
    # Normalize only a simple declaration beginning in this chunk.
    # A previous load (or an outer closure) may use the same spelling.
    normalize = []
    for f in functions:
        fn = "src." + f
        omit = (0, a.change({fn: []}))
        declaration = a.change({n: [n, "src.semi", n, "src.eq", fn] for n in named})
        simple = a.change({n: [n, "src.eq", fn] for n in named})
        rules = [
            ([fn, named, "src.lp"], [(1, declaration), omit], [["src.local", "src.global"]], []),
            ([fn, named, "src.lp"], [(1, simple), omit]),
        ]
        for depth in range(5):
            for sep, ahead, extra in [
                ("src.dot", [], []),
                ("src.colon", ["src.rp"], ["src.self"]),
                ("src.colon", [], ["src.self", "src.comma"]),
            ]:
                left = [fn, named, *(["src.dot", named] * depth), sep, named, "src.lp"]
                append = a.change({"src.lp": ["src.eq", fn, "src.lp", *extra]})
                ops = [(len(left) - 1, append)]
                if sep == "src.colon":
                    ops.append((len(left) - 3, a.change({sep: "src.dot"})))
                rules.append((left, [*ops, omit], [], ahead))
        bind = a.context(rules, visible=SOURCE)
        normalize.append(
            a.context([([pending, fn], [(1, bind)])], visible=[pending, fn, "sourceBoundary"])
        )
    declarations = proj([(["H", pending], [(1, step) for step in normalize])])
    r(
        ["chunkCheck", "compileFrame"],
        ["validate", "checkLoaded", "compileFrame"],
        after=[declarations, push, validate],
    )
    for label, entry in zip(labels, ENTRIES):
        seek = proj([(["H", label], [(1, a.change({label: [label, PC]}))])])
        r(["invoke", "closure", ENV, entry, PTR], ["chunkEnv", "?", 3], after=[push, seek, *getenv])
    start = proj([(["H", "scriptStart"], [(1, a.change({"scriptStart": ["scriptStart", PC]}))])])
    r(
        ["invoke", "closure", ENV, "mainEntry", PTR],
        ["chunkEnv", "?", 3],
        after=[push, start, *getenv],
    )
    env, _ = register("env", ENV)
    caller, _ = register("caller", ENV)
    r(["chunkEnv", ENV, ENV], [(2, caller), (3, env), "collectRest", "nil", U[0], "varargsRef"])
    r(
        ["checkStmt", "eof", "checkLoaded", "compileFrame", ENV],
        ["assignEntry", 5],
        after=[remove, pop, select],
    )
    # Only a successfully validated chunk owns an environment cell.
    # An omitted environment gets a fresh binding to the live global
    # table. An explicit one (including nil) already has its own cell.
    r(["createLoaded", ENTRIES, "nil"], ["find", "nil", "readBinding", "_ENV", "chunkOuterEnv", 2])
    r(["got", PTR, "chunkOuterEnv", ENTRIES], ["new", "nil", 2, "_ENV", "withEnv", "boundRoot", 4])
    r(["withEnv", PTR, "boundRoot", ENTRIES], ["new", "closure", 2, 4, "got"])
    move(["createLoaded", ENTRIES, ENV], ["new", "closure", 3, 2, "got"])
    # Literals stay with their tokens, using the existing collector root
    # representation. The cursor identifies this particular occurrence.
    inject = a.change({x: [x, "bus." + v] for v, x in zip(PTR, registry)})
    loadValue = a.context([([PC, registry], [(1, inject)])], visible=[PC, *registry])
    r(
        ["atom", ["chunkValue", "chunkString"]],
        ["got", "?"],
        [take],
        [proj([(["H", PC], [(1, loadValue)])]), copy, drop],
    )
    r(
        ["post", "chunkString", [*BUILTINS, *PTR]],
        ["call", COUNT[1], "?", 3],
        [take],
        [proj([(["H", PC], [(1, loadValue)])]), copy, drop],
    )
    newline = "chunkLine"
    m.hide(newline)
    for first, second, tag in [(10, 13, "sourceLF"), (13, 10, "sourceCR")]:
        r(["chunkIn", B[first]], [newline, tag, "?"], after=get)
        r([tag, B[second]], ["chunkNext"])
        r([tag, stream], ["chunkIn", 2])
        r(["chunkSpace", B[first]], [newline, tag + "Space", "?"], after=get)
        r([tag + "Space", B[second]], ["chunkSpace", "?"], after=get)
        r([tag + "Space", stream], ["chunkSpace", 2])
    r(["chunkIn", [B[i] for i in [9, 11, 12, 32]]], ["chunkNext"])
    pairs = {
        "::": "labelFence",
        "==": "equal",
        "~=": "unequal",
        "<=": "le",
        ">=": "ge",
        "<<": "shl",
        ">>": "shr",
        "//": "floorDiv",
        "..": "concat",
    }
    sym = {
        **SYMS,
        "#": "length",
        "%": "mod",
        "^": "power",
        "/": "divide",
        "&": "bitAnd",
        "|": "bitOr",
        "~": "bitXor",
        ".": "dot",
        "[": "ls",
        "]": "rs",
        ":": "colon",
    }
    r(["chunkIn", B[45]], ["chunkDash", "?"], after=get)
    r(["chunkDash", B[45]], ["chunkComment", "?"], after=get)
    r(["chunkDash", stream], ["src.sub", "chunkIn", 2])
    r(["chunkComment", "close"], ["chunkIn", "close"])
    r(["chunkComment", [B[10], B[13]]], ["chunkIn", 2])
    r(["chunkComment", B[91]], ["chunkBracket", "?", U[0], "ignoreBlock"], after=get)
    r(["chunkComment", B], ["chunkComment", "?"], after=get)
    sym.pop("-")
    # Keep both the opening width and the current candidate width. When
    # a closing delimiter mismatches, replay its bytes and test the next
    # byte again: it may be the start of the real closing delimiter.
    levels = U[:17]
    modes = ["textBlock", "ignoreBlock"]
    inc = rename(levels[:-1], levels[1:])
    dec = rename(levels[1:], levels[:-1])
    r(["chunkIn", B[91]], ["chunkBracket", "?", U[0], "textBlock"], after=get)
    r(["chunkBracket", B[61], levels[:-1]], ["chunkBracket", "?", (3, inc)], after=get)
    r(["chunkBracket", B[61], levels[-1]], ["unsupported.delimiter"])
    r(["chunkBracket", B[91], levels, modes], ["longStart", "?", 3, 4, "emptyString"], after=get)
    r(["chunkBracket", stream, levels, "ignoreBlock"], ["chunkComment", 2])
    r(["chunkBracket", stream, U[0], "textBlock"], ["src.ls", "chunkIn", 2])
    r(["chunkBracket", B, levels, "textBlock"], ["lexFail", "badString"])
    r(
        ["chunkBracket", "close", levels, "textBlock", "compileFrame", ENV],
        ["received", COUNT[2], "badString", "nil"],
    )
    for first, second, tag in [(10, 13, "longLF"), (13, 10, "longCR")]:
        r(["longStart", B[first]], [newline, tag, "?"], after=get)
        r([tag, B[second]], ["longBody", "?"], after=get)
        r([tag, stream], ["longBody", 2])
        r(
            ["longBody", B[first], levels, "ignoreBlock"],
            [newline, tag, "?", 3, "ignoreBlock"],
            after=get,
        )
        r(
            ["longBody", B[first], levels, "textBlock", S],
            [newline, tag + "Next", "?", 3, 4, 5],
            after=get,
        )
        r([tag + "Next", B[second], levels, "textBlock", S], ["longAdd", SINGLE[10], 3, 5])
        move(
            [tag + "Next", stream, levels, "textBlock", S],
            ["new", "pair", SINGLE[10], 5, "chunkPair", "putRest", 2, U[0], 3],
        )
    r(["longStart", stream], ["longBody", 2])
    r(
        ["longBody", "close", levels, modes, S, "compileFrame", ENV],
        ["received", COUNT[2], "badString", "nil"],
    )
    r(["longBody", B[93], levels], ["longClose", "?", U[0], 3], after=get)
    r(["longBody", B, levels, "ignoreBlock"], ["longBody", "?", 3, 4], after=get)
    r(["longBody", B, levels, "textBlock", S], ["longAdd", (2, rename(B, SINGLE)), 3, 5])
    move(["longAdd", SINGLE, levels, S], ["new", "pair", 2, 4, "chunkPair", "longStep", 3])
    move(["chunkPair", PTR, "longStep", levels], ["longMore", 4, "textBlock", 2])
    r(["longMore"], ["longBody", "?"], after=get)
    r(["longClose", B[61], levels[:-1]], ["longClose", "?", (3, inc)], after=get)
    for width in levels:
        r(["longClose", B[93], width, width, "ignoreBlock", S], ["chunkNext"])
        r(
            ["longClose", B[93], width, width, "textBlock", "emptyString"],
            ["src.emptyString", "chunkNext"],
        )
        r(
            ["longClose", B[93], width, width, "textBlock", PTR],
            ["src.chunkString", (6, rename(PTR, registry)), "chunkNext"],
        )
    r(["longClose", stream, levels, levels, "ignoreBlock"], ["longBody", 2, 4, 5])
    move(
        ["longClose", stream, levels, levels, "textBlock", S],
        ["new", "pair", SINGLE[93], 6, "chunkPair", "putRest", 2, 3, 4],
    )
    move(["chunkPair", PTR, "putRest", stream, levels, levels], ["putRest", 4, 5, 6, 2])
    move(
        ["putRest", stream, levels[1:], levels, S],
        ["new", "pair", SINGLE[61], 5, "chunkPair", "putRest", 2, (3, dec), 4],
    )
    r(["putRest", stream, U[0], levels, S], ["longBody", 2, 4, "textBlock", 5])
    sym.pop("[")
    for c in sorted({k[0] for k in pairs}):
        state = "chunkOp." + sym[c]
        r(["chunkIn", B[ord(c)]], [state, "?"], after=get)
        if c == ".":
            r([state, B[46]], ["thirdDot", "?"], after=get)
            r(["thirdDot", B[46]], ["src.varargs", "chunkNext"])
            r(["thirdDot", stream], ["src.concat", "chunkIn", 2])
        for k, op in pairs.items():
            if k.startswith(c) and c != ".":
                r([state, B[ord(k[1])]], ["src." + op, "chunkNext"])
        if c == ".":
            r([state, B[48:58]], ["chunkNumber", 2, SINGLE[46]])
        r([state, stream], ["src." + sym.pop(c), "chunkIn", 2])
    for c, op in sym.items():
        r(["chunkIn", B[ord(c)]], ["src." + op, "chunkNext"])

    # Hold a full word until its right boundary has been observed.
    def chars(s):
        return [B[ord(x)] for x in s]

    from string import ascii_letters, digits

    initial = chars(ascii_letters + "_")
    digit = chars(digits)
    word = initial + digit
    # Non-ASCII bytes, controls and punctuation that cannot start a
    # token are errors only outside quoted strings and comments. Drain
    # the complete input, including a partial name and any open blocks.
    illegal = [*B[:9], *B[14:32], *B[127:], *chars("!$?@\u005c\u0060")]
    r(["chunkIn", illegal], ["lexFail", "badOperand"])
    r(["chunkWord", illegal], ["badNameByte"])
    r(["badNameByte", word], ["badNameByte"])
    r(["badNameByte", "wordEnd"], ["lexFail", "badOperand"])
    r(["chunkIn", initial], ["chunkWord", "?", 2, "wordEnd"], after=get)
    r(["chunkWord", word], ["chunkWord", "?", 2], after=get)
    for k in ["return", "true", "false", "nil", "and", "or", "not"]:
        r(["chunkWord", stream, *chars(k)[::-1], "wordEnd"], ["src." + k, "chunkIn", 2])
    from lex import DYNAMIC, SPELL
    from runtime import KEY_STRINGS

    pickfn = proj(
        [
            (
                ["H", "assignDynamic", idx],
                [(1, a.change({"assignDynamic": "activate" + fn})), (2, a.change({idx: nxt}))],
            )
            for fn, idx, nxt in zip(functions, fslots, fslots[1:])
        ]
    )

    def kw(s):
        return ["chunkWord", stream, *chars(s)[::-1], "wordEnd"]

    r(kw("function"), ["assignDynamic", 2], after=[pickfn])
    for f, e in zip(functions, END[-len(functions) :]):
        r(["activate" + f, stream], ["src." + f, "chunkIn", 2, f])
        r([*kw("end"), f], ["src." + e, "chunkIn", 2])

    m.hide(remaining, marks)
    m.start.append(remaining[0])
    pickIf = proj(
        [
            (
                ["H", "assignCondition", idx],
                [
                    (1, a.change({"assignCondition": "activate" + branch})),
                    (2, a.change({idx: nxt})),
                ],
            )
            for branch, idx, nxt in zip(cond, remaining, remaining[1:])
        ]
    )
    r(kw("if"), ["assignCondition", 2], after=[pickIf])
    selectElse = a.change({"src.then": "src.thenElse"})
    for branch, alt, end, mark in zip(cond, branches, done, marks):
        # The then token is rewritten only after this exact condition's
        # else is read, keeping nested and adjacent delimiters separate.
        patch = a.context([([mark, "src.then"], [(1, selectElse)])], visible=[mark, "src.then"])
        attach = proj([(["H", mark], [(1, patch)])])
        r(["activate" + branch, stream], ["src." + branch, "chunkIn", 2, branch])
        r([*kw("then"), branch], [mark, "src.then", "chunkIn", 2, alt])
        r([*kw("else"), alt], ["src." + alt, "chunkIn", 2, end], after=[attach])
        r([*kw("end"), [alt, end]], ["src." + end, "chunkIn", 2])

    r(kw("in"), ["src.in", "chunkIn", 2])
    r(kw("break"), ["src.break", "chunkIn", 2])
    for name, heads in loops.items():
        flags = bank("chunkLoop" + name, len(heads) + 1)
        m.hide(flags)
        m.start.append(flags[0])
        key = "select" + name
        assign = proj(
            [
                (["H", key, c], [(1, a.change({key: "activate" + head})), (2, a.change({c: nxt}))])
                for head, c, nxt in zip(heads, flags, flags[1:])
            ]
        )
        r(kw(name), [key, 2], after=[assign])
        for h in heads:
            r(["activate" + h, stream], ["src." + h, "chunkIn", 2, h])
            if name == "repeat":
                r([*kw("until"), h], ["src." + UNTIL[REPEAT.index(h)], "chunkIn", 2])
            else:
                i = LOOP.index(h)
                r([*kw("do"), h], ["src." + BODY[i], "chunkIn", 2, NEXT[i]])
                r([*kw("end"), NEXT[i]], ["src." + NEXT[i], "chunkIn", 2])
    r(kw("do"), ["src.blockDo", "chunkIn", 2, "endDo"])
    r([*kw("end"), "endDo"], ["src.endDo", "chunkIn", 2])
    for block in (cond, branches, done, LOOP, REPEAT, NEXT, "endDo"):
        r(["chunkCheck", block], ["unfinishedBlock"])
        r(["unfinishedBlock", block], ["unfinishedBlock"])
    r([*kw("end"), "compileFrame"], ["rejectEnd", 2, 7])
    r(["rejectEnd", "close", "compileFrame", ENV], ["received", COUNT[2], "badOperand", "nil"])
    r(["rejectEnd", B], ["lexFail", "badOperand"])
    for f in functions:
        r(["chunkCheck", f], ["unfinishedBlock"])
        r(["unfinishedBlock", f], ["unfinishedBlock"])
    r(["unfinishedBlock", "compileFrame", ENV], ["received", COUNT[2], "badOperand", "nil"])
    for k in [
        "local",
        "global",
        "_ENV",
        "_VERSION",
        "_G",
        "n",
        "self",
        "__tostring",
        "__newindex",
        "__metatable",
        "__index",
    ]:
        r(kw(k), ["src." + k, "chunkIn", 2])
    for k, v in SPELL.items():
        r(kw(k), ["src." + v, "chunkIn", 2])
    r(kw("goto"), ["src.forwardGoto", "chunkIn", 2])
    for k in ["then", "else", "elseif", "until"]:
        r(kw(k), ["unsupportedBlock", 2])
    separators = [x for x in [*B[9:14], *B[32:127], "close"] if x not in word]
    stash, resume = register("resumeByte", separators)
    r(["chunkWord", separators], [(2, stash), "buildName", "emptyString"])
    r(
        ["buildName", S, word],
        ["new", "pair", 2, (3, {g: SINGLE[B.index(g)] for g in word}), "buildName"],
    )
    r(["buildName", PTR, "wordEnd"], ["intern0", 2])
    # Dynamic spellings are rooted in exactly the same way as literals.
    for i, ident in enumerate(DYNAMIC):
        marker = "declared." + ident
        m.hide(marker)
        name = "intern" + str(i)
        addr = a.context([([marker, registry], [(1, inject)])], visible=[marker, *registry])
        fetchid = [proj([(["H", marker], [(1, addr)])]), copy, drop]
        r(["print", KEY_STRINGS[ident]], ["print", "?"], after=fetchid)
        r([name, PTR], ["check" + ident, "?", 2], after=fetchid)
        r(
            ["check" + ident, "?", PTR],
            [marker, (3, rename(PTR, registry)), "src." + ident, "chunkResume"],
        )
        r(
            ["check" + ident, PTR, PTR],
            ["compare", 2, "?", "match" + ident, 3, (3, register("target", PTR)[0])],
            after=register("target", PTR)[1],
        )
        r(["sameValue", "match" + ident, PTR], ["src." + ident, "chunkResume"])
        r(["different", "match" + ident, PTR], ["intern" + str(i + 1), 3])
    r(["chunkResume"], ["chunkIn", "?"], after=resume)
    r(["chunkIn", digit], ["chunkNumber", "?", (2, rename(digit, SINGLE[48:58]))], after=get)
    r(["chunkNumber", chars("xX"), SINGLE[48]], ["appendHex", 2, 3, "chunkBody"])
    digitsBody = word + chars(".")
    # A single decimal digit at the end of a numeral already selects
    # an exact integer token. Keep consuming any letters, digits or dot
    # so malformed and non-decimal forms reach the full converter.
    for number in range(10):
        r(
            ["chunkNumber", [g for g in stream if g not in digitsBody], SINGLE[48 + number]],
            ["src." + U[number], "chunkIn", 2],
        )
    for mode, app, expo in [
        ("chunkNumber", "appendDecimal", "eE"),
        ("chunkHex", "appendHex", "pP"),
    ]:
        r([mode, chars(expo), S], [app, 2, 3, "chunkSign"])
        r([mode, digitsBody, S], [app, 2, 3, "chunkBody"])
        r(
            [app, digitsBody, S],
            ["new", "pair", (2, {b: SINGLE[B.index(b)] for b in digitsBody}), 3, "chunkPair", mode],
        )
        r(["chunkPair", PTR, mode, "chunkSign"], [mode + "Sign", "?", 2], after=get)
        r(
            [mode + "Sign", chars("+-"), S],
            [
                "new",
                "pair",
                (2, rename(chars("+-"), [SINGLE[43], SINGLE[45]])),
                3,
                "chunkPair",
                mode,
                "chunkBody",
            ],
        )
        r([mode + "Sign", stream, S], [mode, 2, 3])
        r(["chunkPair", PTR, mode, "chunkBody"], [mode, "?", 2], after=get)
        move([mode, stream, S], ["call", COUNT[1], 3, "tonumber", "numericChunk", 2])
    r(["got", "positiveInfinity", "numericChunk", stream], ["src.floatOverflow", "chunkIn", 4])
    r(["atom", "floatOverflow"], ["got", "positiveInfinity"], [take])
    r(["got", U, "numericChunk", stream], [(2, rename(U, ["src." + v for v in U])), "chunkIn", 4])
    r(
        ["got", PTR, "numericChunk", stream],
        ["src.chunkValue", (2, rename(PTR, registry)), "chunkIn", 4],
    )
    r(
        ["got", "nil", "numericChunk", "close", "compileFrame", ENV],
        ["received", COUNT[2], "badNumeral", "nil"],
    )
    r(["got", "nil", "numericChunk", B], ["lexFail", "badNumeral"])
    # String literals can hold NUL and non-ASCII bytes. Decode escapes
    # now; operators and function calls execute when the closure is called.
    q = chars("'\"")
    r(["chunkIn", q], ["chunkStr", "?", 2, "emptyString"], after=get)
    for quote in q:
        r(["chunkStr", quote, quote, "emptyString"], ["src.emptyString", "chunkNext"])
        r(
            ["chunkStr", quote, quote, PTR],
            ["src.chunkString", (4, rename(PTR, registry)), "chunkNext"],
        )
    r(["chunkStr", "close", q, S, "compileFrame", ENV], ["received", COUNT[2], "badString", "nil"])
    r(["chunkStr", B[92]], ["chunkEscape", "?"], after=get)
    r(["chunkStr", chars("\r\n"), q, S], ["lexFail", "badString"])
    r(["chunkStr", B], ["chunkAppend", (2, rename(B, SINGLE))])
    spaces = [B[i] for i in [9, 10, 11, 12, 13, 32]]
    r(["chunkEscape", B[122]], ["chunkSpace", "?"], after=get)
    r(["chunkSpace", spaces], ["chunkSpace", "?"], after=get)
    r(["chunkSpace", stream], ["chunkStr", 2])
    for first, second, tag in [(10, 13, "escapedLF"), (13, 10, "escapedCR")]:
        r(["chunkEscape", B[first]], [newline, tag, "?"], after=get)
        r([tag, B[second]], ["chunkAppend", SINGLE[10]])
        move([tag, stream, q, S], ["new", "pair", SINGLE[10], 4, "chunkPair", "resumeStr", 2, 3])
    escaped = chars("abfnrtv") + [B[i] for i in [92, 39, 34]]
    letters = [SINGLE[i] for i in [7, 8, 12, 10, 13, 9, 11, 92, 39, 34]]
    r(["chunkEscape", escaped], ["chunkAppend", (2, rename(escaped, letters))])
    r(["chunkEscape", B[117]], ["openCode", "?"], after=get)
    hexes = chars("abcdefABCDEF0123456789")
    toHex = {b: SINGLE[B.index(b)] for b in hexes}
    r(["chunkEscape", B[120]], ["escapeX", "?"], after=get)
    r(["escapeX", hexes], ["escapeX2", "?", (2, toHex)], after=get)
    r(["escapeX2", hexes, S], ["new", "pair", (2, toHex), 3, "chunkPair", "parseX"])
    r(["chunkPair", PTR, "parseX"], ["call", COUNT[2], U[16], 2, "tonumber", "escapedByte"])
    r(["got", U[:256], "escapedByte"], ["chunkAppend", (2, rename(U[:256], SINGLE))])
    r(["chunkEscape", digit], ["escapeD2", "?", (2, toHex)], after=get)
    for stage, tail in [("escapeD2", "parseD2"), ("escapeD3", "parseD3")]:
        r([stage, digit, S], ["new", "pair", (2, toHex), 3, "chunkPair", tail])
        move([stage, stream, S], ["call", COUNT[1], 3, "tonumber", "escapedByteEnd", 2])
    r(["chunkPair", PTR, "parseD2"], ["escapeD3", "?", 2], after=get)
    r(["chunkPair", PTR, "parseD3"], ["call", COUNT[1], 2, "tonumber", "escapedByte"])
    r(["got", U[256:], "escapedByte"], ["decimalOver", "?", 2], after=get)
    r(["got", U[:256], "escapedByteEnd"], ["escapedByteValue", (2, rename(U[:256], SINGLE))])
    move(
        ["escapedByteValue", S, stream, q, S],
        ["new", "pair", 2, 5, "chunkPair", "resumeDigit", 3, 4],
    )
    move(["chunkPair", PTR, "resumeDigit", stream, q], ["chunkStr", 4, 5, 2])
    move(["chunkPair", PTR, "resumeStr", stream, q], ["chunkStr", 4, 5, 2])
    r(["openCode", B[123]], ["codeDigits", "?", "emptyString"], after=get)
    # Build diagnostics only on the failure path. The current byte is
    # part of the near token, except when the source has been consumed.
    # Combine the prefix, opening quote, decoded bytes and partial escape
    # using the same lazy string pairs as ordinary Lua concatenation.
    literalByte = rename(B, SINGLE)

    def invalid(stage, reason, marker, digits=None):
        tail = [digits] if digits else []
        quote = 3 + len(tail)
        pieces = ([3] if digits else []) + [SINGLE[ord(c)] for c in marker[::-1]]
        suffix = [*pieces, SINGLE[92], quote, quote + 1, reason]
        r(
            [stage, B, *tail, q, S],
            ["nearToken", SINGLE[39], (2, literalByte), *suffix, "discardTail"],
        )
        r([stage, "close", *tail, q, S], ["nearToken", SINGLE[39], *suffix, "sourceEnded"])

    r(
        ["chunkEscape", "close", q, S, "compileFrame", ENV],
        ["received", COUNT[2], "badString", "nil"],
    )
    invalid("chunkEscape", "badEscape", "")
    invalid("escapeX", "badHexDigit", "x")
    invalid("escapeX2", "badHexDigit", "x", S)
    invalid("openCode", "badOpenBrace", "u")
    invalid("decimalOver", "badDecimalByte", "", U[256:])
    r(["nearToken", S, [*S, *U]], ["new", "pair", 2, 3, "chunkPair", "nearJoined"])
    r(["chunkPair", PTR, "nearJoined"], ["nearToken", 2])
    for quote in q:
        r(
            ["nearToken", S, quote, S],
            ["new", "pair", 2, 4, "chunkPair", "nearJoined", literalByte[quote]],
        )
    r(["nearToken", PTR, "sourceEnded", "compileFrame", ENV], ["received", COUNT[2], 2, "nil"])
    r(["nearToken", PTR, "discardTail"], ["lexFail", 2])
    # Ignore leading zeros but require a digit. Never allow the base
    # converter to wrap a long Unicode escape modulo 2^64.
    groups = bank("significant", 9)
    r(["codeDigits", B[48], "emptyString"], ["codeDigits", "?", SINGLE[48]], after=get)
    r(["codeDigits", B[48], SINGLE[48]], ["codeDigits", "?", SINGLE[48]], after=get)
    r(["codeDigits", B[125], SINGLE[48]], ["chunkAppend", SINGLE[0]])
    r(
        ["codeDigits", hexes, ["emptyString", SINGLE[48]]],
        ["new", "pair", (2, toHex), "emptyString", "chunkPair", groups[1]],
    )
    for idx, tag in enumerate(groups[1:], 1):
        r(["chunkPair", PTR, tag], [tag, "?", 2], after=get)
        if idx < 8:
            r([tag, hexes, PTR], ["new", "pair", (2, toHex), 3, "chunkPair", groups[idx + 1]])
        if idx == 8:
            r([tag, B[125], PTR], ["call", COUNT[2], U[16], 3, "tonumber", "encodeEscape", 3])
            r([tag, hexes, PTR], ["tooManyDigits", 2, 3])
        else:
            r([tag, B[125], PTR], ["call", COUNT[2], U[16], 3, "tonumber", "encodeEscape"])
        r([tag, stream, PTR], ["incompleteEscape", 2, 3])
    invalid("tooManyDigits", "badCodePoint", "u{", S)
    invalid("incompleteEscape", "badCloseBrace", "u{", S)
    invalid("codeDigits", "badHexDigit", "u{", S)
    r(["got", [*U, *PTR], "encodeEscape"], ["call", COUNT[1], 2, "utf8.char", "unicodeEscape"])
    r(["got", S, "unicodeEscape", PTR], ["chunkAppend", 2])
    r(["got", S, "unicodeEscape"], ["chunkAppend", 2])
    r(
        ["raise", VAL, "unicodeEscape", PTR],
        ["nearToken", SINGLE[39], 4, SINGLE[123], SINGLE[117], SINGLE[92], "invalidScalar"],
    )
    r(
        ["nearToken", PTR, "invalidScalar", q, S],
        ["nearToken", 2, 4, 5, "badCodePoint", "discardTail"],
    )
    move(["chunkAppend", S, q, S], ["new", "pair", 2, 4, "chunkPair", "stringStep", 3])
    move(["chunkPair", PTR, "stringStep", q], ["chunkMore", 4, 2])
    r(["chunkMore"], ["chunkStr", "?"], after=get)
    pending_blocks = [*cond, *branches, *done, *LOOP, *REPEAT, *NEXT, *functions, "endDo"]
    r(
        [
            "dropSourceByte",
            "close",
            ["badString", "badNumeral", "badOperand", *PTR],
            pending_blocks,
        ],
        ["dropSourceByte", "close", 3],
    )
    for err in ["badString", "badNumeral", "badOperand"]:
        r(["lexFail", err], ["dropSourceByte", "?", err], after=get)
        r(["dropSourceByte", B, err], ["lexFail", err])
        r(["dropSourceByte", "close", err, "compileFrame", ENV], ["received", COUNT[2], err, "nil"])
    r(["lexFail", PTR], ["dropSourceByte", "?", 2], after=get)
    r(["dropSourceByte", B, PTR], ["lexFail", 3])
    r(["dropSourceByte", "close", PTR, "compileFrame", ENV], ["received", COUNT[2], 3, "nil"])
    r(["syntax.error.const", ["eq", "comma"]], ["syntax.error.const", "?"], after=[copy, drop])
    # Newline marks travel with the source and stay invisible to
    # grammar lookahead. On rejection consume only those between the
    # provisional chunk label and its live cursor, before popping it.
    count = a.context(
        [
            ([pending, newline], [(1, a.change({newline: "bus.true"}))]),
            ([pending, PC], [(1, a.change({PC: [PC, "bus.false"]}))]),
        ],
        visible=[pending, newline, PC],
    )
    advance = proj([(["H", pending], [(1, count)])])
    for err, prefix in [
        ("syntax.error.invisible", "invisiblePrefix"),
        ("syntax.error.jumpScope", "scopePrefix"),
        ("syntax.error.const", "constPrefix"),
        ("syntax.error.attribute", "attrPrefix"),
    ]:
        r(
            [err, [*KEY_STRINGS.values(), SINGLE[42]], "checkLoaded", "compileFrame", ENV],
            ["new", "pair", 2, prefix, "constMessage"],
        )
    r(
        ["syntax.error.duplicate", list(KEY_STRINGS.values()), "checkLoaded", "compileFrame", ENV],
        ["new", "pair", 2, "labelPrefix", "finishDiagnostic"],
    )
    r(["finishDiagnostic", PTR], ["new", "pair", "labelSuffix", 2, "errorLocation"])
    r(["constMessage", PTR], ["new", "pair", SINGLE[39], 2, "errorLocation"])
    from lex import TOKENS

    # The grammar cursor still points past the offending identifier.
    # Return its spelling, not a numeric slot or an outer binding.
    by_name = {
        "src." + k: ["src." + k, "bus." + v] for k, v in KEY_STRINGS.items() if "src." + k in SOURCE
    }
    previous = a.context(
        [
            ([PC], [(0, a.change({PC: [PC, forms[1]]}))], [name], [])
            for name, forms in by_name.items()
        ],
        visible=[PC, *SOURCE, pending],
    )
    locate = proj([(["H", PC], [(1, previous)])])
    r(
        ["syntax.error.attribute", "globalCloseError", "checkLoaded", "compileFrame", ENV],
        ["errorLocation", "globalCloseError"],
    )
    for kind in ("constPrefix", "envPrefix", "undeclaredPrefix"):
        prefix = [kind] if kind != "undeclaredPrefix" else []
        if prefix:
            r(["syntax.error.global", kind, TOKENS], ["syntax.error.global", kind])
        r(
            ["syntax.error.global", *prefix, "checkLoaded", "compileFrame", ENV],
            ["globalSite", "?", kind],
            after=[locate, copy, drop],
        )
        r(
            ["globalSite", list(KEY_STRINGS.values()), kind],
            ["new", "pair", 2, kind, "constMessage" if prefix else "undeclaredName"],
        )
    r(["undeclaredName", PTR], ["new", "pair", "undeclaredEnd", 2, "errorLocation"])
    r(
        ["globalSite", "?", ["constPrefix", "envPrefix", "undeclaredPrefix"]],
        ["errorLocation", "badGlobal"],
    )
    r(["syntax.error.global", TOKENS], ["syntax.error.global"])
    for err, msg in [
        ("syntax.error.global", "badGlobal"),
        ("syntax.error.duplicate", "duplicateLabel"),
        ("syntax.error.multipleClose", "manyClose"),
    ]:
        r([err, "checkLoaded", "compileFrame", ENV], ["errorLocation", msg])
    r(["errorLocation"], ["countLines", U[1]])
    r(["countLines", U], ["lineCounter", "?", 2], after=[advance, copy, drop])
    r(["lineCounter", "true", U[:-1]], ["countLines", (3, rename(U[:-1], U[1:]))])
    r(
        ["lineCounter", "false", U],
        ["call", COUNT[1], 3, "tostring", "lineNumber"],
        after=[remove, pop],
    )
    r(["got", S, "lineNumber"], ["new", "pair", 2, SINGLE[58], "lineLeader"])
    r(["lineLeader", PTR], ["new", "pair", "lineGap", 2, "linePrefix"])
    move(["linePrefix", PTR, VAL], ["new", "pair", 3, 2, "lineMessage"])
    r(["lineMessage", PTR], ["received", COUNT[2], 2, "nil"])
    for err, msg in [
        ("syntax.error.statement", "badOperand"),
        ("syntax.error.return", "badOperand"),
        ("syntax.error.operand", "badOperand"),
        ("syntax.error.paren", "badGroup"),
        ("syntax.error.for", "badOperand"),
        ("syntax.error.vararg", "badOperand"),
        ("syntax.error.returnLimit", "returnLimit"),
        ("syntax.error.registerLimit", "registerLimit"),
        ("syntax.error.local", "badIdentifier"),
        ("syntax.error.globalClose", "globalCloseError"),
        ("syntax.error.attribute", "badAttribute"),
        ("syntax.error.break", "badBreak"),
        ("syntax.error.params", "badIdentifier"),
        ("syntax.error.table", "badTable"),
        ("syntax.error.delimiter", "badOperand"),
        ("syntax.error.arguments", "badArguments"),
        ("syntax.error.then", "badThen"),
        ("syntax.error.block", "badBlock"),
    ]:
        r(
            [err, "checkLoaded", "compileFrame", ENV],
            ["received", COUNT[2], msg, "nil"],
            after=[remove, pop],
        )
