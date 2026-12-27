"""Decode only the position wire format and check every shaped offset."""


def positions(font, display, shaped):
    block = frac = col = row = 0
    for g, p in shaped:
        assert g.codepoint and not p.x_advance and not p.y_advance
        value = ord(display[g.cluster])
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
            assert g.codepoint == font.get_nominal_glyph(value)
            yield g, value, x / 16, 50 - y / 16
            block = frac = col = row = 0
