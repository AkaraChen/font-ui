"""Small GSUB assembler. All distances in lookup headers are 16-bit.
Share identical headers, use ExtensionSubst for the bodies and keep the
ordered actions of each contextual rule (including repeated calls).
"""

from collections import Counter
from itertools import accumulate, product
from struct import pack

from fontTools.otlLib.builder import buildMarkGlyphSetsDef
from fontTools.ttLib import newTable
from fontTools.ttLib.tables import otTables as ot
from fontTools.ttLib.tables.DefaultTable import DefaultTable


def words(*items):
    return pack(f">{len(items)}H", *items)


def offsets(base, parts):
    return words(*list(accumulate(map(len, parts), initial=base))[:-1]) + b"".join(parts)


def seq(x):
    return [x] if isinstance(x, str) else x


def anchor_context(inputs, actions, ahead):
    # When all edits run at H, the rest of the input is read-only. Keep
    # it in lookahead so a nested lookup returns just past the anchor.
    if inputs[0] == "H" and len(inputs) > 1 and actions and all(i == 0 for i, _ in actions):
        return inputs[:1], [*inputs[1:], *ahead]
    return inputs, ahead


class Assembler:
    def __init__(self):
        self.ids = {}
        self.parts = {}
        self.headers = {}
        self.entries = []
        self.filters = {}
        self.passes = []
        self.execution = range(0)
        self.placement = range(0)
        self.cmap = {}
        self.metrics = {}

    def gid(self, name):
        return self.ids.setdefault(name, len(self.ids))

    def cover(self, names):
        ids = sorted(set(map(self.gid, seq(names))))
        assert ids
        runs = []
        for i, g in enumerate(ids):
            if runs and g == runs[-1][1] + 1:
                runs[-1][1] = g
            else:
                runs.append([g, g, i])
        if len(runs) * 3 < len(ids):
            return words(2, len(runs), *(n for r in runs for n in r))
        return words(1, len(ids), *ids)

    def lookup(self, kind, parts, visible=None, repeat=0):
        indices = tuple(self.parts.setdefault((kind, p), len(self.parts)) for p in parts)
        flag = (
            None
            if visible is None
            else self.filters.setdefault(frozenset(visible), len(self.filters))
        )
        header = flag, indices
        if not repeat and header in self.headers:
            return self.headers[header]
        index = self.headers[header] = len(self.entries)
        self.entries.extend([header] * max(1, repeat))
        self.passes.extend(range(index, index + repeat))
        return index

    def change(self, mapping, **opts):
        keys = sorted(mapping, key=self.gid)
        rows = [list(map(self.gid, seq(mapping[k]))) for k in keys]
        if all(len(row) == 1 for row in rows):
            part = words(2, 6 + 2 * len(rows), len(rows), *(r[0] for r in rows))
            return self.lookup(1, [part + self.cover(keys)], **opts)
        # Offset16 addresses sequences relative to their own subtable.
        # Split disjoint input ranges, sharing identical output sequences.
        parts = []
        start = 0
        while start < len(keys):
            body = bytearray()
            positions = []
            at = {}
            for row in rows[start:]:
                glyphs = tuple(row)
                extra = 0 if glyphs in at else 2 + 2 * len(row)
                if 6 + 2 * (1 + len(positions)) + len(body) + extra > 65535:
                    break
                if glyphs not in at:
                    at[glyphs] = len(body)
                    body.extend(words(len(row), *row))
                positions.append(at[glyphs])
            count = len(positions)
            assert count, "sequence exceeds Offset16"
            base = 6 + 2 * count
            head = words(1, base + len(body), count, *(base + v for v in positions))
            parts.append(head + body + self.cover(keys[start : start + count]))
            start += count
        return self.lookup(2, parts, **opts)

    def join(self, mapping, *, visible=None):
        groups = {}
        for (first, *rest), out in sorted(mapping.items(), key=lambda p: -len(p[0])):
            groups.setdefault(first, []).append(
                words(self.gid(out), len(rest) + 1, *map(self.gid, rest))
            )
        keys = sorted(groups, key=self.gid)
        tables = [words(len(groups[k])) + offsets(2 + 2 * len(groups[k]), groups[k]) for k in keys]
        part = offsets(6 + 2 * len(keys), tables)
        self.lookup(
            4,
            [words(1, 6 + len(part), len(keys)) + part + self.cover(keys)],
            visible=visible,
            repeat=1,
        )

    def exact(self, rules):
        # ChainContext format 1 groups exact tests by first glyph. Keep
        # priority within each group and the original action order.
        groups = {}
        for inputs, actions, *context in rules:
            back, ahead = context or ([], [])
            first, *rest = inputs
            groups.setdefault(first, []).append(
                words(
                    len(back),
                    *map(self.gid, back),
                    len(inputs),
                    *map(self.gid, rest),
                    len(ahead),
                    *map(self.gid, ahead),
                    len(actions),
                    *(n for pair in actions for n in pair),
                )
            )
        keys = sorted(groups, key=self.gid)
        rows = [words(len(groups[k])) + offsets(2 + 2 * len(groups[k]), groups[k]) for k in keys]
        body = offsets(6 + 2 * len(rows), rows)
        return words(1, 6 + len(body), len(keys)) + body + self.cover(keys)

    def classified(self, rules):
        """Pack compatible consecutive chain tests into format 2.

        All slots share a single class partition. Refine overlapping classes
        into disjoint sets when the resulting rules still fit in a subtable.
        Keep input order for each leading class, including singleton matches.
        """
        if len(rules) > 256:
            return
        # A bit in a glyph's signature denotes membership in one of the
        # original input sets. Only identical signatures share a class.
        signatures = {}
        sets = {}
        rows = []
        coverage = set()
        for inputs, actions, *context in rules:
            back, ahead = context or ([], [])
            inputs, ahead = anchor_context(inputs, actions, ahead)
            row = []
            for item in [*inputs, *back, *ahead]:
                key = tuple(seq(item))
                if key not in sets:
                    bit = sets[key] = 1 << len(sets)
                    for g in key:
                        signatures[g] = signatures.get(g, 0) | bit
                row.append(sets[key])
            coverage.update(seq(inputs[0]))
            rows.append((row, actions, len(inputs), len(back)))
        classes = {}
        ids = {}
        for g, sig in signatures.items():
            ids[self.gid(g)] = classes.setdefault(sig, len(classes) + 1)
        options = {bit: [i for sig, i in classes.items() if sig & bit] for bit in sets.values()}
        groups = {}
        # Amortize the extension wrappers without exhausting the shaper's
        # operation budget on expanded class combinations. The separate
        # encoded-size check guards offsets within the subtable itself.
        # Rows at the anchor also scan past hidden records. Limit
        # duplicated tests there more strictly than in local groups.
        budget = (18 if "H" in coverage else 24) * len(rules)
        # Include every rule and its offset before encoding any 16-bit
        # offsets. A small number of long, overlapping rows can exhaust
        # the subtable even when their expansion stays below the row cap.
        space = 65535
        for slots, actions, count, previous in rows:
            choices = [options[bit] for bit in slots]
            size = 1
            for values in choices:
                size *= len(values)
            budget -= size
            space -= size * (8 + 2 * len(slots) + 4 * len(actions))
            if budget < 0 or space < 0:
                return
            tail = words(len(actions), *(n for pair in actions for n in pair))
            end = count + previous
            for row in product(*choices):
                record = words(
                    previous,
                    *row[count:end],
                    count,
                    *row[1:count],
                    len(row) - end,
                    *row[end:],
                )
                groups.setdefault(row[0], []).append(record + tail)
        runs = []
        for gid, idx in sorted(ids.items()):
            if runs and runs[-1][1] + 1 == gid and runs[-1][2] == idx:
                runs[-1][1] = gid
            else:
                runs.append([gid, gid, idx])
        definition = words(2, len(runs), *(n for run in runs for n in run))
        cov = self.cover(coverage)
        offsets_list = [0] * (max(groups) + 1)
        here = 12 + 2 * len(offsets_list)
        def_at = here + len(cov)
        body = bytearray(cov + definition)
        for i, parts in groups.items():
            offsets_list[i] = here + len(body)
            body += words(len(parts)) + offsets(2 + 2 * len(parts), parts)
        if here + len(body) < 65536:
            return words(2, here, def_at, def_at, def_at, len(offsets_list), *offsets_list) + body

    def context(self, rules, **opts):
        # Format 3. Sequence indices refer to the current (edited) sequence.
        tables = []
        exact = []

        # Groups of similar rewrites (e.g. digits, calls and bindings)
        # cost one 16-bit offset and one extension wrapper per group.
        def batches(begin, end):
            if end - begin >= 2:
                rows = rules[begin:end]
                if any(isinstance(v, list) for r in rows for v in r[0]):
                    packed = self.classified(rows)
                    if packed:
                        yield begin, end, packed
                        return
                    mid = (begin + end) // 2
                    yield from batches(begin, mid)
                    yield from batches(mid, end)
                    return
            for pos in range(begin, end):
                yield pos, pos + 1, rules[pos]

        # A midpoint split can separate a run of compatible rows. Join
        # adjacent small fragments only when the ordinary classifier
        # accepts their union under the same expansion and offset limits.
        def compact():
            start = 0
            saved = None
            for first, last, part in batches(0, len(rules)):
                if saved is not None:
                    if last - start <= 16 and (
                        isinstance(part, bytes)
                        or isinstance(saved, bytes)
                        or any(isinstance(v, list) for r in rules[start:last] for v in r[0])
                    ):
                        joined = self.classified(rules[start:last])
                        if joined:
                            saved = joined
                            continue
                    yield saved
                start, saved = first, part
            if saved is not None:
                yield saved

        for rule in compact():
            if isinstance(rule, bytes):
                if exact:
                    tables.append(self.exact(exact))
                    exact = []
                tables.append(rule)
                continue
            inputs, actions, *context = rule
            back, ahead = context or ([], [])
            inputs, ahead = anchor_context(inputs, actions, ahead)
            if all(isinstance(t, str) for t in [*inputs, *back, *ahead]):
                exact.append(rule)
                if len(exact) >= 512:
                    tables.append(self.exact(exact))
                    exact = []
                continue
            if exact:
                tables.append(self.exact(exact))
                exact = []
            sets = list(map(self.cover, [*back, *inputs, *ahead]))
            pos = iter(accumulate(map(len, sets), initial=10 + 2 * len(sets) + 4 * len(actions)))
            head = []
            for group in (back, inputs, ahead):
                head.extend([len(group), *(next(pos) for _ in group)])
            tables.append(
                words(3, *head, len(actions), *(v for a in actions for v in a)) + b"".join(sets)
            )
        if exact:
            tables.append(self.exact(exact))
        return self.lookup(6, tables, **opts)

    def install(self, font):
        font["GDEF"] = newTable("GDEF")
        gdef = font["GDEF"].table = ot.GDEF()
        gdef.Version = 0x00010002
        gdef.GlyphClassDef = ot.GlyphClassDef()
        gdef.GlyphClassDef.classDefs = {
            g: 3 for g in self.ids if g != ".notdef" and g not in self.metrics
        }
        gdef.MarkGlyphSetsDef = buildMarkGlyphSetsDef(self.filters, self.ids)
        # Each top-level pass has a distinct lookup index, even if it shares
        # storage. HarfBuzz deduplicates feature lookups by index.
        # HarfBuzz counts repeated references when sanitizing the
        # LookupList. Exceeding the limit silently disables the GSUB.
        logical = sum(len(parts) for _, parts in self.entries)
        assert logical < 0x4000, f"{logical} GSUB subtable visits"
        headers = sorted(self.headers, key=lambda h: len(h[1]))
        start = 2 + 2 * len(self.entries)
        # LookupList -> lookup and lookup -> ExtensionSubst both use
        # Offset16. Move some unshared wrappers beside their headers to
        # keep the second span short without invalidating shared offsets.
        uses = Counter(i for _, indices in headers for i in indices)

        def size(h):
            return 6 + 2 * len(h[1]) + 2 * (h[0] is not None)

        # Only the start of the final header must be reachable from
        # LookupList. Its subtable offsets are relative to that header.
        room = (65535 - start - sum(map(size, headers[:-1]))) // 8
        at = {}
        ext = {}
        for h in headers:
            at[h] = start
            start += size(h)
            if len(h[1]) == 1 and uses[h[1][0]] == 1 and len(ext) < room:
                ext[h[1][0]] = start
                start += 8
        parts = list(self.parts)
        order = list(dict.fromkeys(i for _, indices in headers for i in indices))
        for i in order:
            if i not in ext:
                ext[i] = start
                start += 8
        blocks = {0: words(len(self.entries), *(at[h] for h in self.entries))}
        for h in headers:
            flag, indices = h
            blocks[at[h]] = words(
                7,
                16 if flag is not None else 0,
                len(indices),
                *(ext[i] - at[h] for i in indices),
            )
            if flag is not None:
                blocks[at[h]] += words(flag)
        for i in order:
            kind, data = parts[i]
            blocks[ext[i]] = pack(">HHI", 1, kind, start - ext[i])
            start += len(data)
        # Private diagnostic features share the actual lookup indices.
        # With calt disabled TRCE runs the same front and back ends.
        # RUN0..RUN7 select 1, 2, ... 128 repetitions of the same VM
        # lookup. No new rules, inputs or state are added for tracing.
        tags = {b"calt": self.passes}
        # A finished display run contains only selectors, operands and
        # offsets. Expose its *same* ligatures without scanning the run
        # through the lexer, VM and measurement passes. Keep calt intact.
        if self.placement:
            tags[b"DPLY"] = [self.passes[i] for i in self.placement]
        if self.execution:
            begin, end = self.execution.start, self.execution.stop
            tags[b"TRCE"] = self.passes[:begin] + self.passes[end:]
            bit = 0
            while begin + (1 << bit) <= end:
                stop = begin + (1 << bit)
                tags[f"RUN{bit}".encode()] = self.passes[begin:stop]
                begin = stop
                bit += 1
        count = len(tags)
        script = words(1) + b"DFLT" + words(8, 4, 0, 0, 0xFFFF, count, *range(count))
        records = []
        bodies = []
        offset = 2 + count * 6
        for tag, indices in sorted(tags.items()):
            records.append(tag + words(offset))
            body = words(0, len(indices), *indices)
            bodies.append(body)
            offset += len(body)
        features = words(count) + b"".join(records + bodies)
        font["GSUB"] = DefaultTable("GSUB")
        font["GSUB"].data = (
            words(1, 0, 10, 10 + len(script), 10 + len(script) + len(features))
            + script
            + features
            + b"".join(blocks[k] for k in sorted(blocks))
            + b"".join(parts[i][1] for i in order)
        )
        print(
            len(self.ids),
            "glyphs",
            len(self.entries),
            "lookups",
            len(self.parts),
            "subtables",
            len(self.filters),
            "mark sets",
            len(font["GSUB"].data),
            "bytes GSUB",
        )
