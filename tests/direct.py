"""Standalone shaping. Only source and an optional raw Lua comment enter HB."""
from io import BytesIO
from pathlib import Path
import hashlib
import json
import uharfbuzz as hb
from fontTools.ttLib import TTFont

out = Path('test-results')
out.mkdir(exist_ok=True)
ttf = Path('web/fonts/LuaUI.ttf')
woff = ttf.with_suffix('.woff2')
sfnt = TTFont(woff)
sfnt.flavor = None
buf = BytesIO()
sfnt.save(buf)
fonts = [hb.Font(hb.Face(data)) for data in (ttf.read_bytes(), buf.getvalue())]
print('HarfBuzz', hb.version_string(), 'woff2', hashlib.sha256(woff.read_bytes()).hexdigest())


def shape(font, source, **features):
    b = hb.Buffer()
    b.add_str(source)
    b.guess_segment_properties()
    hb.shape(font, b, {'calt': True, 'ss01': True, **features})
    return [(font.glyph_to_string(g.codepoint), p.x_advance, p.x_offset, p.y_offset)
            for g, p in zip(b.glyph_infos, b.glyph_positions)]


def check(source, expected, **features):
    glyphs = shape(fonts[0], source, **features)
    assert glyphs == shape(fonts[1], source, **features)
    names = [name for name, w, _, _ in glyphs if w]
    if expected == 'ERROR':
        assert names == [f'u{ord(c):04X}' for c in expected], names
    else:
        assert names[0] == 'action' and names[-1] == 'action.end', names
        label = ''.join(chr(int(g.split('.')[1], 16)) for g in names[1:-1])
        assert label.replace('─', ' ') == expected, label
    assert not any(n.startswith('action') for n, *_ in shape(fonts[0], source, calt=False))
    print(source, '→', expected)
    return dict(source=source, glyphs=glyphs, expected=expected)


results = []
for source, value in [
    ('return Button{label="Score "..(2+3)}', 'Score 5'),
    ('return Button { label = "Try++ " .. (7 * 8) }', 'Try++ 56'),
    ('return Button{label="Bad "..(1-2)}', 'ERROR'),
    ('returnButton{label="Bad "..(1+2)}', 'ERROR'),
]:
    results.append(check(source, value))
(out / 'expressions.json').write_text(json.dumps(results, indent=2))
