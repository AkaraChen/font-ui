"""Compile ordered stack rewrites to standard chaining contextual substitutions.

A single head stays at the start of the buffer. Only the working stack is
visible to the dispatcher. Code, bindings, saved cursors and output are
interleaved marks with separate projections. No host instruction loop.
"""

from ot import seq


def bank(prefix, n):
    return [prefix + str(i) for i in range(n)]


def rename(src, dst):
    return dict(zip(src, dst, strict=True))


class Machine:
    def __init__(self, a):
        self.a = a
        self.rules = []
        self.stack = {"H"}
        self.hidden = set()
        self.start = ["H", "stmt", "main"]
        self.heads = []

    def hide(self, *items):
        self.hidden.update(v for item in items for v in seq(item))

    def projection(self, rules, visible=()):
        marks = ["H", *visible]
        for inputs, *_ in rules:
            for item in inputs:
                marks.extend(seq(item))
        return self.a.context(rules, visible=marks)

    def rule(self, lhs, rhs, before=(), after=()):
        # An integer is a 1-based reference to an input class. Its order must
        # be preserved. Deletions and expansions run right to left.
        cells = [[] for _ in lhs]
        i = 0
        for item in rhs:
            if isinstance(item, (int, tuple)):
                j = item if isinstance(item, int) else item[0]
                assert i <= j - 1 < len(lhs), (lhs, rhs)
                i = j - 1
            cells[i].append(item)
        actions = [(0, k) for k in before]
        for i in reversed(range(len(lhs))):
            values = seq(lhs[i])
            self.stack.update(values)
            mapping = {}
            for v in values:
                out = [
                    v if isinstance(item, int) else item[1][v] if isinstance(item, tuple) else item
                    for item in cells[i]
                ]
                self.stack.update(out)
                if out != [v]:
                    mapping[v] = out
            if mapping:
                actions.append((i + 1, self.a.change(mapping)))
        actions.extend((0, k) for k in after)
        self.rules.append((["H", *lhs], actions))
        self.heads.extend(seq(lhs[0]))

    def run(self, passes=96):
        a = self.a
        self.stack.update(self.start)
        visible = sorted(self.stack - self.hidden)
        # Dispatch on the first state before testing its stack patterns.
        groups = {}
        for inp, act in self.rules:
            groups.setdefault(tuple(seq(inp[1])), []).append((inp, act))
        # For local rewrites, dispatch directly at the state glyph. A rule
        # can fail there without scanning past the entire heap every time.
        local = []
        pure = []
        dispatch = []
        batch = []
        for states, rules in groups.items():
            if all(i > 0 for _, ops in rules for i, _ in ops):
                local.extend((inp[1:], [(i - 1, k) for i, k in ops]) for inp, ops in rules)
                pure.extend(states)
            else:
                if batch and len(batch) + len(rules) > 8:
                    dispatch.append(
                        (["H", [v[0][1] for v in batch]], [(0, a.context(batch, visible=visible))])
                    )
                    batch = []
                batch.extend(rules)
        if batch:
            dispatch.append(
                (["H", [v[0][1] for v in batch]], [(0, a.context(batch, visible=visible))])
            )
        dispatch.insert(0, (["H", pure], [(1, a.context(local, visible=visible))]))
        tick = a.context(dispatch, visible=visible)
        a.context(
            [(["H", sorted(set(self.heads))], [(0, tick)] * 32)], visible=visible, repeat=passes
        )
