"""Small integer transducer for native text layout.

Only the entry selectors and operand digits have cmap entries. MultipleSubst
expands a selector into a chain of internal operations. A filtered lookup
sees either that chain, the register file, or the input stream. Nothing
outside the font fetches, interprets or advances this chain.
"""

from machine import bank, rename

N = 128
REGISTERS = 28


def compile_layout(a, out, programs, entries):
    # Internal scratch marks have disjoint lifetimes. After Lua and its
    # output projections finish, reuse non-encoded, metric-free scratch
    # glyphs. The layout dispatcher itself requires a fresh entry marker.
    reserved = set(a.cmap.values()) | set(a.metrics) | set(out)
    pool = iter(
        g for g in list(a.ids) if g not in reserved and g.startswith(("bus", "peek"))
    )
    aliases = {}

    def local(g):
        if g not in aliases:
            aliases[g] = next(pool, g)
        return aliases[g]

    def names(group, n=N):
        values = bank("layout." + group, n)
        if group != "i":
            values = [local(g) for g in values]
        for g in values:
            a.gid(g)
        return values

    # Signed 14-bit words, little endian. One accumulator, a register
    # window, two temporarily selected digits and a carry.
    low, high, reg, lo, hi, carry, stream = map(
        names, ("l", "h", "r", "x", "y", "c", "i")
    )
    a.cmap.update(enumerate(stream, 0xF9000))
    head, run = "layout.head", "layout.run"

    def select(rules, *visible):
        return a.context(
            rules, visible=[head, *(g for group in visible for g in group)]
        )

    def step(inputs, actions, *extra):
        visible = [x if isinstance(x, list) else [x] for x in inputs]
        return select([([head, *inputs], actions)], *visible, *extra)

    def digits(i):
        return [low[i % N], high[i // N % N]]

    def change(src, dst):
        return a.change(rename(src, dst))

    # Sign-preserving shifts. A modulo addition uses two smaller
    # translations per digit. A low-digit overflow survives both.

    clear = step(
        [low, high],
        [
            (1, a.change(dict.fromkeys(low, low[0]))),
            (2, a.change(dict.fromkeys(high, high[0]))),
        ],
    )
    inc = change(high, high[1:] + high[:1])
    propagate = step([carry, high], [(1, change(carry, low)), (2, inc)])
    increment = step([low], [(1, change(low, low[1:] + carry[:1]))])
    invert = step(
        [low, high], [(1, change(low, low[::-1])), (2, change(high, high[::-1]))]
    )
    half = select(
        [
            (
                [head, low, high[bit::2]],
                [
                    (1, change(low, [low[i // 2 + bit * 64] for i in range(N)])),
                    (
                        2,
                        change(
                            high,
                            [high[(i if i < 64 else i - N) // 2] for i in range(N)],
                        ),
                    ),
                ],
            )
            for bit in (0, 1)
        ],
        low,
        high,
    )

    def add_digit(dst, src, overflow):
        domain = dst + (carry if overflow else [])

        def plus(n):
            return change(
                domain,
                [
                    (carry if overflow and i + n >= N else dst)[(i + n) % N]
                    for i in range(len(domain))
                ],
            )

        small = [plus(i) for i in range(8)]
        large = [plus(8 * i) for i in range(16)]
        return [
            select(
                [([head, dst, src[i::8]], [(1, k)]) for i, k in enumerate(small)],
                dst,
                src,
            ),
            select(
                [
                    ([head, domain, src[8 * i : 8 * i + 8]], [(1, k)])
                    for i, k in enumerate(large)
                ],
                domain,
                src,
            ),
        ]

    add = [*add_digit(low, lo, True), *add_digit(high, hi, False), propagate]

    # Multiplex an accumulator digit into an arbitrary selected cell.
    def copy(dst, src, target):
        rows = names("tmp", 8)
        row = [a.change(dict.fromkeys(dst, r)) for r in rows]
        col = [change(rows, target[i::16]) for i in range(16)]
        return [
            select(
                [
                    ([head, src[i * 16 : i * 16 + 16], dst], [(2, k)])
                    for i, k in enumerate(row)
                ],
                src,
                dst,
            ),
            select(
                [([head, src[i::16], rows], [(2, k)]) for i, k in enumerate(col)],
                src,
                rows,
            ),
        ]

    store = [*copy(lo, low, reg), *copy(hi, high, reg)]
    restore = step([lo, hi], [(1, change(lo, reg)), (2, change(hi, reg))])
    take = step([stream, stream], [(1, change(stream, lo)), (2, change(stream, hi))])
    consume = step(
        [lo, hi],
        [(2, a.change(dict.fromkeys(hi, ()))), (1, a.change(dict.fromkeys(lo, ())))],
    )
    erase = a.change({head: ()})
    actions = {
        "in": [take, clear, *add, consume],
        "half": [half],
        "inc": [increment, propagate],
        "neg": [invert, increment, propagate],
    }
    # Expand an ASCII/style pair using the same advances that populate
    # hmtx. For wrapping expose the space marker and split the advance.
    # For pen motion keep it in sixteenths. No second font metric store
    # or per-character DOM measurements are needed.
    from lex import STYLES

    for name in ("letter", "advance"):
        rules = []
        for style in range(len(STYLES)):
            expand = {}
            for c in range(32, 127):
                width = a.metrics[a.cmap[0xE000 + style * N + c]]
                values = (width,) if name == "advance" else (c, *divmod(width, 16))
                expand[lo[c]] = [stream[d] for w in values for d in (w % N, w // N)]
            drop = a.change({hi[style]: ()})
            rules.append(([head, lo, hi[style]], [(2, drop), (1, a.change(expand))]))
        actions[name] = [take, select(rules, lo, hi)]

    # Prepend a word to the operand stream. Selected register digits
    # already have the right lifetime and can be copied into an input
    # cell without a second stack alphabet. The original operands and
    # any suspended right siblings remain beyond this new pair.
    actions["push"] = [
        step([high], [(1, a.change({h: [h, lo[0], hi[0]] for h in high}))]),
        *copy(lo, low, stream),
        *copy(hi, high, stream),
    ]
    for i in range(REGISTERS):
        mark = step(
            [reg] * (2 * i + 2),
            [(1 + 2 * i, change(reg, lo)), (2 + 2 * i, change(reg, hi))],
        )
        actions[f"ld{i}"] = [mark, clear, *add, restore]
        actions[f"add{i}"] = [mark, *add, restore]
        # -(~a + b) - 1 = a - b, modulo 2^14
        actions[f"sub{i}"] = [mark, invert, *add, invert, restore]
        actions[f"st{i}"] = [mark, *store]

    def op(name):
        return local("layout.op." + name)

    def code(program):
        return [op(s) for s in program.split()]

    # Branch operands are expansion glyphs. Drop the unselected glyph
    # before its block expands, irrespective of the body length.
    skip, go = "layout.skip", "layout.go"
    reject = a.change({head: skip})
    for key, tests in {
        "nz": [[low[0], high[0]]],
        "pos": [[low[0], high[0]], [low, high[64:]]],
        "ge": [[high[64:]]],
    }.items():
        visible = [high] if key == "ge" else [low, high]
        actions[key] = [
            select([([head, *test], [(0, reject)]) for test in tests], *visible)
        ]
    for k in ("ge", "pos", "nz"):
        actions[k].append(a.change({head: go}))
    for name in programs:
        assert name not in actions
    tokens = {tok for s in programs.values() for tok in s.split()}
    for name in sorted(tokens):
        if name.startswith("#"):
            x, y = digits(int(name[1:]))
            actions[name] = [
                step(
                    [low, high],
                    [
                        (1, a.change(dict.fromkeys(low, x))),
                        (2, a.change(dict.fromkeys(high, y))),
                    ],
                )
            ]
    # One instruction consumes its own glyph. Changing that glyph into
    # an output byte also advances the cursor, leaving output in order.
    emit_rows = names("byte", 8)
    upper = [a.change({head: r}) for r in emit_rows]
    lower = [change(emit_rows, out[i::16]) for i in range(16)]
    emit = {}
    for key, src in (("low", low), ("high", high)):
        emit[key] = [
            select(
                [
                    ([head, src[i * 16 : i * 16 + 16]], [(0, k)])
                    for i, k in enumerate(upper)
                ],
                src,
            ),
            select(
                [([emit_rows, src[i::16]], [(0, k)]) for i, k in enumerate(lower)],
                emit_rows,
                src,
            ),
        ]
    start = {op(k): code(v) for k, v in programs.items()}
    for i, k in entries.items():
        a.cmap[0xF9100 + i] = "layout.entry." + k
    prefix = {
        a.cmap[0xF9100 + i]: [
            run,
            op(k),
            op("done"),
            *digits(0),
            *([reg[0]] * (2 * REGISTERS)),
        ]
        for i, k in entries.items()
    }
    a.change(prefix, repeat=1)
    assert tokens <= actions.keys() | emit.keys() | programs.keys(), (
        tokens - actions.keys() - emit.keys() - programs.keys()
    )
    ordinary = [op(k) for k in sorted(actions.keys() | emit.keys()) if k in tokens]
    move = a.change(dict.fromkeys(sorted(ordinary), head))
    cases = []
    for k in sorted(tokens - programs.keys()):
        if k in emit:
            ops = [move, *emit[k]]
        elif k in ("ge", "pos", "nz"):
            ops = [move, *actions[k]]
        else:
            ops = [move, *actions[k], erase]
        cases.append(([op(k)], [(0, x) for x in ops]))
    drop = a.change(dict.fromkeys(start, ()))
    for k, i in [(skip, 1), (go, 2)]:
        cases.append(
            ([k, list(start), list(start)], [(i, drop), (0, a.change({k: ()}))])
        )
    cases.append(([list(start)], [(0, a.change(start))]))
    dispatch = a.context(cases)
    active = sorted(ordinary) + list(start) + [skip, go]
    tick = select([([run, active], [(1, dispatch)])], [run], active, [op("done")])
    # Keep the same instruction budget with fewer LookupList offsets
    # when sharing the header space with the larger Lua instruction set.
    batch = 512 if a.execution else 128
    a.context(
        [([run], [(0, tick)] * batch, [], [active])],
        visible=[run, *active, op("done")],
        repeat=28672 // batch,
    )
    a.context(
        [
            (
                [run, op("done")],
                [(0, a.change({run: "complete"})), (1, a.change({op("done"): "halt"}))],
            )
        ],
        visible=[run, *active, op("done")],
        repeat=1,
    )
