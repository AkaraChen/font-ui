"""Decode only the position wire format and check every shaped offset."""


import uharfbuzz as hb


def verify_placement(font, display, shaped):
    """Compare every default cluster, glyph and metric to the display-only path."""
    buf = hb.Buffer()
    buf.add_str(display)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"calt": False, "DPLY": True}, shapers=["ot"])
    alternate = zip(buf.glyph_infos, buf.glyph_positions, strict=True)
    for (g, p), (other, pos) in zip(shaped, alternate, strict=True):
        assert (g.cluster, g.codepoint) == (other.cluster, other.codepoint)
        assert (p.x_advance, p.y_advance, p.x_offset, p.y_offset) == (
            pos.x_advance, pos.y_advance, pos.x_offset, pos.y_offset
        )
        yield g, p


def display_address(family, u, v):
    """Independent address oracle using the pre-composition cmap."""
    if family <= 10:
        return 0xF4000 + 256 * (family - 1) + 0x3000 * (u // 7 + 2 * (v // 7)) + 11 * (u % 7) + v % 7
    if 32 <= family < 41:
        return 0xE000 + 128 * (family - 32) + u
    if 3936 < family <= 3946:
        return 0xF6000 + 16 * (family - 3936) + u
    if family == 233:
        return 0xE920 + v
    if family == 4064:
        return 0xFE000 + 64 * v + u
    return family * 256 + u


def positions(font, display, shaped, *, spacing=False):
    cursor = 0
    block = frac = col = row = 0
    for g, p in verify_placement(font, display, shaped):
        assert g.codepoint and not p.y_advance
        value = ord(display[g.cluster])
        if spacing and 0xEA00 < value < 0xEE00:
            assert g.codepoint == font.get_nominal_glyph(value)
            assert not p.x_offset and not p.y_offset
            assert p.x_advance == (value - 0xEA00) * 16
            cursor += p.x_advance
            continue
        assert not p.x_advance
        if value == 0x2060:  # Zero-width shaping boundary around a movable range
            assert g.codepoint == font.get_nominal_glyph(32) and not p.x_offset and not p.y_offset
        elif 0xF800 <= value < 0xF900:
            block = value - 0xF800
        elif 0xF340 <= value < 0xF380:
            frac = value - 0xF340
        elif 0xF440 <= value < 0xF460:
            col = 32 * (value - 0xF440)
        elif 0xF640 <= value < 0xF660:
            row = 32 * (value - 0xF640)
        elif 0xF400 <= value < 0xF600:
            x = (block % 8 * 1024 + col + value - 0xF400 - 8) * 16 + frac % 16
        elif 0xF600 <= value < 0xF800:
            y = (58 - block // 8 * 1024 - row - (value - 0xF600)) * 16 - frac // 16 * 4
        else:
            assert (p.x_offset, p.y_offset) == (x, y)
            if spacing:
                assert abs(x) <= 8  # Only the residual half pixel can depend on offsets.
            if value >= 0x100000:
                a, b = map(ord, display[g.cluster + 1 : g.cluster + 3])
                assert 0xEA00 <= a < 0xEE00 and 0xEA00 <= b < 0xEE00
                assert g.codepoint != font.get_nominal_glyph(value)
                value = display_address(value - 0x100000, a - 0xEA00, b - 0xEA00)
            assert g.codepoint == font.get_nominal_glyph(value)
            yield g, value, (cursor + x) / 16, 50 - y / 16
            block = frac = col = row = 0
