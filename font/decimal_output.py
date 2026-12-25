"""Signed %d from a pair of LSB-first 64-bit glyph streams."""

from machine import BODY, group


def fmt_rules(m, head, advance, rules):
    advance(["execPrintArgs"], ["formatSite"], "execFormat")
    advance(["execFormat"], ["k40"], "execFmtArgs")
    advance(["execFmtArgs"], ["openString"], "execFmtString")
    # Mark the template on a forward scan. Materialize its characters
    # only if both placeholders have a corresponding bound argument.
    allowed = [c for c in m.chars + m.esc if c != m.chars[BODY.index("%")]]
    templates = []
    prev = "execFmtString"
    for i in range(3):
        part = m.array(f"execSegment{i}x", len(allowed))
        templates.extend(zip(part, allowed))
        states = [prev, *part]
        rules.append(f"sub {group(states)} {group(allowed)}' by {group(part)};")
        if i < 2:
            prev = f"execSlot{i}"
            percent = "execPercent" + str(i)
            advance(states, [m.chars[BODY.index("%")]], percent)
            advance([percent], [m.chars[BODY.index("d")]], prev)
    advance(states, ["closeString"], "execFmtQuoted")
    prev = ["execFmtQuoted"]
    for i in range(2):
        comma = "execSep" + str(i)
        advance(prev, ["k44"], comma)
        arg = m.array(f"execVariable{i}x", len(head))
        rules.append(f"sub {comma} {group(head)}' by {group(arg)};")
        prev = arg
    advance(arg, ["k41"], "execEndArgs")
    advance(["execEndArgs"], ["k41"], "execFmtEnd")
    return templates


def decimal(m, bits, prefix, slot, start="execRng", places=19):
    """Repeated division by 10. Quotient and remainder travel in one glyph."""
    # Mark the sign from the most significant bit and propagate it backwards.
    neg = m.array(prefix + "Neg", 2)
    flip = m.array(prefix + "Flip", 2)
    sign = m.mark(prefix + "Sign")
    end = m.mark(prefix + "End")
    m.lookup(prefix + "SignBit", [f"sub {bits[1]} {end}' by {sign};"], bits + [end])
    m.lookup(
        prefix + "Negative",
        [f"rsub {group(bits)}' {group([sign, *neg])} by {group(neg)};"],
        bits + neg + [sign],
    )
    m.lookup(
        prefix + "Negate",
        [
            f"sub {group(flip)} {group(neg)}' by {group(flip[::-1])};",
            f"sub {neg[1]}' by {flip[1]};",
        ],
        neg + flip,
    )
    m.lookup(prefix + "Magnitude", [f"sub {group(neg + flip)} by {group(bits * 2)};"])
    d = m.array(prefix + "Remainder", 20)
    low = m.array(prefix + "Low", 20)
    shifted = m.array(prefix + "Extract", 10)
    take = m.array(prefix + "Take", 10)
    m.lookup(
        prefix + "Emit", [f"sub {c} by {slot} {v};" for c, v in zip(shifted, take)], feature=None
    )
    # All decimal places use the same ten digit substitutions.
    for digit, glyph in enumerate(shifted):
        m.lookup(f"{prefix}Digit{digit}", [f"sub {slot} by {glyph};"], feature=None)
    for i in range(places):
        # Reverse chaining has to be top-level. It consumes the previous
        # (more significant) column's remainder before overwriting this bit.
        m.lookup(
            prefix + "Pass" + str(i),
            [
                f"rsub {group(bits)}' [{d[r]} {d[r + 10]}] by {group(d[2 * r : 2 * r + 2])};"
                for r in range(10)
            ]
            + [f"rsub {group(bits)}' [{end} {sign}] by {group(d[:2])};"],
            bits + d + [end, sign],
        )
        m.lookup(
            prefix + "Mark" + str(i),
            [f"sub {start} {group(d)}' by {group(low)};"],
            [start, *d, *low],
        )
        m.lookup(
            prefix + "Extract" + str(i),
            [f"sub [{low[r]} {low[r + 10]}] {slot}' lookup {prefix}Digit{r};" for r in range(10)],
            [*low, slot],
        )
        m.lookup(prefix + "Push" + str(i), [f"sub {group(shifted)}' lookup {prefix}Emit;"])
        m.lookup(
            prefix + "Carry" + str(i),
            [f"sub {group(d + low)} by {group(([bits[0]] * 10 + [bits[1]] * 10) * 2)};"],
        )
    return sign, end, take


def render_format(m, head, state, first, second, templates, output):
    # Resolve each variable independently. Do not rely on the order of the
    # local declaration, nor assume the two references are distinct.
    for j in range(2):
        args = m.array(f"execVariable{j}x", len(head))
        for i, decl in enumerate([second, first]):
            name = m.mark(f"arg{j}lane{1 - i}")
            m.lookup(
                f"Arg{j}from{i}",
                [f"sub {d} {a}' by {name};" for d, a in zip(decl, args)],
                decl + args,
            )
    selectors = [[f"arg{j}lane{i}" for i in range(2)] for j in range(2)]
    valid = m.mark("formatReady")
    m.lookup(
        "CheckFormat",
        [f"sub {group(selectors[0])} {group(selectors[1])} execFmtEnd' by {valid};"],
        [*selectors[0], *selectors[1], "execFmtEnd"],
    )
    m.lookup("FormatStop", ["sub execFmtEnd by unsupported;"])
    m.lookup(
        "FormatOutput",
        [f"sub {src} by {output[(m.chars + m.esc).index(c)]};" for src, c in templates],
    )
    for j in range(2):
        prefix = f"format{j}"
        signed = m.array(prefix + "Bit", 2)
        slot = m.mark(prefix + "Slot")
        m.lookup(
            prefix + "SlotStart", [f"sub execSlot{j}' {valid} by {slot};"], [f"execSlot{j}", valid]
        )
        # Copy the referenced bit lane, preserving all state glyphs.
        for i in range(2):
            name = prefix + "Copy" + str(i)
            linked = m.array(name + "Linked", len(state))
            m.lookup(
                name + "Lane",
                [f"rsub {group(state)}' {group([selectors[j][i], *linked])} by {group(linked)};"],
                state + selectors[j] + linked,
            )
            m.lookup(
                name,
                [
                    f"sub {mark} by {g} {signed[(v >> (4 + i)) & 1]};"
                    for v, (mark, g) in enumerate(zip(linked, state))
                ],
            )
        end = m.mark(prefix + "End")
        m.lookup(prefix + "Terminate", [f"sub execSeeded by {end} execSeeded;"])
        sign, end, take = decimal(m, signed, prefix, slot)
        minus = m.mark(prefix + "Minus")
        m.lookup(prefix + "MinusSign", [f"sub {sign} {slot}' by {minus};"], [sign, slot])
        m.lookup(
            prefix + "Strip",
            [
                f"sub [{slot} {minus} {m.mark(prefix + 'Zero')}] {take[0]}' {group(take)} by {prefix}Zero;"
            ],
        )
        m.lookup(
            prefix + "Digits",
            [f"sub {g} by execOut{48 + i};" for i, g in enumerate(take)]
            + [f"sub {minus} by execOut45;"],
        )
        m.lookup(
            prefix + "Remove",
            [f"sub {g} by NULL;" for g in [slot, prefix + "Zero", *signed, end, sign]],
        )
    m.lookup("FinishFormat", [f"sub {valid} by execPrint;"])
