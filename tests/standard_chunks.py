"""Shape unmodified 5.5.1 excerpts and separate controls with Standard.ttf.

Only line ranges and hashes identify the source. All syntax, condition,
assertion and completion observations come from the shaped glyphs.
"""

import uharfbuzz as hb

from standard import ALL, FONT, ROOT, dump, sha, shape

FILES = {
    "constructs": "fd4eeece596bf53ee3a8ed015960dd34f34abcc9991a332e3c4b83a374cb5514",
    "attrib": "dd2eb13be29628ac0268cddfafdc6a816edcba6552ae15e8637afc6a79742e52",
    "strings": "29ae5d36a220f6afcb865e094806fa70c9a05effc35bb83ace0e0bf647097fa6",
}
VALID = "syntax.valid"
UNCHECKED = "syntax.unchecked"
RETURNED = "chunk-returned"
FAILED = "assertion-failed"
INCOMPLETE = "incomplete"
REJECTED = "syntax-rejected"


def excerpt(file, first, last):
    data = ALL.with_name(file + ".lua").read_bytes()
    assert sha(data) == FILES[file]
    # Only split LF. In particular strings.lua contains non-UTF-8 bytes.
    return b"".join(line + b"\n" for line in data.split(b"\n")[first - 1 : last])


def matrix():
    (ROOT / "chunks").mkdir(parents=True, exist_ok=True)
    records = []

    def check(name, data, passed, syntax=VALID, status=RETURNED, *, origin=None, branches=None):
        data = data.encode() if isinstance(data, str) else data
        value = shape(data)
        path = "chunks/" + name
        (ROOT / (path + ".lua")).write_bytes(data)
        dump(path + ".json", value)
        observed = (
            value["syntax"],
            value["status"],
            value["assertions_passed"],
            value["assertions_failed"],
        )
        expected = (syntax, status, passed, int(status == FAILED))
        assert observed == expected, (name, expected, observed, value.get("next"), value["trace"])
        if branches is not None:
            assert [g for g in value["trace"] if g.startswith("if")] == branches, name
        assert not value["output"] and not value["complete"]
        records.append(
            {
                "name": name,
                "official": origin,
                "input": data.decode("ascii"),
                "bytes": len(data),
                **{k: v for k, v in value.items() if k not in ["glyphs", "output", "complete"]},
            }
        )

    # The unmodified cases are deliberately independent of the file driver.
    for category, file, first, last, passed, branches in [
        ("language", "constructs", 301, 302, 1, ["if0.false.else"]),
        ("language", "constructs", 20, 21, 0, ["if0.false.skip"]),
        ("language", "attrib", 395, 403, 9, []),
        ("language", "attrib", 404, 405, 2, []),
        ("language", "attrib", 406, 408, 3, []),
        ("language", "attrib", 410, 414, 5, []),
        ("language", "constructs", 44, 49, 4, []),
        ("language", "attrib", 418, 418, 1, []),
        ("library", "strings", 137, 138, 2, []),
        ("language", "constructs", 295, 295, None, []),
        ("library", "strings", 139, 139, 1, []),
        ("library", "strings", 140, 140, None, []),
    ]:
        origin = {
            "category": category,
            "file": file + ".lua",
            "lines": [first, last],
            "sha256": FILES[file],
        }
        check(
            f"{file}-{first}",
            excerpt(file, first, last),
            passed or 0,
            VALID if passed is not None or first == 295 else UNCHECKED,
            RETURNED if passed is not None else INCOMPLETE,
            origin=origin,
            branches=branches,
        )

    # Mutation controls never count as official passes.
    language = excerpt("constructs", 301, 302)
    check(
        "nil-inverted",
        language.replace(b"if nil", b"if 0"),
        0,
        status=FAILED,
        branches=["if0.true.then"],
    )
    check("wrong-assignment", language.replace(b"a==2", b"a==1"), 0, status=FAILED)
    check(
        "wrong-tostring",
        excerpt("strings", 137, 138).replace(b'"false"', b'"true"'),
        1,
        status=FAILED,
    )
    check(
        "dead-syntax",
        language.replace(b"a=1", b"a="),
        0,
        "syntax.error.operand",
        REJECTED,
        branches=[],
    )
    check(
        "dead-else",
        "assert(true) if 0 then else assert(2 == ) end",
        0,
        "syntax.error.operand",
        REJECTED,
    )
    check("missing-end", "if false then assert(true)", 0, "syntax.error.block", REJECTED)
    check("missing-then", "if true end", 0, "syntax.error.then", REJECTED)
    check("extra-else", "if true then else else end", 0, "syntax.error.block", REJECTED)
    check("missing-binding", "assert(unassigned == 2)", 0, status=INCOMPLETE)
    check("unsupported-dead", "if false then x = other.field end assert(true)", 1, UNCHECKED)
    check("unsupported-selected", "if true then x = 3 // 0 end", 0, status=INCOMPLETE)
    check("unavailable-value", "assert(1279 + 1 == 0)", 0, status=INCOMPLETE)
    check(
        "signed",
        "assert(127+1==128) assert(-1203+1010==-193) assert(-7*81 == -567) assert(-18<=-17) assert(1279-128==1151)",
        5,
    )
    check(
        "table",
        """local a={1,2,3}
local b=a
a[2]=a[1]+4
assert(b[2]==5)
table.insert(b,7)
assert(#a==4)
assert(a[4]==7)
a["copy"]=b[2]
assert(b["co".."py"]==5)
assert(not a[6])""",
        5,
        UNCHECKED,
    )
    check("fields", "local a={x=5} assert(a.x==5) a.x=7 assert(a.x==7)", 2, UNCHECKED)
    check("short-circuit", "assert(true or assert(false)) assert(not (false and assert(false)))", 2)
    check("short-circuit-selected", "assert(false or assert(false))", 0, status=FAILED)

    # Alternative source shapes, value kinds and effects.
    check(
        "truth",
        """local v = 1
if false then v=100 end
if nil then v=99 end
if 0 then v=v+1 end
if '' then v=v+1 end
assert(v == 3)""",
        1,
        branches=["if0.false.skip", "if1.false.skip", "if2.true.then", "if3.true.then"],
    )
    check(
        "scopes",
        """local n = 1
local seen = 0
if true then
  local n = n+4
  if false then n=99 else local n=n+1 seen=n end
  assert(n == 5)
else n = 80 end
if false then n=2 else local n=77 end
assert(seen==6) assert(n==1)""",
        3,
    )
    check(
        "swapped",
        """local release = 'Lua ' .. 5 .. '.5'
if release == _VERSION then assert(true) else assert(false) end
local _VERSION = "other"
if release ~= _VERSION then assert(true) end""",
        2,
    )
    check(
        "fresh",
        """local l = 'he'..'llo'
local r = "hell" .. "o"
assert(l == r) assert(l == 'hello') assert('hello' == l)
assert('duplicate' == "duplicate") assert("" == '')
assert("medium" == "medi".."um") assert("A" == "".."A")""",
        7,
    )
    check(
        "unequal",
        """assert('' ~= 'A') assert('a' ~= '') assert('prefix' ~= 'prefix!')
assert('abc' ~= 'aBc') assert('abc' ~= 'xbc') assert('abc' ~= 'abd')
assert('suffix' == 'suffix')""",
        7,
    )
    check(
        "types",
        """assert(1 ~= '1') assert(false ~= 0) assert(nil == nil)
assert(true ~= 'true') assert(tostring(12) == '12') assert(tostring(nil) == 'nil')
assert((2 + 3 * 4 == 14) == true) assert(2 == 2 ~= false)""",
        8,
    )
    check(
        "identity",
        """local a = {}
local b = a
local f = function() return 1 end
assert(a == b) assert(a ~= {}) assert(f == f)
assert(f ~= function() return 1 end) assert(a ~= 'table')""",
        5,
        UNCHECKED,
    )
    check(
        "early-return",
        """local function choose(x)
  if x then
    if x == 2 then return 'two' else return 'other' end
  else return 'none' end
  assert(false)
end
assert(choose(2)=='two') assert(choose(0)=='other') assert(choose(nil)=='none')""",
        3,
        UNCHECKED,
    )
    check(
        "escape",
        """local x=3
local f
if true then
  local x=9
  f=function() if x==9 then x=x+1 end return x end
end
assert(f()==10) assert(x==3)""",
        2,
        UNCHECKED,
    )
    code = """-- if nil then; branch keywords in quotes and comments
local text = 'else end'
local x = 2
if text ~= 'else end' then x=7 assert(false) else x=x+3 end
assert(x == 5)"""
    check("dead-effect", code, 1, branches=["if0.false.else"])
    check("selected-effect", code.replace("~=", "=="), 0, status=FAILED, branches=["if0.true.then"])
    check(
        "no-return",
        "local f=function() if true then return end assert(false) end assert(f()==nil)",
        1,
        UNCHECKED,
    )
    dump(
        "chunks.json",
        {"harfbuzz": hb.version_string(), "font_sha256": sha(FONT), "records": records},
    )
    print(len(records), "independent raw chunks")
    for record in records:
        if record["official"]:
            print(record["name"], record["syntax"], record["status"], record["trace"])


if __name__ == "__main__":
    matrix()
