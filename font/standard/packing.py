"""Share nested substitution tables without changing lookup indices.

Offset16 in LookupList limits the combined size of all headers. Two calls
can use the same substitution if *every* caller has already restricted its
slot to the original coverage. Never widen a top-level lookup or a lookup
following an edit that could have changed the slot.
"""

from ot import Assembler, seq


class PackedAssembler(Assembler):
    def __init__(self):
        super().__init__()
        self.candidates = {}
        self.used = set()
        self.unsafe = set()

    def change(self, mapping, **opts):
        index = super().change(mapping, **opts)
        if not opts and len(mapping) <= 256:
            self.candidates[index] = mapping
        return index

    def _inspect(self, rules):
        for inputs, actions, *_ in rules:
            untouched = len(inputs)
            for slot, lookup in actions:
                if lookup in self.candidates and lookup not in self.unsafe:
                    domain = self.candidates[lookup]
                    if slot >= untouched or any(
                        g not in domain for g in seq(inputs[slot])
                    ):
                        self.unsafe.add(lookup)
                    else:
                        self.used.add(lookup)
                # A direct substitution can edit or expand only its own
                # glyph. Earlier input slots still have their original
                # coverage. A nested context may edit even earlier slots
                # through a projection, so it ends that guarantee.
                untouched = min(untouched, slot) if lookup in self.candidates else 0

    def context(self, rules, **opts):
        self._inspect(rules)
        return super().context(rules, **opts)

    def classified(self, rules):
        # Also cover standalone format-2 pages reused by indirect calls.
        self._inspect(rules)
        return super().classified(rules)

    def install(self, font):
        groups = []
        for i in sorted(self.used - self.unsafe - set(self.passes)):
            mapping = self.candidates[i]
            for group, members in groups:
                if len(group) + len(mapping) <= 512 and group.keys().isdisjoint(
                    mapping
                ):
                    group.update(mapping)
                    members.append(i)
                    break
            else:
                groups.append((dict(mapping), [i]))
        for group, members in groups:
            if len(members) > 1:
                header = self.entries[super().change(group)]
                for i in members:
                    self.entries[i] = header
        self.headers = {header: i for i, header in enumerate(self.entries)}
        super().install(font)
