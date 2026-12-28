"""A bounded Lua evaluator in GSUB. Each rule consumes a prefix of the
working stack. CALL saves a source cursor, not a copy of the function.
The heap is a list of tagged triples. References are shared by closures.
"""

import itertools

from lex import (
    ARG_HEADERS,
    ARG_TEXT,
    BASE,
    BUILTINS,
    BYTES,
    COLORS,
    CONSTANTS,
    ELSE,
    END,
    ENTRIES,
    EVENT,
    FI,
    FIELDS,
    FUN,
    IDENTIFIERS,
    IF,
    INTEGERS,
    KEY,
    LIBRARIES,
    LIT,
    LOOP,
    METHODS,
    NAMES,
    NEXT,
    NUM,
    PC,
    SIGNED,
    SINGLE,
    SOURCE,
    SPELL,
    STYLES,
    TOKENS,
    TYPES,
    UNTIL,
)
from machine import bank, rename
from patterns import ERRORS, PATTERN_DATA, patterns

PTR = bank("p", 1024)
ENV = ["nil", *PTR]
PREC = {
    "bitOr": 1,
    "bitXor": 2,
    "bitAnd": 3,
    "shl": 4,
    "shr": 4,
    "and": -1,
    "or": -2,
    "lt": 0,
    "gt": 0,
    "ge": 0,
    "le": 0,
    "equal": 0,
    "unequal": 0,
    "concat": 5,
    "add": 6,
    "sub": 6,
    "mul": 7,
    "floorDiv": 7,
    "mod": 7,
    "divide": 7,
    "power": 8,
}
OP = list(PREC)
NAMES = [
    *NAMES,
    *SPELL.values(),
    "global",
    "_VERSION",
    "_G",
    "_ENV",
    "__metatable",
    "__tostring",
    "__index",
    "__newindex",
    "self",
    "n",
    "varargsRef",
    "iterationValue",
]
GC_OPTIONS = [
    "collect",
    "stop",
    "restart",
    "isrunning",
    "step",
    "count",
    "incremental",
    "generational",
    "param",
]
# Only source-level member keys have visible string spellings. The
# private child link added to heap fields below is not a Lua member.
MEMBER_NAMES = [*NAMES, *FIELDS]
KEY_STRINGS = dict(zip(NAMES, IDENTIFIERS))
KEY_STRINGS.update({k: "key." + k for k in MEMBER_NAMES if k not in KEY_STRINGS})
STRING = [
    *ERRORS,
    *KEY_STRINGS.values(),
    *SINGLE,
    "emptyString",
    *TYPES,
    *ARG_TEXT,
    *LIT,
    *STYLES,
    *COLORS,
    "luaVersion",
    "preloadOrigin",
    "mainKind",
    "builtinSource",
    "builtinShort",
    "localKind",
    "globalKind",
    "fieldKind",
    "methodKind",
    "packageConfig",
    "utf8Pattern",
]
SPECIAL = ["positiveInfinity", "negativeInfinity", "notANumber"]
VAL = [*SPECIAL, *PTR, *CONSTANTS, *STRING, *SIGNED, *BUILTINS, "mainThread"]
FALSY = ["false", "nil"]
TRUTHY = [v for v in VAL if v not in FALSY]
FIELDS = [*FIELDS, "child"]
THREAD_SLOTS = bank("threadSlot", 8)
COUNT = bank("argc", 9)
# A list of return values can be longer than a call's argument vector.
RESULTS = bank("argc", 13)
ARG_SLOTS = len(RESULTS) - 1 + 15
CALL_SITE = bank("callSite", 32)
DATA = [
    *CALL_SITE,
    "rightPad",
    "leftPad",
    "zeroPad",
    "rndState",
    "rndSeed",
    "rndPair",
    "packWide",
    "wideRest",
    "wideCall",
    "wideActual",
    "wideChars",
    "widePrint",
    "spread",
    "wideExit",
    "arrayWide",
    *PATTERN_DATA,
    *THREAD_SLOTS,
    "thread",
    "wrappedThread",
    "busy",
    "dead",
    "asleep",
    *VAL,
    *NAMES,
    *FUN,
    *ENTRIES,
    *FIELDS,
    "metaSlot",
    "globalRef",
    "upAlias",
    "baseSlot",
    "libraryField",
    "iterFirst",
    "iterNext",
    "closure",
    "pair",
    "table",
    "string",
    "repetition",
    "identityString",
    "uniform",
    "delimited",
    "decimalValue",
    "negativeZero",
    "floatPower",
    "scientific",
    "wideNumber",
    "longBits",
    # Continuations that can cross a suspended call.
    "pairsResults",
    "iterValue",
    "yieldFn",
    "toClose",
    "closeSaved",
    "iterState",
    "yieldItem",
    "sequenceFound",
    "protected",
    "xprotected",
    "handling",
    "ignore",
    "field",
    "writeValue",
    "block",
    "advance",
    "again",
    "stepIndex",
    "set",
    "let",
    "arg",
    "test",
    "ret",
    "group",
    "index",
    "neg",
    "negate",
    "firstValue",
    "secondValue",
    "assignValues",
    "tripleInit",
    "returnMore",
    "logicalValue",
    *RESULTS,
    *OP,
    "dyadic",
    "shiftedFloat",
    "longFraction",
    "ratio",
]
DATA = list(dict.fromkeys([*DATA, *LOOP]))
DEPTH = bank("depth", 16)
RET = bank("resume", len(DEPTH))


def runtime(m):
    a = m.a
    r = m.rule
    proj = m.projection

    def ch(src, dest):
        return a.change(rename(src, dest))

    def const(src, dest):
        return a.change(dict.fromkeys(src, dest))

    # Example: r(["readBinding", NAMES], ["find", 2]) keeps the matched
    # name. A tuple (2, map) would instead translate it to a new alphabet.
    # before/after are nested GSUB lookups invoked at H.
    # The source cursor points at the next token. A lookahead is copied
    # only when requested. A move consumes one token, leaving code intact.
    m.hide(SOURCE, PC, RET, DEPTH, EVENT)
    m.start.append(DEPTH[0])

    # Keep one token tagged beside the cursor. A lookahead can inspect
    # the tag without visiting the whole suffix a second time to restore
    # it. Consuming the token or saving the cursor restores the original.
    tagged = ["peek." + t for t in TOKENS]
    code = [*SOURCE, *tagged]
    m.hide(tagged)

    def at_cursor(ops, tokens=code):
        op = a.context([([PC, tokens], ops)], visible=[PC, *code])
        return proj([(["H", PC], [(1, op)])])

    place_cursor = a.change({g: [s, PC] for g, s in zip(code, SOURCE * 2)})
    release = ch(tagged, SOURCE)
    clear = proj([(["H", tagged], [(1, release)])])
    take = at_cursor([(1, place_cursor), (0, const([PC], []))])

    # Saving or removing the cursor releases the lookahead first.
    # Each destination occurs once. Tag the labels of its page in one
    # context, then restore all of them, inserting PC only at the
    # requested column. Nested ends can appear in arbitrary order.
    from labels import LABELS
    from lex import BODY, REPEAT, WHILE

    jump_width = 4
    targets = list(dict.fromkeys([*END, *FUN, *BODY, *NEXT, *WHILE, *ELSE, *FI, *UNTIL, *REPEAT]))
    src_targets = ["src." + t for t in targets]
    active_targets = ["peek." + t for t in targets]

    def project_page(keys, operation):
        return a.classified(
            [
                (["H", *([keys] * k)], [(i, operation) for i in range(k, 0, -1)])
                for k in range(jump_width, 0, -1)
            ]
        )

    select_page = project_page(src_targets, ch(src_targets, active_targets))
    pages = [
        a.lookup(6, [select_page], visible=["H", *src_targets[i : i + jump_width]])
        for i in range(0, len(targets), jump_width)
    ]
    columns = []
    for col in range(jump_width):
        mark = a.change(
            {
                g: [s, PC] if i % jump_width == col else [s]
                for i, (g, s) in enumerate(zip(active_targets, src_targets))
            }
        )
        columns.append(
            a.lookup(6, [project_page(active_targets, mark)], visible=["H", *active_targets])
        )
    jumps = {t: (pages[i // jump_width], columns[i % jump_width]) for i, t in enumerate(targets)}

    def jump(labels):
        # Named labels can be shadowed in a different block. A name
        # does not have the one-occurrence property of numbered tokens.
        if labels is LABELS:
            return [
                a.context([(["H", SOURCE], [(1, place_cursor)])], visible=["H", "src." + t])
                for t in labels
            ]
        return [jumps[label] for label in labels]

    skip = jump(END)
    enter = jump(FUN)
    remove = proj([(["H", PC], [(0, clear), (1, const([PC], []))])])
    # At the outermost saved level, direct recursion can reuse the
    # return address. Only fold adjacent cursors for the very same
    # source boundary. Each frame retains its own environment.
    repeated = RET[-1]
    fold = a.context(
        [([PC, [RET[-2], repeated]], [(0, a.change({PC: repeated}))])],
        visible=[PC, *code, RET[-2], repeated],
    )
    orders = [(["H", d, PC], 2, 1) for d in DEPTH] + [(["H", PC, d], 1, 2) for d in DEPTH]
    push = proj(
        [(seq, [(0, clear), (ci, fold)]) for seq, ci, di in orders if seq[di] == DEPTH[-1]]
        + [
            (seq, [(0, clear), (ci, a.change({PC: s})), (di, a.change({d: n}))])
            for d, n, s in zip(DEPTH, DEPTH[1:], RET)
            for seq, ci, di in [(["H", d, PC], 2, 1), (["H", PC, d], 1, 2)]
        ]
    )
    unfold = a.change({repeated: PC})
    pop = proj(
        [
            (["H", repeated], [(1, unfold)]),
            (["H", DEPTH[-1], repeated], [(2, unfold)]),
        ]
        + [
            (["H", d], [(0, proj([(["H", s], [(1, a.change({s: PC}))])])), (1, a.change({d: n}))])
            for d, n, s in zip(DEPTH[1:], DEPTH, RET)
        ]
    )

    # A single bus moves selected marks to the stack. Partition by glyph
    # range before comparing exact values so we don't scan the entire
    # source for every alternative.
    # Keep common payloads in the first few rows. A cursor read scans
    # the distance back to the head for every candidate row.
    rare = {*SIGNED, *SINGLE, *LIT}
    common = [
        *NAMES,
        *FIELDS,
        *CONSTANTS,
        *BUILTINS,
        *OP,
        *LIT[:16],
        *[t for t in TOKENS if t not in rare],
        *PTR[:96],
        *NUM,
        *KEY,
    ]
    values = list(dict.fromkeys([*common, *BYTES, "close", *DATA, *TOKENS]))
    bus = ["bus." + x for x in values]
    m.hide(bus)
    # Factor transfers through a row and column. Only O(sqrt(n))
    # substitutions are needed for n distinct payloads.
    width = 64
    rows = bank("payload", (len(values) + width - 1) // width)
    column = [a.change(dict(zip(rows, values[i::width]))) for i in range(width)]
    transfers = [
        [(1, a.change({"?": rows[i // width]})), (1, column[i % width])] for i in range(len(values))
    ]
    reverse = a.context([([b, "?"], ops) for b, ops in zip(bus, transfers)], visible=["?", *bus])
    copy = [(["H", bus], [(1, reverse)])]
    transfer_size = 96
    for i in range(0, len(bus), transfer_size):
        group = bus[i : i + transfer_size]
        read = a.context(
            [(["H", "?", b], ops) for b, ops in zip(group, transfers[i : i + transfer_size])],
            visible=["H", "?", *bus],
        )
        copy.append((["H", "?", group], [(0, read)]))
    copy = proj(copy)
    drop = proj([(["H", bus], [(1, const(bus, []))])])
    peek = at_cursor([(1, ch(SOURCE, tagged))], SOURCE)
    cached = rename(TOKENS, tagged)
    # A cached token can sit on either side of the stack. Choose the
    # orientation once, at the head. For loaded code the cached token
    # itself is the first glyph and directly indexes the transfer rule.
    forward = a.context(
        [
            (["?"], [(0, k) for _, k in ops], [], [cached[v]])
            for v, ops in zip(values, transfers)
            if v in cached
        ],
        visible=["?", *tagged],
    )
    backward = a.context(
        [([cached[v], "?"], ops) for v, ops in zip(values, transfers) if v in cached],
        visible=["?", *tagged],
    )
    fetch = proj([(["H", "?"], [(1, forward)]), (["H", tagged], [(1, backward)])])

    advance_op = a.context(
        [
            (
                [PC, code, SOURCE],
                [
                    (2, ch(SOURCE, tagged)),
                    (1, place_cursor),
                    (0, const([PC], [])),
                ],
            )
        ],
        visible=[PC, *code],
    )
    advance = proj([(["H", PC], [(1, advance_op)])])

    def look(lhs, rhs, before=(), after=()):
        if before == [take]:
            r(lhs, [rhs[0], "?", *rhs[1:]], [advance], [fetch, *after])
        else:
            r(lhs, [rhs[0], "?", *rhs[1:]], before, [peek, fetch, *after])

    # The environment register points to a linked list of lexical bindings.
    # Hidden argument and caller stacks use the same read port.
    def register(prefix, items):
        # A value produced and consumed in the very same rule can go
        # directly on the bus. No extra glyph bank or register scan.
        if prefix in {
            "target",
            "result",
            "parent",
            "limit",
            "subject",
            "otherPtr",
            "lookupKey",
            "position",
            "orderLimb",
        }:
            return {v: "bus." + v for v in items}, [copy, drop]
        marks = [prefix + "." + v for v in items]
        if prefix == "chunkByte":
            # The input cmap glyphs are consumed before the VM starts.
            # Reuse their GIDs for the private load() byte stream only.
            marks = [a.cmap.get(i, g) if i < 256 else g for i, g in enumerate(marks)]
            assert items == [*BYTES, "close"] and len(set(marks)) == len(marks)
        m.hide(marks)
        send = a.change(rename(marks, ["bus." + v for v in items]))
        read = proj(
            [
                (["H", *[marks] * i], [(i, send)])
                for i in range(
                    {
                        "packedByte": 8,
                        "arg": ARG_SLOTS,
                        "sigNibble": 14,
                        "powerNibble": 27,
                        "caller": len(DEPTH),
                        "active": len(DEPTH),
                    }.get(prefix, 1),
                    0,
                    -1,
                )
            ]
        )
        if prefix == "caller":
            # Use two bounded windows to reach the *last* caller.
            # The shaper need not match a context as long as the stack.
            leaf = a.context(
                [([marks] * k, [(k - 1, send)]) for k in range(16, 0, -1)], visible=marks
            )
            window = a.context(
                [([marks] * (k + 1), [(k, leaf)]) for k in (48, 32, 16, 0)], visible=marks
            )
            for _ in range(2):
                window = a.context(
                    [([marks] * 49, [(48, window)]), ([marks], [(0, window)])], visible=marks
                )
            read = proj([(["H", *[marks] * 16], [(16, window)]), (["H", marks], [(1, leaf)])])
        return rename(items, marks), [read, copy, drop]

    env, getenv = register("env", ENV)
    args, getarg = register("arg", VAL)
    m.start.append(env["nil"])
    # Allocation uses previously unissued addresses or holes. Rebinding
    # replaces a triple at its old address, preserving aliases.
    free = bank("free", len(PTR) + 1)
    m.hide(free)
    m.start.append(free[0])
    tag = bank("cell", len(PTR))
    stored = ["heap." + v for v in DATA]
    store = rename(DATA, stored)
    address = rename(PTR, tag)
    m.hide(tag, stored)
    # Pair a vacant tag with a stored address. Neither part is a root.
    # An explicit collection must also preserve the high-water mark
    # while the graph walk borrows the free bank.
    reusable = free[:-1]
    vacant, paused = "vacant", "pausedCursor"
    m.hide(vacant, paused)
    slots = [store[p] for p in PTR]
    cursors = [store[n] for n in INTEGERS[: len(PTR)]]

    def unpack_slot(label, values, items):
        return a.context(
            [([label, values], [(1, ch(values, items)), (0, const([label], []))])],
            visible=[label, *values],
        )

    pause = proj(
        [(["H", reusable], [(1, a.change({g: [paused, s] for g, s in zip(reusable, cursors)}))])]
    )
    resume = proj([(["H", paused], [(1, unpack_slot(paused, cursors, reusable))])])
    use = unpack_slot(vacant, slots, ["bus." + p for p in PTR])
    alloc = proj(
        [
            (["H", vacant], [(1, use)]),
            (
                ["H", reusable],
                [(1, a.change({g: [n, "bus." + p] for g, n, p in zip(free, free[1:], PTR)}))],
            ),
        ]
    )
    mark = a.change(rename(stored, ["bus." + x for x in DATA]))
    back = a.change(rename(["bus." + x for x in DATA], stored))
    # Resolve each cell only once for both reading and replacement.
    # Retain its identity until the final field has been copied.
    selected = bank("selected", len(tag))
    m.hide(selected)
    choose = ch(tag, selected)
    # The most recent write is the only live tag for an address.
    # Activate every tag on a single page in one projection. A second
    # projection sees just the active tags outside the desired column.
    # After restoring these tags, only the requested address is selected.
    # This stays valid across replacement, GC, and sparse or partial pages.
    width = 8
    back_to_cell = ch(selected, tag)

    def visit(columns, action):
        return a.classified(
            [
                (["H", *([columns] * k)], [(i, action) for i in range(k, 0, -1)])
                for k in range(width, 0, -1)
            ]
        )

    page = visit(tag, choose)
    restore = visit(selected, back_to_cell)
    # The allocator assigns low addresses first. Spend a bounded part
    # of the LookupList on direct selection there and use sparse pages
    # for the rest. Both forms use the same live tags and GC protocol.
    direct = 192
    single = a.classified([(["H", tag], [(1, choose)])])
    fast = [a.lookup(6, [single], visible=["H", t]) for t in tag[:direct]]
    pages = [
        a.lookup(6, [page], visible=["H", *tag[i : i + width]])
        for i in range(direct, len(tag), width)
    ]
    reset = [
        a.lookup(
            6, [restore], visible=["H", *[g for i, g in enumerate(selected) if i % width != j]]
        )
        for j in range(width)
    ]
    selectors = [
        (
            ["H", p],
            [(0, fast[i])]
            if i < direct
            else [(0, pages[(i - direct) // width]), (0, reset[i % width])],
        )
        for i, p in enumerate(PTR)
    ]
    address_group = 48
    indirect = proj(
        [
            (["H", PTR[i : i + address_group]], [(0, proj(selectors[i : i + address_group], PTR))])
            for i in range(0, len(PTR), address_group)
        ]
    )
    fields = a.context(
        [
            (
                [selected, stored, stored, stored],
                [(0, ch(selected, tag)), (1, mark), (2, mark), (3, mark)],
            )
        ],
        visible=selected + stored,
    )
    triple = proj([(["H", selected], [(1, fields)])])
    discard = const(stored, [])
    erase_record = a.context(
        [
            (
                [selected, stored, stored, stored],
                [(3, discard), (2, discard), (1, discard), (0, const(selected, []))],
            )
        ],
        visible=selected + stored,
    )
    retire = proj([(["H", selected], [(1, erase_record)])])

    def promote(g):
        return proj([(["H", g], [(1, a.change({g: "?"}))])])

    # Reading an address passes the three fields to the continuation.
    reads = [
        "canStart",
        "closeStatus",
        "binaryPeer",
        "loopTarget",
        "iteratorKind",
        "keyStore",
        "roundedCoefficient",
        "trailingGroup",
        "powerPrefix",
        "keyLiteral",
        "clickValue",
        "bothFactors",
        "divideSign",
        "fractionDepth",
        "decimalDivisor",
        "bothFixed",
        "floorBoth",
        "jumpParent",
        "found",
        "invoke",
        "printed",
        "joined",
        "walk",
        "list",
        "body",
        "handler",
        "classify",
        "otherType",
        "array",
        "readTarget",
        "rangeBound",
        "wideShift",
        "wideChar",
        "nativeShape",
        "infoScope",
        "inspectClosure",
        "captureBinding",
        "infoShape",
        "gmatchSubject",
        "joinSource",
        "aliasQuery",
        "aliasValue",
        "upMeta",
        "upCell",
        "setCaptured",
        "relinkClosure",
        "loadUpvalue",
        "readRandom",
        "rndFirst",
        "rndSecond",
        "wideRep",
        "fmtFixedKind",
        "hexValue",
        "boundHigh",
        "entry",
        "pairHead",
        "pairCell",
        "writeHead",
        "sizeOf",
        "numericType",
        "readPlus",
        "readMinus",
        "tailPlus",
        "tailMinus",
        "addRight",
        "bothFloats",
        "addLeft",
        "decimalHead",
        "decimalTail",
        "coStatus",
        "tryRun",
        "joinHead",
        "prefixPart",
        "prefixByte",
        "methodInfo",
        "printFirst",
        "suffixType",
        "joinSuffix",
        "otherRepeat",
        "savedFrame",
        "pauseThread",
        "savedCell",
        "awaken",
        "yieldable",
        "asText",
        "fractionPart",
        "negNumber",
        "numberType",
        "orderSpecial",
        "modfValue",
        "modFloat",
        "mathDecimal",
        "integerKind",
        "otherPower",
        "subLeftType",
        "decimalOp",
        "decimalLeftOp",
        "scientificOther",
        "classOf",
        "highTriple",
        "digits",
        "wideRight",
        "halfKind",
        "wordKind",
        "compareBits",
        "extendNumber",
        "matchInteger",
        "fractionOther",
        "shorterRight",
        "ratioRight",
        "orderPeer",
        "integerPeer",
        "binaryPeer",
        "wordPeer",
        "scaledRight",
        "powerBase",
        "roundMagnitude",
        "floatingBase",
        "floatResult",
        "encodeNumber",
        "concatSize",
        "varargKind",
        "concatMeta",
        "partType",
        "iterState",
        "subKind",
        "subChar",
        "rxCompareLeft",
        "rxCompareRight",
        "subCheckValue",
        "indexHook",
        "tryLeft",
        "tryRight",
        "rightKind",
        "eqLeft",
        "eqRight",
        "unpackObject",
        "unaryReceiver",
        "sortObject",
        "rxOp",
        "rxMember",
        "rxNested",
        "rxPop",
        "rxNextCapture",
        "rxMembers",
        "rxRetry",
        "rxSkipAt",
        "rxLetter",
    ]
    # Preserve the sign through storage and unary negation. Consumers
    # without signed-zero behavior read the ordinary numeric zero.
    normalize = proj(
        [
            (
                [
                    "H",
                    [
                        q
                        for q in reads
                        if q
                        not in (
                            "negNumber",
                            "hexValue",
                            "unaryReceiver",
                            "decimalOp",
                            "decimalDivisor",
                        )
                    ],
                    "negativeZero",
                ],
                [(2, a.change({"negativeZero": "decimalValue"}))],
            )
        ],
        DATA,
    )
    # Transfer the last marked field and restore it in a single visit.
    # Work backwards so the next field always faces the open stack slot.
    drain = [proj([(["H", *[bus] * i], [(i, reverse), (i, back)])]) for i in (3, 2, 1)]
    r(
        ["read", PTR, reads],
        [3, "?3", "?2", "?"],
        [indirect, triple],
        [drain[0], promote("?2"), drain[1], promote("?3"), drain[2], normalize],
    )
    # Commit a new record before resuming the continuation. Hidden data is
    # always appended before the live stack, so traversal order is stable.
    # Anchor both root addresses to the actual initial field list.
    libraries = [SPELL[s] for s in LIBRARIES]
    fields = [("libraryField", key) for key in libraries] + [(name, SPELL[name]) for name in BASE]
    fields.extend([("luaVersion", "_VERSION"), (PTR[0], "baseSlot")])
    outer, main_function = PTR[len(fields) + 1 : len(fields) + 3]
    invalidate_outer = proj(
        [(["H", "plainOuter"], [(1, a.change({"plainOuter": "ordinaryOuter"}))])]
    )
    m.hide("plainOuter", "ordinaryOuter")
    r(
        ["replace", outer, DATA, DATA, DATA],
        [(2, address), (3, store), (4, store), (5, store)],
        [invalidate_outer, indirect],
        [retire],
    )
    r(
        ["replace", PTR, DATA, DATA, DATA],
        [(2, address), (3, store), (4, store), (5, store)],
        [indirect],
        [retire],
    )
    r(["new", DATA, DATA, DATA], ["allocated", "?", 2, 3, 4], after=[alloc, copy, drop])
    # The allocator requests a collection only when full. Preserve
    # every pointer in the unconsumed stack and in hidden registers.
    # Masked references use the idle allocator bank, restored in full
    # before the same bank becomes the live set for the graph walk.
    save_roots, restore_roots = [], []
    masks = []
    for prefix in ("", "env.", "caller.", "arg.", "previous.", "active.", "library."):
        mask = "savedRoot." + prefix
        masks.append(mask)
        m.hide(mask)
        refs0 = [prefix + p for p in PTR]
        protect = a.change({q: [mask, g, "bus." + p] for q, g, p in zip(refs0, reusable, PTR)})
        save_roots.append((["H", refs0], [(1, protect)]))
        restore_roots.append(([mask, reusable], [(1, ch(reusable, refs0)), (0, const([mask], []))]))
    bring_back = a.context(restore_roots, visible=[*masks, *reusable])

    def each(group, action, state):
        advance = proj([(["H", group], [(1, action)])])
        repeat = proj([(["H", group], [(1, action), (0, const(["H"], ["H", state]))])])
        return [advance] * (1 if state == "gcUnmask" else 15) + [repeat]

    running, stopped = "gcRunning", "gcStopped"
    m.hide(running, stopped)
    m.start.append(running)
    modes = [running, stopped]
    status = proj(
        [
            (
                ["H", modes],
                [(1, a.change({running: [running, "bus.true"], stopped: [stopped, "bus.false"]}))],
            )
        ]
    )
    # Old addresses are stable across replacement. A minor pass uses
    # every old record as a root, including its current children. A
    # major pass discards the age list and follows only actual roots.
    old = "oldAddress"
    policy = ["gcIncremental", "gcGenerational"]
    names = [KEY_STRINGS["name." + x] for x in ("incremental", "generational")]
    m.hide(old, policy)
    m.start.append(policy[0])

    def gc_mode(mode):
        return proj(
            [
                (
                    ["H", policy],
                    [
                        (
                            1,
                            a.change({v: [mode or v, "bus." + n] for v, n in zip(policy, names)}),
                        )
                    ],
                )
            ]
        )

    get_mode = gc_mode(None)
    old_refs = ["heap." + p for p in PTR]

    def previous(keep):
        deliver = a.change({q: ["bus." + p] if keep else [] for q, p in zip(old_refs, PTR)})
        return a.context(
            [([old, old_refs], [(1, deliver), (0, const([old], []))])],
            visible=[old, *old_refs],
        )

    r(["gcMajor"], ["gcRoots"], after=each(old, previous(False), "gcDiscardOld"))
    r(["gcDiscardOld"], [], after=each(old, previous(False), "gcDiscardOld"))
    r(["gcStep"], ["gcPolicy", "?"], after=[get_mode, copy, drop])
    r(["gcPolicy", names[0]], ["gcMajor"])
    r(["gcPolicy", names[1]], ["gcMinor"])
    r(
        ["gcMinor"],
        ["gcOlder", "?"],
        after=[proj([(["H", old], [(1, previous(True))])]), copy, drop],
    )
    r(["gcOlder", "?"], ["gcRoots"])
    r(["allocated", "?"], ["gcCheck", "?"], after=[status, copy, drop])
    r(["gcCheck", "true"], ["gcMajor", "gcRetry"])
    r(["gcCheck", "false"], ["heapFull"])
    # Match the option by Lua string contents, including computed names.
    text = [*STRING, *PTR]
    ref, fetch_option = register("target", VAL)
    options = ["name." + s for s in GC_OPTIONS]
    r(["call", COUNT[0], "collectgarbage"], ["gcExplicit"])
    r(["call", COUNT[1], "nil", "collectgarbage"], ["gcExplicit"])
    r(["call", COUNT[1], text, "collectgarbage"], ["gcOption", 3, *options])
    r(["call", COUNT[2], [NUM[0], "nil"], text, "collectgarbage"], ["gcOption", 4, *options])
    r(
        ["gcOption", text, options],
        ["compare", 2, "?", "gcMatch", 2, 3, (3, {g: ref[KEY_STRINGS[g]] for g in options})],
        after=fetch_option,
    )
    r(["different", "gcMatch", text, options], ["gcOption", 3])
    # Report live payload in KiB. Each heap record is exactly four
    # OpenType glyph IDs (address and three fields). Read the issued
    # address count and subtract each free-list entry, without consuming
    # a free address or crossing a collection point during measurement.
    for_count = "countedHole"
    m.hide(for_count)
    high_water = proj(
        [
            (
                ["H", free],
                [(1, a.change({k: [k, "bus." + n] for k, n in zip(free, INTEGERS)}))],
            )
        ]
    )
    hole = proj([(["H", vacant], [(1, a.change({vacant: [for_count, "bus.true"]}))])])
    r(["gcCount", INTEGERS], ["gcHole", "?", 2], after=[hole, copy, drop])
    r(
        ["gcHole", "true", INTEGERS[1:]],
        ["gcCount", (3, rename(INTEGERS[1:], INTEGERS[:-1]))],
    )
    r(["gcHole", "?", INTEGERS], ["gcPutBack", "gcKiB", 3])
    r(["gcPutBack"], [], after=each(for_count, const([for_count], vacant), "gcPutBack"))
    from arithmetic import VALUES

    unit = 1024 // (4 * 2)
    kilobytes = {}
    for i in range(len(free)):
        j = i
        scale = 0
        while j % 2 == 0 and scale < 7:
            j //= 2
            scale += 1
        kilobytes[INTEGERS[i]] = (
            ["decimalValue", INTEGERS[0], INTEGERS[i // unit]]
            if scale == 7
            else ["dyadic", INTEGERS[j], VALUES[scale - 7]]
        )
    r(["gcKiB", list(kilobytes)], ["new", (2, kilobytes), "got"])
    for i, op in enumerate(GC_OPTIONS):
        match = ["sameValue", "gcMatch", text, *options[i:]]
        if op in ("restart", "stop"):
            mode = running if op == "restart" else stopped
            r(match, ["got", NUM[0]], after=[proj([(["H", modes], [(1, const(modes, mode))])])])
        elif op == "isrunning":
            r(match, ["got", "?"], after=[status, copy, drop])
        elif op == "count":
            r(match, ["gcCount", "?"], after=[high_water, copy, drop])
        elif op == "step":
            r(match, ["gcStep", "got", "true"], after=[pause])
        elif op in ("incremental", "generational"):
            j = int(op == "generational")
            r(
                match,
                ["gcChange", "?", names[j]],
                after=[gc_mode(policy[j]), copy, drop],
            )
        elif op == "collect":
            r(match, ["gcExplicit"])
        else:
            r(match, ["unsupported.gcOption", op])
    for n in names:
        r(["gcChange", n, n], ["got", n])
    r(["gcChange", names, names[1]], ["gcMajor", "got", 2], after=[pause])
    r(["gcChange", names, names[0]], ["gcDiscardOld", "got", 2])
    r(["gcOption", text], ["raise", "invalidOptionError"])
    r(["gcExplicit"], ["gcMajor", "got", NUM[0]], after=[pause])
    r(["gcRoots"], ["gcVisit", "?"], after=[proj(save_roots), copy, drop])
    # The page selector borrows the entire selected bank for a single
    # access. Queue an address as a tagged field before the next visit
    # can restore provisional selections in a different column.
    pending = "queuedAddress"
    m.hide(pending)
    enqueue = a.change({g: [pending, s] for g, s in zip(selected, slots)})
    queue = proj([(["H", selected], [(1, enqueue)])])

    r(["gcOlder", PTR], ["gcMinor"], [indirect], [queue])
    r(["gcVisit", PTR], ["gcRoots"], [indirect], [queue])
    r(["gcVisit", "?"], ["gcUnmask", "gcWalk"])
    r(["gcUnmask"], [], after=[*each(masks, bring_back, "gcUnmask")])
    scan_fields = a.context(
        [
            (
                [pending, slots, stored, stored, stored],
                [
                    (4, mark),
                    (3, mark),
                    (2, mark),
                    (1, ch(slots, reusable)),
                    (0, const([pending], [])),
                ],
            )
        ],
        visible=[pending, *stored],
    )
    scan = proj([(["H", pending], [(1, scan_fields)])])
    r(
        ["gcWalk"],
        ["gcCell", "?3", "?2", "?", "gcEnd"],
        after=[scan, drain[0], promote("?2"), drain[1], promote("?3"), drain[2]],
    )
    r(["gcCell", PTR], ["gcCell"], [indirect], [queue])
    ptr_set = set(PTR)
    r(["gcCell", [g for g in DATA if g not in ptr_set]], ["gcCell"])
    r(["gcCell", "gcEnd"], ["gcWalk"])
    r(["gcCell", "?", "?", "?", "gcEnd"], ["gcSweep", "gcAge", "gcRestore"])
    release_slot = a.change({g: [vacant, s] for g, s in zip(tag, slots)})
    erase = discard
    sweep = a.context(
        [([tag, stored, stored, stored], [(3, erase), (2, erase), (1, erase), (0, release_slot)])],
        visible=tag + stored,
    )
    r(["gcSweep"], [], after=[*each(tag, sweep, "gcSweep")])
    age = a.change({g: [old, ref, t] for g, ref, t in zip(reusable, old_refs, tag)})
    r(["gcAge"], ["gcPromote", "?"], after=[get_mode, copy, drop])
    r(["gcPromote", names[0]], ["gcLive"])
    r(["gcPromote", names[1]], ["gcMature"])
    r(["gcMature"], [], after=each(reusable, age, "gcMature"))
    r(["gcLive"], [], after=[*each(reusable, ch(reusable, tag), "gcLive")])
    r(["gcRestore"], [], after=[resume])
    r(["gcRetry"], ["gcResume", "?"], after=[alloc, copy, drop])
    r(["gcResume", PTR], ["allocated", 2])
    r(["gcResume", "?"], ["heapFull"])
    # Keep the new reference for the caller on a separate stack.
    refs, getref = register("result", PTR)
    cont = [
        "copyTail",
        "copyJoin",
        "fmtClose",
        "fmtStringValue",
        "fmtClipped",
        "rndLeft",
        "rndRight",
        "fmtAdd",
        "fmtJoin",
        "fmtQJoined",
        "addressString",
        "fmtDigits",
        "fmtDecimal",
        "got",
        "let",
        "set",
        "replay",
        "final",
        "bind",
        "fieldsDone",
        "nextField",
        "firstValue",
        "secondValue",
        "ignore",
        "record",
        "restTable",
        "restHead",
        "collectRest",
        "collectPack",
        "packFields",
        "packedString",
        "collectList",
        "returnTable",
        "packedPrefix",
        "prefixNext",
        "prefixCharNext",
        "converted",
        "foldText",
        "moreChars",
        "charLink",
        "chunkPair",
        "buildName",
        "withEnv",
        "readerConcat",
        "partAdded",
        "badPartAt",
        "badPartIndex",
        "badPartTail",
        "badPartError",
        "lowerTriple",
        "upperTriple",
        "endPart",
        "globals",
        "globalList",
        "baseField",
        "globalMessage",
        "badClosing",
        "closeFailure",
        "constMessage",
        "finishDiagnostic",
        "rangeErrorEnd",
        "badCallMid",
        "badCallSuffix",
        "badCallEndMsg",
        "undeclaredName",
        "errorLocation",
        "lineLeader",
        "linePrefix",
        "lineMessage",
        "globalError",
        "moduleList",
        "packageHead",
        "packagePaths",
        "moduleReady",
        "freeze",
        "parkFrame",
        "moreFreeze",
        "upFrame",
        "delimiterUnit",
        "newIterator",
        "nativeField",
        "scriptField",
        "callerKind",
        "nativeOptions",
        "infoNameTag",
        "infoCount",
        "infoVararg",
        "infoHead",
        "traceInit",
        "traceStart",
        "aliasMeta",
        "aliasEnv",
        "newLoop",
        "modfPart",
        "subJoin",
        "subJoined",
        "subKept",
        "subReturn",
        "subWhole",
        "rxBuild",
        "rxGroup",
        "rxPushed",
        "rxSpan",
        "rxOrdered",
        "rxAfter",
        "rxCloseSet",
        "rxTrailingDash",
        "rxSetDone",
        "rxList",
    ]
    # A lazy base record initially points to itself. This lets iteration
    # expand it in place without redirecting aliases or losing overrides.
    r(
        ["allocated", PTR, "nil", "baseSlot", "nil", "globalList"],
        [(2, refs), (2, address), (2, store), store["baseSlot"], store["nil"], 6, "?"],
        after=getref,
    )
    r(
        ["allocated", PTR, DATA, DATA, DATA, cont],
        [(2, refs), (2, address), (3, store), (4, store), (5, store), 6, "?"],
        after=getref,
    )
    # Stack values are returned to continuations without moving the data.
    for k in cont:
        r(["done", VAL, k], [k, 2])

    # Statements and binding. A definition captures the current environment
    # pointer. The call site supplies independent parameter/local cells.
    from closing import closing
    from tables import assignment_continuations

    closing(m, look, take, register, promote)
    assignment_continuations(m, COUNT, look, register, promote)
    r(["stmt", "moreGlobals"], ["globalResults"])
    look(["stmt"], ["statement"])
    from labels import JUMPS, forward_jumps

    forward_jumps(m, look, take, remove, jump, env, getenv)

    r(["statement", LABELS], ["stmt"], [take])
    # Leaving a binding changes the active head only. A closure which
    # captured the old cell still sees it after a backward jump.
    r(["statement", "jumpLocal"], ["dropLocal", "?"], [take], getenv)
    r(["dropLocal", PTR], ["read", 2, "jumpParent"])
    r(["jumpParent", ENV, VAL, NAMES], [(2, env), "stmt"])
    for branch, go in zip(JUMPS, jump(LABELS)):
        r(["statement", branch], ["stmt"], after=[remove, go])
    r(["statement", ["lp", "statementParen"]], ["expr", "group", "ignore"], [take])
    r(["statement", "semi"], ["stmt"], [take])
    # Non-UI chunks can reach EOF without producing a display list.
    r(["statement", "eof", "got"], ["exitList", COUNT[0], "got"])
    r(["statement", "eof", "main"], ["chunk.done"])
    r(["statement", IF], ["expr", "test", 2], [take])
    # File chunks may declare a default policy and explicit writable
    # globals. A declaration without an initializer only creates an alias.
    look(["statement", "global"], ["globalDecl"], [take])
    r(["globalDecl", "mul"], ["stmt"], [take])
    r(["globalDecl", SPELL["none"]], ["stmt"], [take])
    look(["globalDecl", "lt"], ["attribute"], [take])
    look(["attribute", SPELL["const"]], ["bracket"], [take])
    look(["bracket", "gt"], ["defaultGlobal"], [take])
    m.hide("constGlobals")
    r(["defaultGlobal", "mul"], ["constGlobals", "stmt"], [take])
    look(["defaultGlobal", NAMES], ["globalInit", 2, "globalTargets"], [take])
    look(["globalDecl", NAMES], ["globalInit", 2, "globalTargets"], [take])
    # In Lua 5.5 compatibility mode global starts a declaration only
    # before an attribute, '*', name or function. Keep the lookahead
    # for the usual assignment and call parser in every other case.
    r(["globalDecl", TOKENS], ["assign", 2, "global"])
    look(["globalInit", "lt"], ["globalAttribute"], [take])
    look(["globalAttribute", SPELL["const"]], ["globalClose"], [take])
    look(["globalClose", "gt"], ["globalInit"], [take])
    # Explicit globals are lexical aliases to _ENV fields. Evaluate the
    # entire RHS in the previous scope before installing the aliases.
    look(["globalInit", "comma"], ["globalMore"], [take])
    look(["globalMore", NAMES], ["globalInit", 2], [take])
    r(["globalInit", "eq"], ["expr", "tripleInit"], [take])
    r(["globalInit", TOKENS], ["declareGlobals"])
    r(["declareGlobals", NAMES], ["binding", "?", "globalRef", 2, "declareGlobals"], after=getenv)
    r(["declareGlobals", "globalTargets"], ["stmt"])
    r(["binding", ENV, "globalRef", NAMES], ["new", 2, 3, 4, "bind"])
    r(["globalResults", VAL], ["globalValue", "?", 2], after=register("resultName", NAMES)[1])
    global_slot, global_read = register("lookupKey", NAMES)
    r(
        ["globalValue", NAMES, VAL],
        [
            "binding",
            "?",
            "globalRef",
            2,
            "globalAlias",
            "readBinding",
            2,
            "initializeGlobal",
            2,
            3,
            "moreGlobals",
        ],
        after=getenv,
    )
    # Initialization is checked at run time, after RHS evaluation. Even
    # false counts as an existing definition. An error must discard the
    # pending declaration names before the caller can catch it.
    r(
        ["got", "nil", "initializeGlobal", NAMES, VAL],
        ["globalAlias", (4, global_slot), "set", 5, "?"],
        after=global_read,
    )
    r(
        ["got", VAL, "initializeGlobal", NAMES, VAL],
        ["new", "pair", (4, KEY_STRINGS), "globalPrefix", "globalMessage"],
    )
    r(["globalMessage", PTR], ["new", "pair", "globalSuffix", 2, "globalError"])
    r(["globalError", PTR], ["raise", 2])
    r(["raise", VAL, "initializeGlobal", NAMES, VAL], ["raise", 2])
    r(
        ["raise", VAL, "moreGlobals", VAL],
        ["dropGlobal", 2, "?"],
        after=register("resultName", NAMES)[1],
    )
    r(["dropGlobal", VAL, NAMES], ["raise", 2, "moreGlobals"])
    r(["raise", VAL, "moreGlobals", "endResults", "globalTargets"], ["raise", 2])
    r(["globalResults", "endResults", "globalTargets"], ["stmt"])
    look(["statement", "local"], ["localName"], [take])
    look(["localName", "lt"], ["prefixLocal"], [take])
    look(["prefixLocal", SPELL["const"]], ["prefixLocalClose"], [take])
    look(["prefixLocalClose", "gt"], ["localName"], [take])
    for state in ("pairEq", "tripleEq"):
        look([state, "lt"], [state + "Attr"], [take])
        look([state + "Attr", SPELL["const"]], [state + "Close"], [take])
        look([state + "Close", "gt"], [state], [take])
    look(["localName", NAMES], ["equals", 2], [take])
    look(["equals", "lt", NAMES], ["localAttribute", 3], [take])
    look(["localAttribute", SPELL["const"]], ["finishAttr"], [take])
    look(["finishAttr", "gt"], ["equals"], [take])
    r(["equals", "eq", NAMES], ["expr", "let", 3], [take])
    look(["equals", "comma", NAMES], ["secondName", 3], [take])
    r(["equals", TOKENS, NAMES], ["let", "nil", 3])
    look(["secondName", NAMES, NAMES], ["pairEq", 2, 3], [take])
    r(["pairEq", "eq", NAMES, NAMES], ["expr", "firstValue", 3, 4], [take])
    look(["firstValue", VAL], ["pairComma", 2])
    r(["pairComma", "comma"], ["expr", "secondValue"], [take])
    r(["pairComma", TOKENS], ["secondValue", "nil"])
    # Both right-hand sides see the old lexical environment.
    # Move the second name through the reverse read port. A separate
    # expansion for each possible name would cost one lookup per name.
    target_name, get_name = register("target", NAMES)
    r(
        ["secondValue", VAL, VAL, NAMES, NAMES],
        [(2, args), "binding", "?2", 3, (4, target_name), 5, "pairLast", "?"],
        after=[*get_name, promote("?2"), *getenv],
    )
    r(["pairLast", NAMES], ["let", "?", 2], after=getarg)
    look(["statement", BUILTINS], ["builtinCall", 2], [take])
    r(["builtinCall", STRING, BUILTINS], ["call", COUNT[1], 2, 3, "ignore"], [take])
    r(["builtinCall", ["lp", "lb"], BUILTINS], ["got", 3, "ignore"])
    r(["ignore", VAL], ["stmt"])
    look(["statement", NAMES], ["assign", 2], [take])
    r(["assign", "colon", NAMES], ["readBinding", 3, "ignore"])
    r(["assign", ["lp", "lb", "chunkString", *STRING], NAMES], ["readBinding", 3, "ignore"])
    r(["assign", "eq", NAMES], ["expr", "set", 3], [take])
    r(["statement", "return"], ["expr", "ret"], [take])
    r(["statement", END], ["exitList", COUNT[0]])
    r(["let", VAL, NAMES], ["new", "?", 2, 3, "bind", "stmt"], after=getenv)
    # Bindings are (parent, value, name). Environment is restored immediately
    # after peeking it, except when installing a new head.
    r(["binding", ENV, VAL, NAMES], ["new", 2, 3, 4, "bind"])
    r(["bind", PTR], [(2, env)])
    for mode in ["readBinding", "set"]:
        r([mode], ["envRead", "?", mode], after=getenv)
    # Most links lead straight to another ordinary binding. Enter the
    # next read here, without redispatching through the root check.
    parents = [p for p in PTR if p != outer]
    r(["envRead", parents], [(2, env), "read", 2, "found", 2])
    r(["envRead", ENV], [(2, env), "find", 2])
    # The implicit root cell is still a real, visible debug upvalue.
    # Bypass its heap read while there is no lexical _ENV, no loaded
    # environment and no possible debug write or alias to that cell.
    fast_root = proj(
        [
            (
                ["H", "plainOuter", "findOuter", outer],
                [(3, a.change({outer: "nil"})), (2, a.change({"findOuter": "find"}))],
            )
        ]
    )
    r(["find", outer], ["findOuter", 2], after=[fast_root])
    r(["findOuter", outer], ["read", 2, "found", 2])
    r(["find", PTR], ["read", 2, "found", 2])
    # Resolve the built-in only after trying all lexical bindings.
    from modules import modules

    modules(m, register, promote)
    builtin = {SPELL[s]: s for s in BASE}
    r(["defaultValue", list(builtin)], ["got", (2, builtin)])
    global_key, read_key = register("target", NAMES)
    global_address, read_address = register("target", PTR)
    # The global pointer is a single registry slot. Reuse its address
    # alphabet so that increasing heap size does not duplicate this bank.
    global_mark = "rootSlot"
    m.hide(global_mark)
    registry = ["library." + p for p in PTR]
    global_pointer = {p: [global_mark, mark] for p, mark in zip(PTR, registry)}
    get_root = a.context(
        [
            (
                [global_mark, registry],
                [(1, ch(registry, ["bus." + p for p in PTR])), (0, const([global_mark], []))],
            )
        ],
        visible=[global_mark, *registry],
    )
    get_globals = [proj([(["H", global_mark], [(1, get_root)])]), copy, drop]

    defaults = [*builtin, *(SPELL[s] for s in LIBRARIES)]
    r(["find", "nil", "readBinding", defaults], ["checkGlobal", "?", 4], after=get_globals)
    r(["checkGlobal", "?", defaults], ["defaultValue", 3])
    r(["checkGlobal", PTR, defaults], ["globals", 2, "globalRead", 3])
    r(["seekEntry", "nil", defaults, "globalLoaded"], ["defaultValue", 3])
    r(["find", "nil", "readBinding", "_ENV"], ["globals", "?"], after=get_globals)
    r(["globals", "?"], ["new", "nil", "baseSlot", "nil", "globalList"])
    r(["globalList", PTR], ["new", "table", 2, NUM[0], "globals"])
    r(
        ["globals", PTR, "globalRead", NAMES],
        [(2, global_pointer), "indexed", "?", 2, (4, global_key), "globalLoaded"],
        after=read_key,
    )
    r(["globals", PTR, "globalWrite", VAL, NAMES], [(2, global_pointer), "globalStore", 2, 4, 5])
    r(
        ["globalStore", PTR, VAL, NAMES],
        ["writeIndex", (2, global_address), 3, 4, "?", "stmt"],
        after=read_address,
    )
    r(["globals", PTR], [(2, global_pointer), "got", 2])
    # The uncalled root chunk has no arguments. A loaded or explicitly
    # invoked chunk binds its own argument table before the same lookup.
    r(["find", "nil", "readBinding", "varargsRef", "expandArgs"], ["received", COUNT[0]])
    r(["find", "nil", "readBinding", NAMES], ["globals", "?", "globalRead", 4], after=get_globals)
    r(["find", "nil", "set", VAL, NAMES], ["globals", "?", "globalWrite", 4, 5], after=get_globals)

    # Resolve a free name in two steps. The first walk must still see
    # locals *outside* a shadowing _ENV. Only a miss or an explicit
    # global declaration starts the walk to the nearest _ENV upvalue.
    # Install the base table in a single substitution before the first
    # allocation. All fields are ordinary records, including the circular
    # _G link. Programs that cannot observe this table retain the lazy path.
    initial = [tag[0], store["table"], store[PTR[len(fields)]], store[NUM[0]]]
    for i, (value, key) in enumerate(fields, 1):
        parent = PTR[i - 1] if i > 1 else "nil"
        initial.extend([tag[i], store[value], store[key], store[parent]])
    # The main function and its _ENV are ordinary rooted heap records,
    # just like a loaded chunk and its outer cell. Only a source that can
    # access the environment needs the eager form. Use the actual address
    # for the debug table, so calls and setupvalue share the same cell.
    main_alloc = proj([(["H", free[0]], [(1, a.change({free[0]: free[len(fields) + 3]}))])])
    bind_main = proj([(["H", env["nil"]], [(1, a.change({env["nil"]: env[outer]}))])])
    r(
        ["startEnvironment"],
        [
            *initial,
            *global_pointer[PTR[0]],
            tag[len(fields) + 1],
            store["nil"],
            store[PTR[0]],
            store["_ENV"],
            tag[len(fields) + 2],
            store["closure"],
            store[outer],
            store["mainEntry"],
            registry[len(fields) + 2],
            "stmt",
        ],
        before=[main_alloc, bind_main],
    )

    r(["startGlobals"], ["plainOuter", "startEnvironment"])
    # Overrides precede this immutable suffix, so an interned key can
    # index it directly. Computed keys and next still walk the real chain.
    # Dynamic code may be the first reference to _ENV, long after
    # globals have been assigned. Resolve interned fields immediately.
    # A computed key or iteration needs the actual linked field list.
    r(["entry", PTR, "baseSlot", "nil", "_G"], ["globals", "?"], after=get_globals)
    r(["entry", PTR, "baseSlot", "nil", "_VERSION"], ["got", "luaVersion"])
    r(["entry", PTR, "baseSlot", "nil", defaults], ["defaultValue", 5])
    r(["entry", PTR, "baseSlot", "nil", NAMES], ["got", "nil"])
    for op in ("entry", "pairCell"):
        r([op, PTR, "baseSlot", "nil"], ["baseField", "nil", NUM[0], 2, op])
    for i, (value, key) in enumerate(fields[:-1]):
        r(["baseField", ENV, NUM[i]], ["new", value, key, 2, "baseField", NUM[i + 1]])
    r(
        ["baseField", PTR, NUM[len(fields) - 1], PTR],
        ["attachBase", "?", 2, 4, (4, global_address)],
        after=read_address,
    )
    r(["attachBase", PTR, PTR], ["linkBase", 2, "?", 3], after=get_globals)
    r(
        ["linkBase", PTR, PTR, PTR, PTR],
        ["replace", 2, (3, global_pointer), 3, "baseSlot", 4, "read", 5],
    )
    r(["entry", PTR, "baseSlot", PTR, "_G"], ["got", 2])
    r(["entry", PTR, "baseSlot", PTR, "_VERSION"], ["got", "luaVersion"])
    r(["entry", PTR, "baseSlot", PTR, defaults], ["defaultValue", 5])
    r(["entry", PTR, "baseSlot", PTR, NAMES], ["got", "nil"])
    r(["entry", PTR, "baseSlot", PTR], ["entry", 2, "_G", 4])
    r(["pairCell", PTR, "baseSlot", PTR], ["pairCell", 2, "_G", 4])
    libraries = [*libraries, SPELL["pi"], SPELL["mininteger"], SPELL["maxinteger"]]
    global_slot_values, read_slot_values = register("target", DATA)
    r(
        ["entry", "libraryField", libraries, ENV, [*VAL, *NAMES, *FIELDS, "metaSlot"]],
        ["compare", 3, "?", "matchLibrary", 3, 4, 5, (5, global_slot_values)],
        after=read_slot_values,
    )
    r(["different", "matchLibrary", libraries, ENV, DATA], ["seekEntry", 4, 5])
    r(["sameValue", "matchLibrary", libraries, ENV, DATA], ["library", 3, "matchedLibrary", 4, 5])
    r(["got", PTR, "matchedLibrary", ENV, DATA], ["sameValue", "matched", 2, 4, 5])
    r(["pairCell", "libraryField", libraries, ENV], ["library", 3, "nextLibrary", 3, 4])
    r(["got", PTR, "nextLibrary", libraries, ENV], ["pairCell", 2, 4, 5])
    # Explicit globals in loaded code may have an _ENV even if the
    # caller has none. Search the lexical chain at the point of use,
    # falling back to the root only when the chain has ended.
    r(["find", "nil", "lookupEnvironment"], ["find", "nil"])
    r(["found", ENV, VAL, "_ENV", PTR, "lookupEnvironment"], ["useEnvironment", 3])
    for n in NAMES:
        r(["found", ENV, VAL, n, PTR, "readBinding", n], ["got", 3])
        r(["found", ENV, VAL, n, PTR, "set", VAL, n], ["update", 2, 5, 7, 8])
        r(["found", ENV, "globalRef", n, PTR, "readBinding", n], ["globalAlias", "readBinding", 7])
        r(["found", ENV, "globalRef", n, PTR, "set", VAL, n], ["globalAlias", "set", 7, 8])
    # Keep every binding probe local to the stack. Invoking a projection
    # here would route every ordinary variable lookup through the head
    # and scan intervening heap records even when _ENV is never used.
    r(["found", "nil", VAL, "_ENV", PTR], ["beginEnvironment"])
    r(["found", parents, [*VAL, "globalRef"], NAMES, PTR], ["read", 2, "found", 2])
    r(["found", ENV, [*VAL, "globalRef"], NAMES, PTR], ["find", 2])
    # Only a lexical _ENV can redirect an explicit global. Probe for
    # stored names first, including bindings created by load. An unrelated
    # binding just costs a walk, which still checks the exact parent chain.
    environment = a.change({"find": "resolveAlias"})
    probe = a.context(
        [
            (["find"], [(0, environment)], [store["_ENV"]], []),
            (["find"], [(0, environment)], [], [store["_ENV"]]),
        ],
        visible=["find", store["_ENV"]],
    )
    explicit = proj([(["H", "find"], [(1, probe)])], visible=["plainOuter"])
    r(["globalAlias"], ["find", "nil"], after=[explicit])
    r(["resolveAlias", "nil"], ["beginEnvironment"])
    r(["beginEnvironment"], ["envRead", "?", "lookupEnvironment"], after=getenv)
    # The original table owns the lazy built-ins. An alias of it must
    # observe the same defaults, even after the chunk replaces _ENV.
    r(["useEnvironment", PTR], ["initialTable", "?", 2], after=get_globals)
    r(["initialTable", "?", PTR], ["environmentType", 3])
    r(["initialTable", PTR, PTR], [(2, global_pointer), "compare", 2, 3, "isInitial", 3])
    r(["sameValue", "isInitial", PTR], ["find", "nil"])
    r(["different", "isInitial", PTR], ["environmentType", 3])
    r(["useEnvironment", VAL], ["environmentType", 2])
    r(["environmentType", VAL], ["call", COUNT[1], 2, "type", "environmentValue", 2])
    from machine import reorder

    move = reorder(m, *register("target", DATA), promote)
    move(["got", "kind.table", "environmentValue", PTR, "readBinding", NAMES], ["metaRead", 6, 4])
    move(
        ["got", "kind.table", "environmentValue", PTR, "set", VAL, NAMES],
        ["metaWrite", 6, 7, 4, "stmt"],
    )
    scalar = {"kind." + k.split(".")[1]: k for k in ERRORS if k.startswith("indexError.")}
    saved, fetch_value = register("target", VAL)
    r(
        ["got", list(scalar), "environmentValue", VAL],
        [
            "call",
            COUNT[1],
            "?",
            "debug.getmetatable",
            "scalarEnvironment",
            (2, scalar),
            4,
            (4, saved),
        ],
        after=fetch_value,
    )
    for mode, op, tail in [
        ("readBinding", "__index", [NAMES]),
        ("set", "__newindex", [VAL, NAMES]),
    ]:
        r(
            ["got", "nil", "scalarEnvironment", list(scalar.values()), VAL, mode, *tail],
            ["raise", 4],
        )
        r(
            ["got", PTR, "scalarEnvironment", list(scalar.values()), VAL, mode],
            ["indexed", op, 2, "scalarHandler", 4, 5, mode],
        )
        r(["got", "nil", "scalarHandler", list(scalar.values()), VAL, mode, *tail], ["raise", 4])
    move(
        [
            "got",
            [*PTR, *BUILTINS],
            "scalarHandler",
            list(scalar.values()),
            VAL,
            "readBinding",
            NAMES,
        ],
        ["got", 2, "getHook", 7, 5],
    )
    move(
        ["got", [*PTR, *BUILTINS], "scalarHandler", list(scalar.values()), VAL, "set", VAL, NAMES],
        ["got", 2, "setHook", 8, 5, 7, "stmt"],
    )
    target, get_target = register("target", PTR)
    r(
        ["update", ENV, PTR, VAL, NAMES],
        ["replace", "?", 2, (3, target), 4, 5, "stmt"],
        after=get_target,
    )

    # On a tail or metatable call, save the call-site kind on the
    # continuation itself, beside its return marker. This field belongs
    # to the suspended Lua frame and travels through coroutine.yield.
    for i, c in enumerate(RESULTS):
        r(["received", c, *([VAL] * i), CALL_SITE], ["received", c, *range(3, i + 3)])
    # An open list is (length, table). Fresh constructor results
    # still carry (table, length) until the n field has been written.
    snapshot = [[*SIGNED, *PTR], PTR]
    for tag, cells in (
        ("got", [VAL]),
        ("raise", [VAL]),
        ("spread", snapshot),
        ("freshList", [PTR, INTEGERS]),
        ("linkedResult", [PTR, INTEGERS, *snapshot]),
    ):
        r([tag, *cells, CALL_SITE], [tag, *range(2, 2 + len(cells))])
    # Capture inspection shares the execution cursors with the text loader.
    from inspect_up import visit as inspect_captures

    inspect_captures(
        m, register, promote, take, push, pop, remove, enter, look, copy, drop, main_function
    )

    from loading import loader

    loader(
        m,
        register,
        promote,
        take,
        push,
        pop,
        remove,
        getenv,
        registry,
        copy,
        drop,
        invalidate_outer,
    )
    look(["expr"], ["atom"])
    r(["atom", [*STRING, *INTEGERS, *BUILTINS, *CONSTANTS]], ["got", 2], [take])
    r(
        ["atom", [*END, *ELSE, *FI, *UNTIL, *NEXT, "endDo", "semi", "eof"], "ret"],
        ["exitList", COUNT[0]],
    )
    r(["atom", NAMES], ["envRead", "?", "readBinding", 2], [take], getenv)
    r(["atom", "lb"], ["fields", "nil", "table", NUM[0]], [take])
    r(["atom", "lp"], ["expr", "group"], [take])
    for f, j in zip(FUN, skip):
        r(["atom", f], ["capture", "?", f], after=[remove, j, *getenv])
    r(["capture", ENV, FUN], [(2, env), "new", "closure", 2, 3, "got"])
    from arithmetic import numbers
    from binary import integers
    from coercion import conversions
    from loops import loops
    from meta import operators
    from order_array import sort_types
    from words32 import wide

    sort_types(m, register, promote)
    route = operators(m, register, promote, args)
    from nonfinite import nonfinite

    nonfinite(m, register)
    integers(m, register)
    conversions(m, register)
    wide(m, look, take, register, promote)
    numbers(m, take, register, look, promote)
    r(
        [
            "numberType",
            [
                "table",
                "closure",
                "pair",
                "string",
                "identityString",
                "delimited",
                "repetition",
                "thread",
                "wrappedThread",
                "asleep",
                "dead",
                "busy",
                "iterFirst",
                "iterNext",
            ],
            DATA,
            DATA,
        ],
        ["got", "nil"],
    )
    loops(m, look, take, jump, remove, env, getenv, register, promote)
    from results import unpack, variadic

    variadic(m, look, take, args, getarg, getenv, [copy, drop])

    unpack(m, register, promote)
    from runs import runs
    from tables import concatenate, enumerate_table, range_move, shift_sequence

    enumerate_table(m, register, promote)
    range_move(m, register, promote, route)

    runs(m, register, promote)
    shift_sequence(m, register, promote)

    concatenate(m, register, promote)
    r(["got", [*INTEGERS, *PTR], "byteCarry"], ["add", 2, INTEGERS[-1], "lastByte"])
    r(["got", [*INTEGERS, *PTR], "lastByte"], ["add", 2, INTEGERS[1]])
    # Resolve a repetition's own count before the outer multiply.
    # Shared concatenations and repeated substrings can nest.
    move(
        ["sizeOf", "repetition", INTEGERS, PTR, PTR], ["read", 4, "sizeOf", 4, "multiplyLength", 3]
    )
    move(["sizeOf", "repetition", INTEGERS, STRING, PTR], ["countBytes", 4, "multiplyLength", 3])
    size = [*INTEGERS, *PTR]
    move(["got", size, "lengthRest", PTR], ["read", 4, "sizeOf", 4, "lengthSum", 2])
    r(["got", size, "lengthSum", size], ["add", 2, 4])
    r(["got", [*INTEGERS, *PTR], "multiplyLength", INTEGERS], ["mul", 2, 4])
    r(["got", PTR, "bareArg"], ["call", COUNT[1], 2])
    r(
        ["got", "nil", "lastIndex", INTEGERS[1:], PTR],
        ["tableLength", (4, rename(INTEGERS[1:], INTEGERS[:-1])), 5],
    )
    r(["got", "nil", "checkBorder", INTEGERS, PTR], ["got", 4])
    r(
        ["got", VAL, "checkBorder", INTEGERS[:-1], PTR],
        ["borderAbove", (4, rename(INTEGERS[:-1], INTEGERS[1:])), 5],
    )
    r(["got", VAL, "lastIndex", INTEGERS, PTR], ["borderAbove", 4, 5])
    callers, getcaller = register("caller", ENV)
    from threads import threads

    threads(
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
    )
    from order_array import order_array

    order_array(m, register, promote, route)
    from formatting import formatting

    formatting(m, register, promote)
    from runes import codes, intervals, offsets

    intervals(m, register, promote)
    offsets(m, register, promote)
    codes(m, register, promote, look, take)
    from strings import char_results

    char_results(m, register, promote)
    from meta import meta

    meta(m, register, promote, remove, pop, env, getenv, getcaller)
    r(["got", VAL, "globalLoaded"], ["got", 2])
    callable_values = [*BUILTINS, *PTR]
    look(["got", callable_values, "methodReceiver", PTR], ["openMethod", 2, 4])
    r(["got", PTR, "bareMethod", VAL, callable_values], ["call", COUNT[2], 2, 4, 5])
    r(
        ["openMethod", "lp", callable_values, PTR],
        ["arguments", COUNT[1], "?", 3, (4, target)],
        [take],
        get_target,
    )
    patterns(m, register, promote, *register("text", [*BYTES, "close"]))
    r(["got", "nil", "basicDot", VAL], ["unsupported.index", 4])
    look(["got", PTR, "basicDot", VAL], ["basicName", 2, 4], [take])
    from random_words import random_words

    random_words(m, register, promote)
    from strings import wide_repetition

    wide_repetition(m, register, promote)
    from results import sparse_results

    sparse_results(m, look, take, env, getenv, getcaller, register, remove, pop, promote)
    # print calls tostring separately for each argument. Handle the
    # continuation before falling back to ordinary expression parsing.
    r(["got", VAL, "logPiece"], ["print", 2, "text.close", "emitLog"])
    # Lua converts the next argument before writing its separator.
    # A failing __tostring leaves only completed fields in the log.
    r(["got", VAL, "logField"], ["logTab", "print", 2, "text.close", "emitLog"])
    look(["got", VAL], ["post", 2])
    r(["post", STRING, [*BUILTINS, *PTR]], ["call", COUNT[1], 2, 3], [take])
    receiver, read_receiver = register("subject", [*STRING, *PTR])
    look(["post", list(METHODS), [*STRING, *PTR]], ["methodCall", 2, 3], [take])
    r(
        ["methodCall", "lp", list(METHODS), [*STRING, *PTR]],
        ["arguments", COUNT[1], "?", (3, METHODS), (4, receiver)],
        [take],
        read_receiver,
    )
    for stage, names, owner, method in [
        ("openMethod", callable_values, PTR, 3),
        ("methodCall", list(METHODS), [*STRING, *PTR], (3, METHODS)),
    ]:
        for token, prefix in [
            (STRING, ["call", COUNT[2], 2]),
            ("lb", ["fields", "nil", "table", NUM[0], "bareMethod"]),
        ]:
            r(
                [stage, token, names, owner],
                [*prefix, "?", method, (4, receiver)],
                [take],
                read_receiver,
            )
    look(["post", "colon", PTR], ["namedMethod", 3], [take])
    r(["namedMethod", MEMBER_NAMES, PTR], ["metaRead", 2, 3, "methodReceiver", 3], [take])
    r(["post", "lp", VAL], ["arguments", COUNT[0], 3], [take])
    r(
        ["post", "lb", [*PTR, *[b for b in BUILTINS if b not in ("Column", "Row")]]],
        ["fields", "nil", "table", NUM[0], "bareArg", 3],
        [take],
    )
    r(["post", "lb", ["Column", "Row"]], ["fields", "nil", 3, NUM[0]], [take])
    from logic import logic
    from tables import tables

    tables(m, look, take, register, get_target, target, promote, COUNT)
    r(["post", ["dot", "ls", "colon"], VAL], ["unsupported.index", 3])
    r(["post", TOKENS, STRING, "lengthOf"], ["countBytes", 3])
    r(["atom", "not"], ["expr", "negate"], [take])
    r(["post", TOKENS, FALSY, "negate"], ["got", "true"])
    r(["post", TOKENS, TRUTHY, "negate"], ["got", "false"])
    for op in OP:
        lower = [
            t
            for t in OP
            if PREC[t] < PREC[op] or (PREC[t] == PREC[op] and op not in ("concat", "power"))
        ]
        if lower:
            r(["post", lower, VAL, op, VAL], [op, 3, 5], after=[route])
    logic(m, look, take, skip, remove)
    r(["post", OP, VAL], ["expr", 2, 3], [take])
    r(["post", TOKENS, VAL, OP, VAL], ["reduce", 3, 4, 5])
    for op in OP:
        r(["reduce", VAL, op, VAL], [op, 2, 4], after=[route])
    from results import results

    results(
        m, look, take, env, getenv, getcaller=getcaller, register=register, remove=remove, pop=pop
    )
    # The terminator is already on the stack. Hand it straight to the
    # caller instead of fetching the very same source token a second time.
    # Consume a completed actual directly when the delimiter is known.
    for c, n in itertools.pairwise(RESULTS):
        r(["post", "comma", VAL, "arg", c], ["expr", "arg", n, 3], [take])
        r(["post", "rp", VAL, "arg", c], ["call", n, 3], [take])
    for continuation, mode in [
        ("test", "decide"),
        ("arg", "argEnd"),
        ("ret", "returnTo"),
        ("group", "closeGroup"),
    ]:
        r(["post", TOKENS, VAL, continuation], [mode, 2, 3])
    r(["post", TOKENS, VAL, "let", NAMES], ["new", "?", 3, 5, "bind", "stmt"], after=getenv)
    r(["post", TOKENS, VAL, "ignore"], ["stmt"])

    r(["post", TOKENS, VAL], ["done", 3])
    r(["closeGroup", "rp", VAL], ["got", 3], [take])
    coercible = [*STRING, *SIGNED, *PTR]
    r(["concat", coercible, coercible], ["new", "pair", 2, 3, "got"])

    # Arguments are evaluated left-to-right, then popped in reverse to a
    # temporary stack. This supports calls nested in argument expressions.
    look(["arguments"], ["nextArg"])
    r(["nextArg", "rp", COUNT[1], VAL, [*BUILTINS, *PTR]], ["call", 3, 4, 5], [take])
    r(["nextArg", "rp", COUNT[0]], ["call", COUNT[0]], [take])
    r(["nextArg", TOKENS], ["atom", 2, "arg"])
    for c, n in itertools.pairwise(RESULTS):
        r(["argEnd", "comma", VAL, c], ["expr", "arg", n, 3], [take])
        r(["argEnd", "rp", VAL, c], ["call", n, 3], [take])
    r(["call", RESULTS[0], "Space"], ["new", "Space", "nil", "nil", "got"])
    r(["call", RESULTS[1], NUM, "Space"], ["new", "Space", 3, "nil", "got"])
    m.hide("assert.pass")
    # Keep an uncaught assertion observable. A protected boundary may
    # sit below intervening Lua frames and their pending close methods.
    protected_assert = proj(
        [
            (
                ["H", "assertBoundary", ["protected", "xprotected", "handling", "coFinish"]],
                [(1, a.change({"assertBoundary": "raise"}))],
            )
        ]
    )
    r(["call", COUNT[0], "assert"], ["raise", "assertValueExpected"])
    r(["failedAssertion", "nil"], ["assertBoundary", "noErrorObject"], after=[protected_assert])
    r(["failedAssertion", VAL], ["assertBoundary", 2], after=[protected_assert])
    r(["assertBoundary", VAL], ["assert.fail", 2])

    for i in range(2, len(RESULTS)):
        tail = [VAL] * (i - 1)
        r(
            ["call", RESULTS[i], *tail, TRUTHY, "assert"],
            ["assert.pass", "received", RESULTS[i], *range(3, i + 3)],
        )
        r(["call", RESULTS[i], *tail, FALSY, "assert"], ["failedAssertion", 1 + i])
    r(["call", COUNT[1], TRUTHY, "assert"], ["assert.pass", "got", 3])
    r(["call", COUNT[1], FALSY, "assert"], ["failedAssertion", "assertDefault"])
    r(["call", COUNT[1], [*CONSTANTS, *coercible], "tostring"], ["new", "string", 3, "nil", "got"])
    r(["call", COUNT[1], VAL, "Text"], ["new", "Text", "body", 3, "got"])
    r(["call", COUNT[2], STYLES, VAL, "Text"], ["new", "Text", 3, 4, "got"])
    r(["call", COUNT[1], PTR, ["Row", "Column"]], ["read", 3, "body", 4])
    for kind in ["Row", "Column"]:
        r(["body", "table", ENV, SIGNED, kind], ["new", kind, 3, "nil", "got"])
    r(["call", COUNT[2], PTR, KEY, "Action"], ["read", 3, "handler", 3, 4])
    # The key may be an interned identifier from pairs, a computed
    # string, or an external field. Recover the exact spelling on the
    # private text bus. The register is drained before handler lookup.
    key_text, next_key_byte = register("text", [*BYTES, "close"])
    key_bytes = {b: k for b, k in zip(BYTES, SINGLE, strict=True) if k in KEY}
    r(
        ["call", COUNT[2], PTR, PTR, "Action"],
        [(3, target), "call", COUNT[1], 4, "type", "actionType", "?", 4],
        after=get_target,
    )
    r(["done", "kind.string", "actionType", PTR, PTR], ["actionString", 4, 5])
    r(["call", COUNT[2], PTR, STRING, "Action"], ["actionString", 3, 4])
    r(
        ["actionString", PTR, [*STRING, *PTR]],
        [(2, target), "print", 3, key_text["close"], "actionByte", "?"],
        after=get_target,
    )
    r(["actionByte"], ["actionStart", "?"], after=next_key_byte)
    r(["actionStart", list(key_bytes)], ["actionEnd", "?", (2, key_bytes)], after=next_key_byte)
    r(
        ["actionEnd", "close", KEY, PTR],
        ["call", COUNT[2], "?", 3, "Action", (4, target)],
        after=get_target,
    )
    actions = bank("action", len(KEY))
    m.hide(actions)
    # Event handlers are roots for the lifetime of the frame. Use the
    # registry's address alphabet, separate from unmarked heap fields.
    handles = {p: "library." + p for p in PTR}
    deliver = a.change({h: [h, refs[p]] for p, h in handles.items()})
    for k, h in zip(KEY, actions):
        r(["handler", "closure", ENV, FUN, PTR, k], [h, (5, handles), "got", k])
    # The entire argument vector has been evaluated. Move its fields
    # to the private stack in one step, keeping the first formal on top.
    for i, c in enumerate(RESULTS):
        target_index = i + 3
        r(
            ["call", c, *([VAL] * i), PTR],
            [
                *((j, args) for j in range(3, target_index)),
                "read",
                target_index,
                "invoke",
                target_index,
                "got",
            ],
        )
    look(
        ["invoke", "closure", ENV, FUN, PTR, "got", "ret"],
        ["maybeTail", 3, 4, 5, INTEGERS[0], "ret"],
    )
    look(
        ["callViaTable", ENV, FUN, PTR, INTEGERS, "ret"],
        ["maybeTail", 2, 3, 4, 5, "ret"],
    )
    plain = rename(INTEGERS[:16], CALL_SITE[:16])
    tail = rename(INTEGERS[:16], CALL_SITE[16:])
    # A pending close in this activation prevents a tail call. The
    # caller's pending closes are separated by the return marker.
    closing_here = proj(
        [(["H", "toClose"], [(1, a.change({"toClose": ["toClose", "bus.true"]}))])],
        visible=["got"],
    )
    r(
        [
            "maybeTail",
            [*END, *ELSE, *FI, *UNTIL, "endDo", "semi", "eof"],
            ENV,
            FUN,
            PTR,
            INTEGERS[:16],
        ],
        ["tailGuard", "?", 3, 4, 5, 6],
        after=[closing_here, copy, drop],
    )
    for guard, site in [("true", plain), ("?", tail)]:
        r(
            ["tailGuard", guard, ENV, FUN, PTR, INTEGERS[:16]],
            ["invoke", "closure", 3, 4, 5, "got", (6, site)],
        )
    r(
        ["maybeTail", TOKENS, ENV, FUN, PTR, INTEGERS[:16]],
        ["invoke", "closure", 3, 4, 5, "got", (6, plain)],
    )
    r(
        ["callViaTable", ENV, FUN, PTR, INTEGERS[:16]],
        ["invoke", "closure", 2, 3, 4, "got", (5, plain)],
    )
    for f, j in zip(FUN, enter):
        r(["invoke", "closure", ENV, f, PTR], ["switch", "?", 3], after=[push, j, *getenv])
    # Surplus arguments cannot be left for another call to consume.
    # Lua would discard them. Clear the scratch stack at the end of the
    # parameter list (the caller has already bound its own arguments).
    argmarks = list(args.values())
    # The arguments are one private stack, separate from the caller.
    # Erase the entire surplus in bounded groups. A nearly empty stack
    # should not scan the full glyph buffer once per possible argument.
    erase_arg = const(argmarks, [])
    batch = 8
    discard_args = [
        proj(
            [
                (["H", *([argmarks] * n)], [(j, erase_arg) for j in range(n, 0, -1)])
                for n in range(batch, 0, -1)
            ]
        )
    ] * ((ARG_SLOTS + batch - 1) // batch)
    # Save the caller and activate the captured chain.
    r(["switch", ENV, ENV], [(2, callers), (3, env), "argsOpen"])
    look(["argsOpen"], ["argsLP"])
    look(["argsLP", "lp"], ["formal"], [take])
    r(["formal", "rp"], ["stmt"], [take], discard_args)
    r(["formal", NAMES], ["param", "?", 2], [take], getarg)
    r(["param", "?", NAMES], ["new", "?", "nil", 3, "bind", "moreParams"], after=getenv)
    r(["param", VAL, NAMES], ["new", "?", 2, 3, "bind", "moreParams"], after=getenv)
    look(["moreParams"], ["formalSep"])
    look(["formalSep", "comma"], ["formal"], [take])
    r(["formalSep", "rp"], ["stmt"], [take], discard_args)
    look(["ret", VAL], ["returnTo", 2])
    r(["returnTo", "semi", VAL], ["ret", 3], [take])
    # A return exits all active arms of this invocation. The caller
    # stack, not the intervening block environments, supplies the new head.
    r(
        ["returnTo", [*ELSE, *FI], VAL, "block", ENV, "got"],
        ["discard", "?", 3, "got"],
        after=[remove, pop, *getenv],
    )
    r(["returnTo", [*ELSE, *FI], VAL, "block", ENV], ["unwind", 3])
    r(["unwind", VAL, "block", ENV], ["unwind", 2])
    r(["returnTo", END, VAL], ["discard", "?", 3], after=[remove, pop, *getenv])
    r(["unwind", VAL, "got"], ["discard", "?", 2, "got"], after=[remove, pop, *getenv])
    r(["discard", ENV, VAL], ["restore", "?", 3], after=getcaller)
    r(["restore", ENV, VAL, "got"], [(2, env), "got", 3])
    r(["returnTo", "eof", VAL, "got"], ["discard", "?", 3, "got"], after=[remove, pop, *getenv])
    r(["returnTo", "eof", VAL, "main"], ["unwind", 3, "main"])
    # A heap reference can be a string, a number, a table or even a
    # callable object. Invoke it only when the input includes a call
    # port. A bare chunk has no implicit call on its return value.
    m.hide("frameRequest", "directRequest", "directEnd", "directField", ARG_HEADERS)
    # Enter the same ordinary call as an event handler. Arguments lie
    # last to first on the value stack. Match the entire field sequence
    # so a ninth input or a missing terminator cannot invoke a prefix.
    finish_arg = a.change({p: [p, "final"] for p in PTR})
    direct = proj(
        [
            (
                ["H", "returnedRef", PTR, "directRequest", *ARG_HEADERS[:n], "directEnd"],
                [
                    (2, finish_arg),
                    (1, a.change({"returnedRef": ["call", COUNT[n], *reversed(ARG_TEXT[:n])]})),
                ],
            )
            for n in range(len(ARG_HEADERS) + 1)
        ],
        visible=["directField"],
    )
    request = proj(
        [(["H", "returnedRef", "frameRequest"], [(1, const(["returnedRef"], "events"))])]
    )
    r(["unwind", PTR, "main"], ["returnedRef", 2], after=[request, direct])
    r(["returnedRef", PTR], ["chunk.done", 2])
    r(["unwind", VAL, "main"], ["chunk.done", 2])
    # Handler lookup uses the key value, independently of presentation order.
    next_event = proj([(["H", EVENT], [(1, a.change(rename(EVENT, ["bus." + v for v in KEY])))])])
    r(["events", PTR], ["event", "?", 2], after=[next_event, copy, drop])
    r(["event", "?", PTR], ["call", COUNT[0], 3, "final"])
    for k, h in zip(KEY, actions):
        select = proj(
            [
                (
                    ["H", h],
                    [
                        (
                            1,
                            a.context(
                                [([h, list(handles.values())], [(1, deliver)])],
                                visible=[h, *handles.values()],
                            ),
                        )
                    ],
                )
            ]
        )
        r(
            ["event", k, PTR],
            ["call", COUNT[0], "?", "replay", 3],
            after=[select, *getref],
        )
    r(["replay", VAL, PTR], ["events", 3])

    # Each decision is an inert mark in the execution trace. No jumps
    # occur while pairing delimiters or when a closure is constructed.
    for i, alt, enter_else, leave in zip(IF, ELSE, jump(ELSE), jump(FI)):
        yes, no, bypass = [i + suffix for suffix in (".true.then", ".false.else", ".false.skip")]
        m.hide(yes, no, bypass)
        r(["decide", ["then", "thenElse"], TRUTHY, i], [yes, "scope", "?"], [take], getenv)
        r(["decide", "thenElse", FALSY, i], [no, "scope", "?"], after=[remove, enter_else, *getenv])
        r(["decide", "then", FALSY, i], [bypass, "stmt"], after=[remove, leave])
        r(["statement", alt, "block", ENV], ["leave", "?", 4], after=[remove, leave, *getenv])
    r(["scope", ENV], [(2, env), "stmt", "block", 2])
    r(["statement", FI, "block", ENV], ["leave", "?", 4], [take], getenv)
    r(["leave", ENV, ENV], [(3, env), "stmt"])

    from decimal64 import decimal64
    from output import output
    from syntax import syntax

    decimal64(m, register, promote, take)
    syntax(m, look, take, remove, OP, copy, drop)
    # Install the final error destination after all value-list and
    # character conversion continuations have registered their unwind.
    for i, count in enumerate(RESULTS[:-1]):
        r(["raise", VAL, ["logPiece", "logField"], count, *[VAL] * i], ["raise", 2])
    r(["raise", VAL], ["runtime.error.raised", 2])
    return output(m, proj, copy, drop, register, promote) | rename(tagged, SOURCE)
