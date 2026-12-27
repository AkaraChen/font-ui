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
        self.maps = []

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
        # Prefer length-preserving changes when successive constants
        # can fill otherwise deleted input slots in order.
        for j in range(len(lhs) - 1, 0, -1):
            if cells[j]:
                continue
            k = j - 1
            while k and not cells[k]:
                k -= 1
            if len(cells[k]) > 1 and isinstance(cells[k][-1], str):
                cells[j].append(cells[k].pop())

        def at_head(steps):
            for step in steps:
                for lookup in step if isinstance(step, tuple) else (step,):
                    yield (0, lookup)

        actions = list(at_head(before))
        for i in reversed(range(len(lhs))):
            values = seq(lhs[i])
            self.stack.update(values)
            mapping = {}
            for v in values:
                out = []
                for item in cells[i]:
                    if isinstance(item, tuple):
                        out.extend(seq(item[1][v]))
                    else:
                        out.append(v if isinstance(item, int) else item)
                self.stack.update(out)
                mapping[v] = out
            if any(out != [v] for v, out in mapping.items()):
                # The parent lookup has already tested this input class.
                # Pack nonconflicting maps into one shared substitution.
                for j, existing in enumerate(self.maps):
                    if all(v not in existing or existing[v] == out for v, out in mapping.items()):
                        existing.update(mapping)
                        break
                else:
                    j = len(self.maps)
                    self.maps.append(mapping)
                actions.append((i + 1, -1 - j))
        actions.extend(at_head(after))
        self.rules.append((["H", *lhs], actions))
        self.heads.extend(seq(lhs[0]))

    def run(self, passes=192):
        a = self.a
        self.stack.update(self.start)
        visible = sorted(self.stack - self.hidden | {"stopped"})
        # Dispatch on the first state before testing its stack patterns.
        groups = {}
        changes = [a.change(mapping) for mapping in self.maps]
        for inp, act in self.rules:
            act = [(i, k if k >= 0 else changes[-1 - k]) for i, k in act]
            groups.setdefault(tuple(seq(inp[1])), []).append((inp, act))
        # For local rewrites, dispatch directly at the state glyph. A rule
        # can fail there without scanning past the entire heap every time.
        local = []
        pure = []
        dispatch = []
        batch = []
        # A nonmatching state cannot change on a later tick. Freeze it
        # once, retaining the stack for diagnostics, instead of retrying
        # it until the shaper consumes its entire operation budget.
        stop = a.change({g: ["stopped", g] for g in self.heads})

        def flush():
            states = [v[0][1] for v in batch]
            batch.append((["H", states], [(1, stop)]))
            dispatch.append((["H", states], [(0, a.context(batch, visible=visible))]))
            batch.clear()

        for states, rules in groups.items():
            if all(i > 0 for _, ops in rules for i, _ in ops):
                local.extend((inp[1:], [(i - 1, k) for i, k in ops]) for inp, ops in rules)
                pure.extend(states)
            else:
                if batch and len(batch) + len(rules) > 230:
                    flush()
                batch.extend(rules)
        if batch:
            flush()
        local.append(([pure], [(0, stop)]))
        # A failed H/state test scans hidden records. Bound that cost by
        # grouping related states, irrespective of how many rules follow.
        branches = dispatch
        dispatch = []
        for start in range(0, len(branches), 24):
            choices = branches[start : start + 24]
            keys = [k for (h, group), actions in choices for k in group]
            dispatch.append((["H", keys], [(0, a.context(choices, visible=visible))]))
        dispatch.insert(0, (["H", pure], [(1, a.context(local, visible=visible))]))
        tick = a.context(dispatch, visible=visible)
        a.execution = range(len(a.passes), len(a.passes) + passes)
        a.context(
            [(["H", sorted(set(self.heads))], [(0, tick)] * 512)], visible=visible, repeat=passes
        )


def reorder(m, bus, fetch, promote):
    """Compile stack permutations, moving only out-of-order operands.

    Context actions preserve the order of the input slots. Keep an
    ordered prefix of source operands. The remaining fields travel over
    the register bus in source order. Their destinations must all occur
    before the bus marks, as a second mark would block a reverse read.
    """

    def rule(lhs, rhs):
        refs = {
            i: (item if isinstance(item, int) else item[0])
            for i, item in enumerate(rhs)
            if not isinstance(item, str)
        }
        keep = set()
        prev = 0
        for k, i in sorted((k, i) for i, k in refs.items()):
            if i < prev:
                break
            keep.add(i)
            prev = i
        todo = sorted((k, i) for i, k in refs.items() if i not in keep)
        after = []
        marks = {}
        for j, (k, i) in enumerate(todo):
            item = rhs[i]
            mapping = (
                bus
                if isinstance(item, int)
                else {src: bus[target] for src, target in item[1].items()}
            )
            marks.setdefault(k, []).append((k, mapping))
            slot = "?" if not j else "?" + str(j + 1)
            rhs[i] = slot
            if j:
                after.append(promote(slot))
            after.extend(fetch)
        for k in sorted(marks):
            rhs.extend(marks[k])
        m.rule(lhs, rhs, after=after)

    return rule
