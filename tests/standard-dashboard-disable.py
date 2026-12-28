"""Disable one real GSUB entry or one final glyph family at a time."""

from io import BytesIO
import json
from pathlib import Path
from struct import unpack_from, pack_into

from fontTools.ttLib import TTFont
import uharfbuzz as hb
from standard import FONT, sha

dest = Path("test-results/standard-dashboard")
tt = TTFont(BytesIO(FONT))
base = tt.reader.tables["GSUB"].offset
face = hb.Font(hb.Face(FONT))


def u16(at):
    return unpack_from(">H", FONT, at)[0]


def coverage(at):
    if u16(at) == 1:
        return [u16(at + 4 + 2 * i) for i in range(u16(at + 2))]
    assert u16(at) == 2
    gids = []
    for i in range(u16(at + 2)):
        pos = at + 4 + 6 * i
        assert u16(pos + 4) == len(gids)
        gids.extend(range(u16(pos), u16(pos + 2) + 1))
    return gids


def lookup_rows():
    features = base + u16(base + 6)
    lookups = base + u16(base + 8)
    for i in range(u16(features)):
        rec = features + 2 + i * 6
        if FONT[rec:rec+4] != b"calt":
            continue
        table = features + u16(rec + 4)
        for j in range(u16(table + 2)):
            at = table + 4 + j * 2
            header = lookups + u16(lookups + 2 + 2 * u16(at))
            assert u16(header) == 7
            for k in range(u16(header + 4)):
                ext = header + u16(header + 6 + 2 * k)
                kind = u16(ext + 2)
                if kind not in (2, 4):
                    continue
                body = ext + unpack_from(">I", FONT, ext + 4)[0]
                for n, gid in enumerate(coverage(body + u16(body + 2))):
                    yield kind, gid, body + u16(body + 6 + n * 2)


def shape(text, font, features=None):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, features or {}, shapers=["ot"])
    return [(g.codepoint, p.x_advance) for g, p in zip(buf.glyph_infos, buf.glyph_positions)]


def disabled(pos):
    # Only the length of one MultipleSubst sequence or one LigatureSet
    # changes. The stock ot shaper reads the in-memory table bytes.
    data = bytearray(FONT)
    pack_into(">H", data, pos, 0)
    return hb.Font(hb.Face(bytes(data)))


inputs = json.loads((dest / "layout-inputs.json").read_text())
probes = {}
for q in inputs["queries"]:
    port = ord(q["input"][0]) - 0xF9100
    if port > 0:
        probes.setdefault(port, q["prefix"] + q["input"] + "\ue813" * q["fuel"])
assert set(probes) == set(range(1, 28))
families = {}
for name in ("unseen", "variant", "redirected", "columns"):
    display = (dest / (name + ".txt")).read_text()
    for i, c in enumerate(display):
        if ord(c) >= 0x100000:
            families.setdefault(ord(c) - 0x100000, display[i:i+3])
assert {32, 228, 233, 3986, 4064} <= families.keys()
rows = {(kind, gid): pos for kind, gid, pos in lookup_rows()}
observations = []
placement = {"calt": False, "DPLY": True}
for kind, code, cases in ((2, 0xF9100, probes), (4, 0x100000, families)):
    for key, text in cases.items():
        gid = face.get_nominal_glyph(code + key)
        pos = rows[kind, gid]
        off = disabled(pos)
        before = shape(text, face)
        after = shape(text, off)
        witness = probes[1 if kind == 4 or key != 1 else 2]
        assert shape(witness, face) == shape(witness, off)
        if kind == 2:
            assert before[0][1] == 129 * 16 and not any(w for _, w in after)
        else:
            assert len(before) == 1 and len(after) == 3 and after[0][0] == gid
            assert shape(text, face, placement) == before
            assert shape(text, off, placement) == after
            assert shape(text, face, {"calt": False}) == after
        observations.append(dict(kind=kind, key=key, input=text, at=pos,
                                 enabled=before[:3], disabled=after[:3]))
(dest / "single-rule.json").write_text(json.dumps(dict(font=sha(FONT), tests=observations)))
print("Disabled individually:", len(probes), "ports and", len(families), "display families")
