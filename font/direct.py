"""Generate a source-reading font. No Lua input or program data at build time."""
from pathlib import Path
from string import ascii_letters, digits

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
FONTS = ROOT / "web/fonts"
ASCII = ''.join(map(chr, range(32, 127)))
LETTERS = ascii_letters + "_"
BODY = ASCII.replace('"', '').replace('\\', '')


def group(items):
    return '[' + ' '.join(items) + ']'


def text(c):
    return 'space' if c == ' ' else f'u{ord(c):04X}'


def key(c):
    return 'k' + str(ord(c))


def tile(c):
    return 'action.' + ('2500' if c == ' ' else f'{ord(c):04X}')


class Machine:
    def __init__(self):
        self.hidden = {}
        self.defs = []
        self.features = {}

    def mark(self, name):
        self.hidden[name] = None
        return name

    def array(self, name, size):
        return [self.mark(f'{name}{i}') for i in range(size)]

    def lookup(self, name, rules, visible=None, feature='calt'):
        flag = ''
        if visible:
            self.defs.append(f'@see{name} = {group(visible)};')
            flag = f'lookupflag UseMarkFilteringSet @see{name};'
        self.defs.append(f'lookup {name} {{ {flag}\n' + '\n'.join(rules) + f'\n}} {name};')
        if feature:
            self.run(name, feature)

    def run(self, name, feature='calt'):
        self.features.setdefault(feature, []).append(f'lookup {name};')

    def make(self):
        font = instantiateVariableFont(TTFont(FONTS / 'PortableUI.ttf', recalcTimestamp=False), {'PADX': 0})
        del font['GSUB']
        for name in self.hidden:
            assert name not in font['glyf'], name
            font['glyf'][name] = TTGlyphPen(None).glyph()
            font['hmtx'][name] = (0, 0)
        font.setGlyphOrder(font['glyf'].glyphOrder)
        code = ['languagesystem DFLT dflt;', 'languagesystem latn dflt;',
                f'table GDEF {{ GlyphClassDef , , {group(self.hidden)}, ; }} GDEF;'] + self.defs
        for tag, rules in self.features.items():
            code.append(f'feature {tag} {{ ' + ' '.join(rules) + f' }} {tag};')
        addOpenTypeFeaturesFromString(font, '\n'.join(code))
        for i, value in [(1, 'Lua UI'), (4, 'Lua UI Regular'), (6, 'LuaUI-Regular')]:
            font['name'].setName(value, i, 3, 1, 0x409)
        font.recalcTimestamp = False
        for ext in ['ttf', 'woff2']:
            font.flavor = None if ext == 'ttf' else ext
            font.save(FONTS / ('LuaUI.' + ext))


def lex(m):
    # Bound a run exactly once. Input remains readable with calt disabled.
    raw = group(map(text, ASCII))
    m.mark('beginRun')
    m.mark('endRun')
    for start in [True, False]:
        name = 'Begin' if start else 'Finish'
        m.lookup(name, [f'sub {g} by ' + (f'beginRun {g};' if start else f'{g} endRun;')
                        for g in map(text, ASCII)], feature=None)
        context = f"{raw} {raw}'" if start else f"{raw}' {raw}"
        m.lookup(name+'Run', [f"ignore sub {context}; sub {raw}' lookup {name};"])
    m.lookup('Keys', [f'sub {raw} by {group(m.mark(key(c)) for c in ASCII)};'])
    m.chars = m.array('literal', len(BODY))
    # Scan quoted bytes before interpreting spaces, operators or keywords.
    inside = group(['openString', *m.chars])
    quote = key('"')
    m.mark('openString')
    m.mark('closeString')
    m.lookup('Strings', [
        f"sub {inside} {quote}' by closeString;",
        f"sub {inside} {group(map(key, BODY))}' by {group(m.chars)};",
        f"sub {quote}' by openString;"])
    m.lookup('Symbols', [f"sub {key(c)} {key(c)} by {m.mark(n)};"
                         for c, n in [('-', 'tape'), ('=', 'equal'), ('.', 'concat')]])
    events = [m.mark('raw'+str(i)) for i in SLOTS]
    m.lookup('Tape', [f"sub {group(['tape', *events])} {key(c)}' by {e};"
                      for c, e in zip('ABC', events)])
    m.lookup('Adjacent', [
        f"sub {group(map(key, digits))} {group(map(key, LETTERS))}' by {m.mark('bad')};",
        f"sub {group([*map(key, digits), m.mark('afterNumber')])} {key(' ')}' by afterNumber;",
        f"sub afterNumber {group(map(key, digits))}' by bad;"])

    tail = m.array('tail', len(LETTERS + digits))
    m.lookup('Words', [
        f"sub {group(list(map(key, LETTERS))+tail)} {group(map(key, LETTERS + digits))}' by {group(tail)};"])
    def word(s):
        return ' '.join([key(s[0])] + [tail[(LETTERS + digits).index(c)] for c in s[1:]])
    m.lookup('Keywords', [f"sub {word(s)} by {m.mark('kw'+s)};"
                          for s in WORDS + NAMES])
    m.lookup('Space', [f'sub {key(" ")} by NULL;', 'sub afterNumber by NULL;'])


def expression(m):
    # Recognize the complete expression, ignoring only string contents.
    d = list(map(key, digits))
    m.numbers = m.array('digit', 10)
    expr = ['kwreturn', 'kwButton', key('{'), 'kwlabel', key('='), 'openString',
            'closeString', 'concat', key('('), group(d), group(map(key, '+*')),
            group(d), key(')'), key('}'), 'endRun']
    m.lookup('Expression', [f"sub beginRun' {' '.join(expr)} by {m.mark('expr')};"],
             [g for g in m.hidden if g not in m.chars])
    sums = []
    for op in '+*':
        for i, a in enumerate(d):
            for j, b in enumerate(d):
                n = i+j if op == '+' else i*j
                sums.append(f"sub {a} {key(op)} {b} by {m.mark('value'+str(n))};")
    m.lookup('ALU', sums)
    m.lookup('Decimal', [f"sub {g} by {' '.join(m.numbers[int(i)] for i in g[5:])};"
                         for g in m.hidden if g.startswith('value')])


def reveal(m):
    m.lookup('Print', ["sub expr by action;", "sub beginRun by " +
                        ' '.join(map(text, 'ERROR')) + ";"])
    m.lookup('Reveal', [
        f"sub {group(['action', *map(tile, ASCII)])} {group(m.chars+m.numbers)}' by {group(map(tile, BODY+digits))};",
        f"sub {group(['action', *map(tile, ASCII)])} endRun' by action.end;"],
        [*m.chars, *m.numbers, 'endRun'])


if __name__ == '__main__':
    from components import SLOTS, NAMES, WORDS, components
    machine = Machine()
    lex(machine)
    expression(machine)
    components(machine)
    reveal(machine)
    machine.make()
