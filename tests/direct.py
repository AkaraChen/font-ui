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


def native(source, events):
    from subprocess import check_output
    return check_output(['dist/complete/src/lua', 'tests/oracle.lua', events],
                        input=source, text=True).splitlines()


def run(name, source, events):
    wire = source + '--' + events
    trace = dict(name=name, text=wire, source=source, events=events)
    for enabled in (True, False):
        glyphs = shape(fonts[0], wire, ss01=enabled)
        assert glyphs == shape(fonts[1], wire, ss01=enabled)
        labels = []
        for g, w, x, y in glyphs:
            if not w:
                continue
            if g == 'action':
                label = ''
            elif g == 'action.end':
                labels.append(label)
            else:
                assert g.startswith('action.'), (name, g)
                label += chr(int(g.split('.')[1], 16)).replace('─', ' ')
        expected = native(wire, events if enabled else '')
        assert labels == expected, (name, wire, labels, expected)
        trace['on' if enabled else 'off'] = dict(native=expected, observed=labels, glyphs=glyphs)
    print(name, events, trace['on']['observed'], trace['off']['observed'])
    return trace


sample = Path('web/direct.lua').read_text()
change = sample.replace('return Button', 'local by = count == 1 and 5 or step return Button').replace(
    'count + step', 'count + by')
label = sample.replace('"Count "', '(count == 1 and "One " or "Count ")')
both = change.replace('== 1', '== 7').replace('"Count "', '(count == 7 and "Seven " or "N ")')
renamed = sample.replace('Counter', 'Meter').replace('count', 'score').replace('step', 'k').replace(
    '= 0', '= 12').replace('"Count "', '"Points + "').replace('Meter(1)', 'Meter(4)').replace(
    'Meter(5)', 'Meter(8)').replace('a(), b()', 'b(), a()')
third = sample.replace('a, b =', 'a, b, c =').replace('Counter(5)', 'Counter(5), Counter(7)').replace(
    'a(), b()', 'c(), b(), a()')
one = sample.replace(', b =', ' =').replace(', Counter(5)', '').replace(', b()', '')
shared = sample.replace('a(), b()', 'a(), b(), a()')
cases = [
    ('initial', sample, ''), ('independent', sample, 'ABA'), ('label', label, 'A'),
    ('dynamic', change, 'AA'), ('late', both, 'A'*7), ('after', both, 'A'*8),
    ('later', label.replace('== 1', '== 37'), 'A'*37),
    ('renamed', renamed, 'ABA'), ('three', third, 'CABAA'), ('shared', shared, 'CBA'),
    ('one', one, 'AAA'), ('limit', one.replace('= 0', '= 99').replace('Counter(1)', 'Counter(9)'), 'A'*48),
]
traces = [run(*case) for case in cases]
for wire in [sample.replace('= 0', '= 1  2'), sample + '--C', sample + '--' + 'A'*49, sample.replace('b()', 'x()'),
             sample.replace('count + step', 'count + count'), sample.replace('a, b', 'a, a'),
             sample.replace('Counter(5)', 'Meter(5)'), sample.replace('Counter(5)', 'Counter(10)'),
             sample.replace('count + step', 'count * step'), sample.replace('= 0', '= 100'),
             sample.replace('Count ', '1234567890123'), sample.replace('a, b =', 'a ='),
             sample.replace(', Counter(5)', ''), sample.replace('count = count', 'a = count')]:
    check(wire, 'ERROR')
(out / 'direct.json').write_text(json.dumps(traces, indent=2))
