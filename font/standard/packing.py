"""Share nested substitution tables and compact internal calls.

Offset16 in LookupList limits the combined size of all headers. Two calls
can use the same substitution if *every* caller has already restricted its
slot to the original coverage. Never widen a top-level lookup or a lookup
following an edit that could have changed the slot.
"""

from struct import pack_into, unpack_from

from ot import Assembler, seq


def chain_calls(data):
    """Byte offsets of LookupListIndex in ChainContext formats 1–3."""

    def value(at):
        return unpack_from(">H", data, at)[0]

    def actions(offset, implicit):
        for hidden in (0, implicit, 0):  # backtrack, input, lookahead
            offset += 2 * (1 + value(offset) - hidden)
        for k in range(value(offset)):
            yield offset + 4 + 4 * k

    fmt = value(0)
    if fmt == 3:
        yield from actions(2, 0)
        return
    assert fmt in (1, 2)
    sets = 4 if fmt == 1 else 10
    for i in range(value(sets)):
        base = value(sets + 2 + i * 2)
        if base:
            for j in range(value(base)):
                yield from actions(base + value(base + 2 + j * 2), 1)


class PackedAssembler(Assembler):
    def __init__(self):
        super().__init__()
        self.candidates = {}
        self.used = set()
        self.unsafe = set()

    def change(self, mapping, **opts):
        index = super().change(mapping, **opts)
        # Include the entire signed immediate domain (2559 glyphs).
        # Only context-restricted substitutions may share coverage.
        if not opts and len(mapping) <= 4096:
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
                # The caller already restricts the input alphabet. Overlap
                # is safe only when both maps give the same substitution.
                # Keep the merged index small. Multiple substitutions
                # with long outputs still split at their own Offset16.
                if len(group) + len(mapping) <= 7500 and all(
                    k not in group or group[k] == v for k, v in mapping.items()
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
        # Coalescing substitutions creates repeated lookup indices. Fold
        # only internal calls. Every top-level pass keeps its own index,
        # in order, even when two passes share the same header.
        emitted = {}
        passes = set(self.passes)
        entries = []
        target = []
        for i, header in enumerate(self.entries):
            if i in passes:
                target.append(len(entries))
                entries.append(header)
            else:
                target.append(emitted.setdefault(header, len(entries)))
                if target[-1] == len(entries):
                    entries.append(header)
        parts = {}
        remap = []
        for kind, blob in self.parts:
            if kind == 6:
                buffer = bytearray(blob)
                for pos in chain_calls(blob):
                    old = unpack_from(">H", blob, pos)[0]
                    pack_into(">H", buffer, pos, target[old])
                blob = bytes(buffer)
            remap.append(parts.setdefault((kind, blob), len(parts)))
        self.parts = parts
        self.entries = [(f, tuple(remap[k] for k in indices)) for f, indices in entries]
        self.passes = [target[k] for k in self.passes]
        assert self.passes == sorted(set(self.passes))
        self.headers = {header: i for i, header in enumerate(self.entries)}
        super().install(font)
