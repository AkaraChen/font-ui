"""Relational operations over previously shaped records.

The result of a projection is a stream of zero-based row indices. No
record name, label, filter text, date or metric is known here. Each input
row carries the operator from its Lua descriptor and its operands.
"""

from machine import bank, rename


def records(a, out):
    def alphabet(base, name, size):
        glyphs = bank("relation." + name, size)
        a.cmap.update(enumerate(glyphs, base))
        return glyphs

    names = [
        "equal",
        "except",
        "member",
        "tail",
        "first",
        "last",
        "highest",
        "number",
        "percent",
    ]
    ops = ["relation." + name for name in names]
    eq, exclude, member, tail, first, last, highest, number, percent = ops
    verbs = alphabet(0xEE00, "verb", 128)
    ids = alphabet(0xEE80, "row", 128)
    left = alphabet(0xEF00, "left", 128)
    right = alphabet(0xEF80, "right", 128)
    ranks = alphabet(0xF000, "rank", 128)
    limits = alphabet(0xF080, "limit", 128)
    values = alphabet(0xF100, "value", 64)
    keys = alphabet(0xF180, "key", 128)
    digits = alphabet(0xF200, "decimal", 10)
    a.join({tuple(verbs[ord(c)] for c in s): op for s, op in zip(names, ops)})
    hit = "relation.hit"
    same = "relation.same"
    a.join(
        {
            **{(x, y): same for x, y in zip(left, right)},
            **{(x, y): hit for x, y in zip(keys, right)},
        }
    )
    # Reject unknown operations instead of mounting unfiltered input.
    a.context(
        [(["state.begin", verbs], [(0, a.change({"state.begin": "relation.error"}))])],
        visible=["state.begin", *verbs],
        repeat=1,
    )
    # A byte mismatch survives an equality test. For a membership test
    # only equal pairs survive. Unpaired positions are padded with NUL.
    a.change(dict.fromkeys([same, *keys], ()), repeat=1)
    drop = a.change(dict.fromkeys(ids, ()))
    a.context(
        [
            ([eq, ids, left], [(1, drop)]),
            ([exclude, ids, left], []),
            ([exclude, ids], [(1, drop)]),
            ([last, ids], [(1, drop)], [], [last]),
        ]
        + [([tail, ids, ranks[n:], cap], [(1, drop)]) for n, cap in enumerate(limits)],
        repeat=1,
    )
    # For set membership a failed key leaves its right operand. Ignore it
    # while checking for a match anywhere in this row, up to the next op.
    a.context(
        [([member, ids, hit], []), ([member, ids], [(1, drop)])],
        visible=[member, *ids, hit],
        repeat=1,
    )
    winners = bank("relation.winner", 128)
    a.context(
        [([[highest, first], ids], [(1, a.change(rename(ids, winners)))])], repeat=1
    )
    a.change(
        dict.fromkeys([*ops[:7], *left, *right, hit, *ranks, *limits], ()), repeat=1
    )
    maximum(a, values, winners)
    # Format a decimal measurement in the font. The amount and unit are
    # independent measures. No field or display policy lives in the host.
    end = "state.end"
    suffix = a.change({end: [out[ord("%")], end]})
    a.context([([end], [(0, suffix)], [percent], [])], visible=[percent, end], repeat=1)
    a.context(
        [
            (
                [digits],
                [(0, a.change({g: [d, out[44]] for g, d in zip(digits, out[48:58])}))],
                [],
                [*([digits] * n), ["state.end", out[ord("%")]]],
            )
            for n in (3, 6, 9)
        ],
        repeat=1,
    )
    a.change(
        {
            number: (),
            percent: (),
            **rename(digits, out[48:58]),
            **rename(ids, out),
            **rename(winners, out),
        },
        repeat=1,
    )


def maximum(a, values, winners):
    """Stable argmax by prefix elimination. Each pass considers one bit.

    The first live bit after each index is promoted. If any contender has
    a one there, delete the indices of all zeroes. Equal values retain
    their input order, including all-zero ties.
    """
    bits = bank("rank.bit", 2)
    promoted = bank("rank.test", 2)
    found, lose = "rank.found", "rank.lose"
    start = "state.begin"
    a.change(
        {g: [bits[int(c)] for c in f"{v:06b}"] for v, g in enumerate(values)}, repeat=1
    )
    steps = [
        a.context([([bits], [(0, a.change(rename(bits, promoted)))], [winners], [])]),
        a.context(
            [([start, promoted[1]], [(0, a.change({start: found}))])],
            visible=[start, promoted[1]],
        ),
        a.context(
            [([promoted[0]], [(0, a.change({promoted[0]: lose}))], [found], [])],
            visible=[found, promoted[0]],
        ),
        a.context([([winners, lose], [(0, a.change(dict.fromkeys(winners, ())))])]),
        a.change({found: start, **dict.fromkeys([lose, *promoted], ())}),
    ]
    for _ in range(12):
        for step in steps:
            a.passes.append(len(a.entries))
            a.entries.append(a.entries[step])
    a.context(
        [([winners], [(0, a.change(dict.fromkeys(winners, ())))], [winners], [])],
        visible=winners,
        repeat=1,
    )
    a.change(dict.fromkeys(bits, ()), repeat=1)
