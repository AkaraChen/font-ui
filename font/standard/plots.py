"""Generic scaled ordinate, chord and wash banks, shared across series.
All geometry comes from the same type library as the text and surfaces.
"""


def plots(a, add, paint, ui, colors):
    # A sequence of unit glyphs yields its sum as a native text advance.
    for i in range(1024):
        a.cmap[0xEA00 + i] = add("magnitude" + str(i), i * 16)
    for i, name in enumerate(colors, 1):
        paint(0xE900 + i, "bar." + name, ui.tile(2, 64, ui.BLEED), name)
        for stroke in (False, True):
            for j in range(-204, 205):
                rise = j / 4 if abs(j) <= 16 else j - (12 if j > 0 else -12)
                key = f"edge.{name}.{int(stroke)}.{j}"
                paint(
                    0xF0000 + 1024 * i + 512 * int(stroke) + 204 + j,
                    key,
                    ui.edge(2, rise, stroke),
                    name,
                )
    for i in range(48):
        key = f"wash.{i}"
        a.cmap[0xE920 + i] = add(key, 0, ui.tile(64, 4))
        a.colors[key] = f"#ffffff{round(225 * i / 47):02x}"
