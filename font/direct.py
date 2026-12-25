"""Build the generic source-reading font. No application inputs at build time."""

from string import digits

from components import NAMES, SLOTS, WORDS, components
from machine import ASCII, BODY, LETTERS, Machine, group, key, text, tile


def lex(m):
    # Bound a run exactly once. Input remains readable with calt disabled.
    raw = group(map(text, ASCII))
    m.mark("beginRun")
    m.mark("endRun")
    for start in [True, False]:
        name = "Begin" if start else "Finish"
        m.lookup(
            name,
            [
                f"sub {g} by " + (f"beginRun {g};" if start else f"{g} endRun;")
                for g in map(text, ASCII)
            ],
            feature=None,
        )
        context = f"{raw} {raw}'" if start else f"{raw}' {raw}"
        m.lookup(name + "Run", [f"ignore sub {context}; sub {raw}' lookup {name};"])
    m.lookup("Keys", [f"sub {raw} by {group(m.mark(key(c)) for c in ASCII)};"])
    m.chars = m.array("literal", len(BODY))
    # Scan quoted bytes before interpreting spaces, operators or keywords.
    inside = group(["openString", *m.chars])
    quote = key('"')
    m.mark("openString")
    m.mark("closeString")
    m.lookup(
        "Strings",
        [
            f"sub {inside} {quote}' by closeString;",
            f"sub {inside} {group(map(key, BODY))}' by {group(m.chars)};",
            f"sub {quote}' by openString;",
        ],
    )
    m.lookup(
        "Symbols",
        [
            f"sub {key(c)} {key(c)} by {m.mark(n)};"
            for c, n in [("-", "tape"), ("=", "equal"), (".", "concat")]
        ],
    )
    events = [m.mark("raw" + str(i)) for i in SLOTS]
    m.lookup(
        "Tape", [f"sub {group(['tape', *events])} {key(c)}' by {e};" for c, e in zip("ABC", events)]
    )
    m.lookup(
        "Adjacent",
        [
            f"sub {group(map(key, digits))} {group(map(key, LETTERS))}' by {m.mark('bad')};",
            f"sub {group([*map(key, digits), m.mark('afterNumber')])} {key(' ')}' by afterNumber;",
            f"sub afterNumber {group(map(key, digits))}' by bad;",
        ],
    )

    tail = m.array("tail", len(LETTERS + digits))
    m.lookup(
        "Words",
        [
            f"sub {group(list(map(key, LETTERS)) + tail)} {group(map(key, LETTERS + digits))}' by {group(tail)};"
        ],
    )

    def word(s):
        return " ".join([key(s[0])] + [tail[(LETTERS + digits).index(c)] for c in s[1:]])

    m.lookup("Keywords", [f"sub {word(s)} by {m.mark('kw' + s)};" for s in WORDS + NAMES])
    m.lookup("Space", [f"sub {key(' ')} by NULL;", "sub afterNumber by NULL;"])


def expression(m):
    # Recognize the complete expression, ignoring only string contents.
    d = list(map(key, digits))
    m.numbers = m.array("digit", 10)
    expr = [
        "kwreturn",
        "kwButton",
        key("{"),
        "kwlabel",
        key("="),
        "openString",
        "closeString",
        "concat",
        key("("),
        group(d),
        group(map(key, "+*")),
        group(d),
        key(")"),
        key("}"),
        "endRun",
    ]
    m.lookup(
        "Expression",
        [f"sub beginRun' {' '.join(expr)} by {m.mark('expr')};"],
        [g for g in m.hidden if g not in m.chars],
    )
    sums = []
    for op in "+*":
        for i, a in enumerate(d):
            for j, b in enumerate(d):
                n = i + j if op == "+" else i * j
                sums.append(f"sub {a} {key(op)} {b} by {m.mark('value' + str(n))};")
    m.lookup("ALU", sums)
    m.lookup(
        "Decimal",
        [
            f"sub {g} by {' '.join(m.numbers[int(i)] for i in g[5:])};"
            for g in m.hidden
            if g.startswith("value")
        ],
    )


def reveal(m):
    m.lookup(
        "Print", ["sub expr by action;", "sub beginRun by " + " ".join(map(text, "ERROR")) + ";"]
    )
    m.lookup(
        "Reveal",
        [
            f"sub {group(['action', *map(tile, ASCII)])} {group(m.chars + m.numbers)}' by {group(map(tile, BODY + digits))};",
            f"sub {group(['action', *map(tile, ASCII)])} endRun' by action.end;",
        ],
        [*m.chars, *m.numbers, "endRun"],
    )


if __name__ == "__main__":
    machine = Machine()
    lex(machine)
    expression(machine)
    components(machine)
    reveal(machine)
    machine.make()
