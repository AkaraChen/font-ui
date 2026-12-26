"""Format the ratio of two measured spans using decimal long division.

Pairs arrive least significant first. Each trial subtracts the divisor in
parallel with a one-bit borrow from the preceding pair. A final borrow
rolls the whole trial back. After nine trials shift the divisor one place.
"""

from machine import bank, rename


def ruler(a, out):
    x = bank("span.", 10)
    y = bank("step.", 10)
    q = bank("quotient.", 10)
    scratch = [bank(f"trial.{i}.", 11) for i in range(10)]
    pairs = [g for row in scratch for g in row]
    debt = [g for i, row in enumerate(scratch) for j, g in enumerate(row) if i < j]
    good = [g for g in pairs if g not in debt]
    for base, alphabet in [(0xE820, x), (0xE830, y), (0xE812, q[:1])]:
        for i, g in enumerate(alphabet):
            a.cmap[base + i] = g

    def lookup(f, *args, **opts):
        # Shared headers but distinct pass indices (as in lex.intern).
        return a.entries[f(*args, **opts)]

    subtract = [a.change({g: row[j] for g, row in zip(x, scratch)}) for j in range(11)]
    trial = lookup(
        a.context,
        [
            ([x], [(0, subtract[i + carry])], context, [])
            for i, g in enumerate(y)
            for carry, context in [(1, [g, debt]), (0, [g])]
        ],
    )
    accept = a.change(
        {g: x[(i - j) % 10] for i, row in enumerate(scratch) for j, g in enumerate(row)}
    )
    inc = a.change(rename(q[:-1], q[1:]))
    commit = lookup(
        a.context,
        [
            (
                [*[pairs, y] * 9, good, q[:-1]],
                [(2 * i, accept) for i in range(10)] + [(19, inc)],
            )
        ],
    )
    revert = lookup(a.change, {g: x[i] for i, row in enumerate(scratch) for g in row})
    shift = lookup(
        a.context, [([y], [(0, a.change(dict.fromkeys(y, g)))], [], [x, g]) for g in y]
    )
    digits = out[48:58]
    emit = lookup(a.change, {g: [q[0], d] for g, d in zip(q, digits)})
    finish = lookup(a.change, {**rename(q, digits), **dict.fromkeys(x + y, ())})
    # Empty measures have zero share. Suppress every trial when the
    # divisor consists of zeroes, including a completely empty column.
    a.context(
        [([q[0]], [(0, a.change({q[0]: [digits[0]] * 4}))], [y[0]] * 10, [])],
        visible=y + [q[0]],
        repeat=1,
    )
    for i in range(4):
        for entry in [trial, commit, revert] * 9 + (
            [shift, emit] if i < 3 else [finish]
        ):
            a.passes.append(len(a.entries))
            a.entries.append(entry)
