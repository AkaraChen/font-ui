"""Decode Lua's extended UTF-8 escapes in GSUB, including 5/6 byte sequences."""

from machine import bank, rename


def unicode_escapes(a, alphabet, once, change, sub):
    def byte(c):
        return alphabet[ord(c)]

    # Decimal escapes consume up to three digits. Out-of-range triples
    # cannot fall back to a shorter prefix and a literal third digit.
    digits = list(map(byte, "0123456789"))
    once(
        [
            (["escape", *map(list, pattern)], [(0, sub("escape", "badEscape"))])
            for pattern in [
                (digits[3:], digits, digits),
                (digits[2:3], digits[6:], digits),
                (digits[2:3], digits[5:6], digits[6:]),
            ]
        ]
    )
    a.join({("escape", byte("u"), byte("{")): "unicodeStart"})
    hex_digits = list(map(byte, "0123456789abcdefABCDEF"))
    nibble = bank("nibble", 16)
    group = bank("sextet", 64)
    bits = bank("bit", 2)
    once(
        [
            (
                [hex_digits],
                [(0, a.change(rename(hex_digits, nibble + nibble[10:])))],
                [["unicodeStart", *nibble]],
                [],
            ),
            ([byte("}")], [(0, sub(byte("}"), "unicodeEnd"))], [nibble], []),
        ]
    )
    once(
        [
            (
                [nibble[0]],
                [(0, sub(nibble[0], "unicodeZero"))],
                [["unicodeStart", "unicodeZero"]],
                [nibble],
            )
        ]
    )
    change({"unicodeZero": []})
    # Pad the high end to a multiple of six bits. A single ligature
    # lookup then partitions the entire payload into base-64 digits.
    once(
        [
            (
                ["unicodeStart", *[nibble] * n, "unicodeEnd"],
                [(0, sub("unicodeStart", ["encode", *[bits[0]] * ((-4 * n) % 6)]))],
            )
            for n in range(1, 9)
        ]
    )

    def binary(i, width):
        return tuple(bits[int(c)] for c in format(i, f"0{width}b"))

    change({d: binary(i, 4) for i, d in enumerate(nibble)})
    a.join({binary(i, 6): d for i, d in enumerate(group)})
    # A two-digit representation starting with one is still ASCII.
    a.join({("encode", group[1], g, "unicodeEnd"): alphabet[64 + i] for i, g in enumerate(group)})
    cont = a.change(rename(group, alphabet[128:192]))
    trim = sub("unicodeEnd", "unicodeTrim")
    rules = []
    for n, base, limit in [
        (1, 0, 64),
        (2, 0xC0, 32),
        (3, 0xE0, 16),
        (4, 0xF0, 8),
        (5, 0xF8, 4),
        (6, 0xFC, 2),
    ]:
        for extra in range(1 + int(2 <= n <= 5)):
            head = group[limit:] if extra else group[:limit]
            prefix = alphabet[256 - (1 << (7 - n))] if extra else "unicodeTrim"
            initial = cont if extra else a.change(rename(head, alphabet[base : base + limit]))
            rules.append(
                (
                    ["encode", head, *[group] * (n - 1), "unicodeEnd"],
                    [
                        (0, sub("encode", prefix)),
                        (1, initial),
                        *((j, cont) for j in range(2, n + 1)),
                        (n + 1, trim),
                    ],
                )
            )
    once(rules)
    change({"unicodeTrim": []})
