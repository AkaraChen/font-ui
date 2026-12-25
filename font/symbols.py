"""Intern local spellings from the input, without a build-time name list.

One pass chooses the next multi-letter declaration and compares its spelling
with every later occurrence. The terminating cell participates in equality,
so prefixes never alias. Partial matches survive intact for the next pass.
"""

from string import digits

from machine import LETTERS, group, key

WIDTH = 12
SLOTS = 4


def intern(m):
    # Recover the original characters when the keyword ligature matched
    # only a prefix, as in "doSomething". Do this after the UI parser.
    m.lookup("RestoreSpelling", [f"sub {g} by {word};" for g, word in m.prefixes])
    first = list(map(key, LETTERS))
    tail = m.array("tail", len(LETTERS + digits))
    letters = m.array("symbolChar", len(tail) + 1)
    end = letters[-1]
    leader = m.array("symbolLead", len(first))
    final = m.array("symbolFinal", len(tail))
    head = m.mark("symbolStart")
    candidate = m.mark("symbolDecl")
    active = m.mark("symbolActive")
    m.lookup("SymbolHead", [f"sub {group(first)}' {group(tail)} by {group(leader)};"])
    m.lookup(
        "SymbolLast",
        [f"ignore sub {group(tail)}' {group(tail)};", f"sub {group(tail)}' by {group(final)};"],
    )
    m.lookup(
        "SymbolDelimit",
        [
            *[f"sub {a} by {head} {b};" for a, b in zip(leader, letters)],
            *[f"sub {a} by {b} {end};" for a, b in zip(final, letters)],
            *[f"sub {a} by {b};" for a, b in zip(tail, letters)],
        ],
    )
    m.lookup(
        "SymbolDeclaration",
        [
            f"sub kwlocal {head}' by {candidate};",
            f"sub kwlocal openFunction {head}' by {candidate};",
        ],
    )
    # Classify each position separately. Comparisons consume their input
    # even on mismatch so that a previous read cannot hide the declaration
    # in the filtered projection.
    count = len(letters)
    source = [m.array(f"sourceChar{i}x", count) for i in range(WIDTH + 1)]
    other = [m.array(f"otherChar{i}x", count) for i in range(WIDTH + 1)]
    match = m.array("sameChar", count)
    valid = m.array("validChar", count)
    miss = m.array("differentChar", count)
    drop = m.mark("eraseChar")
    m.lookup(
        "FirstSymbol",
        [f"sub beginRun {candidate}' by {active};"],
        ["beginRun", candidate, active],
        feature=None,
    )
    m.lookup(
        "SymbolColumns",
        [
            f"sub {group(prev)} {group(letters)}' by {group(row)};"
            for initial, rows in [([active], source), ([candidate, head], other)]
            for prev, row in zip([initial, *rows], rows)
        ],
        feature=None,
    )
    for i, (bank, refs) in enumerate(zip(source, other)):
        m.lookup(f"SameChar{i}", [f"sub {group(refs)} by {group(match)};"], feature=None)
        m.lookup(f"DifferentChar{i}", [f"sub {group(refs)} by {group(miss)};"], feature=None)
        m.lookup(
            f"SymbolCompare{i}",
            [
                *[f"sub {a} {b}' lookup SameChar{i};" for a, b in zip(bank, refs)],
                f"sub {group(refs)}' lookup DifferentChar{i};",
            ],
            [*bank, *refs],
            feature=None,
        )
    m.lookup("MarkSource", [f"sub {group(row)} by {group(match)};" for row in source], feature=None)
    m.lookup(
        "ExactPrefix",
        [f"sub {group([active, head, candidate, *valid[:-1]])} {group(match)}' by {group(valid)};"],
        feature=None,
    )
    m.lookup(
        "RestoreLetters",
        [f"sub {group(row)} by {group(letters)};" for row in [match, miss, valid]],
        feature=None,
    )
    symbols = m.array("interned", SLOTS)
    for index, symbol in enumerate(symbols):
        tag = f"Symbol{index}"
        m.lookup(tag + "Select", [f"sub {candidate}' lookup FirstSymbol;"])
        m.lookup(tag + "Order", [f"sub {group(letters)}' lookup SymbolColumns;"])
        m.lookup(
            tag + "Test",
            [f"sub {group(row)}' lookup SymbolCompare{i};" for i, row in enumerate(other)],
        )
        m.lookup(tag + "Own", [f"sub {group(row)}' lookup MarkSource;" for row in source])
        m.lookup(tag + "Accept", [f"sub {group(match)}' lookup ExactPrefix;"])
        m.lookup(tag + "Erase", [f"rsub {group(valid[:-1])}' [{valid[-1]} {drop}] by {drop};"])
        m.lookup(tag + "Assign", [f"sub [{head} {candidate} {active}]' {drop} by {symbol};"])
        m.lookup(tag + "Trim", [f"sub {v} by NULL;" for v in [drop, valid[-1]]])
        m.lookup(tag + "Reset", [f"sub {group([*match, *valid, *miss])}' lookup RestoreLetters;"])
    # Preserve unallocated spellings for diagnostics and global declarations.
    m.lookup("SpellingHead", [f"sub [{head} {candidate} {active}]' by {head};"])
    m.lookup("SpellingFirst", [f"sub {head} {group(letters[: len(first)])}' by {group(first)};"])
    m.lookup(
        "SpellingRest",
        [
            f"sub {group(letters[:-1])} by {group(tail)};",
            f"sub {end} by NULL;",
            f"sub {head} by NULL;",
        ],
    )
    return symbols


def initialize(m, names):
    # Lua initializes an unassigned local to nil. Introduce that value only
    # for single-name declarations without a list, attribute or initializer.
    decl = m.array("emptyLocal", len(names))
    m.lookup(
        "BareLocal",
        [
            f"ignore sub kwlocal {group(names)}' [k44 k61 k60 {' '.join(m.array('tail', len(LETTERS + digits)))}];",
            f"sub kwlocal {group(names)}' by {group(decl)};",
        ],
    )
    m.lookup("InitialNil", [f"sub {g} by {n} k61 kwnil;" for n, g in zip(names, decl)])


def arm_local(m, names):
    """One literal local at the start of a non-nested conditional arm.

    Resolve only references inside the arm. Keeping these declarations out
    of the ordinary store preserves the outer binding after the join.
    """
    binding = m.array("armBinding", len(names))
    ref = m.mark("armRead")
    values = ["kwnil", "kwtrue", "kwfalse", *map(key, digits)]
    cells = m.array("armCell", len(values))
    m.lookup(
        "ArmDeclaration",
        [f"sub [kwthen kwelse] kwlocal {group(names)}' k61 {group(values)} by {group(binding)};"],
    )
    m.lookup("ArmHeader", [f"sub kwlocal {g} k61 by {g};" for g in binding])
    m.lookup("ArmInitialize", [f"sub {group(binding)} {group(values)}' by {group(cells)};"])
    m.lookup("ArmRead", [f"sub {group(names)} by {ref};"], feature=None)
    for i, (ident, decl) in enumerate(zip(names, binding)):
        m.lookup(
            f"ArmLocal{i}",
            [f"sub {decl} {ident}' lookup ArmRead;"],
            [decl, ident, "kwelse", "kwend", "closeFunction", "kwif"],
        )
    m.lookup(
        "ArmResolve",
        [f"sub {cell} {ref}' by {value};" for cell, value in zip(cells, values)],
        [*cells, ref],
    )
    return binding, cells
