"""Black-box standard OpenType controls. No imports from the font builder.
With --input, shape a user-supplied chunk verbatim. Without it run the matrix.
"""

import argparse
import hashlib
import json
import time
from io import BytesIO
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTFont

ROOT = Path("test-results/standard")
FONT = Path("dist/standard/Standard.ttf").read_bytes()
ALL = Path("dist/complete/suite/all.lua")
HASH = "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def shape(data, features=None, font=FONT, *, lua_bytes=None):
    face = hb.Font(hb.Face(font))
    b = hb.Buffer()
    # A Lua string contains bytes, even when those bytes form valid
    # UTF-8. Preserve source offsets one for one, keeping transport
    # suffixes (events, query, fuel) as single protocol code points.
    if lua_bytes is not None and not data[:lua_bytes].isascii():
        encoding = "byte-cmap"
        b.add_codepoints([*data[:lua_bytes], *map(ord, data[lua_bytes:].decode())])
    else:
        encoding = "utf-8"
        b.add_utf8(data)
    b.guess_segment_properties()
    t = time.perf_counter()
    hb.shape(face, b, features or {}, shapers=["ot"])
    ms = round(1000 * (time.perf_counter() - t), 3)
    glyphs = [
        [g.cluster, face.glyph_to_string(g.codepoint), p.x_advance]
        for g, p in zip(b.glyph_infos, b.glyph_positions)
    ]
    names = [row[1] for row in glyphs]
    result = {
        "input_sha256": sha(data),
        "transport": encoding,
        "font_sha256": sha(font),
        "ms": ms,
        "complete": names[:1] == ["complete"] and "halt" in names,
        "output": [int(g[3:]) for g in names if g.startswith("out")],
        "glyphs": glyphs,
    }
    # These are observed glyphs, never conclusions drawn from source text.
    result["syntax"] = next((g for g in names if g.startswith("syntax.")), "unknown")
    result["trace"] = [g for g in names if g.startswith(("compare.", "assert.", "if")) and "." in g]
    result["assertions_passed"] = names.count("assert.pass")
    result["assertions_failed"] = names.count("assert.fail")
    result["stdout_hex"] = bytes(int(g[4:]) for g in names if g.startswith("log.")).hex()
    result["error"] = next(
        (g for g in names if g.startswith(("runtime.error.", "unsupported."))), None
    )
    if result["syntax"].startswith("syntax.error."):
        result["status"] = "syntax-rejected"
    elif (result["error"] or "").startswith("runtime.error."):
        result["status"] = "runtime-error"
    elif result["assertions_failed"]:
        result["status"] = "assertion-failed"
    elif "chunk.done" in names:
        result["status"] = "chunk-returned"
    elif result["complete"]:
        result["status"] = "frame"
    else:
        result["status"] = "incomplete"
    if "cursor" in names:
        # A cursor's own cluster belongs to the preceding substitution.
        # The next *source token* still has the original byte offset.
        token = next(
            (
                i
                for i in range(names.index("cursor") + 1, len(names))
                if names[i].startswith("src.")
            ),
            None,
        )
        if token is not None:
            pos = glyphs[token][0]
            result["next"] = [names[token], pos, 1 + data[:pos].count(b"\n")]
    return result


def dump(name, record):
    (ROOT / name).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def wire(src, events, pad=0):
    # A missing event port requests a plain chunk, even when padded.
    port = "" if events is None else "\u0100" + events
    return src + (port + "\u01b0" * pad).encode()


def direct(src, args, pad=0):
    """Call the returned closure with independent byte strings, without Action replay."""
    if len(args) > 8:
        raise ValueError("the direct port takes up to eight byte strings")
    fields = "".join("\u01b5" + "".join(chr(0x1E00 + b) for b in arg) for arg in args)
    return src + ("\u01b4" + fields + "\u01b6" + "\u01b0" * pad).encode()


def direct_inputs():
    # Keep every data byte out of the lexer, including Latin code points
    # encoding port separators, NUL, quotes and non-UTF-8 byte sequences.
    one = b'return function(v) if v==nil then return Text("none") end return Text(v) end'
    join = b'return function(a,b,c) return Text(a.."|"..b.."|"..c) end'
    count = b'return function(...) return Text(tostring(select("#", ...))) end'
    echo = b'return function(v) assert(#v==256 and v:byte(1)==0 and v:byte(256)==255) return Text("ok") end'
    binary = b'return function(v) assert(v==string.char(0,10,1,255,13)) return Text("ok") end'
    data = b"""") end error("not code") -- : /|;.+,""" + b"'"
    # No generated Lua assignments. Each closure reads the fields directly.
    module = b"""
local loads=0
package.preload["ui.tabs"]=function()
  loads=loads+1
  local page=""
  return {set=function(s) page=s end, get=function() return page end}
end
return function(k,v)
  local a=require(k)
  a.set(v)
  local b=require(k)
  assert(loads==1 and a==b)
  return Text(b.get())
end"""
    selection = b"""
return function(prior,key)
  local i=string.find(prior,key,1,true)
  if i then return Text(prior:sub(1,i-1)..prior:sub(i+1)) end
  return Text(key..prior)
end"""
    cases = [
        (module, [b"ui.tabs", b"chosen"], b"chosen"),
        (
            b"return function(n) return Text(tostring(math.floor(tonumber(n)*2))) end",
            [b"7.5"],
            b"15",
        ),
        (selection, [b"acbd", b"b"], b"acd"),
        (selection, [b"ac", b"d"], b"dac"),
        (b"return function(s) return Text(tostring(utf8.len(s))) end", ["中文".encode()], b"2"),
        (one, [], b"none"),
        (one, [b""], b""),
        (one, [b"007"], b"007"),
        (one, [data], data),
        (join, [b"0", b"", b"24rr"], b"0||24rr"),
        (count, [], b"0"),
        (count, [b""], b"1"),
        (count, [b"x"] * 8, b"8"),
        (binary, [bytes([0, 10, 1, 255, 13])], b"ok"),
        (echo, [bytes(range(256))], b"ok"),
    ]
    for i, (src, args, want) in enumerate(cases):
        record = shape(direct(src, args, 8192), lua_bytes=len(src))
        dump(
            f"direct-{i}.json",
            dict(record, source=src.decode(), args=[x.hex() for x in args], padding=8192),
        )
        assert record["complete"] and record["output"] == [3, 0, 20, 15, *want, 12, 0], (
            i,
            record["status"],
            record["output"],
        )
    wrong = b'return function(v) assert(v=="120") return Text(v) end'
    assert shape(direct(wrong, [b"0120"], 8192))["status"] == "assertion-failed"
    for record in ("\u01b4\u01b5", "\u01b4" + "\u01b5" * 9 + "\u01b6"):
        bad = shape(one + (record + "\u01b0" * 8192).encode())
        assert not bad["complete"] and not bad["output"]


def action_keys():
    """Single alphanumeric bytes have the same identity in every string representation."""

    def case(name, src, keys, want):
        raw = src.encode()
        result = shape(wire(raw, keys, 16384), lua_bytes=len(raw))
        dump(
            "action-" + name + ".json",
            dict(result, source=src, events=keys, padding=16384, expected=want),
        )
        if want is None:
            assert not result["output"] and not result["complete"], name
        else:
            assert result["complete"] and result["output"] == [
                3,
                0,
                20,
                15,
                *want.encode(),
                12,
                0,
            ], (name, result["status"], result["output"])
        return result

    # Keep both declaration orders. A field's interned ID and the order
    # returned by pairs must have no influence on the registered handler.
    for i, fields in enumerate(
        ('a="1",B="2"', 'B="2",a="1"', '["a"]="1",["B"]="2"', '["B"]="2",a="1"')
    ):
        src = (
            """local t = {"""
            + fields
            + """}
local log = ""
for k,v in pairs(t) do
  assert(type(k)=="string" and #k==1)
  local key=Action(k, function() log=log..v end)
  assert(key==k)
end
return function() return Text(log) end"""
        )
        for events, want in [("BaB", "212"), ("aBa", "121")]:
            result = case(f"fields-{i}-{events}", src, events, want)
            assert result["assertions_passed"] == 4
    for i, (expr, events, want) in enumerate(
        (
            ('"Z"..""', "Z", "1"),
            ('string.format("%s","Z")', "Z", "1"),
            ('string.rep("Z",1)', "Z", "1"),
            ("string.char(90)", "Z", "1"),
            ("tostring(7)", "7", "1"),
            ('"Z".."z"', "Z", None),
            ('"Z\\0"', "Z", None),
            ('""', "Z", None),
            ("7", "7", None),
        )
    ):
        case(
            f"string-{i}",
            'local s="0" Action('
            + expr
            + ',function()s="1"end) return function()return Text(s)end',
            events,
            want,
        )
    # Read a computed key through a dynamic function, and ensure the
    # lexical handler remains reachable across heap collection.
    case(
        "loaded",
        """local make=assert(load("return {a=1}"))
local s=0
for k,v in pairs(make()) do Action(k,function()s=v end) end
return function()return Text(tostring(s))end""",
        "a",
        "1",
    )
    case(
        "collected",
        """local s=""
for k,p in pairs({e="E",r="R"})do
  Action(k,function()collectgarbage() s=s..p end)
end
collectgarbage()
return function()return Text(s)end""",
        "eer",
        "EER",
    )
    # Passing a byte via the data port registers a handler but never
    # dispatches an event. The canonical returned key still prints.
    src = b'return function(k) local x=Action(k,function()end)assert(x=="a") return Text(x) end'
    data = shape(direct(src, [b"a"], 16384))
    assert (
        data["complete"]
        and data["output"] == [3, 0, 20, 15, 97, 12, 0]
        and data["assertions_passed"] == 1
    )
    wrong = 'local n=0 for k in pairs({M=true}) do Action(k,function()n=n+1 end) end return function()assert(n==0) return Text("wrong")end'
    assert case("wrong", wrong, "M", None)["assertions_failed"] == 1


def click_bytes():
    """Present the actual attribute value, bounded away from adjacent labels."""
    for i, (expr, wanted) in enumerate(
        (
            ("next({g=true})", "g"),
            ('"g"', "g"),
            ('"g"..""', "g"),
            ('string.rep("g",1)', "g"),
            ('string.sub("tag",3)', "g"),
            ('string.format("%s","g")', "g"),
            ("string.char(103)", "g"),
            ('"1"', "1"),
            ('""', None),
            ('"g".."g"', None),
            (r'"g\0"', None),
            ('"?"', None),
            ("next({GG=true})", None),
            ("1", None),
            ("{}", None),
        )
    ):
        for label in (False, True):
            source = (
                "local k="
                + expr
                + ' local s="" Action("g",function()s="A"end) return function()return Row{'
                + ('label="AB",' if label else "")
                + "onClick=k,Text(s)} end"
            ).encode()
            result = shape(wire(source, "g", 16384), lua_bytes=len(source))
            name = f"click-bytes-{i}-{int(label)}"
            dump(
                name + ".json",
                dict(result, events="g", padding=16384, source=source.decode(), expected=wanted),
            )
            if wanted is None:
                assert not result["complete"], name
            else:
                prefix = [11, 65, 66, 12] if label else []
                assert result["complete"] and result["output"] == [
                    1,
                    1,
                    0,
                    *prefix,
                    10,
                    ord(wanted),
                    3,
                    0,
                    20,
                    15,
                    65,
                    12,
                    5,
                    0,
                ], name


def label_limits():
    # Exceed each bank by more than one item. The old numbering skipped
    # the first overflow, then silently aliased the first label again.
    for kind, statement, capacity in [
        ("fn", b"f=function() return 1 end; ", 64),
        ("str", b'f="aa"; ', 320),
        ("if", b"if false then end; ", 32),
        ("repeat", b"repeat until true; ", 12),
        ("for", b"for i=1,0 do end; ", 32),
        ("while", b"while false do end; ", 8),
    ]:
        src = b"local f; " + statement * (capacity + 4) + b"assert(true)"
        result = shape(wire(src, "", 32768), lua_bytes=len(src))
        prefix = "src." + kind
        indices = [
            name.removeprefix(prefix) for _, name, _ in result["glyphs"] if name.startswith(prefix)
        ]
        assert [int(i) for i in indices if i.isdecimal()] == list(range(capacity)), kind
        assert result["status"] == "incomplete" and result["assertions_passed"] == 0, kind
        dump("limit-" + kind + ".json", dict(result, source=src.decode(), padding=32768))


def matrix():
    tt = TTFont(BytesIO(FONT))
    tables = sorted(tt.reader.keys())
    assert set(tables) == {
        "COLR",
        "CPAL",
        "GDEF",
        "GPOS",
        "GSUB",
        "OS/2",
        "cmap",
        "glyf",
        "head",
        "hhea",
        "hmtx",
        "loca",
        "maxp",
        "name",
        "post",
    }
    assert b"\0asm" not in FONT
    app = Path("tests/standard-1337.lua").read_bytes()
    text = app.decode()
    assert sha(app) == "fcc532c4546b1bd6ba4733b351e3a5ec396dcb5af6d9c05eb85832b400f8e70a"
    raw = wire(app, "ABA")
    default = shape(raw)
    assert default["complete"]
    dump("ABA.json", default)
    demo = Path("standard/app.lua").read_bytes()
    toggled = wire(demo, "ABA")
    controls = {"calt-off": shape(toggled, {"calt": False})}
    for table in ["GSUB", "GDEF"]:
        stripped = TTFont(BytesIO(FONT), recalcTimestamp=False)
        del stripped[table]
        f = BytesIO()
        stripped.save(f)
        controls["no-" + table] = shape(toggled, font=f.getvalue())
        if table == "GSUB":
            (ROOT / "no-GSUB.ttf").write_bytes(f.getvalue())
    for name, value in controls.items():
        assert not value["complete"] and not value["output"]
        dump(name + ".json", value)

    # Byte-for-byte order of the layout marks, including separate labels,
    # visible text, spacing, dimensions and keys. No Lua evaluation.
    def row(key, name, count):
        return [
            1,
            1,
            0,
            10,
            ord(key),
            11,
            *f"{name} {count}".encode(),
            12,
            6,
            16,
            8,
            10,
            9,
            1,
            3,
            1,
            20,
            15,
            *name.encode(),
            12,
            4,
            0,
            3,
            2,
            38,
            30,
            *str(count).encode(),
            12,
            5,
        ]

    cases = []

    def case(name, source, events, expected=None):
        value = shape(wire(source.encode(), events, 8192))
        if name == "third-duplicate":
            assert "duplicate" in [g for _, g, _ in value["glyphs"]]
        if expected is not None:
            assert value["complete"] and value["output"] == expected, (
                name,
                value.get("next"),
                value["output"],
            )
        else:
            assert not value["complete"], name
        if name.startswith(("toggle", "collect-")) or name in (
            "repeat-renderer",
            "third-instance",
            "third-duplicate",
        ):
            dump(name + ".json", value)
        cases.append(
            {
                "name": name,
                "source": source,
                "events": events,
                "expected": expected,
                "shape_ms": value["ms"],
                "trace": value["trace"],
                "next_token": value.get("next"),
            }
        )

    def pair(name, source, left, right, events="ABA", swap=False):
        rows = [row(*left), row(*right)]
        if swap:
            rows.reverse()
        case(name, source, events, [1, 2, 1, 6, 20, 7, 12, *rows[0], *rows[1], 5, 0])

    a = ("A", "Stars", 2)
    b = ("B", "Votes", 5)
    pair("original", text, a, b)
    assert cases[-1]["expected"] == default["output"]
    # The returned layout captures the Action key, not its callback.
    # Both the registered and currently executing handler must stay live.
    pair(
        "collect-registered",
        text.replace(
            "return function()\n  return Column",
            "collectgarbage()\nreturn function()\n  return Column",
        ),
        a,
        b,
    )
    pair("collect-in-handler", text.replace("n = n + step", "collectgarbage() n = n + step"), a, b)
    pair(
        "rename",
        text.replace("Counter", "MakeScore")
        .replace("name", "caption")
        .replace("step", "stride_1")
        .replace("Stars", "Points")
        .replace("Votes", "Books"),
        ("A", "Points", 2),
        ("B", "Books", 5),
    )
    pair(
        "stride",
        text.replace('"Stars", 1', '"Stars", 7').replace('"Votes", 5', '"Votes", 12'),
        ("A", "Stars", 14),
        ("B", "Votes", 12),
    )
    pair("swap", text.replace("a(), b()", "b(), a()"), a, b, swap=True)
    pair("same", text.replace("Votes", "Stars"), a, ("B", "Stars", 5))
    pair("callback", text.replace("n + step", "n * 2 + step"), ("A", "Stars", 3), b)
    pair(
        "parallel",
        text.replace(
            'a = Counter("A", "Stars", 1)\nlocal b = ', 'a, b = Counter("A", "Stars", 1), '
        )
        .replace("local function Counter", "local Counter = function")
        .replace('"', "'"),
        a,
        b,
    )
    pair(
        "equivalent",
        ("-- comment\n" + text)
        .replace("return Row {", "return Row({")
        .replace("    }", "    })")
        .replace("n + step", "(step + n)")
        .replace("local n = 0", "local n=0;"),
        a,
        b,
    )
    pair(
        "keys",
        text.replace('"A"', '"7"').replace('"B"', '"q"'),
        ("7", "Stars", 2),
        ("q", "Votes", 5),
        "77q",
    )
    pair("long", text.replace("Stars", "Constellations"), ("A", "Constellations", 2), b)
    pair(
        "local",
        text.replace("n = n + step", "local d = step + 1; n = n + d"),
        ("A", "Stars", 4),
        ("B", "Votes", 6),
    )
    pair("burst", text, ("A", "Stars", 8), ("B", "Votes", 20), "ABA" * 4)
    for name, pad, radius, fill, space in [
        ("padding", 8, 10, 1, 0),
        ("radius", 16, 2, 1, 0),
        ("fill", 16, 10, 2, 0),
        ("fixed", 16, 10, 1, 15),
    ]:
        source = (
            text.replace("padding = 16", f"padding = {pad}")
            .replace("radius = 10", f"radius = {radius}")
            .replace('"tint"', '"panel"' if fill == 2 else '"tint"')
        )
        if space:
            source = source.replace("Space()", f"Space({space})")
        expected = [1, 2, 1, 6, 20, 7, 12]
        for data in [a, b]:
            marks = row(*data)
            j = marks.index(6)
            marks[j + 1 : j + 6] = [pad, 8, radius, 9, fill]
            if space:
                marks[marks.index(4) + 1] = space + 1
            expected.extend(marks)
        case(name, source, "ABA", [*expected, 5, 0])
    # Repeating a renderer retains its registration. Creating a third
    # instance must allocate an independent binding and action.
    repeated = text.replace("a(), b()", "a(), b(), a()")
    third = text.replace(
        "return function()\n  return Column",
        'local c = Counter("C", "Likes", 2)\nreturn function()\n  return Column',
    ).replace("a(), b()", "a(), b(), c()")
    for name, src, events, items in [
        (
            "repeat-renderer",
            repeated,
            "",
            [("A", "Stars", 0), ("B", "Votes", 0), ("A", "Stars", 0)],
        ),
        ("third-instance", third, "CABCC", [("A", "Stars", 1), b, ("C", "Likes", 6)]),
    ]:
        expected = [1, 2, 1, 6, 20, 7, 12]
        for item in items:
            expected.extend(row(*item))
        case(name, src, events, [*expected, 5, 0])
    case("third-duplicate", third.replace('"C"', '"B"'), "")
    # Verbatim data declarations from the large app, with the same
    # neutral budget padding as the Worker but no event.
    dashboard = Path("shaper/browser/site/dashboard.lua").read_bytes()
    declarations = b"".join(dashboard.splitlines(True)[:50])
    data_probe = shape(wire(declarations, "", 8192))
    dump("dashboard-data.json", data_probe)
    assert data_probe["status"] == "chunk-returned"
    names = [name for _, name, _ in data_probe["glyphs"]]
    assert "heap.num497" in names and "heap.num261" in names
    ports = {}
    for brush, modifier in [(1, 10), (1, 2), (2, 10)]:
        records = []
        for i in range(10):
            data = "".join(map(chr, [0xE500 + i, 0xE600 + modifier, 0xE700 + brush])).encode()
            glyphs = shape(data)["glyphs"]
            records.append(glyphs)
            assert sum(g[2] for g in glyphs) > 0 if i < 9 else sum(g[2] for g in glyphs) == 0
        ports[f"{brush}-{modifier}"] = records
    dump("placements.json", ports)
    case(
        "capture",
        """local function make(x)
  return function(y) return x + y end
end
local f = make(7)
return function() return Text(tostring(f(2))) end""",
        "",
        [3, 0, 20, 15, 57, 12, 0],
    )
    case(
        "nested",
        """local function scale(n) return n*2 end
local function sum(x) return scale(x)+x end
return function()
  local t = {Text(tostring(sum(4))), Space(6)}
  return Row(t)
end""",
        "",
        [1, 1, 0, 3, 0, 20, 15, 49, 50, 12, 4, 7, 5, 0],
    )
    case(
        "order",
        """local n = 1
local add = Action("X", function() n = n + 4 end)
local mul = Action("Y", function() n = n * 3 end)
return function() return Text(tostring(n)) end""",
        "XYX",
        [3, 0, 20, 15, 49, 57, 12, 0],
    )
    case("duplicate", text.replace('"B"', '"A"'), "")
    case("undefined", text.replace("n + step", "n + missing"), "A")
    case("unbound", text, "Z")
    case("bad-call", text.replace("a(), b()", "a(), Counter(2)"), "")
    case("truncated", text.rstrip()[:-3], "")
    pair(
        "former-overflow",
        text.replace("n + step", "n + 127"),
        ("A", "Stars", 254),
        ("B", "Votes", 0),
        "AA",
    )
    pair(
        "wide-counter",
        text.replace("n + step", "n + 1279"),
        ("A", "Stars", 2558),
        ("B", "Votes", 0),
        "AA",
    )
    case("wrong-handler", text.replace("function() n = n + step end", "Text(name)"), "")
    # Same layout protocol and key sequence. Only the predicate changes.
    pair("toggle", demo.decode(), ("A", "Stars", 0), b)
    direct = shape(toggled)
    assert direct["complete"] and direct["output"] == cases[-1]["expected"]
    assert direct["trace"] == [
        "compare.equal.false",
        "if0.false.else",
        "compare.equal.false",
        "if0.false.else",
        "compare.equal.true",
        "if0.true.then",
    ]
    dump("toggle-unpadded.json", direct)
    pair("toggle-both", demo.decode(), ("A", "Stars", 0), ("B", "Votes", 0), "ABAB")
    assert cases[-1]["trace"] == direct["trace"] + ["compare.equal.true", "if0.true.then"]
    modified = demo.decode().replace("n == step", "n == step * 2")
    pair("toggle-changed", modified, a, ("B", "Votes", 10), "ABAB")
    assert cases[-1]["trace"] == ["compare.equal.false", "if0.false.else"] * 4
    dump("cases.json", cases)
    direct_inputs()
    action_keys()
    click_bytes()
    label_limits()

    # No separator, fuel, flags, source changes or prior tokenization here.
    suite = ALL.read_bytes()
    assert sha(suite) == HASH
    entry = shape(suite)
    assert len(suite) == 7047
    mismatch = suite.replace(b'"Lua 5.5"', b'"Lua 5.4"', 1)
    assert sum(a != b for a, b in zip(suite, mismatch, strict=True)) == 1
    other = shape(mismatch)
    for name, data, result, decision in [
        (
            "all",
            suite,
            entry,
            ["compare.unequal.false", "if0.false.skip", "if1.false.skip", "if2.false.else"],
        ),
        ("mismatch", mismatch, other, ["compare.unequal.true", "if0.true.then"]),
    ]:
        assert result["syntax"] == "syntax.valid"
        assert result["trace"] == decision and result["status"] == "incomplete"
        names = [g for _, g, _ in result["glyphs"]]
        before = names[: names.index("cursor")]
        if name == "all":
            # randomseed, both formats and the path print have completed.
            # The os lookup returned nil. Its field has not been read.
            assert result["next"] == ["src.dot", 1545, 68]
            assert data[1543:1553] == b"os.clock()"
            assert before[-1].startswith("src.id")
            at = names.index("unsupported.index")
            assert names[at : at + 3] == ["unsupported.index", "nil", "let"]
        else:
            assert result["next"] == ["src.dot", 187, 12]
            assert data[185:188] == b"io."
            assert before[-1].startswith("src.id")
            at = names.index("unsupported.index")
            assert names[at : at + 3] == ["unsupported.index", "nil", "lvalue"]
        expected_log = (
            b"\n\tStarting Tests\nrandom seeds: 0, 0\ncurrent path:\n********\n\n"
            if name == "all"
            else b""
        )
        assert bytes.fromhex(result["stdout_hex"]) == expected_log
        assert names.count("constGlobals") == 1
        assert result["assertions_passed"] == result["assertions_failed"] == 0
        dump(name + ".json", result)
        (ROOT / (name + ".lua")).write_bytes(data)
    repro = shape(b"if 1 then return 2 end")
    assert repro["status"] == "chunk-returned" and repro["trace"] == ["if0.true.then"]
    assert "num2" in [g for _, g, _ in repro["glyphs"]]
    dump("if.json", repro)
    summary = {
        "harfbuzz": hb.version_string(),
        "tables": tables,
        "bytes": len(FONT),
        "sha256": sha(FONT),
        "cases": len(cases),
        "controls": list(controls),
        "entry": entry["next"],
        "all_sha256": sha(suite),
        "entry_ms": entry["ms"],
        "entry_trace": entry["trace"],
        "mismatch": other["next"],
        "mismatch_trace": other["trace"],
        "children_returned": 0,
    }
    dump("font.json", summary)
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    port = parser.add_mutually_exclusive_group()
    port.add_argument("--events", default=None)
    port.add_argument("--args", nargs="*", help="call the returned closure with UTF-8 strings")
    parser.add_argument("--pad", type=int, default=0)
    opts = parser.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    if opts.input:
        program = opts.input.read_bytes()
        # Only the source payload uses the byte cmap. Events and padding
        # are transport code points, even when the Lua input is non-ASCII.
        source_size = len(program)
        if opts.args is not None:
            program = direct(program, [arg.encode() for arg in opts.args], opts.pad)
        elif opts.events is not None or opts.pad:
            program = wire(program, opts.events, opts.pad)
        result = shape(program, lua_bytes=source_size)
        print(json.dumps(result))
        raise SystemExit(
            {"frame": 0, "chunk-returned": 0, "assertion-failed": 1, "syntax-rejected": 3}.get(
                result["status"], 2
            )
        )
    matrix()
