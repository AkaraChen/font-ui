"""Bounded nested blocks and fresh identity for empty table constructors."""

from machine import group, key


def blocks(m):
    # Project the token stream to opening / closing keywords. Pair only
    # innermost neighbours on each pass. Hide both members of a matched
    # pair on the next pass, retaining the positions of their bodies.
    tokens = ["kwdo", "kwif", "kwfunction"]
    opened = [m.mark("open" + name) for name in ("Do", "If", "Function")]
    closed = [m.mark("close" + name) for name in ("Do", "If", "Function")]
    pending = [*tokens, "kwend"]
    for i in range(8):
        new = m.array(f"pair{i}x", len(tokens))
        m.lookup(f"PairOpen{i}", [f"sub {group(tokens)}' kwend by {group(new)};"], pending)
        end = m.array(f"end{i}x", len(tokens))
        m.lookup(
            f"PairEnd{i}",
            [f"sub {a} kwend' by {b};" for a, b in zip(new, end)],
            pending + new + end,
        )
        m.lookup(f"EndSave{i}", [f"sub {group(end)} by {group(closed)};"])
        m.lookup(f"PairSave{i}", [f"sub {group(new)} by {group(opened)};"])
    # The statement cursor still distinguishes a function body from a
    # do block. Unknown and unpaired statements stay visible to Locate.
    m.lookup("Unpaired", [f"sub {g} by bad;" for g in pending])
    m.lookup(
        "RestorePairs",
        [
            "sub openIf by kwif;",
            "sub closeIf by kwend;",
            "sub openFunction by kwfunction;",
            "sub closeFunction by kwend;",
        ],
    )


def tables(m):
    allocation = m.mark("allocate")
    refs = m.array("emptyTable", 4)
    m.lookup("NewTable", [f"sub {key('{')} {key('}')} by {allocation};"])
    m.lookup(
        "FreshTable",
        [f"sub {prev} {allocation}' by {cur};" for prev, cur in zip(["beginRun", *refs], refs)],
        ["beginRun", allocation, *refs],
    )
    return refs
