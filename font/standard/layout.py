"""OpenType layout kernels. See typeset.py for the compile-time notation.

read/inputs consume measured or shaped fields. emit writes signed words
to independent Range cells. Each function is an entry point, not a Python
implementation run against a page.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:

    def inputs() -> tuple[int, ...]: ...
    def read() -> int: ...
    def push(*values: int) -> None: ...
    def letter() -> None: ...
    def advance() -> None: ...
    def chords() -> None: ...
    def half(value: int) -> int: ...
    def emit(*values: int) -> None: ...


def scope():
    viewport, available, minimum, maximum, above, below, wide, pad, row = inputs()
    show = 1
    if viewport < minimum:
        show = 0
    if maximum:
        if viewport >= maximum:
            show = 0
    if available < above:
        show = 0
    if below:
        if available >= below:
            show = 0
    # Demand travels down independently of the responsive width. A
    # row needs the natural widths of its fixed children. A group whose
    # own intrinsic width is required also needs its flexible children.
    demand, grow = inputs()
    intrinsic = 0
    if demand > 0:
        intrinsic = 1
        if demand == 1:
            if grow:
                intrinsic = 0
    next = 0
    if row == 1:
        next = 1
    if wide:
        intrinsic = 0
    else:
        wide = available
    if intrinsic:
        next = 2
    if grow:
        if demand >= 0:
            if intrinsic == 0:
                next = -1
    inner = wide
    if row != 1:
        inner = wide - pad - pad
    emit(show, wide, inner, next)


def intrinsic():
    wide, pad, row, gap, span, icon, measured, count = inputs()
    width = 0
    while count:
        w = read()
        if row == 1:
            width = width + w
            if count > 1:
                width = width + gap
        else:
            if w > width:
                width = w
        count = count - 1
    if icon:
        width = 16
    if measured:
        width = measured
    if span > width:
        width = span
    if wide == 0:
        wide = width + pad + pad
    emit(wide)


def allocate():
    outer, pad, row, gap, grid, count = inputs()
    width = outer - pad - pad
    cols = 0
    left = pad
    free = width
    flex = 0
    # Lua computes the column count. Allocate the requested tracks
    # without rounding the same fraction down at every cell.
    if grid:
        cols = grid
        row = 0
    n = count
    while n:
        natural, flexible = inputs()
        if row == 1:
            if flexible:
                flex = flex + 1
            else:
                free = free - natural
            if n > 1:
                free = free - gap
        n = n - 1
    emit(cols, width)
    n = 0
    used = 0
    i = 0
    while count:
        natural, flexible, text, fixed, grow, basis = inputs()
        w = width
        if fixed:
            w = fixed
        if cols:
            if n == 0:
                left = pad
                used = 0
                n = cols
            if cols == 1:
                w = width
            else:
                # The remainder is carried to the next grid edge.
                w, used = divmod(used + width + gap, cols)
                w = w - gap
            n = n - 1
        if row == 1:
            w = natural
            if flexible:
                w = 0
                if free > 0:
                    if flex == 1:
                        w = free
                        free = 0
                    else:
                        w, remain = divmod(free, flex)
                        free = free - w
                flex = flex - 1
            else:
                if free < 0:
                    if text:
                        if w > 16:
                            w = natural + free
                            if w < 16:
                                w = 16
                            free = free + natural - w
        # A negative reference requests a fresh measurement at the
        # granted width, before descending. Zero is a valid width.
        if grow:
            if basis != w:
                i = -i - 1
        emit(i, left, w)
        if i < 0:
            i = -i - 1
        i = i + 1
        if row == 1:
            left = left + w + gap
        if cols:
            left = left + w + gap
        count = count - 1


def vertical():
    row, cols, pad, gap, high, content, icon, n = inputs()
    screen, visible, viewport = inputs()
    minimum = 0
    sticky = 0
    if viewport:
        minimum = screen
        if viewport == 115:  # "sticky"
            minimum = visible
            sticky = 1
    if content < 0:
        content = 0
    if icon:
        content = 16
    while n:
        if row == 1:
            h = read()
            if h > content:
                content = h
            emit(pad, h)
            n = n - 1
        else:
            group = cols
            if group == 0:
                group = 1
            if group > n:
                group = n
            n = n - group
            size = 0
            i = group
            while i:
                h = read()
                if h > size:
                    size = h
                i = i - 1
            while group:
                emit(pad + content, size)
                group = group - 1
            content = content + size
            if n:
                content = content + gap
    h = content + pad + pad
    if h < high:
        h = high
    if h < minimum:
        h = minimum
    emit(content, h, sticky)


def align():
    row, pad, height, content, count = inputs()
    shift = 0
    i = 0
    while count:
        y, h, stretch, flexible, sticky = inputs()
        if row == 1:
            if stretch:
                h = height - pad - pad
            else:
                y = half(height - h)
        else:
            if flexible:
                extra = height - pad - pad - content - shift
                h = h + extra
                shift = shift + extra
            else:
                y = y + shift
        limit = -1
        if sticky:
            limit = height - pad - y - h
            if limit < 0:
                limit = 0
        emit(i, y, h, limit)
        i = i + 1
        count = count - 1


def wrap():
    width, length, measured, leading, baseline = inputs()
    height = 0
    if measured < 0:
        # A caller choosing its own line breaks needs only two metrics:
        # the longest fitting prefix and the last space before overflow.
        fit = 0
        space = 0
        span = 0
        frac = 0
        while fit < length:
            letter()
            c, pixels, units = inputs()
            if c == 32:
                space = fit
            span = span + pixels
            frac = frac + units
            if frac >= 16:
                frac = frac - 16
                span = span + 1
            limit = span
            if frac:
                limit = limit + 1
            if limit > width:
                length = fit
            else:
                fit = fit + 1
        emit(fit, space)
    else:
        if length:
            if measured <= width:
                emit(0, length, baseline)
                height = leading
            else:
                # Accumulate sixteenths separately to preserve fractional
                # advances even for lines longer than 512 CSS pixels.
                start = 0
                space = 0
                span = 0
                frac = 0
                tail = 0
                rem = 0
                i = 0
                while i < length:
                    letter()
                    c, pixels, units = inputs()
                    if c == 32:
                        space = i
                        tail = 0
                        rem = 0
                    else:
                        tail = tail + pixels
                        rem = rem + units
                        if rem >= 16:
                            rem = rem - 16
                            tail = tail + 1
                    span = span + pixels
                    frac = frac + units
                    if frac >= 16:
                        frac = frac - 16
                        span = span + 1
                    limit = span
                    if frac:
                        limit = limit + 1
                    if limit > width:
                        if i > start:
                            if space > start:
                                emit(start, space, baseline + height)
                                start = space + 1
                                span = tail
                                frac = rem
                            else:
                                emit(start, i, baseline + height)
                                start = i
                                span = pixels
                                frac = units
                            height = height + leading
                    i = i + 1
                if start < length:
                    emit(start, length, baseline + height)
                    height = height + leading
        emit(height)


def signals():
    stack, count, total = inputs()
    length = count
    back = 0
    if stack:
        if count > 1:
            length = 1
            back = 1
    # Send channel suffixes in the same character alphabet as bindings.
    emit(length)
    if back:
        emit(66, 97, 99, 107, 0)  # Back
    if count == 0:
        emit(69, 109, 112, 116, 121)  # Empty
    else:
        if count == total:
            emit(70, 117, 108, 108)  # Full
        else:
            emit(77, 105, 120, 101, 100)  # Mixed


PORTS = {
    1: scope,
    2: intrinsic,
    3: allocate,
    4: vertical,
    5: align,
    6: wrap,
    7: signals,
}


def layers():
    w, h, r, shadow, focus, outline, ink, paper, icon, pad = inputs()
    # Negative focus requests only a transient activity mark. Use the
    # supplied swatch inside the hit box without covering its caption.
    if focus < 0:
        if h >= 8:
            if w >= 8:
                emit(half(half(w)), h - 4, half(w), 3, 1, -focus)
        focus = 0
    if shadow:
        emit(0, 2, w, h, r, shadow)
    if focus:
        emit(-2, -2, w + 4, h + 4, r + 2, focus)
    if outline:
        emit(0, 0, w, h, r, outline)
        if ink == 0:
            ink = paper
        w = w - 2
        h = h - 2
        r = r - 1
        if ink:
            emit(1, 1, w, h, r, ink)
        h = h + 2
    else:
        if ink:
            emit(0, 0, w, h, r, ink)
    if icon >= 0:
        emit(pad, half(h - 16), 0, 0, 192 + icon, 228)


def surface():
    w, h, radius, ink = inputs()
    # Addresses are a page of 256 characters and a displacement.
    page = 3903 + ink
    r = radius
    if half(w) < r:
        r = half(w)
    if half(h) < r:
        r = half(h)
    if r > 16:
        r = 16
    if r > 0:
        if w > r + r:
            emit(r, 0, w - r - r, h, ink, 0)
        if h > r + r:
            emit(0, r, r + 1, h - r - r, ink, 0)
            emit(w - r - 1, r, r + 1, h - r - r, ink, 0)
        emit(0, 0, 0, 0, page, 159 + r)
        emit(w, 0, 0, 0, page, 175 + r)
        emit(0, h, 0, 0, page, 143 + r)
        emit(w, h, 0, 0, page, 127 + r)
    else:
        emit(0, 0, w, h, ink, 0)


def tiles():
    # The two displacement vectors form a Cartesian product. Both the
    # anchor and the tile bank stride belong to the typeface.
    span, axis, density, far = inputs()
    limit = 64
    if density > 3072:
        limit = 16
    origin = 0
    if axis == 2:
        far = 0
        origin = -span
    at = read()
    size = limit
    index = 6
    if limit == 16:
        index = 4
    next = 0
    if span - at > limit:
        count, tail = divmod(span - at - 2, limit - 1)
        if count > 48:
            count = 48
            next = 1
        while count:
            emit(origin + at, index)
            at = at + limit - 1
            count = count - 1
        if next:
            next = at
            at = span
    while at < span:
        room = span - at
        if far:
            if at == 0:
                if span > 2:
                    room = room - 1
        while size > room:
            size = half(size)
            index = index - 1
        key = index
        pos = at
        if far:
            if at:
                if at + size == span:
                    pos = span
                    key = key + 7
        emit(origin + pos, key)
        at = at + size
        if at < span:
            at = at - 1
    emit(next)


def wash():
    # Minimize distance to an integral device-pixel step in Q10.
    density = read()
    limit = 64
    if density > 3072:
        limit = 16
    error = 1024
    phase = 0
    k = 0
    while density >= 1024:
        density = density - 1024
    while k < limit:
        phase = phase + density
        if phase >= 1024:
            phase = phase - 1024
        k = k + 1
        if k >= half(half(limit)):
            distance = phase
            if phase > 512:
                distance = 1024 - phase
            if distance <= error:
                best = k
                error = distance
    emit(limit, best)


def bands():
    width, limit, best = inputs()
    # As in tiles, the last word is an opaque cursor. Bound both
    # instruction count and the output prefix even at the densest scale.
    x = read()
    next = 0
    room = 48
    while x < width:
        size = width - x
        if size > limit:
            size = best
        bank = 4064
        if size == 64:
            bank = 233
        emit(x, size, bank)
        x = x + size
        room = room - 1
        if room == 0:
            if x < width:
                next = x
                width = x
    emit(next)


def axis():
    width, spacing, count = inputs()
    span = count - 1
    if count == 1:
        emit(0, 0)
    if width < 1:
        width = 1
    if spacing < 2:
        spacing = 2
    if span > 0:
        # Minimum integral sample separation, with a two-pixel tolerance.
        distance = 0
        remain = 0
        i = span
        while i:
            remain = remain + spacing - 2
            if remain > 0:
                distance = distance + 1
                remain = remain - width
            i = i - 1
        steps = 0
        i = span
        room = width
        while room >= spacing:
            if i >= distance:
                i = i - distance
                steps = steps + 1
                room = room - spacing
            else:
                room = 0
        if steps < 1:
            steps = 1
        if steps > span:
            steps = span
        # Two independent rational walks: sample index and page x.
        dx, rem = divmod(width, span)
        x = 0
        fraction = 0
        k = 0
        next = 0
        residual = half(steps)
        while k <= span:
            size = read()
            if k == next:
                pos = x - half(size)
                if size > half(size) + half(size):
                    if fraction + fraction < span:
                        pos = pos - 1
                if pos > width - size:
                    pos = width - size
                if pos < 0:
                    pos = 0
                emit(k, pos)
                residual = residual + span
                while residual >= steps:
                    residual = residual - steps
                    next = next + 1
            x = x + dx
            fraction = fraction + rem
            if fraction >= span:
                x = x + 1
                fraction = fraction - span
            k = k + 1


PORTS.update({8: layers, 9: surface, 10: tiles, 11: wash, 12: bands, 13: axis})


def abscissae():
    width, count = inputs()
    last = count - 1
    if last > 0:
        pitch, rem = divmod(half(width), last)
        carry = half(last)
        x = 0
        while count:
            emit(x)
            x = x + pitch
            carry = carry + rem
            if carry >= last:
                x = x + 1
                carry = carry - last
            count = count - 1
    else:
        if count:
            emit(0)


def scale():
    # Compute round(4 * (height - 6) * accumulated / extent).
    # Process the multiplier MSB first, keeping a bounded remainder.
    height, extent, count = inputs()
    if extent < 1:
        extent = 1
    size = height - 6
    size = size + size
    size = size + size
    # A negative arity carries a batch length. Reset accumulation for
    # every row. The original single-row port remains a valid request.
    rows = 1
    if count < 0:
        count = -count
        rows = read()
    while rows:
        layers = count
        total = 0
        while layers:
            total = total + read()
            if total > extent:
                total = extent
            result = 0
            rem = 0
            mask = 1024
            value = size
            while mask:
                rem = rem + rem
                result = result + result
                if value >= mask:
                    rem = rem + total
                    value = value - mask
                while rem >= extent:
                    rem = rem - extent
                    result = result + 1
                mask = half(mask)
            if rem + rem >= extent:
                result = result + 1
            emit(result)
            layers = layers - 1
        rows = rows - 1


def trace():
    # x in pitches, y in quarter pixels. Monotone cubic Hermite
    # interpolation with minmod tangents. Bisect at t=1/2, reducing each
    # tangent to the new parameter domain. On a new interval u and v
    # are the adjacent heights. On a continuation they are tangents.
    left, right, a, b, u, v, mode = inputs()
    delta = b - a
    if mode:
        if mode == 1:
            u = a - u
            v = v - b
            if delta > 0:
                if u > delta:
                    u = delta
                if v > delta:
                    v = delta
                if u < 0:
                    u = 0
                if v < 0:
                    v = 0
            else:
                if u < delta:
                    u = delta
                if v < delta:
                    v = delta
                if u > 0:
                    u = 0
                if v > 0:
                    v = 0
        else:
            u = delta
            v = delta
    # Run a depth-first traversal inside GSUB. A terminal request
    # computes up to 32 pitches. Longer intervals return an ordered
    # batch of requests, with a bound on the number of splits per run.
    mode = 0
    limit = 8
    if right - left > 32:
        mode = 1
        limit = 32
        if right - left > 256:
            limit = half(right - left + 1)
    emit(mode)
    if mode == 0:
        emit(left + left)
    pending = 1
    while pending:
        pending = pending - 1
        span = right - left
        while span > limit:
            x = half(left + right)
            mid = half(a + b + half(half(u - v)) + 1)
            delta = b - a
            slope = half(half(delta + delta + delta - half(u + v)))
            push(x, right, mid, b, slope, half(v))
            pending = pending + 1
            right = x
            b = mid
            v = slope
            u = half(u)
            span = right - left
        if mode:
            emit(left, right, a, b, u, v, 0)
        else:
            last = a
            chords()
        if pending:
            left, right, a, b, u, v = inputs()
    if mode == 0:
        emit(2)  # regular horizontal stride of the entire packet


def chord():
    rise = to_y - last
    index = 204 + rise
    if rise > 16:
        rise = half(half(rise + 2))
        index = 216 + rise
        rise = rise + rise
        rise = rise + rise
    if rise < -16:
        rise = half(half(rise + 2))
        index = 192 + rise
        rise = rise + rise
        rise = rise + rise
    depth = last
    if rise < 0:
        depth = last + rise
    emit(-last, half(half(depth)), index)
    last = last + rise


def chord_schedule():
    """Unroll just the topology of five bisections, not any samples.

    A short packet has 0..8 pitches. Walk the binary tree in order and
    reuse shared ancestors. Even the endpoint heights, tangents and the
    choice of schedule remain runtime operands in the font.
    """
    import inspect
    from textwrap import dedent, indent

    step = dedent(inspect.getsource(chord).split("\n", 1)[1])

    def walk(points, lo, hi, a, b, u, v, level):
        if not points:
            return
        if len(points) == 1 and points[0] == hi:
            yield f"to_y = {b}"
            yield step
            return
        mid = (lo + hi) // 2
        y = f"mid{level}" if level else "mid"
        slope = f"slope{level}" if level else "slope"
        yield f"{y} = half({a} + {b} + half(half({u} - {v})) + 1)"
        if points[0] < mid or any(mid < i < hi for i in points):
            yield f"delta = {b} - {a}"
            yield f"{slope} = half(half(delta + delta + delta - half({u} + {v})))"
        yield from walk([i for i in points if i <= mid], lo, mid, a, y, f"half({u})", slope, level + 1)
        yield from walk([i for i in points if i > mid], mid, hi, y, b, slope, f"half({v})", level + 1)

    for size in range(1, 9):
        points = [(64 * i + size) // (2 * size) for i in range(1, size + 1)]
        code = walk(points, 0, 32, "a", "b", "u", "v", 0)
        yield f"if span == {size}:"
        yield indent("\n".join(code), "    ")


def brushes():
    # Resolve palette references to matching contour and solid banks.
    # The caller supplies its own layer records in paint order.
    width, count = inputs()
    emit(half(width) + half(width))
    while count:
        fill, stroke = inputs()
        f = fill + fill
        s = stroke + stroke
        emit(3840 + f + f, 3842 + s + s, 3936 + fill)
        count = count - 1


def gradient():
    h = read()
    y = 0
    denominator = h - 4
    if denominator < 1:
        denominator = 1
    value = 0
    error = half(denominator)
    while y < h:
        # A partial final band can start beyond h - 4. Saturate at
        # the last wash instead of indexing an unrelated glyph.
        if value > 47:
            value = 47
        emit(y, value)
        error = error + 188
        while error >= denominator:
            value = value + 1
            error = error - denominator
        y = y + 4


PORTS.update({14: abscissae, 15: scale, 16: trace, 17: brushes, 18: gradient})


def hit():
    key, x, y, left, top, width, height = inputs()
    x = x + left
    y = y + top
    if width > 0:
        if height > 0:
            emit(key, x, y, x + width, y + height)


def binding():
    visible, matched, hidden, active = inputs()
    show = 1
    if visible:
        show = matched
    if hidden:
        show = 0
    event = 0
    if active:
        event = 89
    emit(show, event)


PORTS.update({19: hit, 20: binding})


def mount():
    # A missing row is distinct from the unit column (zero).
    show, slot, bound, column, inherit, ink, tint, label = inputs()
    series, ticks, summary, source = inputs()
    if show:
        if slot:
            emit(1)
        else:
            if bound:
                if inherit:
                    ink = tint
                if source == 0:
                    if column > 0:
                        emit(2, column - 1)
                        show = 0
            if show:
                # The destination is a port, a cell, or a box with a
                # child projection. Projected cells keep their own ink.
                # Input table, output collection, template field.
                data = 0
                dest = 0
                field = -1
                if source:
                    data = 1
                if summary:
                    field = -2
                if ticks:
                    dest = 1
                    field = column - 1
                if series:
                    field = -3
                    dest = 2
                if label:
                    data = 2
                    field = label - 1
                emit(3, ink, data, dest, field)


def join_rows():
    # Emit one reference per binding. Both axes and labels use a
    # single template. Unbound joins replicate the whole child list.
    children, count, field = inputs()
    if field >= 0:
        children = 1
    if field == -2:
        children = 1
        count = 1
    if field == -3:
        count = 1
    i = 0
    while i < count:
        j = 0
        while j < children:
            emit(j, i)
            j = j + 1
        i = i + 1


def columns():
    count = read()
    while count:
        emit(read() - 1)
        count = count - 1


def visit():
    # The last sink requests an ordered batch of child placements
    # from align. Leaf nodes need no separate placement request.
    ink, shadow, outline, ring, icon, key, chart, line, count = inputs()
    if ink + shadow + outline + ring + icon:
        emit(-1)
    if key:
        emit(-2)
    if chart:
        emit(-3)
    if line:
        emit(-4)
    if count:
        emit(-5)


def pen():
    # Absolute origins within 512px pages. Streaming a continuation
    # preserves long lines and fractional advances in one word per glyph.
    style, count = inputs()
    emit(32 + style)
    x = 0
    base = 0
    while count:
        emit(x)
        advance()
        x = x + read()
        count = count - 1
        if x < 0:
            x = x + 8192
            base = base + 512
            if count:
                emit(-1)
    emit(base - half(half(half(half(-x)))))


def windows():
    # Signed base references into two vectors. A negative reference
    # selects the second vector, starting at -1 for its first sample.
    count, mode = inputs()
    last = count - 1
    if last == 1:
        emit(1, mode, 0, 1, -1, -2, -1, -2)
    if last > 1:
        emit(1, mode, 0, 1, -1, -2, -1, -3)
        if last > 2:
            emit(last - 2, mode, 1, 2, -2, -3, -1, -4)
        emit(1, mode, last - 1, last, -last, -count, 1 - last, -count)


def channel():
    push, pop, choose, toggle, all = inputs()
    if push:
        emit(0, 1, 1, 1)
    else:
        if pop:
            emit(1, 1, 0, 0)
        else:
            if choose:
                emit(2, 0, 0, 1)
            else:
                if toggle:
                    emit(3, 0, 0, 1)
                else:
                    if all:
                        emit(4, 0, 0, 1)


PORTS.update({21: mount, 22: join_rows, 23: columns, 24: visit, 25: pen, 26: windows, 27: channel})
