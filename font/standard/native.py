"""Standard DOM text ports, independent of the program and viewport."""


def native(a, out, add):
    # Each input cell owns its cluster. Read and retire the next output
    # without joining the cell to the machine's (usually shared) cluster.
    a.cmap[0x1B2] = "cell"
    a.cmap[0xE811] = "cell"
    a.cmap[0xE813] = "fuel"
    symbols = [*out, "complete", "halt"]
    retire = a.change(dict.fromkeys(symbols, "retired"))
    # Factor 130 distinct results into 9 + 16 shared SingleSubst
    # lookups. Keep room in LookupList's Offset16 for language extensions.
    high = [f"cell.high{i}" for i in range(9)]
    upper = [a.change({"activeCell": g}) for g in high]
    values = [add(f"cell.width{i}", (i + 1) * 16) for i in range(len(symbols))]
    lower = [a.change(dict(zip(high, values[i::16]))) for i in range(16)]
    copy = a.context(
        [
            (
                ["activeCell", g],
                [(1, retire), (0, upper[i // 16]), (0, lower[i % 16])],
            )
            for i, g in enumerate(symbols)
        ],
        visible=["activeCell", *symbols],
    )
    a.context(
        [(["cell"], [(0, a.change({"cell": "activeCell"})), (0, copy)])], repeat=1
    )
    positioning(a, add)


def positioning(a, add):
    from machine import bank
    from ot import words, offsets
    from fontTools.ttLib.tables.DefaultTable import DefaultTable

    # Class-based PairPos. The only second class is class 0 (the next
    # non-mark). Each axis ignores all other coordinate marks via GDEF.
    tables = []

    def axis(cp, name, values, repeat=1):
        keys = bank(name, len(values))
        a.cmap.update(enumerate(keys, cp))
        coverage = a.cover(keys)
        classes = words(1, a.gid(keys[0]), len(keys), *range(len(keys)))
        second = words(2, 0)
        data = words(*(v & 65535 for pair in values for v in pair))
        p = 16 + len(data)
        pair = (
            words(
                2,
                p,
                0,
                3,
                p + len(coverage),
                p + len(coverage) + len(classes),
                len(keys),
                1,
            )
            + data
            + coverage
            + classes
            + second
        )
        mark = a.filters.setdefault(frozenset(keys), len(a.filters))
        tables.extend([words(2, 16, 1, 10, mark) + pair] * repeat)
        return keys

    # Split each axis into 1024, 32, 1 and fractional steps. Reserve
    # eight pixels for focus rings outside the near edges.
    axis(
        0xF800,
        "plane.block.",
        [(2048 * (i % 8), -2048 * (i // 8)) for i in range(64)],
        8,
    )
    axis(0xF340, "plane.fraction.", [(i % 16, -4 * (i // 16)) for i in range(64)])
    axis(0xF440, "plane.x.", [(i * 512, 0) for i in range(32)])
    axis(0xF640, "plane.y.", [(0, -i * 512) for i in range(32)])
    axis(0xF400, "plane.left.", [((i - 8) * 16, 0) for i in range(32)])
    y = axis(0xF600, "plane.top.", [(0, (58 - i) * 16) for i in range(32)])

    # A chained SinglePos cancels the natural advance only immediately
    # after a Y mark. Ordinary runs still expose hmtx. No duplicate outlines.
    letters = sorted((g for g in a.colors if a.metrics[g]), key=a.gid)
    cover = a.cover(letters)
    back = a.cover(y)
    single = (
        words(
            2,
            8 + 2 * len(letters),
            4,
            len(letters),
            *(-a.metrics[g] & 65535 for g in letters),
        )
        + cover
    )
    cancel = len(tables)
    tables.append(words(1, 0, 1, 8) + single)
    chain = words(3, 1, 18, 1, 18 + len(back), 0, 1, 0, cancel) + back + cover
    tables.append(words(8, 0, 1, 8) + chain)

    script = words(1) + b"DFLT" + words(8, 4, 0, 0, 0xFFFF, 1, 0)
    feature = (
        words(1) + b"kern" + words(8, 0, len(tables) - 1, *range(cancel), cancel + 1)
    )
    a.gpos = DefaultTable("GPOS")
    a.gpos.data = (
        words(1, 0, 10, 10 + len(script), 10 + len(script) + len(feature))
        + script
        + feature
        + words(len(tables))
        + offsets(2 + 2 * len(tables), tables)
    )


def tiles(a, out, add, cells, ui, colors):
    """Fixed-size, reusable pieces of the same colour glyphs.

    A DOM run has a single em size. Integer-sized solids factor into
    dyadic tiles. Curved corners keep the exact radius of the master.
    """
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from plots import BAND, PITCH, WASH

    def put(cp, original, glyph):
        key = f"tile.{cp}"
        a.cmap[cp] = add(key, 0, glyph)
        a.colors[key] = a.colors[a.cmap[original]]

    # Share radius selectors across all inks. The lookahead is the
    # existing brush code, so these requests cost only 17 new glyphs.
    a.cmap.update({0xE580 + v: f"edges.{min(v, 16)}" for v in range(128)})
    requests = []
    for i in range(len(colors)):
        mapping = {}
        original = 0xE480 + 5 * i
        base = 0xF4000 + 256 * i
        for w in range(0, 11, 2):
            for h in range(0, 11, 2):
                put(base + 11 * w + h, original, ui.tile(1 << w, 1 << h))
        for part in range(1, 5):
            for radius in range(1, 17):
                pen = TTGlyphPen(None)
                d = 16 * radius
                ui.corner(radius, part - 1).draw(
                    TransformPen(
                        pen,
                        (
                            1,
                            0,
                            0,
                            1,
                            d if part in (2, 3) else 0,
                            -d if part in (3, 4) else 0,
                        ),
                    ),
                    None,
                )
                put(
                    base + 128 + (part - 1) * 16 + radius - 1,
                    original + part,
                    pen.glyph(),
                )
        for r in range(17):
            selector = f"edges.{r}"
            anchors = [0, r, 64 + r, 64]
            fields = []
            for x, y, part in cells:
                if not r and (x != 1 or y != 1):
                    continue
                addr = base if not part else base + 128 + (part - 1) * 16 + r - 1
                fields.extend(
                    [
                        anchors[x],
                        anchors[y],
                        anchors[x + 1],
                        anchors[y + 1],
                        addr >> 14,
                        (addr >> 7) & 127,
                        addr & 127,
                        int(bool(part)),
                    ]
                )
            mapping[selector] = [out[n] for n in fields]
        requests.append(
            ([list(mapping)], [(0, a.change(mapping))], [], [a.cmap[0xE701 + i]])
        )
        for k in range(8):
            put(
                0xF6000 + 16 * (i + 1) + k, 0xE901 + i, ui.tile(PITCH, 1 << k, ui.BLEED)
            )
    a.context(requests, repeat=1)
    for i in range(WASH):
        for k in (1, 4):
            put(0xF6200 + 16 * i + k, 0xE920 + i, ui.tile(1 << k, BAND))
