"""Original 1000 UPM outlines. All controls share the optical centre (500, 350)."""

from fontTools.pens.ttGlyphPen import TTGlyphPen

# Selected forms are deliberately absent from cmap. They require GSUB.
CMAP = {
    0xE000: "box",
    0xE001: "radio",
    0xE002: "arrow",
    0xE003: "alert",
    0xE004: "tick",
    0xE005: "cursor",
}


def polygon(pen, points, *, hole=False):
    # TrueType outer contours run clockwise, counters run anticlockwise.
    area = sum(x * v - y * u for (x, y), (u, v) in zip(points, points[1:] + points[:1]))
    if (area > 0) != hole:
        points = points[::-1]
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()


def square(pen, inset, radius, *, hole=False):
    r = 500 - inset
    a = r - radius

    def point(x, y):
        return (500 - x if hole else 500 + x, 350 + y)

    pen.moveTo(point(r, a))
    pen.lineTo(point(r, -a))
    pen.qCurveTo(point(r, -r), point(a, -r))
    pen.lineTo(point(-a, -r))
    pen.qCurveTo(point(-r, -r), point(-r, -a))
    pen.lineTo(point(-r, a))
    pen.qCurveTo(point(-r, r), point(-a, r))
    pen.lineTo(point(a, r))
    pen.qCurveTo(point(r, r), point(r, a))
    pen.closePath()


def circle(pen, radius, *, hole=False):
    # Eight quadratic arcs with tangent intersections at tan(pi/8).
    r = radius
    t = round(r * 0.414214)
    points = [(r, -t), (t, -r), (-t, -r), (-r, -t), (-r, t), (-t, r), (t, r), (r, t)]
    pen.moveTo((500 + r, 350))
    pen.qCurveTo(*[(500 + x, 350 - y if hole else 350 + y) for x, y in points], (500 + r, 350))
    pen.closePath()


def draw(name, bold):
    pen = TTGlyphPen(None)
    t = 62 if not bold else 114
    if name == ".notdef":
        polygon(pen, [(150, -30), (150, 730), (850, 730), (850, -30)])
        polygon(pen, [(210, 30), (210, 670), (790, 670), (790, 30)], hole=True)
    elif name.startswith("box"):
        square(pen, 82, 166 if not bold else 126)
        if name == "box":
            square(pen, 82 + t, 166 - t, hole=True)
    elif name.startswith("radio"):
        circle(pen, 424)
        circle(pen, 424 - t, hole=True)
        if name == "radio.on":
            circle(pen, 122 + t)
    elif name == "arrow":
        s = 40 if not bold else 74
        polygon(
            pen,
            [
                (80, 350 + s),
                (710 - s, 350 + s),
                (440 - s, 620 + s),
                (440, 620 + 2 * s),
                (710 + 2 * s, 350),
                (440, 80 - 2 * s),
                (440 - s, 80 - s),
                (710 - s, 350 - s),
                (80, 350 - s),
            ],
        )
    elif name == "alert":
        circle(pen, 424)
        polygon(
            pen,
            [(500 - t // 2, 280), (500 - t // 2, 610), (500 + t // 2, 610), (500 + t // 2, 280)],
            hole=True,
        )
        polygon(pen, [(440, 96), (440, 206), (560, 206), (560, 96)], hole=True)
    elif name == "cursor":
        s = t // 2
        polygon(
            pen,
            [
                (284, 720),
                (716, 720),
                (716, 720 - t),
                (500 + s, 720 - t),
                (500 + s, t - 20),
                (716, t - 20),
                (716, -20),
                (284, -20),
                (284, t - 20),
                (500 - s, t - 20),
                (500 - s, 720 - t),
                (284, 720 - t),
            ],
        )

    if name in ("tick", "box.on"):
        s = 54 if not bold else 82
        polygon(
            pen,
            [
                (246 - s // 2, 366 - s // 2),
                (246 + s // 2, 366 + s // 2),
                (410, 202 + s),
                (754 - s // 2, 546 + s // 2),
                (754 + s // 2, 546 - s // 2),
                (410, 202 - s),
            ],
            hole=name == "box.on",
        )
    return pen.glyph()
