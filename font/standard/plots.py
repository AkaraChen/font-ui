"""Reusable area and stroke glyphs and their native placement profiles."""

PITCH = 2
UNIT = 64
WASH = 48
BAND = 4
SLOPES = [
    j / 4 if abs(j) <= 16 else j - (12 if j > 0 else -12) for j in range(-204, 205)
]


def edge(ink, stroke, index):
    return 0xF0000 + 1024 * ink + 512 * int(stroke) + index


def plots(a, add, paint, ui, colors):
    # A sequence of unit glyphs yields its sum as a native text advance.
    for i in range(1024):
        a.cmap[0xEA00 + i] = add("magnitude" + str(i), i * 16)
    for i, name in enumerate(colors, 1):
        paint(0xE900 + i, "bar." + name, ui.tile(PITCH, UNIT, ui.BLEED), name)
        for stroke in (False, True):
            for j, rise in enumerate(SLOPES):
                paint(
                    edge(i, stroke, j),
                    f"edge.{name}.{int(stroke)}.{j}",
                    ui.edge(PITCH, rise, stroke),
                    name,
                )
    for i in range(WASH):
        key = f"wash.{i}"
        a.cmap[0xE920 + i] = add(key, 0, ui.tile(UNIT, BAND))
        a.colors[key] = f"#ffffff{round(225 * i / (WASH - 1)):02x}"


def profiles(a, out):
    """Return layout coefficients and absolute glyph addresses via GSUB.

    Sample the monotone cubic basis, including its harmonic slope limiter.
    For the central point b in [a,c], the tangent divided by (c-a) is
    2*t*(1-t), t=(b-a)/(c-a). Outside this interval the endpoint weights
    are zero. The straight profile uses the very same placement protocol.
    """
    from lex import COLORS

    def wide(v):
        return [v >> 7, v & 127]

    def address(cp):
        assert cp in a.cmap
        return [cp >> 14, *wide(cp & 16383)]

    def fixed(value):
        return wide(8192 + round(value * 4096))

    def publish(base, rows):
        mapping = {}
        pages = []
        rows = list(rows)
        select = a.change({f"profile.{base}.{i}": "paged" for i in range(len(rows))})
        for i, row in enumerate(rows):
            key = f"profile.{base}.{i}"
            a.cmap[base + i] = key
            mapping[key] = values = [out[n] for n in row]
            # Bound the distance each cell scans. Reuse the same page
            # selectors for all profiles, including the empty end page.
            chunks = {}
            for j in range(len(values) // 64 + 1):
                page = f"profile.page{j}"
                a.cmap[0xF380 + j] = page
                chunks[page] = values[64 * j : 64 * j + 64]
            pages.append(
                (
                    [key, list(chunks)],
                    [(0, select), (1, a.change(chunks))],
                )
            )
        a.context(pages, repeat=1)
        a.change(mapping, repeat=1)

    def basis(linear):
        samples = 256
        yield from [PITCH, 6, *wide(samples + 1)]
        for i in range(samples + 1):
            t = i / samples
            u = 1 - t
            blend = (
                (u, t, 0, 0)
                if linear
                else (u * u * (1 + 2 * t), t * t * (1 + 2 * u), t * u * u, -u * t * t)
            )
            for weight in (*blend, 2 * t * u):
                yield from fixed(weight)

    publish(0xF301, [basis(False), basis(True)])
    inks = range(1, len(COLORS) + 1)
    publish(
        0xF310,
        [
            [
                UNIT,
                *address(0xE480 + (i - 1) * 5),
                BAND,
                WASH,
                *(v for j in range(WASH) for v in address(0xE920 + j)),
            ]
            for i in inks
        ],
    )
    # Each table is ordered by the measured vertical attachment. The
    # renderer can fit a native run without knowing any glyph bank offsets.
    for stroke, base in [(False, 0xF320), (True, 0xF330)]:
        publish(
            base,
            [
                [
                    UNIT,
                    *address(0xE900 + i),
                    *wide(len(SLOPES)),
                    *(
                        v
                        for j, rise in enumerate(SLOPES)
                        for v in [
                            *wide(8192 + round(rise * 4)),
                            *address(edge(i, stroke, j)),
                        ]
                    ),
                ]
                for i in inks
            ],
        )
