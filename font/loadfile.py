"""Lua file boundaries, comment and quote states within a single HB buffer."""

from machine import ASCII, BODY, group, key

SPACE = "\n\r\t\v\f"
CHARS = ASCII + SPACE


def scan(m):
    # A trailing --ABC is the host event channel. Other line comments are
    # lexical whitespace. Match quotes first so "--" in a label stays text.
    m.chars = m.array("literal", len(BODY))
    inside = group(["openString", *m.chars])
    quote = key('"')
    space = key(" ")
    other = group(map(key, CHARS.replace("\n", "").replace("\r", "")))
    raw = group(map(key, CHARS))
    for name in ("openString", "closeString", "lineComment", "tapeStart", "tape"):
        m.mark(name)
    rules = [
        f"sub beginRun {key('#')}' by lineComment;",
        f"sub lineComment {other}' by lineComment;",
        f"sub {inside} {quote}' by closeString;",
        f"sub {inside} {group(map(key, BODY))}' by {group(m.chars)};",
    ]
    ends = []
    for level in range(3):
        start = "-" + "[" + "=" * level + "["
        stop = "]" + "=" * level + "]"
        state = m.mark("block" + str(level))
        rules.append(f"sub k45' {' '.join(map(key, start))} by {state};")
        prev = state
        for index, c in enumerate(stop):
            nxt = m.mark(f"stop{level}_{index}")
            suffix = " ".join(map(key, stop[index + 1 :]))
            rules.append(f"sub {prev} {key(c)}' {suffix} by {nxt};")
            prev = nxt
        ends.append(prev)
        rules.append(f"sub {state} {raw}' by {state};")
    rules += [
        f"sub k45' k45 {group(['endRun', *map(key, 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')])} by tapeStart;",
        "sub tapeStart k45' by tape;",
        "sub k45' k45 by lineComment;",
        f"sub {quote}' by openString;",
    ]
    m.lookup("Scan", rules)
    # Reject unterminated blocks instead of eating the rest of the chunk.
    m.lookup("Closed", [f"sub block{i}' endRun by {m.mark('bad')};" for i in range(3)])
    m.lookup(
        "Trivia",
        [
            f"sub {g} by {space};"
            for g in m.hidden
            if g.startswith(("block", "stop")) or g == "lineComment"
        ]
        + [f"sub {key(c)} by {space};" for c in SPACE]
        + ["sub tapeStart by NULL;"],
    )
