"""Lex a whole buffer. Identifiers are compared by spelling, including
the terminator. Keep literal bytes beside the program for later copying."""

import itertools
from string import ascii_letters, digits

from machine import bank, rename
from ot import seq

CHARS = "".join(map(chr, range(32, 127))) + "\n\r\t\v\f"
KEYS = ascii_letters + digits
NAMES = bank("id", 16)
FUN = bank("fn", 8)
END = bank("end", len(FUN))
LIT = bank("str", 24)
CHAR = bank("char", 95)
KEY = ["chr" + str(ord(c)) for c in KEYS]
NUM = bank("num", 128)
BUILTINS = ["Row", "Column", "Space", "Text", "Action", "tostring"]
FIELDS = ["padding", "gap", "radius", "fill", "onClick", "label"]
STYLES = ["body", "medium", "large", "small", "muted", "title"]
COLORS = ["tint", "panel", "paper", "shade"]
# Keep the original display banks and their ordinal wire IDs as prefixes.
# Additional constructor fields. Position determines the display-list wire ID.
PROPERTIES = [
    "port",
    "slot",
    "px",
    "py",
    "wide",
    "high",
    "grow",
    "stretch",
    "grid",
    "outline",
    "shadow",
    "icon",
    "minWidth",
    "maxWidth",
    "above",
    "below",
    "viewport",
    "inset",
    "channel",
    "initial",
    "listen",
    "toggle",
    "choose",
    "push",
    "pop",
    "all",
    "visible",
    "hidden",
    "active",
    "inactive",
    "item",
    "source",
    "column",
    "summary",
    "series",
    "axis",
    "stroke",
    "swatch",
    "labelFrom",
    "dataKey",
    "tag",
    "align",
    "bind",
    "rowFill",
    "breakAt",
    "cap",
    "selectBy",
    "divisor",
    "shift",
    "curve",
    "guides",
]
FIELDS += PROPERTIES
STYLES += ["brand", "inverse", "badge"]
COLORS += ["ink", "border", "accent", "graphite", "silver", "mutedPaint"]
WORDS = (
    ["local", "function", "return", "end", "global", "const", "if", "then", "else"]
    + BUILTINS
    + FIELDS
)
SYMS = dict(
    zip(
        "(){}=,;+-*<>",
        ["lp", "rp", "lb", "rb", "eq", "comma", "semi", "add", "sub", "mul", "lt", "gt"],
    )
)
TOKENS = [
    *NAMES,
    *FUN,
    *END,
    *LIT,
    *KEY,
    *NUM,
    *WORDS,
    *SYMS.values(),
    *STYLES,
    *COLORS,
    "concat",
    "eof",
    "bad",
]
EVENT = bank("event", len(KEYS))
SOURCE = ["src." + s for s in TOKENS]
PC = "cursor"
SEP = 0x100
QUERY = bank("query", 128)


def lex(a):
    raw = {c: f"u{ord(c):04X}" for c in CHARS}
    a.cmap.update({ord(c): g for c, g in raw.items()})
    a.cmap[SEP] = "events"
    a.cmap.update({SEP + 1 + i: g for i, g in enumerate(QUERY)})
    # Canvas normalizes ASCII line breaks. These aliases preserve them for
    # lexical comments, with no inspection of neighbouring characters.
    a.cmap.update({0x1A0 + i: raw[c] for i, c in enumerate(CHARS[95:])})
    # Latin aliases let text engines that segment on spaces or punctuation
    # shape a whole source run without losing lexical boundaries.
    a.cmap.update({0x200 + ord(c): raw[c] for c in CHARS[:95]})
    a.cmap[0x1B0] = "fuel"
    a.change({"fuel": []}, repeat=1)
    chars = list(raw.values())

    def change(d):
        return a.change(d, repeat=1)

    def sub(g, x):
        return a.change(dict.fromkeys(seq(g), x))

    def once(rules, **opts):
        return a.context(rules, repeat=1, **opts)

    start = a.change({g: ["boot", g] for g in chars})
    once([([chars], [], [[*chars, "events"]], []), ([chars], [(0, start)])])
    stop = a.change({g: [g, "eof"] for g in chars})
    # Input events are separate from Lua comments, in the same run.
    once(
        [
            (
                [list(map(raw.get, KEYS))],
                [(0, a.change(rename(list(map(raw.get, KEYS)), EVENT)))],
                [["events", *EVENT]],
                [],
            )
        ]
    )
    once([([chars], [], [], [chars]), ([chars], [(0, stop)])])
    change({"events": []})
    # Quoted and commented bytes must not participate in name recognition.
    other = [raw[c] for c in CHARS if c not in "\n\r"]
    rules = [
        ([raw["#"]], [(0, sub(raw["#"], "comment"))], ["boot"], []),
        ([other], [(0, sub(other, "comment"))], ["comment"], []),
    ]
    quoted = {}
    for i, c in enumerate("\"'"):
        q = raw[c]
        letters = bank(f"quoted{i}.", 95)
        inside = [f"open{i}", *letters]
        rules.extend(
            [
                ([q], [(0, sub(q, "close"))], [inside], []),
                ([chars[:95]], [(0, a.change(rename(chars[:95], letters)))], [inside], []),
            ]
        )
        quoted.update(rename(letters, CHAR))
    rules.append(([raw["-"]], [(0, sub(raw["-"], "comment"))], [], [raw["-"]]))
    for i, c in enumerate("\"'"):
        rules.append(([raw[c]], [(0, sub(raw[c], f"open{i}"))]))
        quoted[f"open{i}"] = "open"
    once(rules)
    change(quoted)

    def literal(s):
        return ("open", *[CHAR[ord(c) - 32] for c in s], "close")

    a.join({literal(s): s for s in STYLES + COLORS} | {literal(k): v for k, v in zip(KEYS, KEY)})
    number(a, "open", LIT)
    # Isolate whole identifiers before forming keyword ligatures.
    first = [raw[c] for c in ascii_letters + "_"]
    nums = [raw[c] for c in digits]
    tail = bank("tail", len(first + nums))
    once([([first + nums], [(0, a.change(rename(first + nums, tail)))], [[*first, *tail]], [])])
    last = a.change({v: [v, "period"] for v in first + tail})
    once([([first + tail], [], [], [tail]), ([first + tail], [(0, last)])])
    spelling = dict(zip(ascii_letters + "_" + digits, tail))
    a.join({(raw[s[0]], *map(spelling.get, s[1:]), "period"): s for s in WORDS})
    change({g: ["name", t] for g, t in zip(first, tail)})
    # Field names are ordinary identifiers in parameters and expressions.
    # Preserve only the named keys of a constructor.
    once(
        [
            (
                [FIELDS],
                [(0, a.change({k: "field." + k for k in FIELDS}))],
                [[raw[c] for c in "{,;"]],
                [raw["="]],
            )
        ],
        visible=[
            *FIELDS,
            *(raw[c] for c in CHARS if not c.isspace()),
            *tail,
            *WORDS,
            "name",
            "period",
        ],
    )
    change(
        {k: ["name", *map(spelling.get, k), "period"] for k in FIELDS}
        | {"field." + k: k for k in FIELDS}
    )
    intern(a, tail + ["period"])
    a.join({(raw["."], raw["."]): "concat"})
    # Longer numbers leave an adjacent operand, which cannot reduce.
    a.join({tuple(raw[c] for c in str(i)): NUM[i] for i in range(10, len(NUM))})
    change(
        {g: "bad" for g in [*chars, *tail, "name", "period", "open"]}
        | {raw[c]: [] for c in " \n\t\r\v\f"}
        | {"comment": []}
        | {raw[c]: v for c, v in SYMS.items()}
        | rename(nums, NUM[:10])
    )
    # Normalize the declaration sugar, then number definitions by source
    # order. A filtered innermost-pair pass identifies matching ends.
    a.join({("local", "function", n): "define" + n for n in NAMES})
    change({"define" + n: ["local", n, "eq", "function"] for n in NAMES})
    number(a, "function", FUN)
    paired = bank("paired", len(FUN))
    for _ in FUN:
        once(
            [
                ([f, "end"], [(0, sub(f, p)), (1, sub("end", e))])
                for f, p, e in zip(FUN, paired, END)
            ],
            visible=FUN + ["end"],
        )
    change(rename(paired, FUN))
    change(rename(TOKENS, SOURCE) | {"boot": ["init", PC]})


def number(a, item, labels):
    rules = [
        ([item], [(0, a.change({item: dst}))], [prev], [])
        for prev, dst in itertools.pairwise(labels)
    ]
    a.context(
        [*rules, ([item], [], [labels[-1]], []), ([item], [(0, a.change({item: labels[0]}))])],
        visible=[item, *labels],
        repeat=1,
    )


def intern(a, alphabet):
    # Compare one column at a time against the first remaining identifier.
    # A mismatch is restored so it can be selected on a later pass.
    root, other = "root", "name"
    size = len(alphabet)
    width = 17
    ref = [bank(f"ref{i}.", size) for i in range(width)]
    cand = [bank(f"other{i}.", size) for i in range(width)]
    same, miss, valid = [bank(prefix, size) for prefix in ("same", "miss", "valid")]
    select = a.context(
        [([other], [], [[other, root]], []), ([other], [(0, a.change({other: root}))])],
        visible=[root, other],
    )
    columns = []
    for head, rows in [(root, ref), (other, cand)]:
        for prev, row in zip([head, *rows], rows):
            columns.append(([alphabet], [(0, a.change(rename(alphabet, row)))], [prev], []))
    order = a.context(columns)
    tests = []
    yes = a.change({g: s for row in cand for g, s in zip(row, same)})
    no = a.change({g: s for row in cand for g, s in zip(row, miss)})
    for r, c in zip(ref, cand):
        compare = a.context(
            [([y], [(0, yes)], [x], []) for x, y in zip(r, c)] + [([c], [(0, no)])], visible=r + c
        )
        tests.append(([c], [(0, compare)]))
    compare = a.context(tests)
    own = a.change({g: s for row in ref for g, s in zip(row, same)})
    check = a.context(
        [([same], [(0, a.change(rename(same, valid)))], [[root, other, *valid[:-1]]], [])]
    )
    reset = a.change({g: s for row in [valid, miss, same] for g, s in zip(row, alphabet)})
    # ReverseChainSingleSubst goes from an accepted terminator to its start.
    from ot import words

    left = a.cover(valid[:-1])
    right = a.cover([valid[-1], "drop"])
    rev = (
        words(
            1,
            12 + 2 * (size - 1),
            0,
            1,
            12 + 2 * (size - 1) + len(left),
            size - 1,
            *([a.gid("drop")] * (size - 1)),
        )
        + left
        + right
    )
    erase = a.lookup(8, [rev])
    trim = a.change({"drop": [], valid[-1]: [], root: "bad"})
    for n in NAMES:
        assign = a.context([([[root, other]], [(0, a.change({root: n, other: n}))], [], ["drop"])])
        for k in [select, order, compare, own, check, erase, assign, trim, reset]:
            a.passes.append(len(a.entries))
            a.entries.append(a.entries[k])
