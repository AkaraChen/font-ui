"""Shape unmodified 5.5.1 excerpts and separate controls with Standard.ttf.

Only line ranges and hashes identify the source. All syntax, condition,
assertion and completion observations come from the shaped glyphs.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import uharfbuzz as hb

from standard import ALL, FONT, ROOT, dump, sha, shape, wire

FILES = {
    "all": "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309",
    "memerr": "02cc2a754e688bdfcbf507e009d899c4d367f27ced45094b68fdf208a6912491",
    "main": "844d13f96bdbf03a554b8b466fdf21aeac2bcddb907ad2b971814c994898d457",
    "api": "1601abc0d700cba2240c123afd513c2bb638e378b7cf11470edbbac8291efce0",
    "files": "fe0469dd776f79ae0ffb8a09a011c379b290539d2cb6bc4afc0f22c597792b86",
    "heavy": "fe806b885b962d67a1856d65c2d5cc0d0c2aa7c105b8321ced41498bdb1e2f8d",
    "big": "6396916f2f7c857cf1e1bfa70e5de58bbdbcf44984357c2c4d1578d33eee12e6",
    "tracegc": "b064a642e2d5d22c2101ec4fe0a5d805ba633ca5b69470d20ec48b4ee5ca360b",
    "code": "b63335ff980dd318f1cc4aa81bbd54952afc7ac3688c7d9042ea4c45e9993663",
    "cstack": "52ad964a0cf6161c58161d9dd0fcbec81bec949fb7ebd4ea1201c5c978df899c",
    "verybig": "2b6d30c69cbe6974068881108eae297bdedd275b429be8ec614bf5f8ee89707e",
    "db": "82ed710f0aa5ab23eb86fc0ad73705e6d8f8b0cd9c8a3d1b4da31623c3e40f10",
    "gc": "e1768dd5a40921af0e5d24b1d61c9fd4727c45716e28bf167246a45e38735a99",
    "gengc": "5a7a6e525752c97221fbabc4ea4374692e59b3167f6f836d10ceffef16574e03",
    "bwcoercion": "e74cea2bb42125daca7f5536df31bb2684b74ffcbeb3b1198e31cc257aa659f6",
    "tpack": "43984831af8269b9f9c1be90d39880863b395e835bf094e5dc5be2025674a246",
    "sort": "283f72b600acda62016689c92a694f2b91c1fc49dbcba377a9a5ed78b2784dc3",
    "pm": "f1413157b8dc0979f9cda8b2551cc9a953a719e5b14d2b84f375462e56355dc5",
    "closure": "d03b641a7a7c4cb395762321200532f786e1554395e8499838e702b56d21880a",
    "goto": "2e5168bba512878d4874398ba43d411741db0a68400a49818ec7b52ba62dc7cf",
    "vararg": "46405b18946c40a9c092cc63216df9a3944562ce222acfd5e63ae78f19f356be",
    "bitwise": "ea36f2c261483e85a65dffe41b0674fb92869a6372ac744ed7fea8304e6a8a19",
    "coroutine": "d38f7fa8570abb09154d9bf0d8cea34fee08953f0880f3e9c5a641a826c6dfc9",
    "events": "90449c1607a12a7c1841123a68237e0d23b7d6e109b8c445937fcd99306897c9",
    "calls": "e0331ba5557c09ba844c11a54810ca7cc01998638316d5192e252a2ab0a2d407",
    "nextvar": "a49a917beb9e5c000d60baed697cefcdcb4ca985bba27b71d587cff8776b5029",
    "math": "24b1e2a94ab2e5f70d1fca0820e0c2746deca27d7e1a6152499b033de1b463b1",
    "locals": "56b5126c40f48bb1a701f041af28cd72a3a7d50b3db9b05da5659f2485f740c1",
    "constructs": "fd4eeece596bf53ee3a8ed015960dd34f34abcc9991a332e3c4b83a374cb5514",
    "errors": "57bb9cc9e622b16646f5aec072e4f9295a2401b886e98ad4af21f4bd5b19f53d",
    "literals": "ab77f2eb07f794cbb1d704000752fee994a10b6d865c5281f0050fdc149b5af3",
    "utf8": "ba41997fb956fcd4a48d07c31c0b9e404cb88f0e2ea99ddf4a5cdcf48eb09696",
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


def run_case(
    name,
    data,
    passed,
    syntax=VALID,
    status=RETURNED,
    *,
    origin=None,
    branches=None,
    fuel=0,
    required_glyph=None,
    glyph_counts=None,
    tail=None,
    inspect_heap=False,
    stdout=None,
):
    data = data.encode() if isinstance(data, str) else data
    try:
        value = shape(wire(data, None, fuel) if fuel else data, lua_bytes=len(data))
    except MemoryError as error:
        raise MemoryError(f"{name}: no glyphs with {fuel} padding characters") from error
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
    if stdout is not None:
        raw = bytes.fromhex(value["stdout_hex"])
        assert raw == stdout, (name, stdout, raw)
    if required_glyph is not None:
        assert any(g == required_glyph for _, g, _ in value["glyphs"]), name
    if glyph_counts is not None:
        stream = [g for _, g, _ in value["glyphs"]]
        for glyph, count in glyph_counts.items():
            assert stream.count(glyph) == count, (name, glyph, count, stream.count(glyph))
    if tail is not None:
        stream = [x for _, x, _ in value["glyphs"]]
        start = stream.index("chunk.done") + 1
        assert stream[start : start + len(tail) + 1] == ["argc" + str(len(tail)), *tail], (
            name,
            stream[start : start + 8],
        )
    if inspect_heap:
        glyphs = [g for _, g, _ in value["glyphs"]]
        cells = [g for g in glyphs if g.startswith("cell")]
        assert len(cells) == len(set(cells))
        assert "free1024" in glyphs and "pausedCursor" not in glyphs
        if status == INCOMPLETE:
            assert len(cells) == 1024 and "heapFull" in glyphs
        else:
            assert len(cells) < 1024 and len(cells) + glyphs.count("vacant") == 1024

    return {
        "name": name,
        "official": origin,
        "input": data.decode("utf-8", errors="backslashreplace"),
        "bytes": len(data),
        "source_sha256": sha(data),
        "fuel": fuel,
        "expected": {
            "syntax": syntax,
            "status": status,
            "assertions": passed,
            **({"stdout_hex": stdout.hex()} if stdout is not None else {}),
        },
        **{k: v for k, v in value.items() if k not in ["glyphs", "output", "complete"]},
    }


def cases_by_name():
    """Construct the exact inputs for both the inventory and the shaper."""
    cases = {}

    def check(name, *args, **kwargs):
        # Each worker owns a distinct source and raw glyph file.
        assert name not in cases, name
        cases[name] = partial(run_case, name, *args, **kwargs)

    # These are controls, separate from the byte-exact upstream examples.
    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local f,e=load("global _ENV, abc; abc = 10") assert(not f and string.find(e,"_ENV is global when accessing variable \'abc\'"))',
                1,
                RETURNED,
                8192,
            ),
            (
                'local f,e=load("global _ENV, abc; return abc") assert(not f and string.find(e,"variable \'abc\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV; return _ENV") assert(not f and string.find(e,"variable \'_ENV\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV, abc; local abc=22; return abc") assert(f and f()==22)',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV, abc; local _ENV={}; abc=6; return abc") assert(f and f()==6)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local f,e=load("do global _ENV, a end; return 42") assert(f and f()==42)',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global m,_ENV,n; local m=3; return n") assert(not f and string.find(e,"variable \'n\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("local m=3;global _ENV,m;return m") assert(not f and string.find(e,"variable \'m\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global<const>_ENV,m;return m") assert(not f and string.find(e,"variable \'m\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV; global *; return q") assert(not f and string.find(e,"variable \'q\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV, m; local function g(m) return m end return g(42)") assert(f and f()==42)',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV, m; local function g() return m end return g()") assert(not f and string.find(e,"variable \'m\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global _ENV, m; if false then m=20 end") assert(not f and string.find(e,"variable \'m\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global X, v<close>") assert(not f and string.find(e,"cannot be"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global x<close>, y") assert(not f and string.find(e,"cannot be"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,e=load("global x <const>, y; x=1") assert(not f and string.find(e,"const variable \'x\'"))',
                1,
                RETURNED,
                0,
            ),
            ('local f,e=load("global _ENV, abc; abc = 10") assert(f)', 0, FAILED, 0),
            ('local f,e=load("local _ENV = {}; global abc; abc = 10") assert(not f)', 0, FAILED, 0),
        ],
        1,
    ):
        check(f"env-access-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                "local t='0123456789' for i=1,10 do t=t..t end assert(string.len(t)==10240)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local a='q'..'r' local t=a..a for i=1,12 do t=t..t end assert(#t==16384 and rawlen(t)==16384)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local t='='..'!' local s='foo'..'bar' assert(#(t..s)==8 and #(s..t)==8)",
                1,
                RETURNED,
                0,
            ),
            (
                "local t='A\\0B'..'C' local u=t..t assert(#u==8 and string.byte(u,6)==0)",
                1,
                RETURNED,
                0,
            ),
            ('local t=string.rep("abc",47) assert(#(t..t)==282 and #t==141)', 1, RETURNED, 8192),
            (
                'local t=string.rep("abc",47) local z=string.rep("q",7) assert(#(t..z)==148)',
                1,
                RETURNED,
                8192,
            ),
            ("local s='a' for i=1,11 do s=s..s end assert(#s == 2048)", 1, RETURNED, 8192),
            ("local x=12.5 assert(#(x..x)==8)", 1, RETURNED, 0),
            ('local s="12".."34" local t="1".."234" assert(#(s..t)==8)', 1, RETURNED, 0),
            ("local t=''..'' assert(string.len(t..t)==0)", 1, RETURNED, 0),
            (
                "local v=string.char(1,2,3,4) local w=v..v assert(#w==8 and #(v..v..v)==12)",
                1,
                RETURNED,
                0,
            ),
            ("local s='a' for i=1,11 do s=s..s end assert(#s == 1024)", 0, FAILED, 8192),
            ("local s='a'..'z' local r=s..s assert(#r==2)", 0, FAILED, 0),
        ],
        1,
    ):
        check(f"shared-bytes-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            ("assert(3.78 / 4 == 0.945)", 1, RETURNED, 8192),
            ("assert(-3.78 / 4 == -0.945)", 1, RETURNED, 8192),
            ("assert(3.78 / -4 == -0.945)", 1, RETURNED, 8192),
            ("assert(-3.78 / -4 == 0.945)", 1, RETURNED, 8192),
            ("assert(.125/5==.025)", 1, RETURNED, 0),
            ("assert(4.5 / 2 == 2.25)", 1, RETURNED, 8192),
            ("assert(4.5 / 3 == 1.5)", 1, RETURNED, 8192),
            ("assert(12.375 / 5 == 2.475)", 1, RETURNED, 8192),
            ("assert(998.75/125==7.99)", 1, RETURNED, 8192),
            ("assert(-498.25/25==-19.93)", 1, RETURNED, 8192),
            ("assert(16.125 / 5 == 3.225)", 1, RETURNED, 8192),
            ("assert(0.302 / 2 == .151)", 1, RETURNED, 8192),
            ("assert(1.75 / 5 == .35)", 1, RETURNED, 8192),
            ('assert(math.type(2.5/2)=="float")', 1, RETURNED, 8192),
            ("assert(3.78/4 == .946)", 0, FAILED, 8192),
            ("assert(-4.5/3>0)", 0, FAILED, 8192),
            ("assert(1/0.125==8)", 1, RETURNED, 8192),
            ("assert(3.78/4.0==.945)", 1, RETURNED, 8192),
            ("assert(1.125/.25==4.5)", 1, RETURNED, 8192),
        ],
        1,
    ):
        check(f"exact-decimal-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local t=table.pack(pcall(assert,false,"xyz",3,4,5,6,7,8,9,10,11,12,13)) assert(t.n==2 and t[1]==false and t[2]=="xyz")',
                1,
                RETURNED,
                0,
            ),
            (
                "local t=table.pack(pcall(assert,1,nil,3,4,5,6,7,8,9,10,11,12,13)) assert(t.n==14 and t[1] and t[2]==1 and t[3]==nil and t[14]==13)",
                2,
                RETURNED,
                8192,
            ),
            (
                'local t=table.pack(pcall(select,"#",nil,2,3,4,nil,6,nil,8,9,10,11,12,13,14)) assert(t.n==2 and t[1] and t[2]==14)',
                1,
                RETURNED,
                0,
            ),
            (
                "local t=table.pack(pcall(select,-2,nil,2,3,4,nil,6,nil,8,9,10,11,12,13,14)) assert(t.n==3 and t[1] and t[2]==13 and t[3]==14)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local t=table.pack(xpcall(assert,tostring,true,2,nil,4,5,6,7,8,9,10,11,12,13,nil)) assert(t.n==15 and t[1] and t[2] and t[14]==13)",
                2,
                RETURNED,
                8192,
            ),
            (
                "local t=table.pack(pcall(table.pack,nil,2,3,4,nil,6,nil,8,9,10,11,12,nil)) assert(t.n==2 and t[1] and t[2].n==13 and t[2][8]==8)",
                1,
                RETURNED,
                0,
            ),
            (
                "local t=table.pack(pcall(function()return assert(false,77,3,4,5,6,7,8,9,10,11,12,13)end)) assert(t.n==2 and not t[1] and t[2]==77)",
                1,
                RETURNED,
                0,
            ),
            (
                "local t=table.pack(xpcall(function()return assert(false,77,3,4,5,6,7,8,9,10,11,12,13)end,function(v)return v+1 end)) assert(t.n==2 and not t[1] and t[2]==78)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return true,nil,3,4,5,6,7,8,9,10,11,12,13 end local t=table.pack(assert(f())) assert(t.n==13 and t[1] and t[13]==13)",
                2,
                RETURNED,
                0,
            ),
            (
                'local function f() return "#",2,nil,4,5,6,7,8,9,10,11,12,nil end assert(select(f())==12)',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f() return "#",nil,3,4,5,6,7,8,9,10,11,12,13 end assert(select(f())==12)',
                1,
                RETURNED,
                0,
            ),
            (
                "local function f() return 2,1,2,3,4,5,6,7,8,9,10,11,12,13 end local t=table.pack(select(f())) assert(t.n==12 and t[1]==2 and t[12]==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 13,14,nil end local t=table.pack(pcall(assert,true,2,3,4,5,6,7,8,9,10,11,12,f())) assert(t.n==16 and t[15]==14)",
                2,
                RETURNED,
                8192,
            ),
            (
                'local function f()return nil,"fail",3,4,5,6,7,8,9,10,11,12,13 end local ok,msg=pcall(assert,f()) assert(not ok and msg=="fail")',
                1,
                RETURNED,
                0,
            ),
            (
                "local function k()return 0 end local ok,msg=pcall(select,k(),1,2,3,4,5,6,7,8,9,10,11,12,13) assert(not ok)",
                1,
                RETURNED,
                0,
            ),
            (
                'local ok,msg=pcall(assert,false,nil,3,4,5,6,7,8,9,10,11,12,nil) assert(not ok and msg=="<no error object>")',
                1,
                RETURNED,
                0,
            ),
            (
                "local t=table.pack(pcall(assert,true,2,3,4,5,6,7,8,9,10,11,12,13)) assert(t.n==13)",
                1,
                FAILED,
                8192,
            ),
            (
                'local t=table.pack(pcall(select,"#",1,2,3,4,5,6,7,8,9,10,11,12,13)) assert(t[2]==12)',
                0,
                FAILED,
                0,
            ),
            (
                'local ok,msg=pcall(assert) assert(not ok and string.find(msg,"value expected"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local ok,msg=pcall(assert,false) assert(not ok and msg=="assertion failed!")',
                1,
                RETURNED,
                0,
            ),
            (
                'local ok,msg=pcall(assert,false,nil) assert(not ok and msg=="<no error object>")',
                1,
                RETURNED,
                0,
            ),
            (
                'local ok,msg=pcall(function()assert(false)end) assert(not ok and string.find(msg,"assertion failed!"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local ok,msg=xpcall(assert,function(e)return e.." actual" end,false,"failed") assert(not ok and msg=="failed actual")',
                1,
                RETURNED,
                0,
            ),
            (
                "local ok,msg=xpcall(assert,function(v)return 9 end,false,nil) assert(not ok and msg==9)",
                1,
                RETURNED,
                0,
            ),
            (
                "local ok,msg=coroutine.resume(coroutine.create(function() assert(false,34) end)) assert(not ok and msg==34)",
                1,
                RETURNED,
                0,
            ),
            (
                "local a=table.pack(xpcall(function()return 1,2,nil,4,5,6,7,8,9,10,11,nil end,error)) assert(a.n==13 and a[1] and a[2]==1 and a[12]==11 and a[13]==nil)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local a=table.pack(xpcall(function()return 1,2,nil,4,5,6,7,8,9,10,11,nil,13 end,error)) assert(a.n==14 and a[1] and a[2]==1 and a[12]==11 and a[13]==nil and a[14]==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local ok,msg=pcall(function()local a <close> = setmetatable({}, {__close=function() error(91) end}) assert(false,8) end) assert(not ok and msg==91)",
                1,
                RETURNED,
                0,
            ),
            (
                "local ok,msg=pcall(function() local a=function()assert(false,7)end a() end) assert(not ok and msg==7)",
                1,
                RETURNED,
                0,
            ),
            (
                'local s,t=pcall(function() return pcall(assert,false,"bad") end) assert(s and not t)',
                1,
                RETURNED,
                0,
            ),
            ("local s,t=pcall(assert, nil, false) assert(not s and t==false)", 1, RETURNED, 0),
            (
                "local a=table.pack(pcall(select,-13,1,2,3,4,5,6,7,8,9,10,11,12,13)) assert(a.n==14 and a[1] and a[2]==1 and a[14]==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local a=table.pack(pcall(select,-14,1,2,3,4,5,6,7,8,9,10,11,12,13)) assert(not a[1])",
                1,
                RETURNED,
                0,
            ),
            (
                "local a=table.pack(pcall(select,1279,1,2,3,4,5,6,7,8,9,10,11,12,13)) assert(a.n==1 and a[1])",
                1,
                RETURNED,
                0,
            ),
            (
                "local a=table.pack(pcall(select,string.char(35),1,2,3,4,5,6,7,8,9,10,11,12,13)) assert(a.n==2 and a[1] and a[2]==13)",
                1,
                RETURNED,
                0,
            ),
            ("local ok,msg=pcall(assert,false,nil) assert(msg==nil)", 0, FAILED, 0),
            ('local ok,msg=pcall(function()assert(false,"fail")end) assert(ok)', 0, FAILED, 0),
        ],
        1,
    ):
        check(f"protected-slices-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            ("global = 1; assert(global == 1)", 1, RETURNED, 0),
            ("global = 2; assert(global * 3 == 6 and global < 3)", 1, RETURNED, 0),
            ("local global = 9 assert(global == 9 and _G.global == nil)", 1, RETURNED, 0),
            ("local t={global=8} assert(t.global==8 and t['global']==8)", 1, RETURNED, 0),
            ("local global = {x=3} global.x = 2 assert(global.x==2)", 1, RETURNED, 0),
            ("local function global(a) return a*2 end assert(global(3)==6)", 1, RETURNED, 0),
            ("local function f(global) return global * 3 end assert(f(4)==12)", 1, RETURNED, 0),
            ("function global(v) return v+2 end assert(global(0)==2)", 1, RETURNED, 0),
            ("local s=0 local global=function(v) s=v end global(7) assert(s==7)", 1, RETURNED, 0),
            ('assert(load("global = 1;return global")()==1)', 1, RETURNED, 0),
            ('assert(load("local global=8;return global*2")()==16)', 1, RETURNED, 0),
            ("local m,n=0,0 global,m=2,4 assert(m==4 and global==2)", 1, RETURNED, 0),
            ("global *; x=3 assert(x==3)", 1, RETURNED, 0),
            ("global global = 2; assert(global==2 and _G.global==2)", 1, RETURNED, 8192),
            (
                'local f,msg=load("global none; a2=2") assert(not f and string.find(msg,"variable \'a2\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,msg=load("global none; function ABz() end") assert(not f and string.find(msg,"variable \'ABz\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,msg=load("global <const> *; zz = 1") assert(not f and string.find(msg,"const variable \'zz\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,msg=load("global none; local x=bcd") assert(not f and string.find(msg,"variable \'bcd\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,msg=load("global v<close>") assert(not f and string.find(msg,"cannot be"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f,msg=load("global <close> *") assert(not f and string.find(msg,"cannot be"))',
                1,
                RETURNED,
                0,
            ),
            ('local f=load("local global=4 return global") assert(f()==3)', 0, FAILED, 0),
            (
                'local f,msg=load("global none; xx=1") assert(not f and string.find(msg,"variable \'xy\'"))',
                0,
                FAILED,
                0,
            ),
        ],
        1,
    ):
        check(f"global-declaration-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel, stdout) in enumerate(
        [
            ('print("x",2,nil,true,false)', 0, RETURNED, 0, b"x\t2\tnil\ttrue\tfalse\n"),
            ("print()", 0, RETURNED, 0, b"\n"),
            ('print("a", "b", "c") print(10,20)', 0, RETURNED, 0, b"a\tb\tc\n10\t20\n"),
            (
                'local t=setmetatable({},{__tostring=function()return "T" end}) print(1,t,2)',
                0,
                RETURNED,
                0,
                b"1\tT\t2\n",
            ),
            ('assert(select("#",print("A",3))==0)', 1, RETURNED, 0, b"A\t3\n"),
            ('assert(select("#",print("A"))==0)', 1, RETURNED, 0, b"A\n"),
            ('assert(select("#",print())==0)', 1, RETURNED, 0, b"\n"),
            (
                'local seen="" local function f(s)seen=seen..s return s end print(f("1"),f("2"),f("3")) assert(seen=="123")',
                1,
                RETURNED,
                0,
                b"1\t2\t3\n",
            ),
            (
                'local t=setmetatable({},{__tostring=function()error("bad")end}) local ok,e=pcall(print,3,t,4) assert(not ok and e=="bad")',
                1,
                RETURNED,
                0,
                b"3",
            ),
            (
                'local t=setmetatable({},{__tostring=function()return "new"end}) print(t)',
                0,
                RETURNED,
                0,
                b"new\n",
            ),
            (
                "print(1,2,3,4,5,6,7,8,9,10,11,12)",
                0,
                RETURNED,
                0,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\t11\t12\n",
            ),
            ('print(1,"a\\0b",3,"\\n")', 0, RETURNED, 0, b"1\ta\x00b\t3\t\n\n"),
            ('local function g()return "C",nil end print("A",g())', 0, RETURNED, 0, b"A\tC\tnil\n"),
            ("local ok,msg = pcall(print,1,2) assert(ok and msg==nil)", 1, RETURNED, 0, b"1\t2\n"),
            ("print(1,2) assert(false)", 0, FAILED, 0, b"1\t2\n"),
            ("local a = {print(4,5)} assert(#a==1)", 0, FAILED, 0, b"4\t5\n"),
        ],
        1,
    ):
        check(f"printed-bytes-{i}", src, count, status=status, fuel=fuel, stdout=stdout)

    for i, (src, count, status, fuel, stdout) in enumerate(
        [
            (
                "print(1,2,3,4,5,6,7,8,9,10,11,12,13)",
                0,
                RETURNED,
                8192,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\t11\t12\t13\n",
            ),
            (
                'print("zero",nil,3,nil,5,nil,7,nil,9,nil,11,nil,13,nil)',
                0,
                RETURNED,
                8192,
                b"zero\tnil\t3\tnil\t5\tnil\t7\tnil\t9\tnil\t11\tnil\t13\tnil\n",
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10,nil,12,13 end print(f())",
                0,
                RETURNED,
                8192,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\tnil\t12\t13\n",
            ),
            (
                'local function f()return 1,2,3,4,5,6,7,8,9,10,nil,12,13 end print("x",f())',
                0,
                RETURNED,
                8192,
                b"x\t1\t2\t3\t4\t5\t6\t7\t8\t9\t10\tnil\t12\t13\n",
            ),
            (
                'local function f()return 1,2,3,4,5,6,7,8,9,10,nil,12,13 end assert(select("#",print(f()))==0)',
                1,
                RETURNED,
                8192,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\tnil\t12\t13\n",
            ),
            (
                "local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local t=table.pack(xpcall(assert,tostring,true,f())) assert(t.n==15 and t[15]==13 and t[3])",
                2,
                RETURNED,
                8192,
                b"",
            ),
            (
                'local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local ok,msg=xpcall(assert,tostring,false,16,f()) assert(not ok and msg=="16")',
                1,
                RETURNED,
                0,
                b"",
            ),
            (
                'local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local ok,m=xpcall(select,error,"#",f()) assert(ok and m==13)',
                1,
                RETURNED,
                0,
                b"",
            ),
            (
                "local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local t=table.pack(xpcall(function(...)return ... end,tostring,99,nil,f())) assert(t.n==16 and t[2]==99 and not t[3] and t[16]==13)",
                1,
                RETURNED,
                8192,
                b"",
            ),
            (
                "local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local t=table.pack(xpcall(table.pack,tostring,1,2,3,4,f())) assert(t.n==2 and t[2].n==17 and t[2][17]==13)",
                1,
                RETURNED,
                8192,
                b"",
            ),
            (
                "local function f()return true,2,3,4,5,6,7,8,9,10,nil,12,13 end local t=table.pack(xpcall(assert,tostring,true,f())) assert(t.n==14)",
                1,
                FAILED,
                8192,
                b"",
            ),
            (
                'local function f()return 1,2,3,4,5,6,7,8,9,10,nil,12,13 end assert(select("#",print(f()))==1)',
                0,
                FAILED,
                8192,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\tnil\t12\t13\n",
            ),
        ],
        1,
    ):
        check(f"wide-output-{i}", src, count, status=status, fuel=fuel, stdout=stdout)

    for i, (src, count, status, fuel, stdout) in enumerate(
        [
            (
                'local t=setmetatable({},{__tostring=function()error("bad")end}) local ok,e=pcall(print,3,t,4,5,6,7,8,9,10,11,12,13,14) assert(not ok and e=="bad")',
                1,
                RETURNED,
                8192,
                b"3",
            ),
            (
                "local t=setmetatable({},{__tostring=function()error(11)end}) local ok,e=pcall(print,1,2,3,4,5,6,7,8,9,10,11,12,t) assert(not ok and e==11)",
                1,
                RETURNED,
                8192,
                b"1\t2\t3\t4\t5\t6\t7\t8\t9\t10\t11\t12",
            ),
            (
                'local v=setmetatable({},{__tostring=function() print(3,4) return "a" end}) print(1,v,2)',
                0,
                RETURNED,
                0,
                b"13\t4\n\ta\t2\n",
            ),
            (
                'local t=setmetatable({},{__tostring=function()error(11)end}) local ok,e=pcall(print,t,2,3) assert(not ok and e==11) print("end")',
                1,
                RETURNED,
                0,
                b"end\n",
            ),
            (
                "local t=setmetatable({},{__tostring=function()error(11)end}) local ok,e=pcall(print,1,2,t) assert(ok and e==11)",
                0,
                FAILED,
                0,
                b"1\t2",
            ),
        ],
        1,
    ):
        check(f"print-error-{i}", src, count, status=status, fuel=fuel, stdout=stdout)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                "local function f(...) return select(string.char(35),...) end assert(f(nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil)==14)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(a,b,...t) assert(a==1 and b==2 and t.n==11 and t[11]==13) return t[8] end assert(f(1,2,3,4,5,6,7,8,9,10,11,12,13)==10)",
                2,
                RETURNED,
                8192,
            ),
            (
                "local t=table.pack(nil,false,nil,4,nil,nil,nil,nil,nil,10,nil,nil,nil,14,nil) assert(t.n==15 and t[2]==false and t[14]==14 and t[10]==10 and t[4]==4)",
                1,
                RETURNED,
                8192,
            ),
            ('assert(select("#",1,2,3,4,5,6,7,8,9,10,11,12,13,nil)==14)', 1, RETURNED, 8192),
            (
                "assert(select(string.char(35),1,2,3,4,5,6,7,8,9,10,11,12,13,nil)==14)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local a,b,c=select(-3,1,2,3,4,5,6,7,8,9,10,11,nil,13) assert(a==11 and b==nil and c==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local i=0 local function a() i=i+1 return i end local t=table.pack(a(),a(),a(),a(),a(),a(),a(),a(),a(),a(),a(),a(),a(),a(),a()) assert(t.n==15 and i==15) for j=1,15 do assert(t[j]==j) end",
                16,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 13,nil,15 end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f()) assert(t.n==15 and t[13]==13 and t[15]==15)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 13,nil,15 end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f(),16) assert(t.n==14 and t[13]==13 and t[14]==16)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 13,nil,15 end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,(f())) assert(t.n==13 and t[13]==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f()) assert(t.n==12 and t[12]==12)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 10,11,12,13 end local t=table.pack(1,2,3,4,5,6,7,8,9,f()) assert(t.n==13 and t[10]==10 and t[13]==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()return 10,11,12,13 end assert(select("#",1,2,3,4,5,6,7,8,9,f())==13)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 10,11,12,13 end assert(select(-2,1,2,3,4,5,6,7,8,9,f())==12)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 10,11,12,13 end local function g(...) return select(-1,...) end assert(g(1,2,3,4,5,6,7,8,9,f())==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10,11,12,13,nil end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f()) assert(t.n==26 and t[25]==13 and not t[26])",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10,11,12,13,nil end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f(),18) assert(t.n==14 and t[13]==1 and t[14]==18)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(...) return ... end local t=table.pack(f(1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30)) assert(t.n==30 and t[30]==30)",
                1,
                RETURNED,
                8192,
            ),
            (
                'assert(string.char(65,66,67,68,69,70,71,72,73,74,75,76,77,78)=="ABCDEFGHIJKLMN")',
                1,
                RETURNED,
                8192,
            ),
            ("assert(math.max(1,2,3,4,5,6,7,8,9,10,11,12,19,14)==19)", 1, RETURNED, 8192),
            ("assert(math.min(1,2,3,4,5,6,7,8,9,10,11,12,-2,14)==-2)", 1, RETURNED, 8192),
            (
                'local ok,t=pcall(function(...)return select("#",...) end,1,2,3,4,5,6,7,8,9,10,11,12,13) assert(ok and t==13)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f(...) return select("#",...) end assert(f(1,2,3,4,5,6,7,8,9,10,11,12,13,nil)==13)',
                0,
                FAILED,
                8192,
            ),
            (
                "local function f()return 13,nil,15 end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,f()) assert(t[15]==13)",
                0,
                FAILED,
                8192,
            ),
            (
                "local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,13,nil,nil) assert(t.n==13)",
                0,
                FAILED,
                8192,
            ),
        ],
        1,
    ):
        check(f"argument-spill-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local r={} for i=1,16 do r[i]=coroutine.create(function(n)return n end) end for i=1,16 do local ok,v=coroutine.resume(r[i]) assert(ok and v==nil and coroutine.status(r[i])=="dead") end',
                16,
                RETURNED,
                8192,
            ),
            (
                'for i=1,20 do local c=coroutine.create(function(n)return n end) local a,b=coroutine.resume(c,i) assert(a and b==i and coroutine.status(c)=="dead") end',
                20,
                RETURNED,
                8192,
            ),
            (
                "for i=1,13 do local c=coroutine.create(function(n)error(n) end) local a,b=coroutine.resume(c,i) assert(not a and b==i) local x,y=coroutine.close(c) assert(not x and y==i) end",
                26,
                RETURNED,
                8192,
            ),
            (
                "for i=1,12 do local c=coroutine.create(function()coroutine.yield(i) end) local ok,v=coroutine.resume(c) assert(ok and v==i) assert(coroutine.close(c)) end",
                24,
                RETURNED,
                8192,
            ),
            (
                "for i=1,16 do local c=coroutine.create(print) assert(coroutine.close(c)) end",
                16,
                RETURNED,
                8192,
            ),
            (
                "local r={} for i=1,8 do r[i]=coroutine.create(function(k)coroutine.yield()return k end) assert(coroutine.resume(r[i],i)) end for i=8,1,-1 do local ok,v=coroutine.resume(r[i]) assert(ok and v==i) end",
                16,
                RETURNED,
                8192,
            ),
            (
                "local function f(n)if n==0 then return 42 end return coroutine.wrap(f)(n-1) end assert(f(5)==42)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10,11,12,13,14 end for i=1,10 do local c=coroutine.create(f) local t=table.pack(coroutine.resume(c)) assert(t.n==15 and t[1] and t[15]==14) end",
                10,
                RETURNED,
                65536,
            ),
            (
                'local c=coroutine.create(function() return string.gsub("a","a",function() assert(not coroutine.isyieldable()) return "b" end) end) local ok,s,n=coroutine.resume(c) assert(ok and s=="b" and n==1)',
                2,
                RETURNED,
                8192,
            ),
            (
                'local c=coroutine.create(function() local a,b=pcall(string.gsub,"a","a",coroutine.yield) return a,b end) local ok,a,b=coroutine.resume(c) assert(ok and not a and b:find("attempt to yield"))',
                1,
                RETURNED,
                8192,
            ),
            (
                "local x=0 local t=table.pack(assert(true,2,3,4,5,6,7,8,9,10,11,12,nil,14,nil)) assert(t.n==15 and t[14]==14)",
                2,
                RETURNED,
                8192,
            ),
            (
                'local function f()return 1,nil,3 end assert(select("#",assert(true,2,3,4,5,6,7,8,9,10,11,12,f()))==15)',
                2,
                RETURNED,
                8192,
            ),
            (
                "local function b()error(404) end local function g()return table.pack(1,2,3,4,5,6,7,8,9,10,11,12,b(),14) end local ok,v=pcall(g) assert(not ok and v==404)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f(...) return select("#",...) end local ok,n=xpcall(f,tostring,1,2,3,4,5,6,7,8,9,10,11,12,13) assert(ok and n==13)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(...)return select(11,...)end local ok,a,b,c=pcall(f,1,2,3,4,5,6,7,8,9,10,11,nil,13) assert(ok and a==11 and b==nil and c==13)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()return 1,nil,3 end local t=table.pack(1,2,3,4,5,6,7,8,9,10,11,12,nil,14,15,f()) assert(t.n==18 and t[16]==1 and t[18]==3)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f()end local t=table.pack(1,2,3,4,5,6,7,8,9,f()) assert(t.n==9)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local c=coroutine.create(function() coroutine.close() return 5 end) local ok,x=coroutine.resume(c) assert(ok and x==5)",
                0,
                FAILED,
                8192,
            ),
            (
                'local function f(...)return select("#",...)end local ok,n=pcall(f,1,2,3,4,5,6,7,8,9,10,11,12,13) assert(ok and n==12)',
                0,
                FAILED,
                8192,
            ),
            (
                'local c=coroutine.create(function() return string.gsub("a","a",function() assert(coroutine.isyieldable()) return "b" end) end) assert(coroutine.resume(c))',
                0,
                FAILED,
                8192,
            ),
        ],
        1,
    ):
        check(f"resumable-list-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local c=coroutine.create(print) assert(coroutine.resume(c,"ready") and coroutine.status(c)=="dead" and coroutine.close(c))',
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function()return 1 end) local a,b=coroutine.resume(c) local x,y=coroutine.close(c) assert(a and b==1 and x and y==nil and coroutine.close(c))",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(error) local a,b=coroutine.resume(c,77) local x,y=coroutine.close(c) assert(not a and b==77 and not x and y==77 and coroutine.close(c))",
                1,
                RETURNED,
                0,
            ),
            (
                'local c=coroutine.create(function()error("bye")end) local ok,msg=coroutine.resume(c) local x,y=coroutine.close(c) assert(not x and y==msg and coroutine.close(c))',
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function()error(45)end) assert(coroutine.close(c) and not coroutine.resume(c))",
                1,
                RETURNED,
                0,
            ),
            (
                'local main=coroutine.running() assert(coroutine.status(main)=="running")',
                1,
                RETURNED,
                0,
            ),
            (
                'local m=coroutine.running() local co=coroutine.wrap(function() return coroutine.status(m) end) assert(co()=="normal")',
                1,
                RETURNED,
                0,
            ),
            (
                'local a,b local x=coroutine.wrap(function()return coroutine.status(a) end) a=coroutine.create(function()return x() end) local ok,y=coroutine.resume(a) assert(ok and y=="normal")',
                1,
                RETURNED,
                0,
            ),
            (
                'local co=coroutine.wrap(function()local self=coroutine.running() return coroutine.status(self)end) assert(co()=="running")',
                1,
                RETURNED,
                0,
            ),
            (
                'local c=coroutine.create(function()return 5 end) assert(coroutine.status(c)=="suspended")',
                1,
                RETURNED,
                0,
            ),
            (
                'local a,b=pcall(coroutine.close,coroutine.running()) assert(not a and b:find("main"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local main=coroutine.running() local co=coroutine.wrap(function()local ok,msg=pcall(coroutine.close,main) return not ok and msg:find("normal")end) assert(co())',
                1,
                RETURNED,
                0,
            ),
            ("assert(not pcall(coroutine.close,{}))", 1, RETURNED, 0),
            ("assert(not pcall(coroutine.create,{}))", 1, RETURNED, 0),
            ("assert(not pcall(coroutine.create,5))", 1, RETURNED, 0),
            (
                'local t=coroutine.create(function()end) assert(coroutine.close(t) and coroutine.status(t)=="dead")',
                1,
                RETURNED,
                0,
            ),
            (
                "local f=coroutine.wrap(function()return 10 end) assert(f()==10 and not pcall(f))",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function()return coroutine.running()end) local ok,x,y=coroutine.resume(c) assert(ok and x==c and not y)",
                1,
                RETURNED,
                0,
            ),
            (
                'local main=coroutine.running() local co=coroutine.wrap(function() return coroutine.status(main) end) assert(co()=="running")',
                0,
                FAILED,
                0,
            ),
            (
                "local c=coroutine.create(function()end) assert(not coroutine.close(c))",
                0,
                FAILED,
                0,
            ),
            (
                "local c=coroutine.create(function()error(43)end) local ok,e=coroutine.resume(c) local a,b=coroutine.close(c) assert(a or b~=43)",
                0,
                FAILED,
                0,
            ),
        ],
        1,
    ):
        check(f"active-status-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local flag=0 local c=coroutine.create(function() coroutine.yield() flag=1 end) assert(coroutine.resume(c)) assert(coroutine.close(c)) assert(flag==0 and coroutine.status(c)=="dead")',
                3,
                RETURNED,
                0,
            ),
            (
                "local x=0 local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function()x=88 end}) coroutine.yield() x=93 end) assert(coroutine.resume(c)) assert(coroutine.close(c) and x==88)",
                2,
                RETURNED,
                0,
            ),
            (
                'local function q(i) return setmetatable({},{__close=function() X=X..i end}) end X="" local c=coroutine.create(function() local a <close> = q("a") local b <close> = q("b") coroutine.yield() end) assert(coroutine.resume(c)) assert(coroutine.close(c) and X=="ba")',
                2,
                RETURNED,
                0,
            ),
            (
                'local X="" local function q(i) return setmetatable({},{__close=function() X=X..i end}) end local c=coroutine.create(function() local a <close> = q("a") local function f()local b <close> = q("b") coroutine.yield() end f() end) assert(coroutine.resume(c)) assert(coroutine.close(c) and X=="ba")',
                2,
                RETURNED,
                0,
            ),
            (
                'local X="" local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function() X=X.."b" end}) coroutine.yield() X=X.."a" end) assert(coroutine.resume(c)) assert(X=="") assert(coroutine.resume(c) and X=="ab") assert(coroutine.close(c) and X=="ab")',
                4,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function() error(44) end}) coroutine.yield() end) assert(coroutine.resume(c)) local ok,msg=coroutine.close(c) assert(not ok and msg==44) assert(coroutine.close(c))",
                3,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function() assert(not coroutine.isyieldable()) end}) coroutine.yield() end) assert(coroutine.resume(c)) assert(coroutine.close(c))",
                3,
                RETURNED,
                0,
            ),
            (
                'local t local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function() t=coroutine.running() end}) coroutine.yield("abc") end) local ok,r=coroutine.resume(c) assert(ok and r=="abc") assert(coroutine.close(c) and t==c)',
                2,
                RETURNED,
                0,
            ),
            (
                'local t local c=coroutine.create(function() local a <close> = setmetatable({},{__close=function() t=coroutine.running() end}) coroutine.yield("abc") end) assert(coroutine.resume(c)) collectgarbage() assert(coroutine.close(c) and t==c)',
                2,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local x <close> = false coroutine.yield() end) assert(coroutine.resume(c) and coroutine.close(c))",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local x <close> = nil coroutine.yield() end) assert(coroutine.resume(c) and coroutine.close(c))",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local x <close> = setmetatable({},{__close=function() coroutine.yield(7) end}) coroutine.yield(12) end) local ok,t=coroutine.resume(c) assert(ok and t==12) local s,e=coroutine.close(c) assert(not s)",
                2,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function()local x <close> = false return coroutine.yield() end) assert(coroutine.resume(c)) assert(not coroutine.close(c))",
                1,
                FAILED,
                0,
            ),
            (
                'local c=coroutine.create(function()local x <close> = nil coroutine.yield() end) assert(coroutine.resume(c)) coroutine.close(c) assert(coroutine.status(c)=="suspended")',
                1,
                FAILED,
                0,
            ),
        ],
        1,
    ):
        check(f"suspended-close-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local flag=0 local c=coroutine.create(function() coroutine.close() flag=1 end) local a,b=coroutine.resume(c) assert(a and b==nil and flag==0 and coroutine.status(c)=="dead")',
                1,
                RETURNED,
                0,
            ),
            (
                'local c=coroutine.create(function() local me=coroutine.running() coroutine.close(me) error("ran") end) local a,b=coroutine.resume(c) assert(a and b==nil)',
                1,
                RETURNED,
                0,
            ),
            (
                'local c=coroutine.create(function() local me=coroutine.running() pcall(coroutine.close,me) error("ran") end) local a,b=coroutine.resume(c) assert(a and b==nil)',
                1,
                RETURNED,
                0,
            ),
            (
                "local t=0 local c=coroutine.create(function() local x <close> = setmetatable({},{__close=function()t=2 end}) t=1 coroutine.close() t=3 end) assert(coroutine.resume(c) and t==2)",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local x <close> = setmetatable({},{__close=function()error(70) end}) coroutine.close() end) local a,b=coroutine.resume(c)assert(not a and b==70)",
                1,
                RETURNED,
                0,
            ),
            ('local s,e=pcall(coroutine.close) assert(not s and e:find("main"))', 1, RETURNED, 0),
            (
                'local f=coroutine.wrap(function() coroutine.close() return 1,2 end) assert(select("#",f())==0)',
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local function f() coroutine.close() end f() return 44 end) local ok,value=coroutine.resume(c) assert(ok and value==nil)",
                1,
                RETURNED,
                0,
            ),
            (
                "local c=coroutine.create(function() local me=coroutine.running() coroutine.close(me) return 7 end) local a,b=coroutine.resume(c)assert(a and b==7)",
                0,
                FAILED,
                0,
            ),
            ("assert(pcall(coroutine.close))", 0, FAILED, 0),
        ],
        1,
    ):
        check(f"self-close-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                "local n=0 local function c()return setmetatable({},{__close=function()n=n+1 end}) end ::a:: local x <close> =c() local q=42 if n<3 then goto a end assert(n==3 and q==42)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local n=0 local function c()return setmetatable({},{__close=function()n=n+1 end}) end ::a:: local k=12 local x <close> =c() if n<4 then goto a end assert(n==4 and k==12)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local n=0 local function c()return setmetatable({},{__close=function()n=n+1 end}) end ::a:: local x <close> =c() local y <close> = c() if n<4 then goto a end assert(n==4)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local s="" local function c(k)return setmetatable({},{__close=function()s=s..k end}) end do ::a:: local x <close> =c("x") local k=1 local y <close> = c("y") if #s<4 then goto a end assert(s=="yxyx") end assert(s=="yxyxyx")',
                2,
                RETURNED,
                8192,
            ),
            (
                "local x=0 ::a:: local q <const> = x x=x+1 if x<5 then goto a end assert(q==4)",
                1,
                RETURNED,
                0,
            ),
            (
                "local x=0 ::a:: local q <close> = false x=x+1 if x<5 then goto a end assert(q==false)",
                1,
                RETURNED,
                0,
            ),
            (
                "local x=0 ::a:: local q <close> = nil x=x+1 if x<5 then goto a end assert(q==nil)",
                1,
                RETURNED,
                0,
            ),
            (
                "local x=0 local function f()::a:: local q <close> = setmetatable({},{__close=function()x=x+1 error(7) end}) if x==0 then goto a end end local ok,v=pcall(f) assert(not ok and v==7 and x==1)",
                1,
                RETURNED,
                0,
            ),
            (
                "local x=0 local c=setmetatable({},{__close=function()x=x+1 end}) do local t <close> =c ::a:: local q <close> = c if x<2 then goto a end assert(x==2) end assert(x==4)",
                2,
                RETURNED,
                0,
            ),
            (
                "local s=0 do ::again:: local x <close> =setmetatable({},{__close=function()s=s+1 end}) do local y <close> = x if s==0 then goto again end end end assert(s==4)",
                1,
                RETURNED,
                0,
            ),
            (
                "local n=0 local c=setmetatable({},{__close=function()n=n+1 end}) do local x <close> = c goto out ::out:: end assert(n==0)",
                0,
                FAILED,
                0,
            ),
            (
                "local n=0 local c=setmetatable({},{__close=function()n=n+1 end}) ::a:: local x <close> = c if n<1 then goto a end assert(n==2)",
                0,
                FAILED,
                0,
            ),
        ],
        1,
    ):
        check(f"close-jump-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            ("assert(debug.traceback(print)==print)", 1, RETURNED, 0),
            ("assert(debug.traceback(false)==false)", 1, RETURNED, 0),
            ("local a={} assert(debug.traceback(a)==a)", 1, RETURNED, 0),
            ('assert(debug.traceback("m",4)=="m\\nstack traceback:")', 1, RETURNED, 0),
            ('assert(debug.traceback("m",2)=="m\\nstack traceback:")', 1, RETURNED, 0),
            ('assert(debug.traceback(nil,2)=="stack traceback:")', 1, RETURNED, 0),
            (
                'local t=debug.traceback() assert(t:find("in main chunk") and not t:find("pcall"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local t=debug.traceback("hi",0) assert(t:find("hi\\nstack traceback:") and t:find("\'traceback\'"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local a,t=pcall(debug.traceback) assert(a and string.find(t,"pcall"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f()local t=debug.traceback("hello") return t end assert(f():find("in function") and f():find("in main chunk"))',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f() local t=debug.traceback("hello",2) return t end assert(not f():find("in function") and f():find("in main chunk"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f() local t=debug.traceback("hello",3) return t end assert(f()=="hello\\nstack traceback:")',
                1,
                RETURNED,
                0,
            ),
            ('assert(debug.traceback(17,5)=="17\\nstack traceback:")', 1, RETURNED, 0),
            ('assert(debug.traceback("a".."b",2)=="ab\\nstack traceback:")', 1, RETURNED, 0),
            (
                'local a,t=pcall(debug.traceback,"x",2) assert(a and not t:find("pcall") and t:find("main"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local f=debug.traceback local t=f("hi") assert(not t:find("traceback\'") and t:find("main"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f() return (debug.traceback()) end local function g() return (f()) end local s,n=g():gsub("in function","") assert(n==2)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local ok=pcall(function()debug.traceback() error("still active")end) assert(not ok)',
                1,
                RETURNED,
                0,
            ),
            (
                'local f=coroutine.wrap(function()local s=debug.traceback() return s end) assert(not f():find("main chunk"))',
                1,
                RETURNED,
                0,
            ),
            (
                'local t=debug.traceback(0,0) assert(t:find("0\\nstack traceback") and t:find("\'traceback\'"))',
                1,
                RETURNED,
                0,
            ),
            ('assert(debug.traceback(17,3)=="42\\nstack traceback:")', 0, FAILED, 0),
            ('assert(debug.traceback():find("pcall"))', 0, FAILED, 0),
            ('local ok,msg=pcall(debug.traceback) assert(not msg:find("pcall"))', 0, FAILED, 0),
        ],
        1,
    ):
        check(f"traceback-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local function f()local t=debug.getinfo(2) return t.what,t.func end local ok,k,fn=pcall(f) assert(ok and k=="C" and fn==pcall)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()local t=debug.getinfo(2) return t.what,t.func end local ok,k,fn=xpcall(f,print) assert(ok and k=="C" and fn==xpcall)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()local t=debug.getinfo(2,"S") return t.what,t.func end local ok,k,fn=pcall(f) assert(ok and k=="C" and fn==nil)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()local t=debug.getinfo(2,"f") return t.what,t.func end local ok,k,fn=pcall(f) assert(ok and k==nil and fn==pcall)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()local t=debug.getinfo(2) return t.what end local ok,k=pcall(f) assert(ok and k=="Lua")',
                0,
                FAILED,
                8192,
            ),
            (
                "local w local function f() local t <close> = setmetatable({},{__close=function()w=debug.getinfo(2).func end}) error(56) end local ok,n=pcall(f) assert(not ok and n==56 and w==pcall)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f() return debug.getinfo(2, "S").what end local ok,k=pcall(f) assert(ok and k=="C")',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function g()local t=debug.getinfo(2) return t.what end local ok,k=xpcall(g,print) assert(ok and k=="Lua")',
                0,
                FAILED,
                8192,
            ),
        ],
        1,
    ):
        check(f"native-caller-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            ("assert(math.pi - math.pi % 1 == 3)", 1, RETURNED, 8192),
            ("assert(math.pi - math.pi % 0.001 == 3.141)", 1, RETURNED, 8192),
            ("assert(math.pi % 1 == 0x1.21fb54442d18p-3)", 1, RETURNED, 8192),
            ("assert(math.pi % 2 == 0x1.243f6a8885a3p+0)", 1, RETURNED, 8192),
            ("assert(math.pi % -1 == -0x1.b7812aeef4bap-1)", 1, RETURNED, 8192),
            ("assert(-math.pi % 1 == 0x1.b7812aeef4bap-1)", 1, RETURNED, 8192),
            ("assert(-math.pi % -1 == -0x1.21fb54442d18p-3)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.5 == math.pi % 1)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.25 == math.pi % 1)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.001 > 0 and math.pi % 0.001 < 0.001)", 1, RETURNED, 8192),
            ("assert(math.pi - math.pi % 0.01 == 3.14)", 1, RETURNED, 8192),
            ("assert(math.pi - math.pi % 0.125 == 3.125)", 1, RETURNED, 8192),
            ("assert(math.pi - math.pi % 0.5 == 3)", 1, RETURNED, 8192),
            ("assert(math.pi - math.pi % 2 == 2)", 1, RETURNED, 8192),
            ("assert(0x1.04p-4 % 1 == 0x1.04p-4)", 1, RETURNED, 8192),
            ("assert(0x1.04p0 % 1 == 0x1p-6)", 1, RETURNED, 0),
            ("assert(0x1.04p0 - 0x1p-6 == 1)", 1, RETURNED, 0),
            ("assert(0x1.04p0 % 0.125 == 0x1p-6)", 1, RETURNED, 0),
            ("assert(0x1.04p0 % 0x1p-3 == 0x1p-6)", 1, RETURNED, 0),
            ("assert(0x1p-16 - 0x1.0001p0 == -1)", 1, RETURNED, 8192),
            ("assert(math.pi % 1 == 0)", 0, FAILED, 8192),
            ("assert(math.pi - math.pi % 0.001 == 3.142)", 0, FAILED, 8192),
            ("assert(math.pi % 0.5 == math.pi % 2)", 0, FAILED, 8192),
        ],
        1,
    ):
        check(f"binary-remainder-{i}", src, count, status=status, fuel=fuel)

    for i, (src, count, status, fuel) in enumerate(
        [
            ("assert(math.pi % 0.001 > 0)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.001 < 0.001)", 1, RETURNED, 8192),
            ("assert(0.001 > math.pi % 0.001)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.001 <= 0.001)", 1, RETURNED, 8192),
            ("assert(math.pi%0.001 < 0.002)", 1, RETURNED, 8192),
            ("assert(0.002 > math.pi%0.001)", 1, RETURNED, 8192),
            ("assert(0.125 < math.pi%1)", 1, RETURNED, 8192),
            ("assert(math.pi%1 > 0.125)", 1, RETURNED, 8192),
            ("assert(math.pi%1 < 0.150)", 1, RETURNED, 8192),
            ("assert(0.150 > math.pi%1)", 1, RETURNED, 8192),
            ("assert(0.140 < math.pi%1)", 1, RETURNED, 8192),
            ("assert(math.pi%1 > 0.140)", 1, RETURNED, 8192),
            ("assert(math.pi % 0.001 < 0x1.0624dd2f1a9fcp-10)", 1, RETURNED, 8192),
            ("assert(0x1.0624dd2f1a9fcp-10 > math.pi % 0.001)", 1, RETURNED, 8192),
            ("assert(math.pi%0.001 == 0x1.36b95344a0ce8p-11)", 0, FAILED, 8192),
        ],
        1,
    ):
        check(f"decimal-order-{i}", src, count, status=status, fuel=fuel)

    # Expected counts are fixed by the assertions in each Lua program.
    # A negative count here requires the first assertion to fail.
    # generic-factory
    for i, (src, expected, fuel) in enumerate(
        [
            ("local n=0 for x,y,z in ipairs{2,3} do y,z=7,2 n=n+y*z end assert(n==28)", 1, 0),
            (
                "local seen={} for x,y,z in ipairs{2,3} do z=x*5 seen[x]=function()return x,y,z end end local a,b,c=seen[1]() local d,e,f=seen[2]() assert(a==1 and b==2 and c==5) assert(d==2 and e==3 and f==10)",
                2,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end local n=0 for x,y,z,p,q,r,t,u,v,w,a,b,c,d,e in f do n=n+1 assert(x==1 and y==2 and z==nil and p==false and q==5 and t==nil and u==8 and v==9 and w==nil and a==11 and b==12 and c==13 and d==14 and e==nil) end assert(n==1)",
                2,
                8192,
            ),
            (
                "local function f(s,i) if not i then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end local n=0 for x in f do n=n+x end assert(n==1)",
                1,
                0,
            ),
            (
                "local function f(s,i) if not i then return nil,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end local n=0 for x,y,z in f do n=n+x end assert(n==0)",
                1,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end local n=0 for x,y,z in f do n=n+1 assert(x==1 and y==2 and z==nil) break end assert(n==1)",
                2,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end local function g() for a,b,c,d,e in f do return a+b+e,d end end local n,b=g() assert(n==8 and b==false)",
                1,
                8192,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return {},0 end for a,b,c in step,pack() do n=n+a+b+c end assert(n==19)",
                1,
                0,
            ),
            (
                "local function f(s,i) if i<2 then return i+1,42,false end end local n=0 for x,y,z in f,nil,0 do n=n+x end assert(n==3)",
                1,
                0,
            ),
            (
                "local n=0 for a,b,c in ipairs{1,2,3} do n=n+1 if a==2 then goto out end end ::out:: assert(n==2)",
                1,
                0,
            ),
            (
                "local n=0 for x,y,z in ipairs{2,3} do collectgarbage() n=n+x+y end assert(n==8)",
                1,
                0,
            ),
            (
                "local t={1,2,3} local k=0 for x,y,z in ipairs(t) do if x==1 then t[2]=false end if x==2 then assert(y==false) end k=k+1 end assert(k==3)",
                2,
                8192,
            ),
            (
                "local function make() local cnt=0 return function(s,i) if cnt<1 then cnt=cnt+1 return cnt,2,3 end end end local n=0 for a,b,c in make() do n=n+a+b+c end assert(n==6)",
                1,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end for a,b,c,d,e,f,g,h,i,j,k,l,m,n,o in f do assert(i==11) end",
                -1,
                8192,
            ),
            (
                "local function f(s,i) if i==nil then return 1,2,nil,false,5,6,nil,8,9,nil,11,12,13,14 end end for a,b,c,d,e,f,g,h,i,j,k,l,m,n,o in f do assert(o==14) end",
                -1,
                8192,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return {},0,nil,4,5,6,7,8,9,10,11,12,13,14 end for a,b,c in step,pack() do n=n+a+b+c end assert(n==19)",
                1,
                8192,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return step,{},0,nil,5,6,7,8,9,10,11,12,13,14 end for a,b,c in pack() do n=n+a+b+c end assert(n==19)",
                1,
                8192,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return 0,nil,3,4,5,6,7,8,9,10,11,12,13,14 end for a,b,c in step,{},pack() do n=n+a+b+c end assert(n==19)",
                1,
                8192,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return {},0,nil,4,5,6 end for a,b,c in step,pack() do n=n+a+b+c end assert(n==19)",
                1,
                0,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, s end end local function pack()return 3,0,nil,4,5,6 end for a,b in step,pack(),0 do n=n+a+b end assert(n==9)",
                1,
                0,
            ),
            (
                "local n=0 local function step(s,v) if v<2 then return v+1, 3, 5 end end local function pack()return {},0,setmetatable({},{__close=function()n=n+4 end}),4,5,6 end for a,b,c in step,pack() do n=n+a+b+c end assert(n==23)",
                1,
                0,
            ),
        ],
        1,
    ):
        check(
            f"generic-factory-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # exact-border
    for i, (src, expected, fuel) in enumerate(
        [
            ("local t={} for i=1,20 do t[i]=true assert(#t==i) end", 20, 8192),
            ("local t={} for i=1,20 do t[i]=false assert(rawlen(t)==i) end", 20, 8192),
            ('local t={} for i=1,20 do t[i]=i t["p"..i]=i assert(#t==i) end', 20, 8192),
            (
                'local t={} for i=1,20 do t[i.."+"]=true end for i=1,20 do t[i.."+"]=nil end for i=1,20 do t[i]=true assert(#t==i) end',
                20,
                8192,
            ),
            ("local t={} t.x=1 t[2]=true t[1]=false assert(#t==2)", 1, 0),
            ("local t={} t.x=1 t[3]=true t[1]=false t[2]=7 assert(#t==3)", 1, 0),
            ("local t={} t.x=1 t[2]=true t[2]=nil t[1]=false assert(#t==1)", 1, 0),
            ("local t={} t[1]=true t[2]=true t[3]=false t[3]=nil assert(#t==2)", 1, 0),
            ("local t={} t[1]=true t[2]=true t[3]=false t[2]=nil t[3]=nil assert(#t==1)", 1, 0),
            ("local t={} t[1]=true t[2]=true t[3]=false t[3]=nil t[3]=4 assert(#t==3)", 1, 0),
            ('local t={} t[1]="a" t[2]="b" assert(#t==2 and table.concat(t)=="ab")', 1, 0),
            ('local t={} t.x=4 t[1]=1 t[2]=2 assert(table.concat(t,",")=="1,2")', 1, 0),
            ('local t={} t.a=1 t[1]=true t[2]="s" assert(#t==2)', 1, 0),
            ("local t={} t[1]=nil assert(#t==0)", 1, 0),
            ("local t={} t[2.0]=9 t[1]=5 assert(#t==2 and t[2]==9)", 1, 0),
            ("local t={} t[1.0]=false t[2.0]=false assert(#t==2)", 1, 0),
            (
                "local t={} local p=setmetatable(t,{__len=function()return 22 end}) t.x=1 t[1]=2 assert(#p==22 and rawlen(p)==1)",
                1,
                0,
            ),
            ("local t={} t.foo=1 t[1]=1 t[2]=2 table.remove(t,1) assert(#t==1 and t[1]==2)", 1, 0),
            (
                "local t={} t.foo=1 t[1]=1 t[2]=2 table.insert(t,1,7) assert(#t==3 and t[1]==7 and t[3]==2)",
                1,
                0,
            ),
            ("local t={} t[2]=3 t[4]=7 t[3]=false t[1]=8 assert(#t==4)", 1, 0),
            ("local t={[2]=8} t[1]=7 assert(#t==2)", 1, 0),
            ("local t={} t[1],t[2]=1,2 assert(#t==2)", 1, 0),
            (
                "local t={} t[1]=false t[2]=false local c=0 for k,v in pairs(t) do c=c+1 end assert(c==2)",
                1,
                0,
            ),
            (
                "local t={} t[1]=false t[2]=false local c=0 for k,v in ipairs(t) do c=c+1 end assert(c==2)",
                1,
                0,
            ),
            (
                "local a={} local b={} a[1]=b b[1]=a b[2]=b collectgarbage() assert(#a==1 and #b==2 and b[1][1]==b)",
                1,
                0,
            ),
            ("local a={} a[1]=true a[2]=true a[2]=nil assert(#a==2)", -1, 0),
            ("local a={} a[2]=true a[1]=true assert(#a==1)", -1, 0),
            ("local a={} a[false]=1 a[-1]=1 a[0]=1 a[1]=false assert(#a==1)", 1, 0),
            ("local a={} a[{}]=1 a[1]=false a[2]=0 a[1]=nil a[2]=nil assert(#a==0)", 1, 0),
            ('local a={} a[1]=true a.n=1 a[2]=false assert(select("#",table.unpack(a))==2)', 1, 0),
            (
                'local a={} a.x=1 for i=1,30 do a[i]="x" end assert(table.concat(a)==string.rep("x",30))',
                1,
                8192,
            ),
            (
                "local a={} for i=1,8 do a[i]=9-i end table.sort(a) assert(#a==8 and a[1]==1 and a[8]==8)",
                1,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"exact-border-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # wide-factor
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(0x7a7040a5 % 2^32 == 0x7a7040a5)", 1, 8192),
            ("assert(0xf993a012 % 2^32 == 0xf993a012)", 1, 8192),
            ("assert((0xf993a012 % 2^32)*2^15 == (0xf993a012 << 15))", 1, 8192),
            ('assert(math.type(0x7a7040a5 % 2^32)=="float")', 1, 8192),
            ("assert(-0x80000001 % 2^32 == 2147483647)", 1, 8192),
            ("assert(0x80000001 % -(2^32) == -2147483647)", 1, 8192),
            ("assert(2147483653.0 % 2147483648 == 5.0)", 1, 8192),
            ("assert(2147483653.0 % 2147483648.0 == 5)", 1, 8192),
            ("assert(2147483653.0 % -2147483648.0 == -2147483643)", 1, 8192),
            ("local n=2147483653%0.0 assert(n~=n)", 1, 0),
            ("assert(0x0.000000001 * 2^36 == 1)", 1, 0),
            ("assert(-0x0.000000001 * 2^36 == -1)", 1, 0),
            ("assert(0x0.000000001 * 2^39 == 8)", 1, 0),
            ("assert(0x0.000000001 * 2^30 == 0x1p-6)", 1, 8192),
            ("assert(0x1.fffffffffffffp-1 * 2^53 == 9007199254740991)", 1, 8192),
            ("assert(2^36 * 0x0.000000001 == 1)", 1, 0),
            ("assert(0x0.000000001 * 2^35 == 1)", -1, 0),
            ("assert(0x7a7040a5 % 2^32 == 0x7a7040a6)", -1, 8192),
            (
                "math.randomseed(1007) local n=math.random() assert(n*2^53==0x7a7040a5a323c9d6>>11)",
                1,
                8192,
            ),
            (
                "math.randomseed(1007) local n=math.random() assert(n==0x0.7a7040a5a323c9d6)",
                1,
                8192,
            ),
            (
                "math.randomseed(1007) local n=math.random() assert(2^53*n==0x7a7040a5a323c9d6>>11)",
                1,
                8192,
            ),
            ("assert(1200000.0 % 600000 == 0)", 1, 8192),
            ("assert(1200001.0 % 600000 == 1)", 1, 8192),
            ("assert(1200001 % 600000.0 == 1)", 1, 8192),
            ("assert(1200001.0 % 600000.0 == 1)", 1, 8192),
        ],
        1,
    ):
        check(
            f"wide-factor-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # forward-chars
    for i, (src, expected, fuel) in enumerate(
        [
            (
                'local function r(i,j) if i<=j then return i,r(i+1,j) end end assert(string.char(r(64,85))=="@ABCDEFGHIJKLMNOPQRSTU")',
                1,
                8192,
            ),
            (
                "local function r(i,j) if i<=j then return i,r(i+1,j) end end assert(utf8.char(r(122,145))==utf8.char(122)..utf8.char(r(123,145)))",
                1,
                16384,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(25),89)==2)',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(string.char(f(22),65)==string.char(22).."A")',
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local a=string.char(f(128)) assert(#a==128 and a:byte(1)==128 and a:byte(128)==1)",
                1,
                131072,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(128))==128)',
                1,
                32768,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end return nil, false, 50 end assert(select("#",f(22))==25)',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(32))==33)',
                -1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end assert(string.char(f(19)):byte(12)==9)",
                -1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end return 88,89 end assert(string.char(f(21)):sub(-2)=="XY")',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end local function g()return "a",false,f(20)end local a=table.pack(g()) assert(a.n==22 and a[1]=="a" and a[2]==false and a[3]==20 and a[22]==1)',
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local function p()return string.char(f(19)) end local ok,s=pcall(p) assert(ok and #s==19)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end return nil end local function p()return string.char(f(19)) end assert(not pcall(p))",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return 300,f(n-1) end end local function p()return string.char(f(19)) end assert(not pcall(p))",
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return 0,f(n-1) end end assert(string.char(f(25))==string.rep("\\0",25))',
                1,
                8192,
            ),
            (
                "local function r(i,j) if i<=j then return i,r(i+1,j) end end assert(utf8.char(r(95,124)):byte(16)==110)",
                1,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"forward-chars-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # dyadic-boundary
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(2^53/2==2^52)", 1, 8192),
            ("assert(2^52/4==2^50)", 1, 8192),
            ("assert(-2^50/8==-2^47)", 1, 8192),
            ("assert(10000000/8==1250000.0)", 1, 8192),
            ("assert(10000001/2==0x4c4b40.8)", 1, 8192),
            ("assert((2^53/2-0.5)<4503599627370496)", 1, 8192),
            ("assert(not(2^52-0.5>=4503599627370496))", 1, 8192),
            ("assert(-(2^52-0.5)>-4503599627370496)", 1, 8192),
            ("assert(2^52-0.5==0x1FFFFFFFFFFFFFp-1)", 1, 8192),
            ("assert(2^52-0.5>4503599627370495)", 1, 8192),
            ("assert(2^52-0.5<4503599627370496)", 1, 8192),
            ("assert(2^52-0.5<=4503599627370496)", 1, 8192),
            ("assert(4503599627370496>2^52-0.5)", 1, 8192),
            ("assert(4503599627370496>=2^52-0.5)", 1, 8192),
            ("assert(-4503599627370496<-(2^52-0.5))", 1, 8192),
            ("assert(-4503599627370495>-(2^52-0.5))", 1, 8192),
            ("assert(4503599627370495<2^52-0.5)", 1, 8192),
            ("assert(2^52-0.5>=4503599627370496)", -1, 8192),
            ("assert(2^52-0.5<4503599627370495)", -1, 8192),
            ("assert(2^52-0.5==2^52)", -1, 8192),
            ("assert(2^52-0.5==4503599627370495)", -1, 8192),
            ("assert(100000.0-0.5==0x30D3Fp-1)", 1, 8192),
            ("assert(100000.0-0.5>99999 and 100000.0-0.5<100000)", 1, 8192),
            ("assert(2^53-0.5==2^53)", 1, 8192),
            ("assert(2^50-0.5<2^50)", 1, 8192),
            ('assert(math.type(2^53/2)=="float")', 1, 0),
            ("assert(10000000/8==1250001)", -1, 8192),
        ],
        1,
    ):
        check(
            f"dyadic-boundary-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # ratio-and-unary
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(1/3==1/3)", 1, 0),
            ("assert(1/2==1/3)", -1, 0),
            ("assert(1/2~=1/3)", 1, 0),
            ("assert(1/3~=1/2)", 1, 0),
            ("assert(1/2==1/2)", 1, 0),
            ("assert(1/3==1/4)", -1, 0),
            ("assert(0.125==1/8 and 1/8==0.125)", 1, 0),
            ("assert(-0.2==-1/5 and -1/5==-0.2)", 1, 0),
            ("assert(1/3==0.333)", -1, 0),
            (
                'local n=0 local function f() n=n+1 return nil,"xx" end local x=math.sin(0,f()) assert(x==0 and n==1)',
                1,
                0,
            ),
            ("local x=math.abs(-7,1,2) assert(x==7)", 1, 0),
            ("assert(math.abs(4,8)==8)", -1, 0),
            ('assert(math.type(2.0,2)=="float")', 1, 0),
            ("assert(math.floor(3.125,true)==3)", 1, 0),
            (
                'local x=0 local function f(k) if k>0 then return k,f(k-1) end end assert(select("#",f(37))==37)',
                1,
                8192,
            ),
            ("local s=0 for i=1,5 do if i%2==1 then s=s+i else s=s-i end end assert(s==3)", 1, 0),
            (
                "local a=0 do goto again a=1 ::again:: a=a+5 end do goto again a=1 ::again:: a=a+7 end assert(a==12)",
                1,
                0,
            ),
        ],
        1,
    ):
        check(
            f"ratio-and-unary-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # Expanded arguments, thread boundaries and open snapshots. Keep the
    # original arity across nil holes and tail calls.
    for i, (src, count, status, fuel) in enumerate(
        [
            (
                'local function f(...) return select("#", ...) end assert(f(1,2,3,4,5,6,7,8,9)==9)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f(...) return select("#", ...) end assert(f(1,2,3,4,5,6,7,8,9,nil,nil,nil)==12)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(a,b,c,d,e,g,h,i,j,k,l,m) return a+j+k+l+m end assert(f(1,2,3,4,5,6,7,8,9,10,11,12)==43)",
                1,
                RETURNED,
                0,
            ),
            (
                "local a=table.pack(1,nil,3,nil,nil,nil,7,8,9,10,nil,nil) assert(a.n==12 and a[1]==1 and a[2]==nil and a[7]==7 and a[9]==9 and a[10]==10 and a[12]==nil)",
                1,
                RETURNED,
                0,
            ),
            (
                'local t={1,2,3,4,5,6,7,8,9,10} assert(select("#", table.unpack(t))==10)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(...)return ... end local a=table.pack(f(1,2,3,4,5,6,7,8,9,10,11,nil)) assert(a.n==12 and a[10]==10 and a[12]==nil)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local t={1,2,3,4,5,6,7,8,9,10} local ok,n=pcall(select,"#",table.unpack(t)) assert(ok and n==10)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f(...)return select("#",...) end local a,b=pcall(f,nil,2,3,4,5,6,7,8,9,10,11) assert(a and b==11)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local a,b=xpcall(function(...)error(select("#",...))end,function(n)return n+5 end,1,2,3,4,5,6,7,8,9,10) assert(not a and b==15)',
                1,
                RETURNED,
                8192,
            ),
            (
                'local a,b=pcall(assert,false,"bad",3,4,5,6,7,8,9,10) assert(not a and b=="bad")',
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return 9,10,11,12 end local t=table.pack(1,2,3,4,5,6,7,8,f()) assert(t.n==12 and t[9]==9 and t[12]==12)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f(x)return x end assert(f(1,2,3,4,5,6,7,8,9,10)==1 and f(11)==11)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f(a,b,c) return a,b,c end local a,b,c=f(5,6,7,8,9,0,1,2,3,4,5,nil) assert(a==5 and b==6 and c==7)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f() return 9,10 end assert(select(9,1,2,3,4,5,6,7,8,f())==9)",
                1,
                RETURNED,
                0,
            ),
            (
                'local function f()return 9,10 end assert(select("#",1,2,3,4,5,6,7,8,f())==10)',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f()return 9,10 end assert(select("#",1,2,3,4,5,6,7,8,f(),nil)==10)',
                1,
                RETURNED,
                0,
            ),
            (
                "local n=0 local function f(i)n=n+1 return i end local function g()end g(f(1),f(2),f(3),f(4),f(5),f(6),f(7),f(8),f(9),f(10),f(11)) assert(n==11)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local ok,e=pcall(function() return assert(true,2,3,4,5,6,7,8,9,error("no")) end) assert(not ok and e=="no")',
                1,
                RETURNED,
                0,
            ),
            (
                'local function f(...)return select("#",...)end assert(f(1,2,3,4,5,6,7,8,9,10)==8)',
                0,
                FAILED,
                8192,
            ),
            ('assert(select("#",1,2,3,4,5,6,7,8,9,10,11)==10)', 0, FAILED, 0),
            ("local t=table.pack(1,2,3,4,5,6,7,8,9,nil) assert(t.n==9)", 0, FAILED, 0),
        ],
        1,
    ):
        check(f"vector-{i}", src, count, status=status, fuel=fuel)
    for i, (src, count, status, fuel) in enumerate(
        [
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10 end local t={coroutine.wrap(f)()} assert(t[1]==1 and t[10]==10 and #t==10)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f() return 1,2,3,4,5,6,7,8,9,10,11 end local t=table.pack(coroutine.resume(coroutine.create(f))) assert(t.n==12 and t[1]==true and t[12]==11)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local f=coroutine.wrap(function(...)return ... end) local a=table.pack(f(1,2,3,4,5,6,7,8,9,nil,nil)) assert(a.n==11 and a[1]==1 and a[9]==9 and a[11]==nil)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local f=coroutine.wrap(function()local a,b=coroutine.yield(1,nil,3,4,5,6,7,nil,9,nil) return a,b end) local t=table.pack(f()) local a,b=f(91,92) assert(t.n==10 and t[9]==9 and a==91 and b==92)",
                1,
                RETURNED,
                0,
            ),
            (
                "local f=coroutine.wrap(function(...)local a=table.pack(...)return a[1],a[11] end) local a,b=f(1,2,3,4,5,6,7,8,9,10,11) assert(a==1 and b==11)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local x=coroutine.create(function()return coroutine.yield()end) local ok=coroutine.resume(x) local t=table.pack(coroutine.resume(x,1,2,3,4,5,6,7,8,9,nil)) assert(ok and t.n==11 and t[10]==9)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10 end local t={coroutine.wrap(f)()} assert(t[10]==9)",
                0,
                FAILED,
                8192,
            ),
            (
                "local function f() return 1,2,3,4,5,6,7,8,9,10,11 end local t=table.pack(coroutine.resume(coroutine.create(f))) assert(t.n==11)",
                0,
                FAILED,
                8192,
            ),
            (
                'local co=coroutine.create(function(a,b,...)return a,b,select("#",...) end) local ok,a,b,n=coroutine.resume(co,1,2,3,4,5,6,7,8,9,10,11) assert(ok and a==1 and b==2 and n==9)',
                1,
                RETURNED,
                0,
            ),
            (
                'local t={pcall(pcall,pcall,pcall,pcall,pcall,pcall,pcall,error,"hi")} assert(t[1] and t[8]==false and t[9]=="hi")',
                1,
                RETURNED,
                0,
            ),
            (
                'local co=coroutine.wrap(function()local t={pcall(pcall,pcall,pcall,pcall,pcall,pcall,pcall,error,"msg")} return pcall(assert,table.unpack(t)) end) local t={co()} assert(t[10]=="wrong")',
                1,
                FAILED,
                8192,
            ),
        ],
        1,
    ):
        check(f"co-vector-{i}", src, count, status=status, fuel=fuel)
    for i, (src, count, status, fuel) in enumerate(
        [
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10 end local function g()return f() end local t=table.pack(g()) assert(t.n==10 and t[10]==10)",
                1,
                RETURNED,
                0,
            ),
            (
                "local f=setmetatable({},{__call=function()return 1,2,3,4,5,6,7,8,9,10 end}) local t=table.pack(f()) assert(t.n==10 and t[10]==10)",
                1,
                RETURNED,
                0,
            ),
            (
                'local function f()return 1,nil,3,4,5,6,7,8,9,10,nil end local function g()return f() end assert(select("#",g())==11)',
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return 1,nil,3,4,5,6,7,8,9,10,nil end local function g()return f() end local t={pcall(g)} assert(t[1] and t[11]==10 and t[3]==nil)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local f=coroutine.wrap(function()return 1,2,3,4,5,6,7,8,9,nil,nil,nil,13,nil end) local a=table.pack(f()) assert(a.n==14 and a[1]==1 and a[13]==13 and a[14]==nil and not pcall(f))",
                1,
                RETURNED,
                0,
            ),
            (
                'local c=coroutine.create(function()return 1,2,3,4,5,6,7,8,9,nil,nil,nil,13,nil end) local t=table.pack(coroutine.resume(c)) assert(coroutine.status(c)=="dead" and t.n==15 and t[1] and t[14]==13 and t[15]==nil)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local c=coroutine.create(function()return 1,2,3,4,5,6,7,8,9,nil,nil,nil,13,nil end) local t=table.pack(coroutine.resume(c)) assert(t[14]==12)",
                0,
                FAILED,
                8192,
            ),
            (
                "local f=setmetatable({},{__call=function()return 1,2,3,4,5,6,7,8,9,10 end}) local t=table.pack(f()) assert(t.n==1)",
                0,
                FAILED,
                0,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10 end local g=coroutine.wrap(function()return f()end) local t=table.pack(g()) assert(t.n==10 and t[10]==10)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return 1,2,3,4,5,6,7,8,9,10 end local a=table.pack(f()) assert(a.n==10 and a[10]==10)",
                1,
                RETURNED,
                0,
            ),
            (
                "local function f()return table.unpack({1,2,3,4,5,6,7,8,9,10,11,12,13,14}) end local function g()return f() end local t=table.pack(g()) assert(t.n==14 and t[14]==14)",
                1,
                RETURNED,
                8192,
            ),
            (
                "local function f(...)return ... end local function g()return f(table.unpack({1,2,3,4,5,6,7,8,9,10,11,12,13,14})) end local t=table.pack(g()) assert(t.n==14 and t[14]==14)",
                1,
                RETURNED,
                8192,
            ),
            (
                'local function f()return table.unpack({1,2,3,4,5,6,7,8,9,10,11,12,13,14}) end local c=coroutine.create(f) local t=table.pack(coroutine.resume(c)) assert(coroutine.status(c)=="dead" and t.n==15 and t[1] and t[15]==14)',
                1,
                RETURNED,
                8192,
            ),
            (
                "local f=setmetatable({},{__call=function()return table.unpack({1,2,3,4,5,6,7,8,9,10,11,12,13,14}) end}) local t=table.pack(f()) assert(t.n==14 and t[14]==14)",
                1,
                RETURNED,
                8192,
            ),
        ],
        1,
    ):
        check(f"open-vector-{i}", src, count, status=status, fuel=fuel)
    # rational-order
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(-1/3<0 and -1/3~=-0.333)", 1, 0),
            (
                'local function f() error("stop") end assert(not pcall(function() math.sin(0,f()) end))',
                1,
                0,
            ),
            ("assert(1/3>0 and 1/3<1 and 0<1/3 and 1>1/3)", 1, 0),
            ("assert(1/3<2/3 and 1/3<=1/3 and 1/3>=1/3)", 1, 0),
            ("assert(1/3<0.5 and 1/3>0.25 and 0.25<1/3 and 0.5>=1/3)", 1, 0),
            ("assert(1/3>=0.5)", -1, 0),
            ("assert(1/3>2/3)", -1, 0),
            ("assert(1/3>1/3)", -1, 0),
            ("assert(-1/3<0 and -0.5 < -1/3 and -1/3>=-1/3)", 1, 0),
            ("assert(-1/3<-1/2)", -1, 0),
            ("assert(-0.75<-2/3 and 0.125>1/9)", 1, 0),
            ("assert(0.375<=3/8 and 0.375>=3/8)", 1, 0),
            ("assert(1/3<1.0 and 1.0>1/3)", 1, 0),
            (
                "local function g() error(17) end local ok,msg=pcall(function() math.abs(g()) end) assert(not ok and msg==17)",
                1,
                0,
            ),
            (
                'local run=false local function g()error("stop")end local function f()run=true end local ok,msg=pcall(function() f(g()) end) assert(not ok and msg=="stop" and not run)',
                1,
                0,
            ),
            (
                'local function g() error(17) end local ok,msg=pcall(function() print("before",g()) end) assert(ok)',
                -1,
                0,
            ),
        ],
        1,
    ):
        check(
            f"rational-order-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # callsite
    for i, (src, expected, fuel) in enumerate(
        [
            ('assert(debug.getinfo(1,"t").extraargs==0)', 1, 8192),
            (
                'local function f()local t=debug.getinfo(1,"t") return t.extraargs==0 and not t.istailcall end assert(f())',
                1,
                8192,
            ),
            (
                'local function f(...)return debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=f}) assert(t("a","b")==1)',
                1,
                8192,
            ),
            (
                'local function f(...)local t=debug.getinfo(1,"t") return t.extraargs end local t=setmetatable({},{__call=f}) local q=setmetatable({},{__call=t}) assert(q(1)==2)',
                1,
                8192,
            ),
            (
                'local function f() return debug.getinfo(1,"t").istailcall end local function g() return f() end assert(g())',
                1,
                8192,
            ),
            (
                'local function f() return debug.getinfo(1,"t").istailcall end local function g() return (f()) end assert(not g())',
                1,
                8192,
            ),
            (
                'local function f() return debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=f}) local function g() return t() end assert(g()==1)',
                1,
                8192,
            ),
            (
                'local function f() return debug.getinfo(1,"t").istailcall end local t=setmetatable({},{__call=f}) local function g() return t() end assert(g())',
                1,
                8192,
            ),
            (
                'local function f()local v=debug.getinfo(1,"t") return v.extraargs end local function g()local x=f() return x+debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=g}) assert(t()==1)',
                1,
                8192,
            ),
            (
                "local function f() return 1,2,3 end local t=setmetatable({},{__call=f}) local a,b,c=t() assert(a==1 and b==2 and c==3)",
                1,
                0,
            ),
            (
                'local function f() end local t=setmetatable({},{__call=f}) assert(select("#",t())==0)',
                1,
                0,
            ),
            (
                "local function f() error(44) end local t=setmetatable({},{__call=f}) local ok,n=pcall(t) assert(not ok and n==44)",
                1,
                0,
            ),
            (
                'local function f()return debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=f}) assert(t()==0)',
                -1,
                8192,
            ),
            ('local function f()return debug.getinfo(1,"t").istailcall end assert(f())', -1, 8192),
            (
                "local function f() return debug.getinfo(1,'t').istailcall and 1 or 0 end local function g() return f()+2 end assert(g()==2)",
                1,
                8192,
            ),
            (
                'local function f() local a=debug.getinfo(1,"t").extraargs coroutine.yield(a) return debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=f}) local co=coroutine.wrap(function()local a=t() return a end) assert(co()==1 and co()==1)',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").extraargs end local t=setmetatable({},{__call=f}) assert(t()==1 and f()==0 and debug.getinfo(1,"t").extraargs==0)',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g() return f(); end assert(g())',
                1,
                8192,
            ),
            (
                'local function f(...) local t=debug.getinfo(1,"t") return t.extraargs==select("#",...) end for i=0,5 do assert(f()) f=setmetatable({},{__call=f}) end',
                6,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"callsite-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # generations
    for i, (src, expected, fuel) in enumerate(
        [
            (
                'local old=collectgarbage("generational") assert(old=="incremental" or old=="generational")',
                1,
                8192,
            ),
            (
                'local a=collectgarbage("incremental") local b=collectgarbage("generational") local c=collectgarbage("generational") assert(b=="incremental" and c=="generational")',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("genera".."tional") assert(f("incremental")=="generational")',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("incremental") assert(f("incre".."mental")=="incremental")',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("stop") f("generational") assert(not f("isrunning"))',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("stop") f("generational") f("step") assert(not f("isrunning"))',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") f("incremental") assert(f("isrunning"))',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("incremental") assert(f("generational")=="generational")',
                -1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") assert(f("incremental")=="incremental")',
                -1,
                8192,
            ),
            (
                'local f=collectgarbage local t={a=1} f("generational") t.b={x=12} f("step") assert(t.a==1 and t.b.x==12)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage local t={7} f("generational") t[1]=t f("step") f("step") assert(t[1]==t)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") local t={1} f("step") t[1]=2 f("collect") assert(t[1]==2)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage local t={1} f("generational") t[1]=nil f("step") local a={45} f("incremental") f() assert(t[1]==nil and a[1]==45)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage local function g()local x=0 return function() x=x+1 return x end end local c=g() f("generational") local a=c() f("step") assert(a==1 and c()==2)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") local t={} for i=1,20 do t[i]={q=i} end f() t[17].q=88 f("step") assert(t[17].q==88 and t[3].q==3)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") assert(not pcall(f,"bad") and f("generational")=="generational")',
                1,
                8192,
            ),
            (
                'local f=collectgarbage f("generational") local t={x=5} f("collect") f("step") assert(t.x==6)',
                -1,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"generations-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # scaled-decimal
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(tonumber('+1.23E18') == 1.23*10.0^18)", 1, 32768),
            ("assert(1.23*10.0^18==1230000000000000000)", 1, 16384),
            ("assert(1230000000000000000==10.0^18*1.23)", 1, 32768),
            ("assert(1.23*10000==12300)", 1, 8192),
            ("assert(1.25*2000==2500)", 1, 8192),
            ("assert(1.23*10.0^5==123000)", 1, 8192),
            ("assert(tonumber('+1.23E18')==1230000000000000000)", 1, 8192),
            ("assert(0.125*8000==1000)", 1, 8192),
            ("assert(0.125*8001==1000.125)", 1, 8192),
            ("assert(-2.5*10000==-25000)", 1, 8192),
            ("assert(0.125*-8001==-1000.125)", 1, 8192),
            ("assert(1.25*2000==2000)", -1, 8192),
            ("assert(1.23*10.0^18==1000000000000000000)", -1, 16384),
            ("assert(10.0^18==1000000000000000000)", 1, 16384),
            ("assert(1.25*1000000000000.0==1250000000000)", 1, 8192),
            ("assert(1.234*10000000==12340000)", 1, 8192),
            ("assert(-2.75*-40000==110000)", 1, 8192),
            ("assert(1.25*4000.0==5000)", 1, 8192),
            ("assert(4000.0*1.25==5000)", 1, 8192),
            ("assert(0.5*4001==2000.5)", 1, 8192),
            ("assert(0.5*4001==2000)", -1, 8192),
            ("assert(-0.5*4001==-2000.5)", 1, 8192),
            ("assert(4001*0.5==2000.5)", 1, 8192),
            ("assert(-0.5*-4001==2000.5)", 1, 8192),
            ("assert(123.25*2001==246623.25)", 1, 8192),
            ("assert(10001*0.125==1250.125)", 1, 8192),
            ("assert(1.23*10000~=12301)", 1, 8192),
            ("assert(1.25*10.0^18 > 1200000000000000000)", 1, 16384),
            ('assert(math.type(2.5*8000)=="float")', 1, 8192),
            ("assert(3.125*1001.0==3128.125)", 1, 8192),
            ("assert(2048*0.125==256)", 1, 8192),
        ],
        1,
    ):
        check(
            f"scaled-decimal-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # closing-frame
    for i, (src, expected, fuel) in enumerate(
        [
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()local x <close> = setmetatable({},{__close=function() end}) return f() end assert(not g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()local x <close> = setmetatable({},{__close=function() end}) do return f() end end assert(not g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()local x <close> = nil return f() end assert(not g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()return f() end local x <close> = setmetatable({},{__close=function() end}) assert(g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()return f() end local x <close> = nil assert(g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()do local x <close> = nil end return f() end assert(g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()if true then return f() end end assert(g())',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()return 1,f() end local _,b=g() assert(not b)',
                1,
                8192,
            ),
            (
                'local function f()return debug.getinfo(1,"t").istailcall end local function g()return f(),2 end local a=g() assert(not a)',
                1,
                8192,
            ),
            (
                'local a=0 local function f()return debug.getinfo(1,"t").istailcall end local function g()local x <close> = setmetatable({},{__close=function() a=1 end}) return f() end assert(not g() and a==1)',
                1,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"closing-frame-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # heap-and-dyadics
    for i, (src, expected, fuel) in enumerate(
        [
            ('assert(type(collectgarbage("count"))=="number")', 1, 0),
            (
                'local f=collectgarbage local a=f("count") local t={} local b=f("count") assert(b>a)',
                1,
                0,
            ),
            ('local f=collectgarbage local a=f("count") assert(a>=0)', 1, 0),
            ('local f=collectgarbage local a=f("count") assert(math.type(a)=="float")', 1, 0),
            (
                'local f=collectgarbage local a=f("count") local t={a=1,b=2,c=3} f() local b=f("count") assert(a<=b and t.c==3)',
                1,
                0,
            ),
            (
                'local f=collectgarbage local a=f("count") local t={} for i=1,20 do t[i]={11} end local b=f("count") t=nil f() local c=f("count") assert(a<b and b>c)',
                1,
                8192,
            ),
            ('local f=collectgarbage local a=f("count") assert(a*1024>=0)', 1, 0),
            (
                'local f=collectgarbage local a=f("count") local b=f("count") assert(b*1024>a*1024)',
                1,
                8192,
            ),
            (
                'local f=collectgarbage local a=f("count") local t={7} t=nil f() local b=f("count") local c={x=9} f() local d=f("count") assert(c.x==9 and d>b)',
                1,
                0,
            ),
            (
                'local f=collectgarbage local a=f("count") local t={} local b=f("count") assert(a>b)',
                -1,
                0,
            ),
            (
                'local f=collectgarbage f("stop") local a=f("count") assert(not f("isrunning") and math.type(a)=="float")',
                1,
                0,
            ),
            ('assert(collectgarbage("count")<0)', -1, 0),
            (
                'local f=collectgarbage local a=f("count") f("generational") local b=f("count") f("step") local c=f("count") f("incremental") local d=f("count") assert(a>0 and b>0 and c>0 and d>0)',
                1,
                8192,
            ),
            ("assert(0x1p-1>0x1p-2 and 0x1p-1>=0x1p-2)", 1, 0),
            ("assert(0x3p-8<0x5p-8 and 0x3p-8<=0x5p-8)", 1, 8192),
            ("assert(0x5p-8>0x1p-6 and 0x5p-8<0x1p-5)", 1, 0),
            ("assert(0x3p-12<=0x3p-12 and 0x3p-12>=0x3p-12)", 1, 0),
            ("assert(-0x1p-1 < -0x1p-2 and -0x1p-1 <= -0x1p-2)", 1, 0),
            ("assert(-0x5p-8 < -0x1p-6 and -0x5p-8 > -0x1p-5)", 1, 0),
            ("assert(-0x1p-500<0x1p-700)", 1, 0),
            ("assert(0x1p-700 < 0x1p-500)", 1, 0),
            ("assert(0x1p-700 < 0x1p-700)", -1, 0),
            ("assert(0x3p-3 >= 0x1p-1)", -1, 0),
            ("assert(-0x1p-9 > 0x1p-4)", -1, 0),
        ],
        1,
    ):
        check(
            f"heap-and-dyadics-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    check(
        "heap-minor",
        'local f=collectgarbage local t={7} f("generational") t=nil f("step") assert(f("isrunning"))',
        1,
        fuel=8192,
        glyph_counts={"oldAddress": 4, "heap.num7": 1},
    )
    check(
        "heap-major",
        'local f=collectgarbage local t={7} f("generational") t=nil f("collect") assert(f("isrunning"))',
        1,
        fuel=8192,
        glyph_counts={"oldAddress": 2, "heap.num7": 0},
    )
    check(
        "heap-incremental",
        'local f=collectgarbage local t={7} f("generational") t=nil f("incremental") f() assert(f("isrunning"))',
        1,
        fuel=8192,
        glyph_counts={"oldAddress": 0, "heap.num7": 0},
    )
    # repeated-return
    for i, (src, expected, fuel) in enumerate(
        [
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(12)==78)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(16)==136)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(32)==528)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(64)==2080)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return f(n-1) end return n end assert(f(128)==0)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return f(n-1) end return n end assert(f(26)==0 and f(31)==0)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(24)==301)",
                -1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return f(n-1) end return n end assert(f(35)==1)",
                -1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return f(n-1) else error("bad") end end local a,b=pcall(f,25) assert(not a and b=="bad")',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(16))==16)',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(32))==32)',
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end assert(string.char(f(18)):byte(13)==6)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n+f(n-1) end return 0 end assert(f(128)==8256)",
                1,
                16384,
            ),
            (
                "local function f(n)if n>0 then local x=f(n-1) return n+x end return 0 end assert(f(64)==2080)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then local x=f(n-1) return n+x end return 0 end assert(f(96)==4656)",
                1,
                16384,
            ),
            (
                "local function f(n)local b=n+7 if n>0 then return f(n-1)+b end return 0 end assert(f(99)==5643)",
                1,
                16384,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(64))==64)',
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(128))==128)',
                1,
                32768,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local a=table.pack(f(28)) assert(a.n==28 and a[1]==28 and a[15]==14 and a[28]==1)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local a=string.char(f(32)) assert(#a==32 and a:byte(1)==32 and a:byte(32)==1)",
                1,
                16384,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end return nil, false, 50 end local t=table.pack(f(22)) assert(t.n==25 and t[1]==22 and t[22]==1 and t[23]==nil and not t[24] and t[25]==50)",
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end assert(select("#",f(32))==33)',
                -1,
                8192,
            ),
            (
                "local function f(n)if n>0 then local x=f(n-1) return n+x end return 0 end assert(f(31)==493)",
                -1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local a = f(22)+1 assert(a==23)",
                1,
                8192,
            ),
            (
                "local function f(n)if n>0 then return n,f(n-1) end end local a,b = f(22) assert(a==22 and b==21)",
                1,
                8192,
            ),
            (
                'local function f(n)if n>0 then return n,f(n-1) end end local function g()return "a",false,f(20)end local a=table.pack(g()) assert(a.n==22 and a[1]=="a" and a[2]==false and a[3]==20 and a[22]==1)',
                1,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"repeated-return-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # chained-call
    for i, (src, expected, fuel) in enumerate(
        [
            ('local t=setmetatable({},{__call=type}) assert(t()=="table")', 1, 0),
            ('local t=setmetatable({},{__call=rawget}) t.x=38 assert(t("x")==38)', 1, 0),
            ('local t=setmetatable({},{__call=rawset}) assert(t("x",77)==t and t.x==77)', 1, 0),
            (
                'local t=setmetatable({},{__call=table.pack}) local a=t(nil,false,"x") assert(a.n==4 and a[1]==t and a[2]==nil and a[3]==false and a[4]=="x")',
                1,
                0,
            ),
            (
                'local f=function(...)return select("#",...) end for i=1,15 do f=setmetatable({},{__call=f}) end assert(f(1,2,3)==18)',
                1,
                8192,
            ),
            (
                "local f=table.pack for i=1,14 do f=setmetatable({i},{__call=f}) end local t=f(32,nil,65) assert(t.n==17 and t[1][1]==1 and t[14][1]==14 and t[15]==32 and t[16]==nil and t[17]==65)",
                1,
                8192,
            ),
            (
                "local t=setmetatable({},{__call=function(s,a,b) return s,a,b end}) local s,a,b=t(5,6) assert(s==t and a==5 and b==6)",
                1,
                0,
            ),
            ('local t={} local ok,v=pcall(t) assert(not ok and v:find("table"))', 1, 0),
            (
                'local f=table.pack for i=1,16 do f=setmetatable({},{__call=f}) end local ok,v=pcall(f) assert(not ok and v:find("too long"))',
                1,
                8192,
            ),
            (
                'local t={} setmetatable(t,{__call=t}) local ok,v=pcall(t,1,2) assert(not ok and v:find("too long"))',
                1,
                0,
            ),
            (
                'local t={} setmetatable(t,{__call=t}) local ok=pcall(t,"old") local function g(...)return select("#",...) end assert(not ok and g()==0)',
                1,
                0,
            ),
            (
                "local t={} local ok=pcall(t,5) local function g(a,b) return a,b end local a,b=g(10,11) assert(not ok and a==10 and b==11)",
                1,
                0,
            ),
            ("local t={} setmetatable(t,{__call=t}) assert(pcall(t))", -1, 0),
            (
                "local f=table.pack for i=1,15 do f=setmetatable({},{__call=f}) end local t=f() assert(t.n==14)",
                -1,
                8192,
            ),
            (
                "local f=function(...)return {...} end for i=1,15 do f=setmetatable({i},{__call=f}) end local t=f(19,20) assert(t[15][1]==15 and t[16]==19 and t[17]==20)",
                1,
                8192,
            ),
            ('local t=setmetatable({5,8,2},{__call=table.concat}) assert(t(".")=="5.8.2")', 1, 0),
            (
                'local t=setmetatable({},{__call=function(s,...)return select("#",...) end}) assert(t(1,2,3)==3)',
                1,
                0,
            ),
        ],
        1,
    ):
        check(
            f"chained-call-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # shift-boundary
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(0x8000000000000000p0==2^63)", 1, 0),
            ("assert(0xFFFFFFFFFFFFFFFFp0==2^64)", 1, 0),
            ("assert(0x7FFFFFFFFFFFFFFFp0==2^63)", 1, 8192),
            ("assert(0x8000000000000001p0==2^63)", 1, 0),
            ("assert(0xFFFFFFFFFFFFFC00p0==2^64)", 1, 0),
            ("assert(0x8000000000000400p0==2^63)", 1, 0),
            ("assert(0x8000000000000401p0~=2^63)", 1, 0),
            ("assert(0xFFFFFFFFFFFFFBFFp0~=2^64)", 1, 0),
            ("assert(-0x8000000000000000p0==math.mininteger)", 1, 8192),
            ("assert(-0xFFFFFFFFFFFFFFFFp0==-(2^64))", 1, 0),
            ("assert(0x.ffffffffffffffffp63==2^63)", 1, 0),
            ("assert(0x.ffffffffffffffffp1024==math.huge)", 1, 8192),
            ("assert(0x.8000000000000000p1024==2^1023)", 1, 0),
            ("assert(0x.ffffffffffffffffp1023==2^1023)", 1, 0),
            ("assert(0x.8000000000000000p1025==math.huge)", 1, 0),
            ("assert(0x8000000000000000p0==math.mininteger)", -1, 8192),
            ("assert(0xffffffffffffffffp0==0)", -1, 0),
            ("assert(0x8000000000000401p0==2^63)", -1, 0),
            ("assert(0x.8000000000000000p63==2^62)", 1, 8192),
            ("assert(0x.8p64==2^63)", 1, 0),
            ("assert(0x1.0p63==2^63)", 1, 0),
            ("assert(0x1.0000000000000p63==2^63)", 1, 0),
            ("assert(0x1.fffffffffffffp63==0xfffffffffffffbffp0)", 1, 8192),
            ("assert(0x1.0000000000001p63==0x8000000000000401p0)", 1, 8192),
            ("assert(0xFFFFFFFFFFFFFBFFp0>0)", 1, 0),
            ("assert(0x8000000000000401p0>0)", 1, 8192),
        ],
        1,
    ):
        check(
            f"shift-boundary-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # wide-hex
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(0x.7a7040a5a323c9d6==0x1.e9c102968c8f2p-2)", 1, 8192),
            ("assert(0x2FFFFFFFFFFFFFp0==0x30000000000000)", 1, 8192),
            ("assert(0x2FFFFFFFFFFFFFp0~=0)", 1, 8192),
            ("assert(0x20000000000001p0==0x20000000000000)", 1, 0),
            ("assert(0x20000000000003p0==0x20000000000004)", 1, 8192),
            ("assert(0x20000000000005p0==0x20000000000004)", 1, 0),
            ("assert(0x.FFFFFFFFFFFFFFFF==1.0)", 1, 8192),
            ("assert(0x.8000000000000001==0.5)", 1, 8192),
            ("assert(0x.80000000000003ff==0.5)", 1, 8192),
            ("assert(0x.8000000000000400==0.5)", 1, 8192),
            ("assert(0x.8000000000000401==0x1.0000000000001p-1)", 1, 8192),
            ("assert(0x.8000000000000c00==0x1.0000000000002p-1)", 1, 8192),
            ("assert(0x.8000000000000bff==0x1.0000000000001p-1)", 1, 8192),
            ("assert(0x.FFFFFFFFFFFFFBFF==0x1.fffffffffffffp-1)", 1, 8192),
            ("assert(0x.FFFFFFFFFFFFFc00==1.0)", 1, 8192),
            ("assert(0x.7fffffffffffffff==0.5)", 1, 8192),
            ("assert(-0x.7fffffffffffffff==-0.5)", 1, 8192),
            ("assert(0x.7fffffffffffffffP+1==1.0)", 1, 8192),
            ("assert(0x.7fffffffffffffffP-1==0.25)", 1, 8192),
            ("assert(0x.fffffffffffffffp+1==2.0)", 1, 8192),
            ("assert(0x.ffffffffffffffp-1==0.5)", 1, 8192),
            ("assert(0xffffffffffffffffp-64==1.0)", 1, 8192),
            ("assert(0X8000000000000001p-63==1.0)", 1, 8192),
            ("assert(0xFfFFffffFfffffff == -1)", 1, 0),
            ('assert(math.type(0x.8000000000000400)=="float")', 1, 8192),
            ('assert(math.type(0x8000000000000001)=="integer")', 1, 0),
            ("assert(0x7fffffffffffffff==math.maxinteger)", 1, 8192),
            ("assert(0x.8000000000000401==0.5)", -1, 8192),
            ("assert(0x2fffffffffffffp0==0x2fffffffffffff)", -1, 8192),
            ("assert(0x.FFFFFFFFFFFFFFFF==0x1.fffffffffffffp-1)", -1, 8192),
            ("assert(0x.0000000000000001==0x1p-64)", 1, 0),
            ("assert(0x.0000000000000123==0x123p-64)", 1, 0),
            ("assert(0x.ffffffffffffffff==0x0.ffffffffffffffff)", 1, 8192),
            ("assert(0x.7a7040a5a323c9d6==0x.7a7040a5a323c800)", 1, 8192),
            ("assert(0x.7a7040a5a323c9d6~=0x.7a7040a5a323c400)", 1, 8192),
            ("assert(0.5==0x.8000000000000001)", 1, 8192),
            ("assert(-0.5==-0x.8000000000000001)", 1, 8192),
            ("assert(0.5~=0x.8000000000000401)", 1, 8192),
            ("assert(0.25==0x.7fffffffffffffffP-1)", 1, 8192),
            ("assert(0.5==0x.8)", 1, 8192),
            ("assert(0x.8==0.5)", 1, 8192),
            ("assert(0.625==0x.a)", 1, 8192),
            ("assert(0x1.8==1.5)", 1, 8192),
            ("assert(1.5==0x1.8)", 1, 8192),
            ("assert(0x1.8~=1.501)", 1, 8192),
            ("assert(0x1.8==1.501)", -1, 8192),
            ("assert(-0x.8==-0.5)", 1, 8192),
            ("assert(-0x.fffffffffffffff==-1.0)", 1, 8192),
            ("assert(-0x1.fffffffffffffp0==-1.999)", -1, 8192),
            ("assert(-0x1.fffffffffffffp0<0)", 1, 8192),
            ("assert(-0x1.fffffffffffffp0==-(0x1.fffffffffffffp0))", 1, 8192),
            ("assert(-0x.8^2==-0.25)", 1, 0),
            ("assert(-0x.8000000000000001==-0.5)", 1, 8192),
            ("assert(-0x.7fffffffffffffff~=-0.5)", -1, 8192),
            ("assert(-0xfedcbap0==-0xfedcba)", 1, 8192),
            ("assert(-0xfedcbap-1==-0x7f6e5d)", 1, 8192),
            ("assert(-0x1.921fb54442d18p1==-math.pi)", 1, 8192),
            ("assert(0x1.921fb54442d18p1==math.pi)", 1, 8192),
            ("assert((-0x.8)^2==0.25)", 1, 0),
            ("assert((-0x.8)^3==-0.125)", 1, 0),
            ("assert(0x.a^2==0x.64)", 1, 8192),
            ("assert(0x.8^16==0x1p-16)", 1, 0),
            ("assert(0x1.8^3==3.375)", 1, 0),
            ("assert(-0.5^2==-0.25)", 1, 0),
            ("assert((-0.5)^3==-0.125)", 1, 0),
            ("assert((-0.5)^2==0.25)", 1, 0),
            ("assert(0.25^2==0x.1)", 1, 0),
            ("assert((-0x.8)^2==-0.25)", -1, 0),
            ("assert(-0x.8^2==0.25)", -1, 0),
            ("assert(0x.8^0==1.0)", 1, 0),
            ('assert(math.type(0x.8^4)=="float")', 1, 0),
        ],
        1,
    ):
        check(
            f"wide-hex-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # generic-loop
    for i, (src, expected, fuel) in enumerate(
        [
            (
                "local n=0 for k,v,w in pairs({a=3,b=5}) do n=n+v assert(w==nil) end assert(n==8)",
                3,
                0,
            ),
            (
                "local n=0 for i,v,a,b,c in ipairs{5,6} do n=n+v assert(a==nil and b==nil and c==nil) end assert(n==11)",
                3,
                0,
            ),
            (
                "local t={3,4} local n=0 for k,v,z in next,t do assert(z==nil) n=n+v end assert(n==7)",
                3,
                0,
            ),
            (
                "local function expl()return function(_,i) if i<2 then return i+1, 4,5,6,7,8 end end,nil,0 end local n=0 for k,a,b,c,d,e in expl() do assert(a==4 and b==5 and c==6 and d==7 and e==8) n=n+k end assert(n==3)",
                3,
                8192,
            ),
            (
                "local function expl()return function(_,i) if i<2 then return i+1, nil,5,false,7 end end,nil,0 end local n=0 for k,a,b,c,d,e in expl() do assert(a==nil and b==5 and c==false and d==7 and e==nil) n=n+k end assert(n==3)",
                3,
                8192,
            ),
            (
                "local function expl()return function(_,i) if i<2 then return i+1,4,5,6,7,8 end end,nil,0 end local n=0 for k,a,b in expl() do assert(a==4 and b==5) n=n+k end assert(n==3)",
                3,
                0,
            ),
            ("local n=0 for x,y,z in ipairs({1,2}) do n=n+y break end assert(n==1)", 1, 0),
            (
                "local x,y,z=4,5,6 for x,y,z in ipairs({1,2}) do assert(x==y and z==nil) end assert(x==4 and y==5 and z==6)",
                3,
                0,
            ),
            (
                'local function f() for x,y,z in pairs({x=2}) do return x,y,z end end local x,y,z=f() assert(x=="x" and y==2 and z==nil)',
                1,
                0,
            ),
            (
                "local t={} for x,y,z in ipairs{5,9} do t[x]=function()return y end end assert(t[1]()==5 and t[2]()==9)",
                1,
                0,
            ),
            (
                "local n=0 for x,y,z in ipairs({1,2}) do for a,b,c in ipairs({2,3}) do n=n+x*b end end assert(n==15)",
                1,
                8192,
            ),
            ("local n=0 for x,y,z in ipairs({}) do n=n+1 end assert(n==0)", 1, 0),
            (
                "local function f() return function(s,i) if i < 1 then return i+1,7,6 end end,{},0 end for i,x,y in f() do assert(x==6 and y==7) end",
                -1,
                0,
            ),
            (
                "local function f() return function(s,i) if i < 1 then return i+1,7,6 end end,{},0 end for i,x,y in f() do assert(x==7 and y==6) end",
                1,
                0,
            ),
            ("local n=0 for i,x,y in ipairs({1,2}) do n=n+1 end assert(n==0)", -1, 0),
            (
                'local k=0 for a,b,c in string.gmatch("12.34.56","(%d+)%.(%d+)%.(%d+)") do assert(a=="12" and b=="34" and c=="56") k=k+1 end assert(k==1)',
                2,
                8192,
            ),
        ],
        1,
    ):
        check(
            f"generic-loop-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # iterator-state
    for i, (src, expected, fuel) in enumerate(
        [
            (
                'local n=0 local function f(...) assert(select("#",...)==2) n=n+1 if n<3 then return n,n+1,n+2 end end for a,b,c in f do assert(a==n and c-b==1) end assert(n==3)',
                6,
                8192,
            ),
            (
                "local k=0 local function f(s,i)assert(s==nil and i==(k>0 and k or nil)) k=k+1 if k<2 then return k,7 end end for x,y in f do assert(x==1 and y==7) end assert(k==2)",
                4,
                0,
            ),
            (
                "local function f(s,v) if v<2 then return v+1,s[v+1],6 end end local n=0 for x,y,z in f,{12,20},0 do n=n+y assert(z==6) end assert(n==32)",
                3,
                0,
            ),
            (
                "local function f(s,v) if v==nil then return s,2,3 end end local n=0 for x,y,z in f,12 do n=n+1 assert(x==12 and y==2 and z==3) end assert(n==1)",
                2,
                0,
            ),
            (
                "local v=0 local t=setmetatable({},{__close=function()v=v+1 end}) local function f(s,i) if i<2 then return i+1,2,3 end end for x,y,z in f,nil,0,t do assert(y==2 and z==3) end assert(v==1)",
                3,
                0,
            ),
            (
                "local v=0 local t=setmetatable({},{__close=function()v=v+1 end}) local function f(s,i) return i+1,2,3 end for x,y,z in f,nil,0,t do break end assert(v==1)",
                1,
                0,
            ),
            (
                "local function f(s,v)if not v then return 1,2,3,4,5,6,7,8,9,10 end end for a,b,c,d,e,g,h,i,j,k,l in f do assert(a==1 and k==10 and l==nil) end",
                1,
                8192,
            ),
            (
                "local function f(s,v)if not v then return 1,2,3,4,5,6,7,8,9 end end for a,b in f do assert(a==1 and b==2) end",
                1,
                0,
            ),
            (
                'local function f() error("broken") end local ok,e=pcall(function()for a,b,c in f do end end) assert(not ok and e=="broken")',
                1,
                0,
            ),
            (
                'local function g() error("oops") end local ok,e=pcall(function()for a,b,c in g() do end end) assert(not ok and e=="oops")',
                1,
                0,
            ),
            (
                'local ok=pcall(function()for k,v,u in utf8.codes("a\\xff") do end end) assert(not ok)',
                1,
                0,
            ),
            (
                'local t=setmetatable({},{__index=function()error("bad")end}) local ok,e=pcall(function() for k,v,u in ipairs(t) do end end) assert(not ok and e=="bad")',
                1,
                0,
            ),
            (
                'local t=setmetatable({},{__pairs=function()error("bad")end}) local ok,e=pcall(function() for k,v,u in pairs(t) do end end) assert(not ok and e=="bad")',
                1,
                0,
            ),
            (
                'local n=0 for i,c,z in utf8.codes("AB") do assert(z==nil and i+64==c) n=n+1 end assert(n==2)',
                3,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return false,1,2 elseif i==false then return 0,3,4 end end local n=0 for k,u,v in f do n=n+v end assert(n==6)",
                1,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 5,6,7 end end for a,b,c in f do assert(a==6) end",
                -1,
                0,
            ),
            (
                "local function f(s,i) if i==nil then return 5,6,7 end end for a,b,c in f do assert(c==8) end",
                -1,
                0,
            ),
            (
                "local function g(s,i) if i==nil then return 1,2 end end local count=0 for a,b,c in g do local x=c or a+b assert(x==3) count=count+1 end assert(count==1)",
                2,
                0,
            ),
            (
                "local function g(s,i) if i==nil then return 1,2 end end local n=0 for a,b,c in g,nil,nil,false do n=n+a+b end assert(n==3)",
                1,
                0,
            ),
            (
                "local function g(s,i) if i==nil then return 1,2 end end local n=0 for a in g do n=n+a end assert(n==1)",
                1,
                0,
            ),
        ],
        1,
    ):
        check(
            f"iterator-state-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # array-hint
    for i, (src, expected, fuel) in enumerate(
        [
            ('local t=table.create(5) assert(type(t)=="table" and next(t)==nil and #t==0)', 1, 0),
            (
                "local f=table.create local a,b=f(0,3),f(0,0) a[1]=7 assert(b[1]==nil and #b==0 and a~=b)",
                1,
                0,
            ),
            (
                'local f=require("table").create local t=f(128,0) for i=1,10 do t[i]=i end assert(#t==10)',
                1,
                8192,
            ),
            ("local t=table.create(3.0,nil) assert(#t==0)", 1, 0),
            ('local t=table.create("3","4",false) assert(type(t)=="table")', 1, 0),
            ("local t=table.create(4096,4096) t[2]=true assert(t[2])", 1, 0),
            ("local t=table.create(0,0) assert(#t==0 and rawget(t,1)==nil)", 1, 0),
            ("assert(not pcall(table.create,-1))", 1, 0),
            ("assert(not pcall(table.create,0,-1))", 1, 0),
            ("assert(not pcall(table.create))", 1, 0),
            ("assert(not pcall(table.create,nil))", 1, 0),
            ("assert(not pcall(table.create,true))", 1, 0),
            ("assert(not pcall(table.create,3,{}))", 1, 0),
            ("assert(not pcall(table.create,2.1))", 1, 0),
            ("assert(not pcall(table.create,0,1.9))", 1, 0),
            ("assert(not pcall(table.create,0x80000000))", 1, 0),
            ("assert(not pcall(table.create,12,0x80000000))", 1, 0),
            ("assert(not pcall(table.create,math.maxinteger))", 1, 8192),
            ("assert(not pcall(table.create,math.mininteger))", 1, 8192),
            ('assert(not pcall(table.create,0,"8a"))', 1, 0),
            (
                'assert(table.create ~= coroutine.create and type(coroutine.create(function()end))=="thread")',
                1,
                0,
            ),
            (
                "local f=table.create table.create=function(a,b)return a+b end assert(table.create(3,4)==7 and #f(1)==0)",
                1,
                0,
            ),
            ("assert(#table.create(3)==3)", -1, 0),
            ("local t=table.create(2) t[1]=4 assert(t[1]==1)", -1, 0),
            (
                'local a,e=pcall(table.create, 0,-8) assert(not a and string.find(e,"out of range"))',
                1,
                0,
            ),
            (
                "local a=table.create(0) a.x=12 a[1]=3 local n=0 for k,v in pairs(a) do n=n+v end assert(n==15)",
                1,
                0,
            ),
            ("local t=table.create(10,10) assert(table.pack(table.create(4)).n==1)", 1, 0),
        ],
        1,
    ):
        check(
            f"array-hint-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # bounds-conversion
    for i, (src, expected, fuel) in enumerate(
        [
            (
                "assert(math.tointeger(nil)==nil and math.tointeger(false)==nil and math.tointeger(true)==nil)",
                1,
                0,
            ),
            ("assert(not pcall(math.tointeger))", 1, 0),
            ("assert(math.tointeger(5,6,7)==5 and math.tointeger(nil,6)==nil)", 1, 0),
            ("assert(math.tointeger(print)==nil and math.tointeger(function()end)==nil)", 1, 0),
            ("assert(math.tointeger(coroutine.create(function()end))==nil)", 1, 0),
            (
                'local f=table.create assert(f~=coroutine.create and type(f)=="function" and type(f(5))=="table")',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,0,0x7fffffff) assert(not ok and string.find(e,"table overflow"))',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,0,0x40000001) assert(not ok and string.find(e,"table overflow"))',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,0,0x80000000) assert(not ok and string.find(e,"out of range"))',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,-1) assert(not ok and string.find(e,"out of range"))',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,0,-1) assert(not ok and string.find(e,"out of range"))',
                1,
                0,
            ),
            (
                'local ok,e=pcall(table.create,0x80000000,12) assert(not ok and string.find(e,"out of range"))',
                1,
                0,
            ),
            ('local t=table.create("64",0.0) assert(#t==0)', 1, 0),
            ("assert(math.tointeger(true)==1)", -1, 0),
            ("assert(pcall(table.create,0,0x40000001))", -1, 0),
            ('assert(tonumber("1"..string.rep("0",24).."3e+") == nil)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."3.1..") == nil)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."3e1.") == nil)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."9 9") == nil)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."!" )==nil)', 1, 8192),
        ],
        1,
    ):
        check(
            f"bounds-conversion-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    # round-trip-limit
    for i, (src, expected, fuel) in enumerate(
        [
            ("assert(9223372036854775808 > math.maxinteger)", 1, 8192),
            ("assert(-9223372036854775808 == math.mininteger)", 1, 8192),
            ('assert(math.type(-9223372036854775808)=="float")', 1, 8192),
            ('assert(math.type(tonumber("-9223372036854775808"))=="integer")', 1, 0),
            ('assert(math.type(9223372036854775807)=="integer")', 1, 8192),
            ("assert(9223372036854775808 == 2.0^63)", 1, 8192),
            ("assert(9223372036854775809 == 2.0^63)", 1, 8192),
            ("assert(9223372036854776832 == 2.0^63)", 1, 8192),
            ("assert(9223372036854775808.0 == 2.0^63)", 1, 8192),
            ("assert(-9223372036854775808.0 == math.mininteger)", 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."3")==1e25)', 1, 8192),
            ('assert(tonumber(" -1"..string.rep("0",24).."3 ")==-1e25)', 1, 8192),
            ('assert(tonumber("9"..string.rep("0",27).."999")==9e30)', 1, 8192),
            ('assert(tonumber("3"..string.rep("0",27).."001")==3e30)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."3")==1e24)', -1, 8192),
            ('assert(math.type(-9223372036854775808)=="integer")', -1, 8192),
            ("assert(9223372036854775808==math.maxinteger)", -1, 8192),
            ('assert(tonumber("8"..string.rep("0",23).."23")==8e25)', 1, 8192),
            ('assert(tonumber("5"..string.rep("0",30).."883")==5e33)', 1, 8192),
            ('assert(tonumber("144"..string.rep("0",23).."8")==144e24)', 1, 8192),
            ('assert(tonumber("999"..string.rep("0",30).."1")==999e31)', 1, 8192),
            ('assert(tonumber("128"..string.rep("0",30).."3")==128e31)', 1, 8192),
            ('assert(tonumber("7"..string.rep("0",28).."70")==7e30)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."3!") == nil)', 1, 8192),
            ('assert(tonumber("1"..string.rep("0",24).."4e") == nil)', 1, 8192),
        ],
        1,
    ):
        check(
            f"round-trip-limit-{i}",
            src,
            max(expected, 0),
            status=FAILED if expected < 0 else RETURNED,
            fuel=fuel,
        )

    check(
        "byte-slice-round-9",
        'local s="alwhsdozk" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-9",
        'local s="alwhsdozk" local t=table.pack(string.byte(s,1,-1)) assert(t.n==9) assert(t[9]==107 and t[1]==97)',
        2,
    )
    check(
        "byte-slice-round-11",
        'local s="alwhsdozkvg" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-11",
        'local s="alwhsdozkvg" local t=table.pack(string.byte(s,1,-1)) assert(t.n==11) assert(t[11]==103 and t[1]==97)',
        2,
    )
    check(
        "byte-slice-round-12",
        'local s="alwhsdozkvgr" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-12",
        'local s="alwhsdozkvgr" local t=table.pack(string.byte(s,1,-1)) assert(t.n==12) assert(t[12]==114 and t[1]==97)',
        2,
    )
    check(
        "byte-slice-round-13",
        'local s="alwhsdozkvgrc" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-13",
        'local s="alwhsdozkvgrc" local t=table.pack(string.byte(s,1,-1)) assert(t.n==13) assert(t[13]==99 and t[1]==97)',
        2,
    )
    check(
        "byte-slice-round-16",
        'local s="alwhsdozkvgrcnyj" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-16",
        'local s="alwhsdozkvgrcnyj" local t=table.pack(string.byte(s,1,-1)) assert(t.n==16) assert(t[16]==106 and t[1]==97)',
        2,
    )
    check(
        "byte-slice-round-19",
        'local s="alwhsdozkvgrcnyjufq" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-19",
        'local s="alwhsdozkvgrcnyjufq" local t=table.pack(string.byte(s,1,-1)) assert(t.n==19) assert(t[19]==113 and t[1]==97)',
        2,
        fuel=8192,
    )
    check(
        "byte-slice-round-25",
        'local s="alwhsdozkvgrcnyjufqbmxite" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-25",
        'local s="alwhsdozkvgrcnyjufqbmxite" local t=table.pack(string.byte(s,1,-1)) assert(t.n==25) assert(t[25]==101 and t[1]==97)',
        2,
        fuel=8192,
    )
    check(
        "byte-slice-round-32",
        'local s="alwhsdozkvgrcnyjufqbmxitepalwhsd" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bytes-32",
        'local s="alwhsdozkvgrcnyjufqbmxitepalwhsd" local t=table.pack(string.byte(s,1,-1)) assert(t.n==32) assert(t[32]==100 and t[1]==97)',
        2,
        fuel=8192,
    )
    check(
        "byte-slice-round-63",
        'local s="alwhsdozkvgrcnyjufqbmxitepalwhsdozkvgrcnyjufqbmxitepalwhsdozkvg" assert(string.char(string.byte(s,1,-1))==s)',
        1,
        fuel=32768,
    )
    check(
        "byte-slice-bytes-63",
        'local s="alwhsdozkvgrcnyjufqbmxitepalwhsdozkvgrcnyjufqbmxitepalwhsdozkvg" local t=table.pack(string.byte(s,1,-1)) assert(t.n==63) assert(t[63]==103 and t[1]==97)',
        2,
        fuel=8192,
    )
    check(
        "byte-slice-head",
        'assert(string.char(65,66,string.byte("cdefghijklmnopq",1,-1))=="ABcdefghijklmnopq")',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-shorthead",
        'assert(string.char(65,66,string.byte("cdefghi",1,-1))=="ABcdefghi")',
        1,
        fuel=8192,
    )
    check("byte-slice-badnum", "assert(not pcall(string.char,1,2,-1))", 1)
    check("byte-slice-badval", "assert(not pcall(string.char,256,2))", 1)
    check("byte-slice-badstr", 'assert(not pcall(string.char,"a"))', 1)
    check("byte-slice-empty", 'assert(string.char()=="" and string.char(0,255)== "\\0\\xff")', 1)
    check("byte-slice-utf", 'assert(utf8.char(65,0x4f60,0x597D,0,66)=="A你好\\0B")', 1, fuel=8192)
    check(
        "byte-slice-wrong",
        'assert(string.char(string.byte("abcdefghijklm",1,-1))=="abcdefghijkl")',
        0,
        fuel=8192,
        status=FAILED,
    )
    check(
        "byte-slice-badslot",
        "local t={} for i=1,16 do t[i]=80+i end t[13]=2000 local function f()return string.char(table.unpack(t))end assert(not pcall(f))",
        1,
        fuel=8192,
    )
    check(
        "byte-slice-bound",
        'local s="abcdefghijklmnopq" assert(string.char(string.byte(s, 2, 14))=="bcdefghijklmn")',
        1,
        fuel=8192,
    )
    check(
        "byte-slice-sparse",
        "local function f(...t) t.n=45 return string.char(...) end assert(not pcall(f,65,66,67))",
        1,
        fuel=8192,
    )
    check("rune-range-1", 'assert(utf8.len("a汉bc",2,3)==1)', 1)
    check("rune-range-2", 'assert(utf8.len("a汉bc",-5)==3)', 1)
    check("rune-range-3", 'assert(utf8.len("a汉bc",7)==0)', 1)
    check("rune-range-4", 'assert(utf8.len("123",-3,-1)==3 and utf8.len("a",2,0)==0)', 1)
    check("rune-range-5", 'assert(utf8.len("",1,-1)==0)', 1)
    check("rune-range-6", 'assert(not pcall(utf8.len,"x",3,-1))', 1)
    check("rune-range-7", 'assert(not pcall(utf8.len,"xx",1,3))', 1)
    check("rune-range-8", 'local n,p=utf8.len("a汉b",3) assert(n==nil and p==3)', 1)
    check("rune-range-9", 'local n,p=utf8.len("hello\\xff",3,-1) assert(n==nil and p==6)', 1)
    check("rune-range-10", 'local n,p=utf8.len("a\\xee",2) assert(n==nil and p==2)', 1)
    check("rune-range-11", 'local n,p=utf8.len("a\\u{D800}",2,-1,true) assert(n==1 and p==nil)', 1)
    check("rune-range-12", 'assert(not utf8.len("a\\u{D800}",2,-1,false))', 1)
    check("rune-range-13", 'assert(utf8.codepoint("a汉b",2,3)==0x6C49)', 1)
    check("rune-range-14", 'assert(utf8.codepoint("abc",-2)==98)', 1)
    check("rune-range-15", 'assert(utf8.codepoint("abc",-2,-1)==98)', 1)
    check("rune-range-16", 'assert(not pcall(utf8.codepoint,"ab",3))', 1)
    check("rune-range-17", 'assert(not pcall(utf8.codepoint,"汉字",2))', 1)
    check("rune-range-18", 'assert(not pcall(utf8.codepoint,"",1))', 1)
    check("rune-range-19", 'assert(not pcall(utf8.codepoint,"abc",0,3))', 1)
    check("rune-range-20", 'assert(select("#",utf8.codepoint("abcd",4,3))==0)', 1)
    check(
        "rune-range-21", 'assert(utf8.char(utf8.codepoint("a汉字!",1,-1))=="a汉字!")', 1, fuel=8192
    )
    check(
        "rune-range-22",
        'local a,b,c=utf8.codepoint("A\\0Z",1,3) assert(a==65 and b==0 and c==90)',
        1,
    )
    check(
        "rune-range-23",
        'local t={utf8.codepoint("A\\0Z",1,-1)} assert(#t==3 and t[1]==65 and t[2]==0 and t[3]==90)',
        1,
    )
    check("rune-range-24", 'local s="abcd\\xE3" assert(not pcall(utf8.codepoint,s,1,#s))', 1)
    check("rune-range-25", 'assert(utf8.len("a汉bc",2,3)==2)', 0, status=FAILED)
    check("rune-range-26", 'assert(utf8.codepoint("abc",-2)==99)', 0, status=FAILED)
    check("rune-range-27", 'assert(pcall(utf8.codepoint,"a\\xFFb",1,3))', 0, status=FAILED)
    check("rune-offset-1", 'local p,e=utf8.offset("a☃b",2) assert(p==2 and e==4)', 1)
    check("rune-offset-2", 'local p,e=utf8.offset("a☃b",-2) assert(p==2 and e==4)', 1)
    check("rune-offset-3", 'local p,e=utf8.offset("a☃b",0,3) assert(p==2 and e==4)', 1)
    check("rune-offset-4", 'local p,e=utf8.offset("a☃b",0,-2) assert(p==2 and e==4)', 1)
    check("rune-offset-5", 'local p,e=utf8.offset("a☃b",2,2) assert(p==5 and e==5)', 1)
    check("rune-offset-6", 'local p,e=utf8.offset("a☃b",-1,2) assert(p==1 and e==1)', 1)
    check("rune-offset-7", 'local p,e=utf8.offset("a☃b",4) assert(p==6 and e==6)', 1)
    check("rune-offset-8", 'local p,e=utf8.offset("a☃b",5) assert(p==nil and e==nil)', 1)
    check("rune-offset-9", 'local p,e=utf8.offset("a☃b",-4) assert(p==nil and e==nil)', 1)
    check("rune-offset-10", 'local p,e=utf8.offset("",1) assert(p==1 and e==1)', 1)
    check("rune-offset-11", 'assert(not utf8.offset("",-1))', 1)
    check("rune-offset-12", 'assert(not pcall(utf8.offset,"a☃b",1,3))', 1)
    check("rune-offset-13", 'assert(not pcall(utf8.offset,"a☃b",-1,3))', 1)
    check("rune-offset-14", 'assert(not pcall(utf8.offset,"a☃b",1,7))', 1)
    check("rune-offset-15", 'local p,e=utf8.offset("\\xE0\\x80",1,1) assert(p==1 and e==2)', 1)
    check("rune-offset-16", 'local p,e=utf8.offset("a☃b",2) assert(e==2)', 0, status=FAILED)
    check("rune-offset-17", 'assert(pcall(utf8.offset,"a☃b",1,3))', 0, status=FAILED)
    check(
        "rune-offset-18",
        'local f,s,i=utf8.codes("A☃b") assert(i==0 and s=="A☃b" and type(f)=="function") local p,c=f(s,i) assert(p==1 and c==65) p,c=f(s,p) assert(p==2 and c==9731) p,c=f(s,p) assert(p==5 and c==98) assert(f(s,p)==nil)',
        5,
    )
    check(
        "rune-offset-19",
        'local k=0 for p,c in utf8.codes("x☃y") do k=k+1 assert(c==utf8.codepoint("x☃y",p)) end assert(k==3)',
        4,
        fuel=8192,
    )
    check(
        "rune-offset-20",
        'local k=0 for p,c in utf8.codes("a\\u{D900}b",true) do k=k+1 end assert(k==3)',
        1,
    )
    check("rune-offset-21", 'local f=utf8.codes("") assert(select("#",f("",0))==0)', 1)
    check("rune-offset-22", 'local f=utf8.codes("") assert(not pcall(f,"abc\\xff",3))', 1)
    check("rune-value-1", 'assert(string.char("65",66,67)=="ABC")', 1)
    check("rune-value-2", 'assert(string.char(65.0)=="A")', 1)
    check("rune-value-3", "assert(not pcall(string.char,65.1))", 1)
    check("rune-value-4", "assert(not pcall(string.char,{}))", 1)
    check("rune-value-5", "assert(not pcall(string.char,false,65))", 1)
    check("rune-value-6", "assert(not pcall(string.char,256))", 1)
    check("rune-value-7", "assert(not pcall(utf8.char,0x80000000))", 1)
    check("rune-value-8", "assert(not pcall(utf8.char,-1,68))", 1)
    check("rune-value-9", 'assert(utf8.char("65",66,67)=="ABC")', 1)
    check("rune-value-10", 'assert(utf8.char(65.0)=="A")', 1)
    check("rune-value-11", "assert(not pcall(utf8.char,65.1))", 1)
    check("rune-value-12", "assert(not pcall(utf8.char,{}))", 1)
    check(
        "rune-value-13",
        'local t=table.pack(utf8.codepoint("abcdefghijklm",1,-1)) assert(t.n==13 and t[13]==109)',
        1,
    )
    check(
        "rune-value-14",
        'local t=table.pack(utf8.codepoint("abcdefghijklm",1,12)) assert(t.n==12 and t[12]==108)',
        1,
    )
    check(
        "rune-value-15", 'local s="a☃b" assert(utf8.len(s,nil,-1)==3 and utf8.len(s,1,nil)==3)', 1
    )
    check("rune-value-16", 'local s="a☃b" assert(utf8.codepoint(s,nil,1)==97)', 1)
    check("rune-value-17", 'assert(select("#",utf8.codepoint("a",2,1))==0)', 1)
    check("rune-value-18", 'assert(not pcall(utf8.len,"x",2,2))', 1)
    check("rune-value-19", 'assert(not pcall(utf8.offset,"a",0,0))', 1)
    check("rune-value-20", 'assert(not pcall(utf8.codepoint,"abé",4,4))', 1)
    check(
        "rune-value-21",
        'local t=table.pack(utf8.codes("abc")) assert(t.n==3 and t[2]=="abc" and t[3]==0)',
        1,
    )
    check(
        "rune-value-22",
        'local f=utf8.codes("xyz") local g=utf8.codes("β") assert(f==g) assert(f~=utf8.codes("X",true))',
        2,
    )
    check(
        "rune-value-23", 'local f,s,i=utf8.codes("x☃y") local p,c=f(s,i) assert(p==1 and c==120)', 1
    )
    check(
        "rune-value-24",
        'local f,s,i=utf8.codes("x☃y") local p,c=f(s,1) assert(p==2 and c==9731)',
        1,
    )
    check(
        "rune-value-25",
        'local it=utf8.codes local s=0 for p,c in it("abc") do s=s+c end assert(s==294)',
        1,
    )
    check(
        "rune-value-26",
        'local it=utf8.codes local s=0 for p,c in it("xyz") do if p==2 then break end s=s+c end assert(s==120)',
        1,
    )
    check("rune-value-27", 'local f=utf8.codes("") assert(not pcall(f,"z\\x80",0))', 1)
    check("rune-value-28", 'local f=utf8.codes("") assert(f("a",0)==1)', 1)
    check(
        "rune-value-29",
        'local function q() for i,c in utf8.codes("bad\\x80") do assert(i) end end assert(not pcall(q))',
        3,
    )
    check("rune-value-30", 'assert(not pcall(utf8.codes,"\\x80"))', 1)
    check(
        "rune-value-31", 'local s="A\\xFFB" local v,p=utf8.len(s,-2,-1) assert(not v and p==2)', 1
    )
    check("rune-value-32", 'local s="A☃b" assert(utf8.len(s,-3,-1)==nil)', 1)
    check("rune-value-33", 'local s="A☃b" assert(utf8.offset(s,-1,-1)==2)', 1)
    check("rune-value-34", 'local s="A☃b" assert(utf8.offset(s,2,2)==5)', 1)
    check("rune-value-35", 'local s="A☃b" assert(utf8.offset(s,3,2)==6)', 1)
    check("rune-value-36", 'local s="A☃b" assert(utf8.offset(s,1,6)==6)', 1)
    check("rune-value-37", 'local s="A☃b" assert(utf8.offset(s,2,6)==nil)', 1)
    # Literal headers preserve their source order even across lookup pages.
    for n in (7, 8, 9, 16, 24, 31, 32, 63, 64, 127, 128, 255, 318):
        body = "local s; " + 's="xx";' * n + 's="end"; assert(s=="end")'
        check(f"literal-page-{n}", body, 1, fuel=8192 if n == 318 else 0)
    for start in range(128, 256, 8):
        octets = bytes(range(start, start + 8))
        values = ",".join(map(str, octets)).encode()
        check(f"latin-bytes-{start}", b'assert("' + octets + b'"==string.char(' + values + b"))", 1)
    check(
        "literal-cursor-call",
        'local function f(a) return "a"..a end local t=f"x" assert(t=="ax")',
        1,
    )
    check(
        "literal-cursor-wrong",
        'local function f(a) return "a"..a end local t=f"x" assert(t=="xa")',
        0,
        status=FAILED,
    )
    check("rune-stream-1", 'assert(not pcall(utf8.offset,"\\x9c", -1))', 1, fuel=0)
    check("rune-stream-2", 'assert(not pcall(utf8.offset,"\\x80\\x80a", -1,3))', 1, fuel=0)
    check("rune-stream-3", 'assert(not pcall(utf8.offset,"\\x80\\x80a", 0,2))', 1, fuel=0)
    check("rune-stream-4", 'assert(utf8.offset("\\x80\\x80a", -3)==nil)', 1, fuel=0)
    check("rune-stream-5", 'assert(utf8.offset("\\x80\\x80a",-1)==3)', 1, fuel=0)
    check(
        "rune-stream-6",
        'local t=table.pack(utf8.codepoint("abcdefghijkl€b",1,-1)) assert(t.n==14 and t[13]==8364 and t[14]==98)',
        1,
        fuel=0,
    )
    check(
        "rune-stream-7",
        'local t=table.pack(utf8.codepoint("abcdefghijkl€",1,-1)) assert(t.n==13 and t[13]==8364)',
        1,
        fuel=0,
    )
    check(
        "rune-stream-8",
        'local t=table.pack(utf8.codepoint("abcdefghijkl€𨳊b",1,16)) assert(t.n==14 and t[13]==8364 and t[14]==0x28CCA)',
        1,
        fuel=8192,
    )
    check(
        "rune-stream-9", 'local f=utf8.codes("x") assert(f("xy")==1 and f("xy",nil)==1)', 1, fuel=0
    )
    check(
        "rune-stream-10",
        'local f=utf8.codes("x") assert(f("xy",true)==1 and f("xy",{})==1)',
        1,
        fuel=0,
    )
    check(
        "rune-stream-11",
        'local f=utf8.codes("x") assert(f("xy","1")==2 and f("xy",1.0)==2)',
        1,
        fuel=0,
    )
    check(
        "rune-stream-12",
        'local f=utf8.codes("x") assert(f("xy",2)==nil and f("xy",-1)==nil)',
        1,
        fuel=0,
    )
    check("rune-stream-13", 'local f=utf8.codes("x") assert(f("x\\x90\\x91y",1)==4)', 1, fuel=0)
    check(
        "rune-stream-14", 'local f=utf8.codes("x") assert(not pcall(f,"x\\x90\\x91y",0))', 1, fuel=0
    )
    check("rune-stream-15", 'local f=utf8.codes("x") assert(not pcall(f,"\\xff",0))', 1, fuel=0)
    check(
        "rune-stream-16", 'local f=utf8.codes("x") assert(not pcall(f,"\\xf0\\x80",0))', 1, fuel=0
    )
    check(
        "rune-stream-17",
        'local s="x🌠abc" local n=0 for p,c in utf8.codes(s) do n=n+c end assert(n==120+0x1f320+97+98+99)',
        1,
        fuel=8192,
    )
    # Counterexamples deliberately invert the result of one assertion.
    for name, src, count in [
        (
            "wide-list-1",
            "local function f(...t) t.n=45 return ... end local t=table.pack(f(2,nil,4)) assert(t[1]==2 and t[2]==nil and t[3]==4 and t.n==45)",
            1,
        ),
        (
            "wide-list-2",
            "local function f(...a) a.n=13 a[14]=79 a[13]=5 return ... end local x=table.pack(f()) assert(x[13]==5 and x[14]==nil and x.n==13)",
            1,
        ),
        (
            "wide-list-3",
            "local function f(...a) a.n=42 return 7,nil, ... end local r=table.pack(6,f(9)) assert(r.n==45 and r[1]==6 and r[2]==7 and r[3]==nil and r[4]==9)",
            1,
        ),
        (
            "wide-list-4",
            "local function f(...args) args.n=5000 return ... end local t=table.pack(f(12)) assert(t.n==5000 and t[1]==12)",
            1,
        ),
        (
            "wide-list-5",
            "local function f(...args) args.n=5000 return ... end local t=table.pack(f(12)) assert(t.n==4999)",
            0,
        ),
        (
            "wide-list-6",
            'local function f(...args) args.n=32 args[30]=false return ... end assert(select("#",f())==32)',
            1,
        ),
        (
            "wide-list-7",
            "local function f(...args) args.n=32 args[30]=false return ... end assert(table.pack(f())[30]==false)",
            1,
        ),
        (
            "wide-list-8",
            "local function f(...args) args.n=18 args[4]=44 local a,b,c,d=... return d end assert(f(1,2)==44)",
            1,
        ),
        (
            "wide-list-9",
            "local function f(...a) a.n=142 return ... end local function g() return f(17,2) end assert(table.pack(g()).n==142)",
            1,
        ),
        (
            "wide-list-10",
            "local function f(...a) a.n=99 return ... end local z=f(8)+1 assert(z==9)",
            1,
        ),
        (
            "wide-list-11",
            "local function f(...a) a.n=99 return ... end local z=f(8)+1 assert(z==12)",
            0,
        ),
        (
            "wide-list-12",
            "local function f(...a) a.n=40 a[2]=6 a.x=8 a[-2]=17 a[0]=9 return ... end local z=table.pack(f()) assert(z.x==nil and z[2]==6 and z.n==40 and z[-2]==nil and z[0]==nil)",
            1,
        ),
        (
            "wide-list-13",
            "local saved local function f(...a) saved=a a.n=17 return ... end local t=table.pack(f(1,2,3)) saved[3]=4 assert(t~=saved and t[3]==3)",
            1,
        ),
        (
            "wide-list-14",
            'local function f(...a) a.n=99 setmetatable(a,{__index=function() error("read") end}) return ... end local r=table.pack(f()) assert(r[87]==nil)',
            1,
        ),
        (
            "wide-list-15",
            "local function f(...a) a.n=20 a[19]=43 a[19]=nil return ... end local r=table.pack(f()) assert(r[19]==nil)",
            1,
        ),
        (
            "wide-list-16",
            "local function f(...a) a.n=19 a[17]=71 return ... end local t={f()} assert(t[17]==71)",
            1,
        ),
        (
            "wide-list-17",
            "local function f(...a) a.n=19 a[17]=71 return ... end local t={1,2,f()} assert(t[19]==71)",
            1,
        ),
        (
            "wide-list-18",
            "local function f(...a) a.n=19 a[17]=71 return ... end local t=table.pack(f()) assert(t[17]==72)",
            0,
        ),
        ("wide-operator-19", "assert(3.0<<2.0==12)", 1),
        (
            "wide-operator-20",
            'local ok,e=pcall(function() return 1.0 << 3.5 end) assert(not ok and e:find("integer"))',
            1,
        ),
        ("wide-operator-21", "local ok=pcall(function() return ~1.5 end) assert(not ok)", 1),
        (
            "wide-operator-22",
            "local ok=pcall(function() return 2.5 & 9 end) assert(not ok and (7|8)==15)",
            1,
        ),
        ("wide-operator-23", "local ok=pcall(function() return 2.5 >> 0 end) assert(not ok)", 1),
        ("repeat-format-24", 'assert(string.rep("x",1300)==string.rep("xx",650))', 1),
        ("repeat-format-25", 'assert(string.len(string.rep("z",2000))==2000)', 1),
        ("repeat-format-26", 'assert(string.rep("xy",-1588)=="")', 1),
        ("repeat-format-27", 'assert(string.format("%.4s",string.rep("A",1588))=="AAAA")', 1),
        (
            "repeat-format-28",
            'local t,e=pcall(string.format,"%.999d",1) assert(not t and e:find("invalid conversion"))',
            1,
        ),
        (
            "repeat-format-29",
            'local t,e=pcall(string.format,"%"..string.rep("+",60).."i",1) assert(not t and e:find("too long"))',
            1,
        ),
        (
            "typename-1",
            'local t=setmetatable({},{__name="Box"}) assert(string.sub(tostring(t),1,5)=="Box: ")',
            1,
        ),
        (
            "typename-2",
            'local t=setmetatable({},{__name="Box",__tostring=function() return "override" end}) assert(tostring(t)=="override")',
            1,
        ),
        (
            "typename-3",
            'local t=setmetatable({},{__name="Box",__tostring=function() return 16 end}) assert(tostring(t)=="16")',
            1,
        ),
        (
            "typename-4",
            'local t=setmetatable({},{__name=3}) assert(tostring(t):sub(1,7)=="table: ")',
            1,
        ),
        (
            "typename-5",
            'local t=setmetatable({},{__tostring=function() return {} end}) local ok,e=pcall(tostring,t) assert(not ok and e:find("must return a string"))',
            1,
        ),
        (
            "typename-6",
            "local t=setmetatable({},{__tostring=function() error(44) end}) local ok,e=pcall(tostring,t) assert(not ok and e==44)",
            1,
        ),
        (
            "typename-7",
            'local t=setmetatable({},{__tostring=function() return true end}) local ok,e=pcall(string.format,"%s",t) assert(not ok and e:find("must return"))',
            1,
        ),
        (
            "typename-8",
            'local t=setmetatable({},{__name="Box"}) assert(string.sub(tostring(t),1,5)=="box: ")',
            0,
        ),
        (
            "typename-9",
            'local a={} local m={__name="X"} setmetatable(a,m) local b=setmetatable({},m) assert(tostring(a)~=tostring(b))',
            1,
        ),
        ("sort-pair", "local a={2,1} table.sort(a) assert(a[1]==1 and a[2]==2)", 1),
        (
            "sort-descending-input",
            'local a={4,3,2,1} table.sort(a) assert(table.concat(a)== "1234")',
            1,
        ),
        (
            "sort-descending-order",
            "local a={1,7,-4,7,9,3} local b=a table.sort(a,function(x,y) return x>y end) assert(b[1]==9 and b[2]==7 and b[3]==7 and b[6]==-4)",
            1,
        ),
        (
            "sort-byte-order",
            'local a={"xy","z","a","a"} table.sort(a) assert(table.concat(a)=="aaxyz")',
            1,
        ),
        ("sort-empty", "local a={} table.sort(a,error) assert(#a==0)", 1),
        ("sort-single", "local a={1} table.sort(a,error) assert(#a==1)", 1),
        (
            "sort-alias",
            'local f=table.sort local a={7,1,3} assert(select("#",f(a))==0) assert(a[1]==1 and a[2]==3 and a[3]==7)',
            2,
        ),
        (
            "sort-invalid-order",
            'local a={1,2,3,4} local ok,e=pcall(table.sort,a,function(x,y) return true end) assert(not ok and string.find(e,"invalid order"))',
            1,
        ),
        (
            "sort-callback-error",
            "local a={3,2,1} local ok,e=pcall(table.sort,a,function(x,y) error(7) end) assert(not ok and e==7)",
            1,
        ),
        (
            "sort-collect",
            "local t={3,1,2} table.sort(t,function(x,y) collectgarbage() return x<y end) assert(t[2]==2)",
            1,
        ),
        ("sort-wrong-order", "local t={2,1} table.sort(t) assert(t[1]==2)", 0),
        (
            "sort-less-method",
            "local mt={__lt=function(a,b) return a.v<b.v end} local a={setmetatable({v=5},mt),setmetatable({v=2},mt)} table.sort(a) assert(a[1].v==2)",
            1,
        ),
        ("sort-mutation", "local a={3,2,1} a[1]=7 table.sort(a) assert(a[3]==7)", 1),
        (
            "sort-cross-yield",
            "local a={3,2,1} local f=coroutine.wrap(function () local ok=pcall(table.sort,a,coroutine.yield) return not ok end) assert(f())",
            1,
        ),
        (
            "sort-yieldability",
            "local a={1,2} local cmp=function(a,b) assert(not coroutine.isyieldable()) return a<b end local f=coroutine.wrap(function() table.sort(a,cmp) return coroutine.isyieldable() end) assert(f())",
            2,
        ),
        ("sort-nil-order", "local a={1,2} table.sort(a,nil) assert(a[2]==2)", 1),
        (
            "sort-duplicates",
            'local a={9,1,7,3,7,2} table.sort(a,function(a,b) return a<b end) assert(table.concat(a,",")=="1,2,3,7,7,9")',
            1,
        ),
        (
            "sort-proxy",
            "local t={3,7,2} local x={} setmetatable(x,{__len=function() return #t end,__index=t,__newindex=t}) table.sort(x) assert(t[2]==3 and t[3]==7)",
            1,
        ),
        (
            "sort-boolean-order",
            "local a={5,4,3} local ok,err=pcall(table.sort,a,false) assert(not ok)",
            1,
        ),
        (
            "sort-too-big",
            'local t=setmetatable({},{__len=function() return math.maxinteger end}) local ok,e=pcall(table.sort,t) assert(not ok and string.find(e,"too big"))',
            1,
        ),
        ("sort-extra-argument", "local a={4,1} table.sort(a,nil,123) assert(a[1]==1)", 1),
        (
            "sort-bad-function",
            'local a={4,1} local ok,e=pcall(table.sort,a,{}) assert(not ok and string.find(e,"function expected"))',
            1,
        ),
        (
            "sort-string-source",
            'local ok,e=pcall(table.sort,"hey") assert(not ok and string.find(e,"table expected"))',
            1,
        ),
        ("sort-missing-source", "local ok,e=pcall(table.sort) assert(not ok)", 1),
        (
            "sort-numeric-source",
            'local ok,e=pcall(table.sort,4) assert(not ok and string.find(e,"table expected"))',
            1,
        ),
        ("sort-short-order", "local a={5} table.sort(a,{}) assert(a[1]==5)", 1),
        (
            "sort-length-error",
            "local a=setmetatable({},{__len=function() error(123) end}) local s,e=pcall(table.sort,a) assert(not s and e==123)",
            1,
        ),
        (
            "sort-fractional-length",
            'local a=setmetatable({},{__len=function() return 1.5 end}) local s,e=pcall(table.sort,a) assert(not s and string.find(e,"integer"))',
            1,
        ),
        (
            "sort-integral-length",
            "local a=setmetatable({1,3,2},{__len=function() return 3.0 end}) table.sort(a) assert(a[3]==3)",
            1,
        ),
        (
            "sort-order-error",
            "local mt={__lt=function() error(13) end} local a={setmetatable({},mt),setmetatable({},mt)} local s,e=pcall(table.sort,a) assert(not s and e==13)",
            1,
        ),
        (
            "array-append-arity",
            'local t={} assert(select("#",table.insert(t,3))==0 and t[1]==3)',
            1,
        ),
        (
            "array-insert-arity",
            'local t={1,3} assert(select("#",table.insert(t,2,2))==0 and t[2]==2 and t[3]==3)',
            1,
        ),
        (
            "array-beyond-end",
            'local t={1,3} local ok,e=pcall(table.insert,t,4,4) assert(not ok and string.find(e,"position out of bounds"))',
            1,
        ),
        (
            "array-before-start",
            'local t={1,3} local ok,e=pcall(table.insert,t,0,4) assert(not ok and string.find(e,"position out of bounds"))',
            1,
        ),
        (
            "array-prepend",
            'local t={1,3} table.insert(t,1,7) assert(table.concat(t,",")=="7,1,3")',
            1,
        ),
        ("array-wrong-slot", "local t={1,3} table.insert(t,2,8) assert(t[2]==3)", 0),
        (
            "array-unpack-all",
            "local t={1,2,3} local a,b,c=table.unpack(t) assert(a==1 and b==2 and c==3)",
            1,
        ),
        (
            "array-unpack-holes",
            "local a,b,c=table.unpack({[0]=42,[2]=8},0,2) assert(a==42 and b==nil and c==8)",
            1,
        ),
        (
            "array-empty-range",
            'local t={1} local n=select("#",table.unpack(t,2,1)) assert(n==0)',
            1,
        ),
        (
            "array-nil-start",
            "local t={1} local a,b=table.unpack(t,nil,1) assert(a==1 and b==nil)",
            1,
        ),
        (
            "array-index-hook",
            "local t=setmetatable({},{__len=function() return 3 end, __index=function(a,k) return 7*k end}) local a,b,c=table.unpack(t) assert(a==7 and b==14 and c==21)",
            1,
        ),
        (
            "array-skip-first",
            "local t={1,2,3} local a={table.unpack(t,2)} assert(#a==2 and a[1]==2 and a[2]==3)",
            1,
        ),
        (
            "array-eight-results",
            "local t={1,2,3,4,5,6,7,8} local a={table.unpack(t)} assert(#a==8)",
            1,
        ),
        (
            "array-max-key",
            "local x=math.maxinteger local t={[x]=3} assert(table.unpack(t,x,x)==3)",
            1,
        ),
        (
            "array-min-key",
            "local x=math.mininteger local t={[x]=3} assert(table.unpack(t,x,x)==3)",
            1,
        ),
        (
            "array-explicit-bounds",
            "local n=0 local a,b=table.unpack(setmetatable({1,3},{__len=function() n=n+1 return 2 end}),1,1) assert(a==1 and b==nil and n==1)",
            1,
        ),
        (
            "array-excess-results",
            'local x=math.maxinteger local p,q=pcall(table.unpack,{},0,x) assert(not p and string.find(q,"too many results"))',
            1,
        ),
        ("array-wrong-arity", "local t={1,2,3} local a,b,c=table.unpack(t,1,2) assert(c==3)", 0),
        (
            "move-aliased",
            'local t={1,2,3,4,5} local t2=t local b=table.move(t,1,3,2,t2) assert(b==t and table.concat(b)=="11235")',
            1,
        ),
        (
            "move-independent",
            "local a={1,2,3,4} local b={} table.move(a,1,4,3,b) assert(b[3]==1 and b[6]==4 and b[1]==nil and #a==4)",
            1,
        ),
        (
            "move-backward",
            'local l="" local mt={__index=function(t,i) l=l.."r"..i return i end,__newindex=function(t,k,v) l=l.."w"..k end} local a=setmetatable({},mt) table.move(a,1,3,2) assert(l=="r3w4r2w3r1w2")',
            1,
        ),
        (
            "move-forward",
            'local l="" local mt={__index=function(t,i) l=l.."r"..i return i end,__newindex=function(t,k,v) l=l.."w"..k end} local a=setmetatable({},mt) local b=setmetatable({},mt) table.move(a,1,3,2,b) assert(l=="r1w2r2w3r3w4")',
            1,
        ),
        (
            "move-interrupted-read",
            "local n=0 local a=setmetatable({}, {__index=function(_,k)n=n+1 if k==2 then error(7) end return k end}) local b={} local s,e=pcall(table.move,a,1,4,2,b) assert(not s and e==7 and n==2 and b[2]==1 and b[3]==nil)",
            1,
        ),
        (
            "move-interrupted-write",
            "local n=0 local a=setmetatable({}, {__index=function(_,k)n=n+1 return k end}) local b=setmetatable({},{__newindex=function() error(9) end}) local s,e=pcall(table.move,a,1,3,2,b) assert(not s and e==9 and n==1)",
            1,
        ),
        (
            "move-nil-destination",
            "local a={1,2} local t=table.move(a,1,2,2,nil) assert(t==a and a[2]==1 and a[3]==2)",
            1,
        ),
        (
            "move-wrong-shift",
            "local a={1,2} local t=table.move(a,1,2,2,nil) assert(t==a and a[2]==2)",
            0,
        ),
        (
            "move-overflow",
            'local a={1,2} local s,e=pcall(table.move,a,1,2,math.maxinteger) assert(not s and string.find(e,"wrap around") and a[1]==1 and a[2]==2)',
            1,
        ),
        (
            "move-too-long",
            'local a={1,2} local s,e=pcall(table.move,a,math.mininteger,math.maxinteger,1) assert(not s and string.find(e,"too many") and a[1]==1)',
            1,
        ),
        (
            "move-reversed",
            "local a={1,2} local s,e=pcall(table.move,a,math.maxinteger,math.mininteger,1) assert(s and e==a and a[1]==1)",
            1,
        ),
        (
            "move-equivalent",
            'local l="" local mt={__eq=function() return true end,__index=function(t,i) l=l.."r"..i return i end,__newindex=function(t,k,v) l=l.."w"..k end} local a=setmetatable({},mt) local b=setmetatable({},mt) table.move(a,1,3,2,b) assert(l=="r3w4r2w3r1w2")',
            1,
        ),
        (
            "c-boundary-nested-sort",
            'local y=coroutine.wrap(function () coroutine.yield("one") return "two" end) local a={1,2} table.sort(a,function(a,b) assert(y()=="one") return a<b end) assert(y()=="two")',
            2,
        ),
        (
            "c-boundary-nested-xpcall",
            "local y=coroutine.wrap(function() assert(coroutine.isyieldable()) coroutine.yield(2) return 7 end) local s,e=xpcall(error,function() return y() end) assert(not s and e==2 and y()==7)",
            2,
        ),
        (
            "c-boundary-unpack-length",
            'local f=coroutine.wrap(function() local a={} setmetatable(a,{__len=function() return coroutine.yield(1) end}) local s,e=pcall(table.unpack,a) return s,e end) local ok,e=f() assert(not ok and string.find(e,"yield"))',
            1,
        ),
        (
            "c-boundary-move-read",
            'local f=coroutine.wrap(function() local a={} setmetatable(a,{__index=function() return coroutine.yield(1) end}) local s,e=pcall(table.move,a,1,1,2) return s,e end) local ok,e=f() assert(not ok and string.find(e,"yield"))',
            1,
        ),
        (
            "c-boundary-insert-length",
            "local f=coroutine.wrap(function() local a={} setmetatable(a,{__len=function() assert(not coroutine.isyieldable()) return 0 end}) table.insert(a,77) return a[1] end) assert(f()==77)",
            2,
        ),
        (
            "c-boundary-unpack-read",
            "local f=coroutine.wrap(function() local a={} setmetatable(a,{__len=function()return 1 end,__index=function() return coroutine.isyieldable() end}) return table.unpack(a) end) assert(f()==false)",
            1,
        ),
        (
            "c-boundary-explicit-thread",
            "local f=coroutine.wrap(function() local a={1,2} table.sort(a,function(x,y) assert(not coroutine.isyieldable((coroutine.running()))) return x<y end) return coroutine.isyieldable() end) assert(f())",
            2,
        ),
        ("format-empty", 'assert(string.format("")=="")', 1),
        ("format-percent", 'assert(string.format("a%%b")=="a%b")', 1),
        ("format-nil", 'assert(string.format("%s %s",nil,true)=="nil true")', 1),
        (
            "format-mixed",
            'assert(string.format("a%s/%i|%c%d",false,20,120,-32)=="afalse/20|x-32")',
            1,
        ),
        (
            "format-tostring",
            'local a={} local t=setmetatable(a,{__tostring=function(t) return "hello" end}) assert(string.format("%s",t)=="hello")',
            1,
        ),
        (
            "format-repeated",
            'local s="" for i=1,3 do s=string.format("%s(%d,%d)",s,i,10*i) end assert(s=="(1,10)(2,20)(3,30)")',
            1,
        ),
        ("format-computed", 'local fmt="%".."d" assert(string.format(fmt,-4)=="-4")', 1),
        (
            "format-missing",
            'local ok,e=pcall(string.format,"abc%s") assert(not ok and string.find(e,"no value"))',
            1,
        ),
        ("format-alias", 'local f=string.format assert(f("%s%%","hey")=="hey%")', 1),
        ("format-integral-float", 'local a=string.format("%d",3.0) assert(a=="3")', 1),
        (
            "format-fractional",
            'local ok,e=pcall(string.format,"%d",1.5) assert(not ok and string.find(e,"integer"))',
            1,
        ),
        ("format-wrong-text", 'assert(string.format("abc%d",17)=="xyz17")', 0),
        (
            "format-five-fields",
            'assert(string.format("%s%s%s%s%s","A","B","C","D","E")=="ABCDE")',
            1,
        ),
        ("format-extra", 'assert(string.format("%s","x",1,2)=="x")', 1),
        ("format-dangling", 'local ok,e=pcall(string.format,"abc%") assert(not ok)', 1),
        (
            "format-zero-bytes",
            'assert(string.format("\\0%s\\0","\\0\\0\\1")=="\\0\\0\\0\\1\\0")',
            1,
        ),
        ("format-characters", 'local s=string.format("%c%c",65,66) assert(s=="AB")', 1),
        (
            "rest-arity",
            'local function f(...t) return select("#",...), t.n end local n,x=f(1,nil,nil) assert(n==3 and x==3)',
            1,
        ),
        (
            "rest-grow",
            "local function f(...t) t.n=4 return ... end local a=table.pack(f(11)) assert(a.n==4 and a[1]==11 and a[4]==nil)",
            1,
        ),
        (
            "rest-shrink",
            "local function f(...t) t.n=1 return ... end local a=table.pack(f(11,12,13)) assert(a.n==1 and a[1]==11 and a[2]==nil)",
            1,
        ),
        (
            "rest-raw",
            "local function f(...t) setmetatable(t,{__index=error,__len=error}) return ... end local a=table.pack(f(1,nil,nil)) assert(a.n==3 and a[3]==nil)",
            1,
        ),
        (
            "rest-missing",
            'local function f(...t) t.n=nil return ... end local s,e=pcall(f,1) assert(not s and e:find("no proper"))',
            1,
        ),
        (
            "rest-float",
            'local function f(...t) t.n=1.0 return ... end local s,e=pcall(f,1) assert(not s and e:find("no proper"))',
            1,
        ),
        (
            "rest-negative",
            'local function f(...t) t.n=-1 return ... end local s,e=pcall(f,1) assert(not s and e:find("no proper"))',
            1,
        ),
        (
            "rest-zero",
            "local function f(...t) t.n=0 return ... end local a=table.pack(f(11)) assert(a.n==0 and a[1]==nil)",
            1,
        ),
        (
            "rest-wrong",
            "local function f(...t) return ... end local t=table.pack(f(1,nil,nil)) assert(t.n==1)",
            0,
        ),
        (
            "array-bad-destination",
            'local s,e=pcall(table.move,{},1,0,1,1) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-bad-source",
            'local s,e=pcall(table.move,"test",1,0,1) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-bad-text",
            'local s,e=pcall(table.move,{},1,0,1,"test") assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-insert-text",
            'local s,e=pcall(table.insert,"abc",2) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-insert-number",
            'local s,e=pcall(table.insert,11,2) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-unpack-text",
            'local t=table.pack(table.unpack("abc")) assert(t.n==3 and t[1]==nil and t[2]==nil and t[3]==nil)',
            1,
        ),
        (
            "array-unpack-number",
            'local s,e=pcall(table.unpack,12) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-remove-number",
            'local s,e=pcall(table.remove,1) assert(not s and e:find("table expected"))',
            1,
        ),
        (
            "array-order-boolean",
            'local s,e=pcall(table.sort,{1,false}) assert(not s and e:find("compare"))',
            1,
        ),
        (
            "array-order-mixed",
            'local s,e=pcall(table.sort,{3,"foo"}) assert(not s and e:find("compare"))',
            1,
        ),
        (
            "array-order-objects",
            'local s,e=pcall(table.sort,{{},{}}) assert(not s and e:find("compare"))',
            1,
        ),
        (
            "array-one-comparison",
            "local a={2,1} local n=0 table.sort(a,function(a,b)n=n+1 return a<b end) assert(n==1 and a[1]==1)",
            1,
        ),
        (
            "array-pair-order",
            "local a={1,2} local x=pcall(table.sort,a,function() return true end) assert(x and a[1]==2)",
            1,
        ),
        (
            "array-nonnumber",
            'local ok,e=pcall(string.format,"%d","abc") assert(not ok and e:find("number"))',
            1,
        ),
        (
            "array-numeric-string",
            'local ok,e=pcall(string.format,"%d","17") assert(ok and e=="17")',
            1,
        ),
        (
            "array-insert-proxy",
            "local a={13,27,42} local n=0 local t=setmetatable({},{__len=function() return #a end,__index=a,__newindex=function(_,k,v) n=n+1 a[k]=v end}) table.insert(t,2,70) assert(a[2]==70 and a[3]==27 and a[4]==42 and n==3)",
            1,
        ),
        (
            "remove-proxy",
            "local a={13,27,42} local n=0 local t=setmetatable({},{__len=function() return #a end,__index=a,__newindex=function(_,k,v) n=n+1 a[k]=v end}) assert(table.remove(t,1)==13 and a[1]==27 and a[2]==42 and a[3]==nil and n==3)",
            1,
        ),
        ("format-radix-1", 'assert(string.format("%x",255)=="ff")', 1),
        ("format-radix-2", 'assert(string.format("%X",4095)=="FFF")', 1),
        ("format-radix-3", 'assert(string.format("%X",1280)=="500")', 1),
        ("format-radix-4", 'assert(string.format("%x",-1)=="ffffffffffffffff")', 1),
        ("format-radix-5", 'assert(string.format("%o",-1)=="1777777777777777777777")', 1),
        ("format-radix-6", 'assert(string.format("%o",10)=="12")', 1),
        ("format-radix-7", 'assert(string.format("%x",0.0)=="0")', 1),
        ("format-radix-8", 'assert(string.format("%u",0)=="0")', 1),
        ("format-radix-9", 'assert(string.format("%u",123)=="123")', 1),
        ("format-radix-10", 'assert(string.format("%u",-1)=="18446744073709551615")', 1),
        (
            "format-radix-11",
            'assert(string.format("%u",math.mininteger)=="9223372036854775808")',
            1,
        ),
        ("format-radix-12", 'assert(string.format("%u/%X/%o",100,200,300)=="100/C8/454")', 1),
        ("format-radix-13", 'assert(string.format("%x",math.maxinteger)=="7fffffffffffffff")', 1),
        ("format-radix-14", 'assert(string.format("%x",math.mininteger)=="8000000000000000")', 1),
        ("format-radix-15", 'assert(string.format("%X",255)=="ff")', 0),
        ("format-radix-16", 'assert(string.format("%o",-1)=="-1")', 0),
        ("format-radix-17", 'assert(string.format("%u",-1)=="-1")', 0),
        ("format-width-1", 'assert(string.format("%.s",true)=="")', 1),
        ("format-width-2", 'assert(string.format("%.2s","ABC")=="AB")', 1),
        ("format-width-3", 'assert(string.format("%-4s","hi")=="hi  ")', 1),
        ("format-width-4", 'assert(string.format("%3s","a")=="  a")', 1),
        ("format-width-5", 'assert(string.format("%3c",97)=="  a")', 1),
        ("format-width-6", 'assert(string.format("%-2c",65)=="A ")', 1),
        ("format-width-7", 'assert(string.format("%03X",255)=="0FF")', 1),
        ("format-width-8", 'assert(string.format("%08x",10)=="0000000a")', 1),
        ("format-width-9", 'assert(string.format("%05d",20)=="00020")', 1),
        ("format-width-10", 'assert(string.format("%-.3s",false)=="fal")', 1),
        ("format-width-11", 'assert(string.format("%6.3s",true)=="   tru")', 1),
        ("format-width-12", 'assert(string.format("%02x",16)=="10")', 1),
        ("format-width-13", 'assert(string.format("%10s","abcdefghijk")=="abcdefghijk")', 1),
        ("format-width-14", 'assert(string.format("%2s","xxx")=="xx")', 0),
        ("format-width-15", 'assert(string.format("%.2s","ABC")=="ABC")', 0),
        ("format-modifiers-1", 'assert(string.format("%+05d",20)=="+0020")', 1),
        ("format-modifiers-2", 'assert(string.format("%+05d",-20)=="-0020")', 1),
        ("format-modifiers-3", 'assert(string.format("%05d",-20)=="-0020")', 1),
        ("format-modifiers-4", 'assert(string.format("% 05d",20)==" 0020")', 1),
        ("format-modifiers-5", 'assert(string.format("%-4d",42)=="42  ")', 1),
        ("format-modifiers-6", 'assert(string.format("%#X",10)=="0XA")', 1),
        ("format-modifiers-7", 'assert(string.format("%#o",8)=="010")', 1),
        ("format-modifiers-8", 'assert(string.format("%#x",0)=="0")', 1),
        ("format-modifiers-9", 'assert(string.format("%#.3o",9)=="011")', 1),
        ("format-modifiers-10", 'assert(string.format("%#08x",10)=="0x00000a")', 1),
        ("format-modifiers-11", 'assert(string.format("%-3.1s","test")=="t  ")', 1),
        ("format-modifiers-12", 'assert(string.format("%.0d",0)=="")', 1),
        ("format-modifiers-13", 'assert(string.format("%2.5d",-100)=="-00100")', 1),
        ("format-modifiers-14", 'assert(string.format("%03d",12345)=="12345")', 1),
        ("format-modifiers-15", 'assert(string.format("%+.3d",7)=="+007")', 1),
        ("format-modifiers-16", 'assert(string.format("%+d",7)=="+7")', 1),
        ("format-modifiers-17", 'assert(string.format("%010d",23)=="0000000023")', 1),
        (
            "format-modifiers-18",
            'local s,e=pcall(string.format,"%.1c",11) assert(not s and e:find("invalid conversion"))',
            1,
        ),
        (
            "format-modifiers-19",
            'local s,e=pcall(string.format,"%0s","hello") assert(not s and e:find("invalid conversion"))',
            1,
        ),
        (
            "format-modifiers-20",
            'local s,e=pcall(string.format,"%t",true) assert(not s and e:find("invalid conversion"))',
            1,
        ),
        (
            "format-modifiers-21",
            'local s,e=pcall(string.format,"%2s","a\\0b") assert(not s and e:find("contains zeros"))',
            1,
        ),
        ("format-modifiers-22", 'assert(string.format("%+05d",-20)=="00-20")', 0),
        ("format-modifiers-23", 'assert(string.format("%#x",0)=="0x0")', 0),
        (
            "format-identity-bits-1",
            'local p=string.format local t={} assert(p("%p",t)==p("%p",t) and p("%p",{})~=p("%p",t))',
            1,
        ),
        (
            "format-identity-bits-2",
            'local p=string.format local s="a".."b" assert(p("%p",s)==p("%p","ab"))',
            1,
        ),
        (
            "format-identity-bits-3",
            'local p=string.format local s=string.rep("abc",30) assert(p("%p",s)~=p("%p",string.rep("abc",30)))',
            1,
        ),
        (
            "format-identity-bits-4",
            'local t=string.format("%p","abc") collectgarbage() assert(string.format("%p", "a".."bc")==t)',
            1,
        ),
        ("format-identity-bits-5", 'assert(string.format("%p",nil)=="(null)")', 1),
        (
            "format-identity-bits-6",
            'local p=string.format assert(p("%p",print)~=p("%p",assert))',
            1,
        ),
        ("format-identity-bits-7", 'local p=string.format assert(p("%p",1.25)=="(null)")', 1),
        ("format-identity-bits-8", 'local p=string.format assert(p("%p",false)==p("%p",{}))', 0),
        (
            "format-identity-bits-9",
            'local p=string.format local t={} assert(p("%p",t)~=p("%p",t))',
            0,
        ),
        ("format-identity-bits-10", "assert((2^52 | 0)==4503599627370496)", 1),
        ("format-identity-bits-11", "assert((9.0 & 15)==9)", 1),
        ("format-identity-bits-12", "assert((~1.0)==-2)", 1),
        ("format-identity-bits-13", "assert((1.0 << 3)==8)", 1),
        ("format-identity-bits-14", "assert((9.0 & 15)==8)", 0),
        (
            "format-identity-bits-15",
            "local ok,e=pcall(function() return 1.5 | 1 end) assert(not ok)",
            1,
        ),
        ("format-quoting-conversion-1", 'assert(string.format("%q","ab")==\'"ab"\')', 1),
        ("format-quoting-conversion-2", 'assert(string.format("%q","\\\\")==\'"\\\\\\\\"\')', 1),
        ("format-quoting-conversion-3", 'assert(string.format("%q","\\0")==\'"\\\\0"\')', 1),
        (
            "format-quoting-conversion-4",
            'assert(string.format("%q","\\1".."3")==\'"\\\\0013"\')',
            1,
        ),
        (
            "format-quoting-conversion-5",
            'assert(string.format("%q","\\b\\r\\t")==\'"\\\\8\\\\13\\\\9"\')',
            1,
        ),
        ("format-quoting-conversion-6", 'assert(string.format("%q",\'a"b\')==\'"a\\\\"b"\')', 1),
        ("format-quoting-conversion-7", 'assert(string.format("%q",false)=="false")', 1),
        ("format-quoting-conversion-8", 'assert(string.format("%q",nil)=="nil")', 1),
        (
            "format-quoting-conversion-9",
            'assert(string.format("%q",math.mininteger)=="0x8000000000000000")',
            1,
        ),
        ("format-quoting-conversion-10", 'assert(string.format("%q",-21)=="-21")', 1),
        (
            "format-quoting-conversion-11",
            'local ok,e=pcall(string.format,"%q",{}) assert(not ok and e:find("no literal"))',
            1,
        ),
        ("format-quoting-conversion-12", 'assert(string.format("%q","\\0")==\'"\\\\000"\')', 0),
        ("format-quoting-conversion-13", 'assert(string.format("%q","\\1".."3")==\'"\\\\13"\')', 0),
        (
            "format-quoting-conversion-14",
            'local ok,e=pcall(string.format,"%"..string.rep("0",22).."d",17) assert(not ok and e:find("too long"))',
            1,
        ),
        (
            "format-quoting-conversion-15",
            'local ok,e=pcall(string.format,"%"..string.rep("0",21).."d",17) assert(ok and e=="17")',
            1,
        ),
        (
            "format-quoting-conversion-16",
            'local ok,e=pcall(string.format,"%1."..string.rep("0",21).."d",17) assert(not ok and e:find("too long"))',
            1,
        ),
        ("format-quoting-conversion-17", 'assert(string.format("%c%c",-1,257)=="\\255\\1")', 1),
        (
            "format-quoting-conversion-18",
            "local ok=pcall(function() return 1 & 1.5 end) assert(not ok)",
            1,
        ),
        ("format-quoting-conversion-19", 'assert(3.0>>0==3 and math.type(3.0>>0)=="integer")', 1),
    ]:
        fuel = 32768 if name in {"repeat-format-24", "repeat-format-25"} else 8192
        check(name, src, count, status=RETURNED if count else FAILED, fuel=fuel)

    for name, src, count, status, fuel in [
        ("fixed-integer-default", 'assert(string.format("%f",7)=="7.000000")', 1, RETURNED, 8192),
        (
            "fixed-default-fraction",
            'assert(string.format("%f",10.3)=="10.300000")',
            1,
            RETURNED,
            8192,
        ),
        ("fixed-half-down", 'assert(string.format("%.0f",0.5)=="0")', 1, RETURNED, 8192),
        ("fixed-half-up", 'assert(string.format("%.0f",1.5)=="2")', 1, RETURNED, 8192),
        ("fixed-half-even", 'assert(string.format("%.0f",2.5)=="2")', 1, RETURNED, 8192),
        ("fixed-negative-even", 'assert(string.format("%.0f",-2.5)=="-2")', 1, RETURNED, 8192),
        ("fixed-exact-eighth", 'assert(string.format("%.2f",0.125)=="0.12")', 1, RETURNED, 8192),
        (
            "fixed-exact-three-eighths",
            'assert(string.format("%.2f",0.375)=="0.38")',
            1,
            RETURNED,
            8192,
        ),
        (
            "fixed-negative-eighth",
            'assert(string.format("%.2f",-0.375)=="-0.38")',
            1,
            RETURNED,
            8192,
        ),
        (
            "fixed-negative-quarter",
            'assert(string.format("%.1f",-0.25)=="-0.2")',
            1,
            RETURNED,
            8192,
        ),
        (
            "fixed-one-three-quarters",
            'assert(string.format("%.1f",1.75)=="1.8")',
            1,
            RETURNED,
            8192,
        ),
        ("fixed-alternate", 'assert(string.format("%#.0f",25)=="25.")', 1, RETURNED, 8192),
        ("fixed-zero-padding", 'assert(string.format("%05.0f",1.5)=="00002")', 1, RETURNED, 8192),
        (
            "fixed-signed-padding",
            'assert(string.format("%+08.2f",0.75)=="+0000.75")',
            1,
            RETURNED,
            8192,
        ),
        (
            "fixed-space-sign",
            'assert(string.format("% 08.2f",0.75)==" 0000.75")',
            1,
            RETURNED,
            8192,
        ),
        (
            "fixed-left-align",
            'assert(string.format("%-8.2f",-0.75)=="-0.75   ")',
            1,
            RETURNED,
            8192,
        ),
        ("fixed-three-places", 'assert(string.format("%+.3f",1.789)=="+1.789")', 1, RETURNED, 8192),
        ("fixed-carry", 'assert(string.format("%.2f",1.999)=="2.00")', 1, RETURNED, 8192),
        ("fixed-tiny", 'assert(string.format("%.2f",0.004)=="0.00")', 1, RETURNED, 8192),
        ("fixed-negative-zero", 'assert(string.format("%.2f",-0.004)=="-0.00")', 1, RETURNED, 8192),
        ("fixed-large", 'assert(string.format("%.3f",12345)=="12345.000")', 1, RETURNED, 8192),
        ("fixed-coerce", 'assert(string.format("%.5f","3.25")=="3.25000")', 1, RETURNED, 8192),
        (
            "fixed-max-precision",
            'assert(string.format("%.99f",3.25)=="3.25"..string.rep("0",97))',
            1,
            RETURNED,
            8192,
        ),
        ("fixed-wrong-even", 'assert(string.format("%.0f",2.5)=="3")', 0, FAILED, 8192),
        ("fixed-wrong-up", 'assert(string.format("%.2f",0.375)=="0.37")', 0, FAILED, 8192),
        ("fixed-wrong-default", 'assert(string.format("%f",10.3)=="10.30000")', 0, FAILED, 8192),
        ("fixed-lower-tenth", 'assert(string.format("%.1f",0.15)=="0.1")', 1, RETURNED, 8192),
        ("fixed-lower-hundredth", 'assert(string.format("%.2f",2.675)=="2.67")', 1, RETURNED, 8192),
        (
            "format-literal",
            'local s=string.format("  return function(x,y) return x %s y end  ","+") assert(s=="  return function(x,y) return x + y end  ")',
            1,
            RETURNED,
            8192,
        ),
        (
            "format-literal-nested",
            'local a=setmetatable({},{__tostring=function() return string.format("(%d)",2) end}) assert(string.format("a%sb%d!",a,3)=="a(2)b3!")',
            1,
            RETURNED,
            8192,
        ),
        (
            "format-literal-wrong",
            'assert(string.format("abc%sdef%sghi","7","8")=="abc8def7ghi")',
            0,
            FAILED,
            8192,
        ),
        ("random-single", "local x,y=math.randomseed(7) assert(x==7 and y==0)", 1, RETURNED, 8192),
        (
            "random-signed",
            "local x,y=math.randomseed(-10,235) assert(x==-10 and y==235)",
            1,
            RETURNED,
            8192,
        ),
        (
            "random-default",
            'local x,y=math.randomseed() assert(math.type(x)=="integer" and math.type(y)=="integer")',
            1,
            RETURNED,
            8192,
        ),
        (
            "random-known-word",
            "math.randomseed(1007) assert(math.random(0)==0x7a7040a5a323c9d6)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-wrong-word",
            "math.randomseed(1007) assert(math.random(0)==0x7a7040a5a323c9d5)",
            0,
            FAILED,
            32768,
        ),
        (
            "random-repeat",
            "local x,y=math.randomseed() local a=math.random(0) math.randomseed(x,y) assert(a==math.random(0))",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-successive",
            "math.randomseed(-100,35) local x=math.random(0) local y=math.random(0) assert(x~=y)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-changed-second",
            "math.randomseed(10,13) local x=math.random(0) math.randomseed(10,14) assert(math.random(0)~=x)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-zero",
            "math.randomseed(0,0) local x=math.random(0) math.randomseed(0,0) assert(math.random(0)==x)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-float",
            'math.randomseed(1007) assert(math.type(math.random())=="float")',
            1,
            RETURNED,
            32768,
        ),
        (
            "random-fractional",
            "local ok=pcall(math.randomseed,1.5) assert(not ok)",
            1,
            RETURNED,
            8192,
        ),
        (
            "random-both-bounds",
            "math.randomseed(1007) assert(math.random(1,8)==7)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-upper-bound",
            "math.randomseed(1007) assert(math.random(16)==7)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-negative",
            "math.randomseed(1007) assert(math.random(-8,-1)==-2)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-singleton",
            "math.randomseed(1007) assert(math.random(5,5)==5)",
            1,
            RETURNED,
            32768,
        ),
        (
            "random-retry",
            "math.randomseed(1007) local n=math.random(4,8) assert(n>=4 and n<=8)",
            1,
            RETURNED,
            8192,
        ),
        (
            "random-retry-wrong",
            "math.randomseed(1007) local n=math.random(4,8) assert(n<4 or n>8)",
            0,
            FAILED,
            8192,
        ),
        (
            "random-empty",
            "math.randomseed(1007) local ok=pcall(math.random,8,2) assert(not ok)",
            1,
            RETURNED,
            32768,
        ),
        (
            "gsub-id-no-match",
            'local s=string.rep("a",41) local r,n=string.gsub(s,"z","b",1) assert(n==0) assert(s==r) assert(string.format("%p",s)==string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-absent",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".",{},1) assert(n==1) assert(s==r) assert(string.format("%p",s)==string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-nil",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".",function(x) return nil end,1) assert(n==1) assert(s==r) assert(string.format("%p",s)==string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-false",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".",function(x) return false end,1) assert(n==1) assert(s==r) assert(string.format("%p",s)==string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-unchanged-bytes",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".",function(x) return x end,1) assert(n==1) assert(s==r) assert(string.format("%p",s)~=string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-mapped",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".",{a="a"},1) assert(n==1) assert(s==r) assert(string.format("%p",s)~=string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-template",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".","%0",1) assert(n==1) assert(s==r) assert(string.format("%p",s)~=string.format("%p",r))',
            3,
            RETURNED,
            8192,
        ),
        (
            "gsub-id-wrong-identity",
            'local s=string.rep("a",41) local r,n=string.gsub(s,".", {},1) assert(n==1) assert(s==r) assert(string.format("%p",s)~=string.format("%p",r))',
            2,
            FAILED,
            8192,
        ),
        ("binary-order-1", "assert(0x1p-20 > 0 and 0x1p-20 <= 1)", 1, RETURNED, 32768),
        ("binary-order-2", "assert(-0x1p-20 < 0 and -0x1p-20 >= -1)", 1, RETURNED, 32768),
        (
            "binary-order-3",
            "assert(0 <= 0x1000000000001p-50 and 1 > 0x1000000000001p-50)",
            1,
            RETURNED,
            32768,
        ),
        (
            "binary-order-4",
            "assert(0x1000000000001p-47 > 2 and 0x1000000000001p-47 < 3)",
            1,
            RETURNED,
            32768,
        ),
        (
            "binary-order-5",
            "assert(-0x1000000000001p-47 < -2 and -0x1000000000001p-47 > -3)",
            1,
            RETURNED,
            32768,
        ),
        ("binary-order-6", "assert(0x1p-90 < 0)", 0, FAILED, 32768),
        ("binary-order-7", "assert(0x1p-120 == 0x2p-121)", 1, RETURNED, 32768),
        ("binary-order-8", "assert(-0x1p-120 == -0x2p-121)", 1, RETURNED, 32768),
        ("binary-order-9", "assert(not (-0x1p-120 == 0x2p-121))", 1, RETURNED, 32768),
        ("binary-order-10", "assert(0x1p-120 <= 0)", 0, FAILED, 32768),
        ("binary-order-11", "assert(-0x1p-120 >= 0)", 0, FAILED, 32768),
        ("binary-order-12", "assert(1 < 0x1p-120)", 0, FAILED, 32768),
        ("binary-order-13", "assert(-1 > -0x1p-120)", 0, FAILED, 32768),
        (
            "draw-1",
            "math.randomseed(1007) local r=math.random() assert(r>0 and r<1)",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-3",
            "math.randomseed(12,56) local x=math.random() math.randomseed(12,56) assert(x==math.random())",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-4",
            "math.randomseed(1007) assert(math.random(0)==0x7a7040a5a323c9d6 and math.random(0)~=0x7a7040a5a323c9d6)",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-5",
            "local x=math.random(0) local a,b=math.randomseed() local y=math.random(0) math.randomseed(a,b) assert(y==math.random(0))",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-6",
            "math.randomseed(1007) assert(math.random(math.mininteger,math.maxinteger)==0xfa7040a5a323c9d6)",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-7",
            "math.randomseed(1007) local ok=pcall(math.random, -1) assert(not ok)",
            1,
            RETURNED,
            32768,
        ),
        (
            "draw-8",
            "math.randomseed(1007) local ok=pcall(math.random, 0.75) assert(not ok)",
            1,
            RETURNED,
            32768,
        ),
        ("draw-9", "math.randomseed(1007) assert(math.random(4,8)~=10)", 1, RETURNED, 32768),
        (
            "draw-10",
            "local x=math.random(0) local y=math.random(0) assert(x~=y)",
            1,
            RETURNED,
            32768,
        ),
    ]:
        check(name, src, count, status=status, fuel=fuel)

    check(
        "pack-sparse-holes",
        "local t=table.pack(1,nil,3) t[14]=14 local z=table.pack(table.unpack(t,1,16)) assert(z[1]==1 and z[2]==nil and z[14]==14 and z.n==16)",
        1,
        fuel=32768,
    )
    check(
        "pack-sparse-offset",
        "local t={[4]=7,[23]=99} local z=table.pack(0,table.unpack(t,4,23)) assert(z[1]==0 and z[2]==7 and z[21]==99 and z.n==21)",
        1,
        fuel=32768,
    )
    check(
        "spread-front",
        "local t={[1]=8,[5]=9,[12]=18,[19]=2} local function u(a,b,c,...) return a,b,c,table.pack(...) end local a,b,c,z=u(1,2,table.unpack(t,1,20)) assert(a==1 and b==2 and c==8 and z.n==19 and z[4]==9 and z[11]==18 and z[18]==2)",
        1,
        fuel=32768,
    )
    check(
        "spread-index-once",
        "local n=0 local t=setmetatable({},{__index=function(_,k) n=n+1 assert(k==n) return k end}) local z=table.pack(table.unpack(t,1,21)) assert(z.n==21 and n==21 and z[20]==20)",
        22,
        fuel=32768,
    )
    check(
        "spread-index-fail",
        "local t=setmetatable({},{__index=function(_,k) if k>13 then error('boom') end return k end}) assert(not pcall(table.unpack,t,1,20))",
        1,
        fuel=32768,
    )
    check(
        "spread-return-fixed",
        "local t={[1]=21,[12]=45} local function u(...) return select('#',...),... end assert(u(table.unpack(t,1,12))==12)",
        1,
        fuel=32768,
    )
    check(
        "spread-nine",
        "local t={[1]=12,[9]=24} local function u(...) return select('#',...) end assert(u(table.unpack(t,1,9))==9)",
        1,
        fuel=32768,
    )
    check(
        "spread-fifteen",
        "local t={[1]=12,[15]=24} local function u(...) return select('#',...) end assert(u(table.unpack(t,1,15))==15)",
        1,
        fuel=32768,
    )
    check(
        "spread-truncate",
        "local t={[1]=12,[15]=24} local z=table.pack(table.unpack(t,1,15),20) assert(z.n==2 and z[1]==12 and z[2]==20)",
        1,
        fuel=32768,
    )
    check(
        "spread-locals",
        "local t={[1]=12,[15]=24} local a,b=table.unpack(t,1,15) assert(a==12 and b==nil)",
        1,
        fuel=32768,
    )
    check(
        "spread-constructor",
        "local t={[1]=12,[15]=24} local z={7,table.unpack(t,1,15)} assert(z[1]==7 and z[2]==12 and z[16]==24)",
        1,
        fuel=32768,
    )
    check(
        "spread-wrong-n",
        "local t={[1]=12,[15]=24} local z=table.pack(table.unpack(t,1,15)) assert(z.n==14)",
        0,
        status=FAILED,
        fuel=32768,
    )
    check(
        "spread-min-leading",
        "local t={} for i=1,23 do t[i]=i end assert(math.min(0,table.unpack(t))==0)",
        1,
        fuel=32768,
    )
    check(
        "spread-max",
        "local t={} for i=1,23 do t[i]=i end assert(math.max(table.unpack(t))==23)",
        1,
        fuel=32768,
    )
    check(
        "spread-max-leading",
        "local t={} for i=1,23 do t[i]=i end assert(math.max(-4,table.unpack(t))==23)",
        1,
        fuel=32768,
    )
    check(
        "spread-min-twelve",
        "local t={} for i=1,12 do t[i]=i end assert(math.min(table.unpack(t))==1)",
        1,
        fuel=32768,
    )
    check(
        "spread-max-twelve",
        "local t={} for i=1,12 do t[i]=i end assert(math.max(55,table.unpack(t))==55)",
        1,
        fuel=32768,
    )
    check(
        "spread-select",
        "local t={} for i=1,15 do t[i]=i end assert(select(13,table.unpack(t))==13)",
        1,
        fuel=32768,
    )
    check(
        "spread-prepend-return",
        "local t={[1]=8,[5]=9,[12]=18,[19]=2} local function u(...) return 98,99,... end local z=table.pack(u(table.unpack(t,1,20))) assert(z.n==22 and z[1]==98 and z[2]==99 and z[3]==8 and z[21]==2)",
        1,
        fuel=32768,
    )
    check(
        "spread-protected",
        "local t={[1]=8,[5]=9,[12]=18,[19]=2} local z=table.pack(pcall(table.unpack,t,1,20)) assert(z.n==21 and z[1]==true and z[2]==8 and z[20]==2)",
        1,
        fuel=32768,
    )
    check(
        "spread-protected-twelve",
        "local t={[1]=8,[5]=9,[12]=18} local z=table.pack(pcall(table.unpack,t,1,12)) assert(z.n==13 and z[1]==true and z[2]==8 and z[13]==18)",
        1,
        fuel=32768,
    )
    check(
        "spread-select-twelve",
        "local t={[1]=8,[5]=9,[12]=18} local z=table.pack(select(8,table.unpack(t,1,12))) assert(z.n==5 and z[5]==18)",
        1,
        fuel=32768,
    )
    check(
        "spread-negative",
        "local t={[1]=8,[5]=9,[12]=18} local z=table.pack(select(-3,table.unpack(t,1,12))) assert(z.n==3 and z[3]==18)",
        1,
        fuel=32768,
    )
    check(
        "spread-zero",
        "local t={[1]=8,[5]=9,[12]=18} local z=table.pack(select(0,table.unpack(t,1,12))) assert(false)",
        0,
        status="runtime-error",
        fuel=32768,
    )
    check(
        "spread-over-end",
        "local t={[1]=8,[5]=9,[12]=18} local z=table.pack(select(18,table.unpack(t,1,12))) assert(z.n==0)",
        1,
        fuel=32768,
    )
    check(
        "spread-invalid-negative",
        "local t={} local function f(...) return select(-20,...) end assert(not pcall(function() f(table.unpack(t,1,16)) end))",
        1,
        fuel=32768,
    )
    check(
        "spread-invalid-zero",
        "local t={} local function f(...) return select(0,...) end assert(not pcall(function() f(table.unpack(t,1,16)) end))",
        1,
        fuel=32768,
    )
    check(
        "spread-echo",
        "local t={} for i=1,16 do t[i]=i end local function f(a,...) return a,... end local z=table.pack(f(table.unpack(t))) assert(z.n==16 and z[1]==1 and z[16]==16)",
        1,
        fuel=32768,
    )
    check(
        "spread-32",
        "local t={} for i=1,32 do t[i]=i end local function f(a,b,c,...) return a+b+c,select('#',...) end local a,b=f(table.unpack(t)) assert(a==6 and b==29)",
        1,
        fuel=32768,
    )
    check(
        "spread-40",
        "local t={} for i=1,40 do t[i]=i end local function f(a,b,c,...) return a+b+c,select('#',...) end local a,b=f(table.unpack(t)) assert(a==6 and b==37)",
        1,
        fuel=32768,
    )
    check(
        "spread-shift-10000",
        "local function u(a,b,...t) assert(a==10 and b==nil and t[1]==20 and t.n==9998 and t[9998]==30) end local function g(...t) t.n=10000 t[1]=10 t[3]=20 t[10000]=30 return u(...) end g()",
        1,
        fuel=32768,
    )
    check(
        "spread-forward-10000",
        "local function f(...t) t.n=10000 return ... end local function g(...t) assert(t.n==10000) end g(f())",
        1,
        fuel=32768,
    )
    check(
        "spread-prefix-10000",
        "local function f(...t) t.n=10000 return ... end local function g(a,...t) assert(a==1 and t.n==10000) end g(1,f())",
        1,
        fuel=32768,
    )
    check(
        "spread-prefix-twelve",
        "local function f(a,b,...t) assert(a==1 and b==2 and t.n==10 and t[1]==3 and t[10]==12) end local t={} for i=1,12 do t[i]=i end f(table.unpack(t))",
        1,
        fuel=32768,
    )
    check(
        "vararg-entry-writable",
        "local function f (...t) t[1]=7 return ... end assert(f(5)==7)",
        1,
        fuel=32768,
    )
    check(
        "vararg-inner-shadow",
        "local function f (...t) do local t={} t=7 assert(t==7) end return ... end assert(f(5)==5)",
        2,
        fuel=32768,
    )
    check(
        "vararg-captured-write",
        "local function f (...t) return function() t=1 end end",
        0,
        "syntax.error.const",
        REJECTED,
        fuel=32768,
    )
    check(
        "vararg-local-shadow",
        "local function f (...t) local t=1 t=4 return t end assert(f()==4)",
        1,
        fuel=32768,
    )
    check(
        "local-eight",
        "local a,b,c,d,e,f,g,h=1,nil,3,4,5,6,7,8 assert(a==1 and b==nil and c==3 and d==4 and e==5 and f==6 and g==7 and h==8)",
        1,
        fuel=32768,
    )
    check(
        "local-missing",
        "local a,b,c,d,e,f,g,h=1,2,3 assert(a==1 and b==2 and c==3 and d==nil and h==nil)",
        1,
        fuel=32768,
    )
    check(
        "local-excess",
        "local t={[1]=11,[8]=3,[10]=28} local a,b,c,d,e,f,g,h=table.unpack(t,1,10) assert(a==11 and b==nil and h==3)",
        1,
        fuel=32768,
    )
    check(
        "local-spread",
        "local t={[1]=1,[8]=8,[14]=14} local a,b,c,d,e,f,g,h=table.unpack(t,1,14) assert(a==1 and h==8)",
        1,
        fuel=32768,
    )
    check(
        "local-prepend",
        "local a,b,c,d,e,f,g,h=1,table.unpack({2,3,4,5,6,7,8}) assert(a==1 and h==8)",
        1,
        fuel=32768,
    )
    check(
        "vararg-param-shadow",
        "local function f(...x) local function g(x) x=1 return x end return g() end assert(f()==1)",
        1,
        fuel=32768,
    )
    check(
        "vararg-assigned-first",
        "local function f(...x) x,y={},1 end",
        0,
        "syntax.error.const",
        REJECTED,
        fuel=32768,
    )
    check(
        "vararg-assigned-last",
        "local function f(...x) y,x=1,{} end",
        0,
        "syntax.error.const",
        REJECTED,
        fuel=32768,
    )

    check(
        "load-diagnostic-1",
        "local f,e=load([[return 'oh\\p']]) assert(f==nil and e:find([[near ''oh\\p']],1,true))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-2",
        'local f,e=load([[return "ab\\x4!"]]) assert(f==nil and e:find([[near \'"ab\\x4!\']],1,true))',
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-3",
        "local f,e=load([[return '\\999q']]) assert(f==nil and e:find([[near ''\\999q']],1,true))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-4",
        "local f,e=load([[return 'a\\u{A?']]) assert(f==nil and e:find([[near ''a\\u{A?']],1,true))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-5",
        "local f,e=load([[return '\\u{80000000}']]) assert(f==nil and e:find([[near ''\\u{80000000']],1,true))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-6",
        "local f,e=load([[return 'a\\u99']]) assert(f==nil and e:find([[missing '{']],1,true))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-7",
        "local f,e=load([[return 'b\\u{7fffffff}']]) assert(f()=='b'..utf8.char(2147483647))",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-8",
        "local f,e=load([[return '\\400x']]) assert(f==nil and e:find([[near ''\\400y']],1,true))",
        0,
        status=FAILED,
        fuel=32768,
    )
    check(
        "load-diagnostic-9",
        "local f,e=load([[return '\\x4x']]) assert(f==nil and e:find([[near ''\\x4']],1,true))",
        0,
        status=FAILED,
        fuel=32768,
    )
    check(
        "load-diagnostic-10",
        "local f,e=load([[return '\\u{3d']]) assert(f==nil and e:find([[near ''\\u{3D'']],1,true))",
        0,
        status=FAILED,
        fuel=32768,
    )
    check(
        "load-diagnostic-11",
        "local a=load('global n return n',nil,'t',{n=30}) local b=load('global n return n',nil,'t',{n=40}) assert(a()==30 and b()==40 and n==nil)",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-12",
        "local f=load('local _ENV={v=19} do local _ENV={v=90} global v end global v return v',nil,'t',{v=5}) assert(f()==19)",
        1,
        fuel=32768,
    )
    check(
        "load-diagnostic-13",
        "local f=load([[local _ENV={v=31} global v return function() return v end]],nil,'t',{v=44}) local h=f() collectgarbage() assert(h()==31)",
        1,
        fuel=32768,
    )

    # A loaded chunk owns its binding. The default table remains shared,
    # including when only the dynamic source refers to the environment.
    check("load-root-base-field", 'assert(load("return _ENV.assert")()==assert)', 1)
    check("load-root-version", 'assert(load("return _ENV._VERSION")()==_VERSION)', 1)
    check("load-root-identity", 'local f=load("return _ENV") assert(f()==_G)', 1, fuel=8192)
    check(
        "load-root-default-table",
        'local f=load("return _ENV") local g=load("return _ENV") assert(f()==g())',
        1,
    )
    check(
        "load-root-upvalue-ids",
        'local f=load("return _ENV") local g=load("return _ENV") assert(debug.upvalueid(f,1)~=debug.upvalueid(g,1))',
        1,
        fuel=8192,
    )
    check(
        "load-root-setupvalue",
        'local f=load("return _ENV") local g=load("return _ENV") local x={} assert(debug.setupvalue(f,1,x)=="_ENV" and f()==x and g()==_G)',
        1,
        fuel=8192,
    )
    check(
        "load-root-getupvalue",
        'local f=load("return _ENV") local k,v=debug.getupvalue(f,1) assert(k=="_ENV" and v==_G)',
        1,
        fuel=8192,
    )
    check(
        "load-root-child-cell",
        'local f=load("return function() return _ENV end") local g=f() assert(debug.upvalueid(f,1)==debug.upvalueid(g,1))',
        1,
        fuel=8192,
    )
    check(
        "load-root-child-write",
        'local f=load("_ENV={} return _ENV") local g=load("return _ENV") assert(f()~=g() and g()==_G)',
        1,
        fuel=8192,
    )
    check("load-root-nil", 'local f=load("return _ENV",nil,"t",nil) assert(f()==nil)', 1)
    check("load-root-false", 'local f=load("return _ENV",nil,"t",false) assert(f()==false)', 1)
    check(
        "load-root-live-globals",
        'local f=load("return x") x=2 assert(f()==2) x=3 assert(f()==3)',
        2,
    )
    check(
        "load-root-child-reads",
        'local f=load("return function() return _ENV end") local g=f() local x={} debug.setupvalue(f,1,x) assert(g()==x)',
        1,
        fuel=8192,
    )
    check(
        "load-root-child-writes",
        'local f=load("return function() return x end") local g=f() x=3 assert(g()==3) debug.setupvalue(f,1,{x=8}) assert(g()==8 and x==3)',
        2,
        fuel=8192,
    )
    check(
        "load-root-gc", 'local f=load("return _ENV") collectgarbage() assert(f()==_G)', 1, fuel=8192
    )
    check(
        "load-root-nondefault",
        'local f=load("return _ENV",nil,"t",{}) assert(f()~=_G)',
        1,
        fuel=8192,
    )
    check(
        "load-root-separate-loaded",
        'local f=load("local a=2 return a") assert(f()==2) assert(load("local a=2 return a")()==2)',
        2,
    )
    check(
        "load-root-literal-reused",
        'local s="return 3+7" for k=1,3 do assert(load(s)()==10 and s=="return 3+7") end',
        3,
        fuel=8192,
    )
    check(
        "load-root-captured-source",
        'local s="return 6" local function a() return load(s) end assert(a()()==6 and a()()==6)',
        1,
    )
    check(
        "load-root-same-cell-wrong",
        'local f=load("return _ENV") local g=load("return _ENV") assert(debug.upvalueid(f,1)==debug.upvalueid(g,1))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-root-child-wrong",
        'local f=load("return function() return _ENV end") local x={} local g=f() debug.setupvalue(f,1,x) assert(g()~=x)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-root-base-members",
        'local t=load("return _ENV")() assert(t.assert==assert and t.type==type and t.load==load)',
        1,
    )
    check(
        "load-root-set-global",
        'local t=load("return _ENV")() assert(t.checked==nil) t.checked=1 assert(checked==1)',
        2,
    )
    check(
        "load-root-computed-key",
        'local t=load("return _ENV")() local k="ass".."ert" assert(t[k]==assert and rawget(t,k)==assert)',
        1,
        fuel=8192,
    )
    check(
        "load-root-module",
        'local t=load("return _ENV")() local k="str".."ing" assert(t[k]==string and rawget(t,k).char(65)=="A")',
        1,
        fuel=8192,
    )
    check(
        "load-root-iterate",
        'local t=load("return _ENV")() local n=0 for k,v in pairs(t) do if k=="assert" and v==assert then n=n+1 end end assert(n==1)',
        1,
        fuel=8192,
    )
    check(
        "load-root-once",
        'local t=load("return _ENV")() assert(t._G==t and t._VERSION==_VERSION)',
        1,
        fuel=8192,
    )
    check(
        "load-root-override",
        'local t=load("return _ENV")() local a=assert t.assert=3 a(t.assert==3 and load("return assert")()==3)',
        1,
    )
    check(
        "load-root-delete",
        'local t=load("return _ENV")() local a=assert t.assert=nil a(t.assert==nil and rawget(t,"assert")==nil)',
        1,
    )
    check(
        "load-root-collect-write",
        'local t=load("return _ENV")() local k="ty".."pe" assert(t[k]==type) collectgarbage() assert(t[k]==type)',
        2,
        fuel=8192,
    )
    check(
        "load-root-concat-write",
        'local f=load("return _ENV") local a=f() local b=f() a["a".."bc"]=5 assert(b.abc==5)',
        1,
    )
    check(
        "load-root-parameters",
        'local function f() return load("return _ENV")() end local a=f() local k="assert" assert(a[k]==assert) local x=9 assert(a==f() and f()[k]==assert)',
        2,
        fuel=8192,
    )
    check(
        "load-root-wrong-member",
        'local t=load("return _ENV")() assert(t.assert==type)',
        0,
        status=FAILED,
    )
    check(
        "load-root-wrong-missing",
        'local t=load("return _ENV")() local k="ass".."ert" assert(rawget(t,k)==nil)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-root-ordinary-table",
        'local a={_VERSION=_VERSION} assert(a.assert==nil and a.load==nil and a["ass".."ert"]==nil)',
        1,
    )
    check(
        "load-root-explicit-field",
        'local f=load("return _ENV.assert",nil,"t",{assert=5}) assert(f()==5)',
        1,
    )
    check(
        "load-root-shadowed-field",
        'local t=load("return _ENV")() local a=assert t.assert=3 a(t.assert==3 and t["ass".."ert"]==3)',
        1,
    )
    check(
        "load-root-next",
        'local t=load("return _ENV")() local k,v=next(t) assert(k and t[k]==v)',
        1,
        fuel=8192,
    )
    check(
        "load-root-explicit-empty",
        'local f=load("return _ENV",nil,"t",{}) local a=f() assert(a.assert==nil and next(a)==nil)',
        1,
    )
    check(
        "load-root-computed-root", 'local t=load("return _ENV")() assert(t["_G"]==t)', 1, fuel=8192
    )
    check("load-root-global", 'assert(load("return _G")()==load("return _ENV")())', 1)
    check("load-root-dynamic-root", 'assert(load("return _G.assert")()==assert)', 1)
    check(
        "load-root-stable-fields",
        'local t=load("return _ENV")() local k="assert" assert(t[k]==assert and t[k]==assert and t._VERSION==_VERSION)',
        1,
        fuel=8192,
    )
    check(
        "load-root-existing-binding",
        'local t=load("return _ENV")() checked=2 local c=t["checked"] assert(c==2 and t["assert"]==assert)',
        1,
        fuel=8192,
    )
    check(
        "load-root-read-after-delete",
        'local a=assert local t=load("return _ENV")() local k="assert" a(t[k]==a) t.assert=nil a(t[k]==nil)',
        2,
        fuel=8192,
    )
    check(
        "load-root-reassign",
        'local f=load("return _ENV") local env=f() local g=load("_ENV={} return _ENV") local e=g() assert(env==f() and env~=e)',
        1,
    )
    check(
        "load-root-identity-child",
        'local t=load("return _ENV")() local f=load("return function() return _ENV end") local g=f() assert(t==g())',
        1,
    )
    check(
        "load-root-lookup-chain",
        'local t=load("return _ENV")() local a={} setmetatable(a,{__index=t}) assert(a.assert==assert and a["type"]==type)',
        1,
        fuel=8192,
    )
    check(
        "load-root-existing-closure",
        'local f=load("return _ENV") local a=f() local k="assert" assert(a[k]==assert) local x=9 assert(a==f() and f()[k]==assert)',
        2,
        fuel=8192,
    )
    check(
        "load-root-bad-chain",
        'local t=load("return _ENV")() local a={} setmetatable(a,{__index=t}) assert(a.type==assert)',
        0,
        status=FAILED,
    )
    check(
        "load-root-update-by-key",
        'local t=load("return _ENV")() local k="assert" local a=assert t[k]=7 a(load("return _ENV")()[k]==7)',
        1,
        fuel=8192,
    )
    check(
        "load-root-remove-by-key",
        'local t=load("return _ENV")() local a=assert local k="a".."ssert" a(t[k]==assert) t[k]=nil a(load("return assert")()==nil)',
        2,
        fuel=8192,
    )
    check(
        "dynamic-recursion-1",
        'local f=load("local function f(n) if n==0 then return 1 end return n*f(n-1) end return f(4)") assert(f()==24)',
        1,
        fuel=8192,
    )
    check(
        "dynamic-recursion-2",
        'local f=load("local function f()return f end return f")() assert(f()==f)',
        1,
    )
    check(
        "dynamic-recursion-3",
        'local f=load("local function f() return function() return f end end return f")() assert(f()()==f)',
        1,
    )
    check(
        "dynamic-recursion-4",
        'local f=load("local f=function()return f end return f")() assert(f()==nil)',
        1,
    )
    check(
        "dynamic-recursion-5",
        'local f=load("local f=3 local function f() return f end return f")() assert(f()==f)',
        1,
    )
    check(
        "dynamic-recursion-6",
        'local f=load("local function f() return f end return f")() local g=load("local function f() return f end return f")() assert(f()~=g() and f()==f and g()==g)',
        1,
        fuel=8192,
    )
    check(
        "dynamic-recursion-7",
        'local f=load("global function f()return f end return f")() assert(f()==f)',
        1,
    )
    check(
        "dynamic-recursion-8",
        'local f=load("local function f()return f end return f")() assert(f()==nil)',
        0,
        status=FAILED,
    )
    check(
        "dynamic-recursion-9",
        'local f=load("function f()return 5 end return f()") assert(f()==5 and f()==5)',
        1,
        fuel=8192,
    )
    check(
        "dynamic-recursion-10",
        'local f=load("local t={} function t.x(n) return n+1 end return t.x(4)") assert(f()==5)',
        1,
        fuel=8192,
    )
    check(
        "dynamic-recursion-11",
        'local f=load("local t={k=4} function t:x(n) return self.k+n end return t:x(4)") assert(f()==8)',
        1,
        fuel=8192,
    )
    check("close-local-1", "do local a <close> = nil assert(a==nil) end", 1)
    check("close-local-2", "do local <close> a = false assert(not a) end", 1)
    check("close-local-3", 'local f=load("local a<close> = nil") assert(f and f()==nil)', 1)
    check(
        "close-local-4",
        'local f,e=load("local a <close>, b<close> = nil,nil") assert(not f and string.find(e,"multiple"))',
        1,
    )
    check(
        "close-local-5",
        'local f,e=load("local <close> a,b = nil,nil") assert(not f and string.find(e,"multiple"))',
        1,
    )
    check(
        "close-local-6",
        'local f,e=load("local a <close> = false; if false then a = true end") assert(not f and string.find(e,"\'a\'"))',
        1,
        fuel=8192,
    )
    check("close-local-7", "local ok=pcall(function() local a<close> = true end) assert(not ok)", 1)
    check(
        "close-local-8",
        "local ok,why=pcall(function() local bad<close> = {} end) assert(not ok and string.find(why,\"'bad' got a non%-closable value\"))",
        1,
        fuel=8192,
    )
    check(
        "close-local-9",
        "local n=0 do local x<close> = setmetatable({}, {__close=function() n=n+1 end}) assert(n==0) end assert(n==1)",
        2,
    )
    check(
        "close-local-10",
        "local n=0 do local x<close> = setmetatable({n=24}, {__close=function(t,e) assert(e==nil); n=t.n end}) end assert(n==24)",
        2,
    )
    check(
        "close-local-11",
        'local n="" local function mk(s) return setmetatable({}, {__close=function() n=n..s end}) end do local x<close> = mk("a") local y<close> = mk("b") do local z<close> = mk("c") end n=n.."x" end assert(n=="cxba")',
        1,
        fuel=8192,
    )
    check(
        "close-local-12",
        "local n=0 local function f() local a<close> = setmetatable({}, {__close=function() n=5 end}) return 7 end assert(f()==7 and n==5)",
        1,
    )
    check(
        "close-local-13",
        "local n=0 local function f() local a<close> = setmetatable({}, {__close=function() n=5 end}) return 7,9,nil,13 end local a,b,c,d=f() assert(a==7 and b==9 and c==nil and d==13 and n==5)",
        1,
    )
    check(
        "close-local-14",
        "local n=0 local function f() local a<close> = setmetatable({}, {__close=function() n=5 end}) end f() assert(n==5)",
        1,
    )
    check(
        "close-local-15",
        "local msg local ok,e=pcall(function() local x<close> = setmetatable({}, {__close=function(_,err) msg=err end}) error(7) end) assert(not ok and e==7 and msg==7)",
        1,
    )
    check(
        "close-local-16",
        "local ok,e=pcall(function() local x<close> = setmetatable({}, {__close=function() error(8) end}) error(7) end) assert(not ok and e==8)",
        1,
    )
    check(
        "close-local-17",
        "local ok,e=pcall(function() local x<close> = setmetatable({}, {__close=function() error(9) end}) return 7 end) assert(not ok and e==9)",
        1,
    )
    check(
        "close-local-18",
        "local n=0 for i=1,3 do local x<close> = setmetatable({}, {__close=function() n=n+1 end}) end assert(n==3)",
        1,
        fuel=8192,
    )
    check(
        "close-local-19",
        "local n=0 while true do local x<close> = setmetatable({}, {__close=function() n=n+1 end}) break end assert(n==1)",
        1,
    )
    check(
        "close-local-20",
        "local n=0 if true then local x<close> = setmetatable({}, {__close=function() n=7 end}) else n=8 end assert(n==7)",
        1,
    )
    check(
        "close-local-21",
        "local n=0 local x=setmetatable({}, {__close=function() n=1 end}) do local v<close> = x getmetatable(x).__close=function() n=3 end end assert(n==3)",
        1,
    )
    check(
        "close-local-22",
        "local n=0 local v=setmetatable({}, {__close=function() n=9 end}) do local a,b<close>,c=1,v,2 assert(a==1 and b==v and c==2) end assert(n==9)",
        2,
    )
    check(
        "close-local-23",
        "local n=0 local v=setmetatable({}, {__close=function() n=9 end}) do local a<close>,b,c=v,3,7 assert(a==v and b==3 and c==7) end assert(n==9)",
        2,
    )
    check(
        "close-local-24",
        "local n=0 local v=setmetatable({}, {__close=function() n=9 end}) do local a,b,c<close> = 1,2,v assert(a==1 and b==2 and c==v) end assert(n==9)",
        2,
    )
    check(
        "close-local-25",
        "local n=0 do local x <close> = setmetatable({}, {__close=function() n=n+1 end}) end assert(n==0)",
        0,
        status=FAILED,
    )
    check(
        "close-local-26",
        'local f,e=load("local a<close>,b<close> = nil,nil") assert(f)',
        0,
        status=FAILED,
    )
    check(
        "close-local-27",
        "local n=0 if false then local x<close> = setmetatable({}, {__close=function() n=n+1 end}) end assert(n==0)",
        1,
    )
    check(
        "close-local-28",
        "local n=0 do local x<close> = setmetatable({}, {__close=function() n=n+1 end}) collectgarbage() end assert(n==1)",
        1,
    )
    check(
        "close-local-29",
        "local n=0 local function foo() local a <close> = setmetatable({}, {__close=function() n=1 end}) return n end local v=foo() assert(v==0 and n==1)",
        1,
    )
    check(
        "close-local-30",
        "local n=0 local x=setmetatable({}, {__close=function() n=n+1 end}) repeat local v <close> = x until true assert(n==1)",
        1,
    )
    check(
        "close-local-31",
        "local n=0 local x=setmetatable({}, {__close=function() n=n+1 end}) local function f() do local v <close> = x return 9 end end assert(f()==9 and n==1)",
        1,
    )
    check(
        "close-local-32",
        'local f=load("local a<close> = false; return not a") assert(f and f())',
        1,
    )
    check(
        "close-block-1",
        'local n do local a<close> = setmetatable({}, {__close=function(...) n=select("#",...) end}) end assert(n==1)',
        1,
    )
    check(
        "close-block-2",
        'local n local ok,e=pcall(function() local a<close> = setmetatable({}, {__close=function(...) n=select("#",...) end}) error("bb") end) assert(not ok and n==2)',
        1,
    )
    check(
        "close-block-3",
        "local n=0 local a={} repeat local x <close> = setmetatable({i=n}, {__close=function(v) a[#a+1]=v.i end}) n=n+1 until x.i==2 assert(n==3 and a[1]==0 and a[3]==2)",
        1,
        fuel=8192,
    )
    check(
        "close-block-4",
        "local n=0 do local a<close> = setmetatable({}, {__close=function() n=5 end}) local b<close> = false end assert(n==5)",
        1,
    )
    check(
        "close-block-5",
        "local n=0 local function f() do local a<close> = setmetatable({}, {__close=function() n=5 end}) return nil,3,nil end end local a,b,c=f() assert(a==nil and b==3 and c==nil and n==5)",
        1,
    )
    check(
        "close-block-6",
        "local ok,e=pcall(function() local bad<close> = 1 end) assert(not ok and string.find(e,\"'bad'\"))",
        1,
        fuel=8192,
    )
    check(
        "close-block-7",
        "local n=0 do local a<close> = setmetatable({}, {__close=function() n=1 end}) end assert(n==2)",
        0,
        status=FAILED,
    )
    check(
        "close-block-8",
        'local f=load("local a<close> = false; if false then a=4 end") assert(f)',
        0,
        status=FAILED,
    )
    check(
        "close-block-9",
        "local n=0 repeat local a<close> = setmetatable({}, {__close=function() n=n+1 end}) break until false assert(n==1)",
        1,
    )
    check(
        "close-block-10",
        "local x=false do local v <close> = setmetatable({}, {__close=function() x=true end}) end assert(x)",
        1,
    )
    check(
        "close-iterator-1",
        "local n=0 local function factory()return function()return nil end,nil,nil,setmetatable({},{__close=function()n=n+1 end}) end for k in factory() do n=900 end assert(n==1)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-2",
        "local n=0 local function iter(t,i) if i<t then return i+1, 3*i end end local function a()return iter,3,0 end for i,x in a() do n=n+i+x end assert(n==15)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-3",
        "local n=0 local function iter(t,i) if i<t then return i+1 end end local function a()return iter,3,0,setmetatable({},{__close=function()n=n+10 end}) end for i in a() do n=n+i break end assert(n==11)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-4",
        "local n=0 local function iter(t,i) if i<t then return i+1 end end local function a()return iter,3,0,setmetatable({},{__close=function()n=n+10 end}) end local function f() for i in a() do n=n+i return 16 end end assert(f()==16 and n==11)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-5",
        "local a=0 local function f()return nil end for k in f do a=a+1 end assert(a==0)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-6",
        "local n=0 local function it()return function()return nil end,nil,nil,true end local ok=pcall(function()for i in it()do n=5 end end) assert(not ok and n==0)",
        1,
        fuel=8192,
    )
    check(
        "close-iterator-7",
        'local n local function factory()return function()return 1 end,nil,nil,setmetatable({},{__close=function(_,v)n=v end}) end local ok=pcall(function()for i in factory()do error("xx") end end) assert(not ok and n=="xx")',
        1,
        fuel=8192,
    )
    check(
        "outer-caller-1",
        'local function probe() return debug.getinfo(2,"n").name end local function test() local k=probe() return k end assert(test()=="test")',
        1,
        fuel=8192,
    )
    check(
        "outer-caller-2",
        'local function probe() return debug.getinfo(2).name end local function outer() local k=probe() return k end assert(outer()=="outer")',
        1,
        fuel=8192,
    )
    check(
        "outer-caller-3",
        'local function f()return debug.getinfo(2).namewhat end local t={a=function() local k=f() return k end} assert(t.a()=="field")',
        1,
        fuel=8192,
    )
    check(
        "outer-caller-4",
        'local function f()return debug.getinfo(2,"n").name end local t={a=function() local k=f() return k end} assert(t:a()=="a")',
        1,
        fuel=8192,
    )
    check(
        "outer-caller-5",
        'local function f()return debug.getinfo(2,"n").name end local function f2()local k=f() return k end assert(f2()=="f")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("outer-caller-6", "assert(debug.getinfo(2)==nil)", 1, fuel=8192)
    check(
        "outer-caller-7",
        'local f=function()return debug.getinfo(2,"n").name end assert(f()==nil)',
        1,
        fuel=8192,
    )
    check(
        "long-results-1",
        "local function f()return 1,2,3,4,5,6,7,8,9 end local t={f()} assert(#t==9 and t[9]==9 and t[1]==1)",
        1,
        fuel=8192,
    )
    check(
        "long-results-2",
        "local function f()return 1,2,3,4,5,6,7,8,9,10 end local t={f()} assert(#t==10 and t[10]==10 and t[1]==1)",
        1,
        fuel=8192,
    )
    check(
        "long-results-3",
        "local function f()return 1,2,3,4,5,6,7,8,9,nil,nil end local t=table.pack(f()) assert(t.n==11 and t[9]==9 and t[10]==nil)",
        1,
        fuel=8192,
    )
    check(
        "long-results-4",
        "local function f()return false,2,3,4,5,6,7,8,9,10,nil end assert(select('#',f())==11)",
        1,
        fuel=8192,
    )
    check(
        "long-results-5",
        "local function g()return \"ok\",false,nil end local function f()return 1,2,3,4,5,6,7,8,9,g() end local t=table.pack(f()) assert(t.n==12 and t[10]=='ok' and t[11]==false)",
        1,
        fuel=8192,
    )
    check(
        "long-results-6",
        "local function f()return 1,2,3,4,5,6,7,8,9,10 end assert(f()==1)",
        1,
        fuel=8192,
    )
    check(
        "long-results-7",
        'local f=assert(load("return 10"..string.rep(",10",19))) local t={f()} assert(#t==20 and t[20]==10)',
        2,
        fuel=8192,
    )
    check(
        "long-results-8",
        'local f,err=load("return 0"..string.rep(",1",254)) assert(not f and string.find(err,"too many returns"))',
        1,
        fuel=8192,
    )
    check(
        "long-results-9",
        'local f,err=load("if false then return 0"..string.rep(",1",254).." end") assert(not f and string.find(err,"too many returns"))',
        1,
        fuel=8192,
    )
    check(
        "long-results-10",
        'local f=assert(load("return 10"..string.rep(",10",253))) local t={f()} assert(#t==254 and t[254]==10)',
        2,
        fuel=65536,
    )
    check(
        "list-boundary-1",
        "local n=0 local function hit(v) n=n+1 return v,n end local function g() return hit(1),hit(2),hit(3),hit(4),hit(5),hit(6),hit(7),hit(8),hit(9),hit(10) end local r=table.pack(g()) assert(r[1]==1 and r[9]==9 and r[10]==10 and r.n==11 and n==10 and r[11]==10)",
        1,
        fuel=8192,
    )
    check(
        "list-boundary-2",
        "local function f()return 1,2,3,4,5,6,7,8,9,10 end local t={f()} assert(#t==9)",
        0,
        status=FAILED,
    )
    check(
        "list-boundary-3",
        'local f=load("return 3"..string.rep(",false",8)..",nil,42") local r=table.pack(f()) assert(r[1]==3 and r[9]==false and r[10]==nil and r[11]==42 and r.n==11)',
        1,
        fuel=8192,
    )
    check(
        "list-boundary-4",
        'local f=assert(load("return 8"..string.rep(",2",252)..",math.max(7,3,2)")) local t={f()} assert(t[254]==7 and #t==254)',
        2,
        fuel=32768,
    )
    check(
        "list-boundary-5",
        'local f=load("return nil"..string.rep(",5",254)) assert(f)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "list-boundary-6",
        'local f=load("return 2"..string.rep(",0",253)) assert(not f)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "list-boundary-7",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,nil end local t={f()} assert(t.n==nil and t[10]==10)",
        1,
    )
    check(
        "list-boundary-8",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,nil end local n=select('#',f()) assert(n==11)",
        1,
    )
    check(
        "list-boundary-9",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,nil end local a,b,c=f() assert(a==1 and b==2 and c==3)",
        1,
        fuel=8192,
    )
    check(
        "list-boundary-10",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,nil end local r=table.pack(pcall(f)) assert(r.n==12 and r[1] and r[11]==10)",
        1,
        fuel=8192,
    )
    check(
        "list-boundary-11",
        "local n=0 local function f()local x<close> = setmetatable({},{__close=function()n=n+1 end}) return 1,2,3,4,5,6,7,8,9,10 end local a={f()} assert(#a==10 and n==1)",
        1,
    )
    check(
        "list-boundary-12",
        "local n=0 local x=setmetatable({},{__close=function()n=n+1 end}) for k,v in next,{3},nil,x do n=n+v break end assert(n==4)",
        1,
    )
    check(
        "list-boundary-13",
        "local n=0 local function iter(t,i) return nil,10 end local function f()return iter,1,2 end for a,b in f() do n=1 end assert(n==0)",
        1,
    )
    check(
        "list-boundary-14",
        "local function f()return 1,2,3,4,5,6,7,8,nil,nil end local r={f()} assert(r[8]==8 and r[9]==nil)",
        1,
    )
    check(
        "list-boundary-15",
        'local f=load("return 3"..string.rep(",5",254)) assert(not f)',
        1,
        fuel=8192,
    )
    check("list-boundary-16", 'assert(string.format("%+012a",1)=="+0x000001p+0")', 1)
    check("list-boundary-17", 'assert(string.format("%010A",3)=="0X001.8P+1")', 1)
    check("list-boundary-18", 'assert(string.format("%.0a",1/3)=="0x1p-2")', 1)
    check(
        "list-boundary-19",
        'assert(string.format("%a",-45/247)=="-0x1.751e0e829751ep-3")',
        1,
        fuel=8192,
    )
    check(
        "list-boundary-20",
        'assert(string.format("%a",1/3)=="0x5.5555555555551p-2")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "list-boundary-21", 'assert(string.format("%a",0.1)=="0x1.999999999999ap-4")', 1, fuel=8192
    )
    check(
        "list-boundary-24",
        "local function f()return "
        + ",".join(["1"] * 254)
        + " end local t={f()} assert(#t==254 and t[254]==1)",
        1,
        fuel=8192,
    )
    check(
        "list-boundary-25",
        "if false then return " + ",".join(["1"] * 255) + " end",
        0,
        "syntax.error.returnLimit",
        REJECTED,
    )
    check("hex-float-1", 'assert(string.format("%a",0)=="0x0p+0")', 1, fuel=8192)
    check("hex-float-2", 'assert(string.format("%a",1)=="0x1p+0")', 1, fuel=8192)
    check("hex-float-3", 'assert(string.format("%a",3)=="0x1.8p+1")', 1, fuel=8192)
    check("hex-float-4", 'assert(string.format("%+.2A",12)=="+0X1.80P+3")', 1, fuel=8192)
    check("hex-float-5", 'assert(string.format("%.4A",-12)=="-0X1.8000P+3")', 1, fuel=8192)
    check("hex-float-6", 'assert(string.format("%a",0.0)=="0x0p+0")', 1, fuel=8192)
    check("hex-float-7", 'assert(string.format("%a",-0.0)=="-0x0p+0")', 1, fuel=8192)
    check("hex-float-8", 'assert(string.format("%A",1/0)=="INF")', 1, fuel=8192)
    check("hex-float-9", 'assert(string.format("%a",-1/0)=="-inf")', 1, fuel=8192)
    check("hex-float-10", 'assert(string.format("%a",0/0)=="nan")', 1, fuel=8192)
    check("hex-float-11", 'assert(string.format("%a",0.1)=="0x1.999999999999ap-4")', 1, fuel=8192)
    check("hex-float-12", 'assert(string.format("%a",0.125)=="0x1p-3")', 1, fuel=8192)
    check("hex-float-13", 'assert(string.format("%A",-12.375)=="-0X1.8CP+3")', 1, fuel=8192)
    check("hex-float-14", 'assert(string.format("%.0a",1.5)=="0x2p+0")', 1, fuel=8192)
    check("hex-float-15", 'assert(string.format("%#.0a",1.25)=="0x1.p+0")', 1, fuel=8192)
    check("hex-float-16", 'assert(string.format("%.2a",1.999)=="0x2.00p+0")', 1, fuel=8192)
    check("hex-float-17", 'assert(string.format("%a",1)=="0x1p-1")', 0, status=FAILED, fuel=8192)
    check("hex-float-18", 'assert(string.format("%a",-0.0)=="0x0p+0")', 0, status=FAILED, fuel=8192)
    check("hex-float-19", 'assert(string.format("%a",0.5)=="0x1p-1")', 1, fuel=8192)
    check(
        "hex-float-20", 'assert(-0.0==0.0 and -0.0==0 and math.type(-0.0)=="float")', 1, fuel=8192
    )
    check("hex-float-21", 'assert(string.format("%a",-(-0.0))=="0x0p+0")', 1, fuel=8192)
    check("hex-float-22", 'assert(string.format("%a",1.1)=="0x1.199999999999ap+0")', 1, fuel=8192)
    check("hex-float-23", 'assert(string.format("%a",1024)=="0x1p+10")', 1, fuel=8192)
    check("hex-float-24", 'assert(string.format("%a",1/3)=="0x1.5555555555555p-2")', 1, fuel=8192)
    check("hex-float-25", 'assert(string.format("%a","4")=="0x1p+2")', 1, fuel=8192)
    check("hex-float-26", 'assert(not pcall(string.format,"%a","oops"))', 1, fuel=8192)
    check(
        "close-wide-1",
        "local m={} local n=0 setmetatable(m,{__index={__close=function()n=n+1 end}}) local ok=pcall(function()local a<close> = setmetatable({},m) end) assert(not ok and n==0)",
        1,
    )
    check(
        "close-wide-2",
        "local n=0 do local a<close> = setmetatable({},{__close=function()n=n+1 end}) goto out end ::out:: assert(n==1)",
        1,
    )
    check(
        "close-wide-3",
        "local n=0 local function f()local a<close> = setmetatable({},{__close=function(...)n=select('#',...) end}) error(nil)end local st,e=pcall(f) assert(not st and e==\"<no error object>\" and n==2)",
        1,
    )
    check(
        "close-wide-4",
        "local n=0 local function f()local a<close> = setmetatable({},{__close=function(...)n=select('#',...) end}) error(false)end local st,e=pcall(f) assert(not st and e==false and n==2)",
        1,
    )
    check(
        "close-wide-5",
        "local n=0 do local a<close> = setmetatable({},{__close=function()n=n+1 end}) repeat local b<close> = setmetatable({},{__close=function()n=n+1 end}) until n>0 end assert(n==3)",
        1,
    )
    check(
        "close-wide-6",
        "local n=0 local function f() local a<close> = setmetatable({},{__close=function() n=n+1 end}) return nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil end local t=table.pack(f()) assert(n==1 and t.n==13 and t[13]==nil)",
        1,
    )
    check(
        "close-wide-7",
        'local f=load("local a <close> = nil return function() a=false end") assert(not f)',
        1,
    )
    check(
        "close-wide-8",
        "local t={} local function f() local x <close> = setmetatable({}, {__close=function() t[1]=7 end}) return t end assert(f()[1]==7)",
        1,
    )
    check(
        "close-wide-9",
        "local n=0 local function f() local x<close> = setmetatable({}, {__close=function() n=n+1 end}) return 1,2,3,4,5,6,7,8,9,10 end assert(n==0 and f()==1 and n==1)",
        1,
    )
    check(
        "close-wide-10",
        "local function f() return 1,2,3,4,5,6,7,8,9,10 end local t={0,f()} assert(#t==11 and t[1]==0 and t[10]==9)",
        1,
        fuel=8192,
    )
    check(
        "close-wide-11",
        "local function f() return 1,2,3,4,5,6,7,8,9,10 end local function g()return 11,12,f() end local t=table.pack(g()) assert(t.n==12 and t[12]==10)",
        1,
        fuel=8192,
    )
    check("hex-compare-1", 'assert(tonumber("0x1.999999999999ap-4")==0.1)', 1, fuel=8192)
    check("hex-compare-2", 'assert(-0.1==tonumber("-0x1.999999999999ap-4"))', 1, fuel=8192)
    check("hex-compare-3", 'assert(tonumber("0x1.999999999999bp-4")~=0.1)', 1, fuel=8192)
    check("hex-compare-4", 'assert(0.1~=tonumber("0x1.9999999999999p-4"))', 1, fuel=8192)
    check("hex-compare-5", 'assert(0.1~=tonumber("-0x1.999999999999ap-4"))', 1, fuel=8192)
    check("hex-compare-6", 'assert(tonumber("0x1.5555555555555p-2")==1/3)', 1, fuel=8192)
    check("hex-compare-7", 'assert(tonumber("0x1.5555555555556p-2")~=1/3)', 1, fuel=8192)
    check("hex-compare-8", 'assert(-45/247==tonumber("-0x1.751e0e829751ep-3"))', 1, fuel=8192)
    check(
        "hex-compare-9",
        'assert(tonumber("0x1.999999999999ap-4")~=0.1)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "hex-compare-10",
        'assert(tonumber("0x1.999999999999bp-4")==0.1)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("hex-compare-11", 'assert(string.format("%a", 0x1p-70)=="0x1p-70")', 1, fuel=8192)
    check(
        "hex-compare-12",
        'assert(string.format("%a", tonumber("0x1.999999999999ap-4"))=="0x1.999999999999ap-4")',
        1,
        fuel=8192,
    )
    check("hex-compare-13", 'assert(string.format("%a", -0x1p-40)=="-0x1p-40")', 1, fuel=8192)
    check("hex-compare-14", 'assert(tonumber("0x1.fffffffffffffp-1")<1)', 1, fuel=8192)
    check("hex-compare-15", 'assert(tonumber("0x1.0000000000001p-1")~=0.5)', 1, fuel=8192)
    check(
        "hex-compare-16",
        'assert(tonumber("0x1.fffffffffffffp-1")~=tonumber("0x1.ffffffffffffep-1"))',
        1,
        fuel=8192,
    )
    check(
        "hex-scientific-1",
        'assert(string.format("%a",1e30)=="0x1.93e5939a08ceap+99")',
        1,
        fuel=8192,
    )
    check("hex-scientific-2", 'assert(tonumber("0x1.93e5939a08ceap+99")==1e30)', 1, fuel=8192)
    check("hex-scientific-3", 'assert(1e30==tonumber("0x1.93e5939a08ceap+99"))', 1, fuel=8192)
    check(
        "hex-scientific-4",
        'assert(string.format("%a",-1e30)=="-0x1.93e5939a08ceap+99")',
        1,
        fuel=8192,
    )
    check("hex-scientific-5", 'assert(tonumber("-0x1.93e5939a08ceap+99")==-1e30)', 1, fuel=8192)
    check("hex-scientific-6", 'assert(-1e30==tonumber("-0x1.93e5939a08ceap+99"))', 1, fuel=8192)
    check(
        "hex-scientific-7",
        'assert(string.format("%a",3e-20)=="0x1.1b578c96db19bp-65")',
        1,
        fuel=8192,
    )
    check("hex-scientific-8", 'assert(tonumber("0x1.1b578c96db19bp-65")==3e-20)', 1, fuel=8192)
    check("hex-scientific-9", 'assert(3e-20==tonumber("0x1.1b578c96db19bp-65"))', 1, fuel=8192)
    check(
        "hex-scientific-10",
        'assert(string.format("%a",-3e-20)=="-0x1.1b578c96db19bp-65")',
        1,
        fuel=8192,
    )
    check("hex-scientific-11", 'assert(tonumber("-0x1.1b578c96db19bp-65")==-3e-20)', 1, fuel=8192)
    check("hex-scientific-12", 'assert(-3e-20==tonumber("-0x1.1b578c96db19bp-65"))', 1, fuel=8192)
    check(
        "hex-scientific-13",
        'assert(string.format("%a",7e-123)=="0x1.28272fdbdd4fep-406")',
        1,
        fuel=8192,
    )
    check("hex-scientific-14", 'assert(tonumber("0x1.28272fdbdd4fep-406")==7e-123)', 1, fuel=8192)
    check("hex-scientific-15", 'assert(7e-123==tonumber("0x1.28272fdbdd4fep-406"))', 1, fuel=8192)
    check(
        "hex-scientific-16",
        'assert(string.format("%a",8e65)=="0x1.e62c4e38ff872p+218")',
        1,
        fuel=8192,
    )
    check("hex-scientific-17", 'assert(tonumber("0x1.e62c4e38ff872p+218")==8e65)', 1, fuel=8192)
    check("hex-scientific-18", 'assert(8e65==tonumber("0x1.e62c4e38ff872p+218"))', 1, fuel=8192)
    check(
        "hex-scientific-19",
        'assert(string.format("%a",45e-31)=="0x1.6d1557ec93af3p-98")',
        1,
        fuel=8192,
    )
    check("hex-scientific-20", 'assert(tonumber("0x1.6d1557ec93af3p-98")==45e-31)', 1, fuel=8192)
    check("hex-scientific-21", 'assert(45e-31==tonumber("0x1.6d1557ec93af3p-98"))', 1, fuel=8192)
    check(
        "hex-scientific-22",
        'assert(string.format("%a",31e23)=="0x1.4839ab1a2409fp+81")',
        1,
        fuel=8192,
    )
    check("hex-scientific-23", 'assert(tonumber("0x1.4839ab1a2409fp+81")==31e23)', 1, fuel=8192)
    check("hex-scientific-24", 'assert(31e23==tonumber("0x1.4839ab1a2409fp+81"))', 1, fuel=8192)
    check(
        "hex-scientific-25",
        'assert(string.format("%a",900e105)=="0x1.8869e04dc931p+358")',
        1,
        fuel=8192,
    )
    check("hex-scientific-26", 'assert(tonumber("0x1.8869e04dc931p+358")==900e105)', 1, fuel=8192)
    check("hex-scientific-27", 'assert(900e105==tonumber("0x1.8869e04dc931p+358"))', 1, fuel=8192)
    check(
        "hex-scientific-28",
        'assert(string.format("%a",503e-43)=="0x1.186e8f16e548dp-134")',
        1,
        fuel=8192,
    )
    check("hex-scientific-29", 'assert(tonumber("0x1.186e8f16e548dp-134")==503e-43)', 1, fuel=8192)
    check("hex-scientific-30", 'assert(503e-43==tonumber("0x1.186e8f16e548dp-134"))', 1, fuel=8192)
    check(
        "hex-scientific-31",
        'assert(string.format("%a",252e212)=="0x1.2b6c030f5a69ap+712")',
        1,
        fuel=8192,
    )
    check("hex-scientific-32", 'assert(tonumber("0x1.2b6c030f5a69ap+712")==252e212)', 1, fuel=8192)
    check("hex-scientific-33", 'assert(252e212==tonumber("0x1.2b6c030f5a69ap+712"))', 1, fuel=8192)
    check(
        "hex-scientific-34",
        'assert(string.format("%a",13e-280)=="0x1.7990195b68f5cp-927")',
        1,
        fuel=8192,
    )
    check("hex-scientific-35", 'assert(tonumber("0x1.7990195b68f5cp-927")==13e-280)', 1, fuel=8192)
    check("hex-scientific-36", 'assert(13e-280==tonumber("0x1.7990195b68f5cp-927"))', 1, fuel=8192)
    check(
        "hex-scientific-37", 'assert(string.format("%a",111e11)=="0x1.430d71d3p+43")', 1, fuel=8192
    )
    check("hex-scientific-38", 'assert(tonumber("0x1.430d71d3p+43")==111e11)', 1, fuel=8192)
    check("hex-scientific-39", 'assert(111e11==tonumber("0x1.430d71d3p+43"))', 1, fuel=8192)
    check(
        "hex-scientific-40",
        'assert(string.format("%a",47e-88)=="0x1.2b308d7e6a05p-287")',
        1,
        fuel=8192,
    )
    check("hex-scientific-41", 'assert(tonumber("0x1.2b308d7e6a05p-287")==47e-88)', 1, fuel=8192)
    check("hex-scientific-42", 'assert(47e-88==tonumber("0x1.2b308d7e6a05p-287"))', 1, fuel=8192)
    check(
        "load-location-1",
        'local f,e=load("local a <const> = 1; a=2") assert(not f and string.find(e,":1: attempt to assign to const variable \'a\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-2",
        'local f,e=load("local item <close> = nil\\n item=5") assert(not f and string.find(e,":2: attempt to assign to const variable \'item\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-3",
        'local f,e=load("-- a comment\\n\\nlocal x <const> = false\\n x=2") assert(not f and string.find(e,":4: attempt to assign to const variable \'x\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-4",
        'local f,e=load("local x<const> = 1\\r\\n\\r\\nx=2") assert(not f and string.find(e,":3:"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-5",
        'local f,e=load("local x<const> = 1\\n\\r\\n\\rx=2") assert(not f and string.find(e,":3:"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-6",
        'local f,e=load("--[[\\nline1\\nline2\\n]]\\nlocal x <bad> = 1") assert(not f and string.find(e,":5: unknown attribute \'bad\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-7",
        'local f,e=load("local a=[[\\nfirst\\nsecond\\n]]\\nlocal x<const> = 1\\nx=2") assert(not f and string.find(e,":6:"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-8",
        'local f,e=load("local x <const> = 1;\\n if false then\\nx=2 end") assert(not f and string.find(e,":3:"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-9",
        'local f,e=load("local foo<flag> = 0") assert(not f and string.find(e,"unknown attribute \'flag\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-10",
        'local f,e=load("local x <const> = 1\\n x=2") assert(not f and string.find(e,":1:"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-location-11",
        'local f,e=load("local x <flag> = 1") assert(not f and string.find(e,"unknown attribute \'x\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-location-12",
        'local a=assert(load("return 3")) local f,e=load("local x <const> = 1\\nx=2") local g,w=load("local z<close> = nil\\n\\nz=5") assert(not f and not g and a()==3 and string.find(e,":2:") and string.find(w,":3:"))',
        2,
        fuel=8192,
    )
    check(
        "load-location-13",
        'local c=0 local function read() c=c+1 if c==1 then return "local t<const> = false\\n" elseif c==2 then return "t=3" end end local f,e=load(read) assert(not f and string.find(e,":2:"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-14",
        'local f,e=load("global none\\n local y=x") assert(not f and string.find(e,":2:") and string.find(e,"not declared"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-15",
        'local f,e=load("local x<close>, y<close> = nil,nil") assert(not f and string.find(e,":1:") and string.find(e,"multiple"))',
        1,
        fuel=8192,
    )
    check(
        "load-location-16",
        'local f,e=load("local x<const> = 1\\n local function get() return x end\\n return get()") assert(f and f()==1 and not e)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-1",
        'local i,j=string.find("xyz-kit-kit","kit") assert(i==5 and j==7)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-2", 'local i,j=string.find("aaab","aab") assert(i==2 and j==4)', 1, fuel=8192
    )
    check(
        "literal-find-3",
        'local i,j=string.find("abababc","ababc") assert(i==3 and j==7)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-4",
        'local i,j=string.find("xxxxxx","xx",3) assert(i==3 and j==4)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-5",
        'local i,j=string.find("x.y.zz",".",1,true) assert(i==2 and j==2)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-6", 'local i,j=string.find("x.y.zz",".") assert(i==1 and j==1)', 1, fuel=8192
    )
    check(
        "literal-find-7",
        'local i,j=string.find("ab\\0cd","\\0c") assert(i==3 and j==4)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-8",
        'local i,j=string.find("你好Lua世界","Lua") assert(i==7 and j==9)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-9",
        'local i,j=string.find("xxxyabc","yab",-5) assert(i==4 and j==6)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-10",
        'local i,j=string.find("abcdefgh","defghi") assert(not i and not j)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-11",
        'local i,j=string.find("xxabc","abc",4) assert(not i and not j)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-12", 'local i,j=string.find("xxabc","",6) assert(i==6 and j==5)', 1, fuel=8192
    )
    check(
        "literal-find-13",
        'local i,j=string.find("xxabc","",7) assert(i==nil and j==nil)',
        1,
        fuel=8192,
    )
    check("literal-find-14", 'local i,j=string.find("","") assert(i==1 and j==0)', 1, fuel=8192)
    check("literal-find-15", 'assert(not string.find("","a"))', 1, fuel=8192)
    check(
        "literal-find-16",
        'local i,j=string.find("abcdbcde","b.d") assert(i==2 and j==4)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-17",
        'local i,j=string.find("foobar","a.",1,true) assert(not i and not j)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-18",
        'local t=string.rep("k",28).."abz" local i,j=string.find(t,"ab") assert(i==29 and j==30)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-19",
        'local i,j=string.find("no match","nz") assert(not i and not j)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-20",
        'local i,j=string.find("zxxxy","xy") assert(i==3 and j==4)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("literal-find-21", 'assert(not string.find("aaaab","aab"))', 0, status=FAILED, fuel=8192)
    check(
        "literal-find-22",
        'local i,j=string.find("q199zzy","[a-z]%d+") assert(i==1 and j==4)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-23",
        'local i,j=string.find("abc", "ab",0) assert(i==1 and j==2)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-24",
        'assert(not string.find("aaaa","aaax") and string.find("hello","e")==2)',
        1,
        fuel=8192,
    )
    check(
        "literal-find-25",
        'local i,j=string.find(("ab"):rep(10).."xx", "bxx") assert(i==20 and j==22)',
        1,
        fuel=8192,
    )
    check("load-label-1", 'local f=assert(load("::a:: return 5")) assert(f()==5)', 2, fuel=8192)
    check(
        "load-label-2",
        'local f,e=load("::a::\\n::a::") assert(not f and string.find(e,":2:") and string.find(e,"already defined"))',
        1,
        fuel=8192,
    )
    check(
        "load-label-3",
        'local f,e=load("::a:: local x=1;::b::\\n::a::") assert(not f and string.find(e,":2:"))',
        1,
        fuel=8192,
    )
    check(
        "load-label-4",
        'local f,e=load("::a:: do ::a:: end") assert(not f and string.find(e,"already defined"))',
        1,
        fuel=8192,
    )
    check(
        "load-label-5",
        'local f,e=load("::a:: do ::b:: end ::b:: return 8") assert(f and f()==8)',
        1,
        fuel=8192,
    )
    check(
        "load-label-6",
        'local f=assert(load("do ::a:: end ::a:: return 4")) assert(f()==4)',
        2,
        fuel=8192,
    )
    check(
        "load-label-7",
        'local f=assert(load("::a:: local function g() ::a:: return 7 end return g()")) assert(f()==7)',
        2,
        fuel=8192,
    )
    check(
        "load-label-8",
        'local f=assert(load("::a:: ::b:: ::c:: return 2")) assert(f()==2)',
        2,
        fuel=8192,
    )
    check(
        "load-label-9",
        'local f,e=load("if false then ::a:: ::a:: end") assert(not f and string.find(e,"already defined"))',
        1,
        fuel=8192,
    )
    check(
        "load-label-10",
        'local f,e=load("::a:: ::a::") local g=assert(load("::a:: return 1")) assert(not f and g()==1)',
        2,
        fuel=8192,
    )
    check(
        "load-label-11",
        'local f,e=load("::a: return 5") assert(not f and type(e)=="string")',
        1,
        fuel=8192,
    )
    check(
        "load-label-12",
        'local f,e=load("::if:: return 5") assert(not f and type(e)=="string")',
        1,
        fuel=8192,
    )
    check(
        "load-label-13",
        'local f,e=load("::a::\\n::a::") assert(not f and string.find(e,":1:"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-label-14",
        'local f=assert(load("::a:: return 7")) assert(f()==5)',
        1,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-label-15",
        'local f,e=load("::print::\\n::print::") assert(not f and string.find(e,":2:"))',
        1,
        fuel=8192,
    )
    check(
        "load-label-16",
        'local f,e=load("::a:: ::b:: ::c:: ::b::") assert(not f and string.find(e,"already defined"))',
        1,
        fuel=8192,
    )
    # The identifier const is contextual. Both malformed and successfully
    # loaded declarations must preserve earlier closures and their labels.
    check(
        "load-const-1",
        'local f,e=load("local a<const> = 1; a=2") assert(not f and string.find(e,"attempt to assign to const variable \'a\'"))',
        1,
    )
    check(
        "load-const-2",
        'local f,e=load("local a<const> = 1; if false then a=2 end") assert(not f and string.find(e,"\'a\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-3",
        'local f,e=load("local x, y <const>, z = 10, 20, 30; x = 11; y = 12") assert(not f and string.find(e,"\'y\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-4",
        'local f,e=load("local a, b<const> = 2,3; b,a=3,7") assert(not f and string.find(e,"\'b\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-5",
        'local f,e=load("local<const> x = 1; function x() end") assert(not f and string.find(e,"\'x\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-6",
        'local f,e=load("local x<const> = 2; local function f() x=3 end") assert(not f and string.find(e,"\'x\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-7",
        'local f,e=load("local a<const> = 1; do local a=2 a=3 end return a") assert(f and f()==1)',
        1,
    )
    check(
        "load-const-8",
        'local f=load("local a<const> = {}; a.x=2 return a.x") assert(f and f()==2)',
        1,
    )
    check(
        "load-const-9",
        'local f=load("local a<const> = 2; local function x(a) a=a+4 return a end return x(5)") assert(f and f()==9)',
        1,
        fuel=8192,
    )
    check("load-const-10", 'local f=load("local a<const> = 2; return a") assert(f and f()==2)', 1)
    check(
        "load-const-11",
        'local f=load("function f(x) return x+1 end return f(4)") assert(f and f()==5)',
        1,
    )
    check(
        "load-const-12",
        'local f=load("local function f(y) return y*2 end return f(6)") assert(f and f()==12)',
        1,
    )
    check("load-const-13", 'local f,e=load("local x <const> = 2 x=3") assert(f)', 0, status=FAILED)
    check(
        "load-const-14",
        'local f,e=load("local x <const> = 2 x=3") assert(e and string.find(e,"\'y\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-const-15",
        'local f=load("local a<const> = 8; return a") assert(f and f()==7)',
        0,
        status=FAILED,
    )
    check(
        "load-const-16",
        'local f,e=load("global XX <const>; XX = 10") assert(not f and string.find(e,"\'XX\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-17",
        'local f,e=load("local _ENV; global XX <const>; XX = 10") assert(not f and string.find(e,"\'XX\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-const-18",
        "local a=load(\"return 'x'\") local b=load(\"local c <const> = 3 c=2\") local c=load(\"return 'y'\") assert(a()=='x' and not b and c()=='y')",
        1,
    )
    check("load-const-19", "local f=load(\"return 'const'\") assert(f()=='const')", 1)
    check(
        "load-const-20",
        'local f,e=load("local code<const> = 2; code=5") assert(e and string.find(e,"\'code\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-reuse-1",
        'local old=load("return function(n) return n+3 end")() for i=1,10 do local f=load("local a<const> = 3; function x() a=1 end") assert(not f) end local newer=load("return function(x) return x*5 end")() assert(old(8)==11 and newer(8)==40)',
        11,
        fuel=8192,
    )
    check(
        "load-reuse-2",
        'for i=1,10 do local f=load("return function() return + end") assert(not f) end local a=load("return function(n) return n end")() assert(a(6)==6)',
        11,
        fuel=8192,
    )
    check(
        "load-reuse-3",
        'for i=1,10 do local f=load("return function()") assert(not f) end local a=load("return function(n) return n+6 end")() assert(a(6)==12)',
        11,
        fuel=8192,
    )
    check(
        "load-reuse-4",
        'local f=load("return function(n) return n end")() for i=1,9 do local b=load("local y<const> = 1; function foo() function g() y=0 end end") assert(not b) end local h=load("return function(x) return x-1 end")() assert(h(8)==7 and f(8)==8)',
        10,
        fuel=8192,
    )
    check(
        "load-reuse-5",
        'for i=1,10 do local f=load("local function f(n) return \'\\\\xQ\' end") assert(not f) end local h=load("return function() return 7 end")() assert(h()==7)',
        11,
        fuel=8192,
    )
    check(
        "load-reuse-6",
        'local f=load("return function(x) return x+1 end")() for i=1,8 do local a=load("function z()") assert(not a) end collectgarbage() local g=load("return function(x) return x*3 end")() assert(f(5)==6 and g(5)==15)',
        9,
        fuel=8192,
    )
    check(
        "load-reuse-7",
        'local f=load("return function(x) return x+1 end")() for i=1,8 do local a=load("function z()") assert(not a) end local g=load("return function(x) return x*3 end")() assert(f(5)==15)',
        8,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-reuse-8",
        'local f=load("local function a(x) return x+10 end return function(y) return a(y) end")() assert(f(8)==18)',
        1,
        fuel=8192,
    )
    check(
        "load-reuse-9",
        'local f,e=load("local a<const> = 1; function h() a=3 end") assert(not f and string.find(e,"\'a\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-reuse-10",
        'local a=load("local a<const> = 1; function h() a=3 end") assert(a)',
        0,
        status=FAILED,
    )
    check(
        "load-reuse-11",
        'local a=load("local y<const> = 1; return function(x) return x+y end")() local b=load("local y<const> = 2; return function(x) return x+y end")() assert(a(1)==2 and b(1)==3 and a(2)==3)',
        1,
        fuel=8192,
    )
    check(
        "load-reuse-12",
        'local f=load("local function inc(y) return y+1 end return inc(6)") assert(f()==7 and f()==7)',
        1,
        fuel=8192,
    )
    check(
        "load-reuse-13",
        'local f=load("return function() return function() return 17 end end")() local t=load("local y<const> = 1; function f() y=2 end") local h=load("return function() return 9 end")() assert(not t and f()()==17 and h()==9)',
        1,
    )
    check("load-reuse-14", 'local f=load("local const=4 return const") assert(f and f()==4)', 1)
    check(
        "load-reuse-15",
        'local f=load("local x=1; local const=3; return x<const") assert(f and f())',
        1,
    )
    check("load-labels-1", "local const=4 local a=2 assert(const==4 and a<const)", 1)
    check("load-labels-2", "local const<const> = 4 assert(const==4)", 1)
    check(
        "load-labels-3",
        'local k="const" local t={const="ok"} assert(t[k]=="ok" and t.const=="ok")',
        1,
    )
    check(
        "load-labels-4",
        'local f=load("local const=5 local t={const=3} return const+t.const") assert(f()==8)',
        1,
    )
    check(
        "load-labels-5",
        'local f,e=load("local const<const> = 1; const=3") assert(f==nil and string.find(e,"\'const\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-labels-6",
        'local foo=3 local c=load("local <const> foo=10; return foo") assert(c()==10 and foo==3)',
        1,
    )
    check("load-labels-7", 'local f,e=load("local a<foo> = 1;return a") assert(not f and e)', 1)
    check(
        "load-labels-9",
        'local f=load("if true then return 42 else return 47 end") for i=1,8 do local g=load("if true then return + else return 0 end") assert(not g) end local h=load("if false then return 1 else return 2 end") assert(f()==42 and h()==2)',
        9,
        fuel=8192,
    )
    check(
        "load-labels-10",
        'for i=1,10 do local a=load("if true then") assert(not a) end assert(load("if 1 then return true end")())',
        11,
        fuel=8192,
    )
    check(
        "load-labels-11",
        'for i=1,9 do local f=load("for i=1,8 do return + end") assert(not f) end assert(load("for i=2,4 do return i end")()==2)',
        10,
        fuel=8192,
    )
    check(
        "load-labels-12",
        'for i=1,10 do local f=load("while true do local end") assert(not f) end assert(load("while 1 do return 6 end")()==6)',
        11,
        fuel=8192,
    )
    check(
        "load-labels-13",
        'for i=1,8 do local f=load("repeat local until true") assert(not f) end assert(load("local n=0 repeat n=n+1 until n==4 return n")()==4)',
        9,
        fuel=8192,
    )
    check(
        "load-labels-14",
        'local q=load("if false then return 1 else return 2 end") for i=1,8 do local f=load("if true then return function() return + end end") assert(not f) end local h=load("if true then return function() return 3 end end") assert(q()==2 and h()()==3)',
        9,
        fuel=8192,
    )
    check(
        "load-labels-15",
        'local b=load("if true then return 7 end")() assert(b==8)',
        0,
        status=FAILED,
    )
    check(
        "load-labels-16",
        'local f=load("if false then local a<const> = 1; a=2 end") assert(f)',
        0,
        status=FAILED,
    )
    check(
        "load-labels-17",
        'local f,e=load("local a<const> = 1; if false then a=2 end") assert(not f and not string.find(e,"\'a\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-labels-18",
        'local f,e=load("local <const> x=2; x=1") assert(not f and e and string.find(e, "\'x\'"))',
        1,
        fuel=8192,
    )
    check(
        "load-labels-19",
        'local n=0 for i=1,8 do n=n+1 local f,e=load("local v<const> = 2;for i=1,3 do v=i end") assert(not f and string.find(e,"\'v\'")) end assert(n==8 and load("for i=10,12 do return i end")()==10)',
        9,
        fuel=32768,
    )
    check(
        "load-labels-20",
        'local f=load("local function add(a,b) return a+b end return add(2,3)") assert(f()==5)',
        1,
        fuel=8192,
    )
    check(
        "load-labels-21",
        'local f=load("local a<const> = 1;do local a=2;a=4 end return a") assert(f()==1)',
        1,
    )
    check(
        "load-labels-22",
        'local f=load("local a<const> = 1;local f=function(a) a=a+1 return a end return f(4)") assert(f and f()==5)',
        1,
        fuel=8192,
    )
    check(
        "load-labels-23",
        'local f=load("local a<const> = 1;for a=1,2 do local t=1 end return a") assert(f and f()==1)',
        1,
    )
    check("load-text-1", 'assert(type(load)=="function")', 1)
    check("load-text-2", 'assert(type(load("return true"))=="function")', 1)
    check("load-text-3", 'local f=load("return true") assert(f() and f()==true)', 1)
    check("load-text-4", 'assert(load("return 3")()==3)', 1)
    check("load-text-5", 'assert(load("return 2 + 3 * 4")()==14)', 1)
    check("load-text-6", 'local f=load("return 32-19") assert(f()==13)', 1)
    check("load-text-7", 'local f=load("return (7+3)*2") assert(f()==20)', 1)
    check("load-text-8", 'assert(load("return false")()==false)', 1)
    check("load-text-9", 'assert(load("return \'\'")()=="")', 1)
    check("load-text-10", 'assert(load("return \'abc\'")()=="abc")', 1)
    check("load-text-11", 'local t="q" local f=load("ret".."urn \'"..t.."\'") assert(f()=="q")', 1)
    check("load-text-12", 'local f=load("return \\"hi\\"") assert(f()=="hi")', 1)
    check("load-text-13", 'assert(load("return \'\\\\u{41}\'")()=="A")', 1)
    check("load-text-14", 'assert(load("return \'\\\\u{4eac}\'")()=="京")', 1)
    check("load-text-15", 'assert(load("return \'\\\\u{1F697}\'")()=="🚗")', 1, fuel=8192)
    check(
        "load-text-16",
        'assert(load("return \'\\\\u{0}\\\\u{20}\\\\u{7fffffff}\'")()=="\\0 \\u{7fffffff}")',
        1,
        fuel=8192,
    )
    check(
        "load-text-17",
        'local function f(n) return load("return "..n.."+10") end local a,b=f(1),f(9) assert(a()==11 and b()==19 and a()==11)',
        1,
    )
    check(
        "load-text-18",
        'local f=load("return 3, 5, nil") local r=table.pack(f()) assert(r.n==3 and r[1]==3 and r[2]==5)',
        1,
    )
    check("load-text-19", 'assert(load("return 2+3")()==6)', 0, status=FAILED)
    check("load-text-20", 'local f,e=load("return 1 +") assert(not f and type(e)=="string")', 1)
    check("load-text-21", 'local f,e=load("return (3") assert(not f and type(e)=="string")', 1)
    check("load-text-22", 'local f,e=load("return \'foo") assert(not f and type(e)=="string")', 1)
    check(
        "load-text-23",
        'local f,e=load("return \'\\\\u{XZ}\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-text-24",
        'local a=load("return \'one\'") local b=load("return \'two\'") assert(a()=="one" and b()=="two" and a()=="one")',
        1,
    )
    check(
        "load-text-25",
        'local f=load("return \'a\\\\nb\'") collectgarbage() assert(f()=="a\\nb")',
        1,
    )
    check(
        "load-text-26",
        'local f=load("return 1, \'a\', 2, \'b\'") local a,b,c,d=f() assert(a==1 and b=="a" and c==2 and d=="b")',
        1,
    )
    check("load-text-27", 'local f=load("return true and false or 4") assert(f()==4)', 1)
    check("load-text-28", 'assert(select("#",load("")())==0)', 1)
    check("load-text-29", 'assert(load("return 0")()==0)', 1)
    check("load-text-30", 'assert(load("return 100")()==100)', 1)
    check("load-text-31", 'assert(load("return \'a\'")()=="z")', 0, status=FAILED)
    check("load-operator-1", 'assert(assert(load("return 3.4"))() == 3.4)', 2)
    check("load-operator-2", 'assert(assert(load("return .4,3"))() == .4)', 2)
    check("load-operator-3", 'assert(assert(load("return 4."))() == 4.)', 2)
    check("load-operator-4", 'assert(assert(load("return 4.+.5"))() == 4.5)', 2)
    check("load-operator-5", 'local f,e=load("return 4.5.") assert(not f and type(e)=="string")', 1)
    check("load-operator-6", 'assert(load("return 34e-1")()==3.4)', 1)
    check("load-operator-7", 'assert(load("return 0x1e+1")()==31)', 1)
    check("load-operator-8", 'assert(load("return 1e+2")()==100)', 1)
    check("load-operator-9", 'assert(load("return 0x.8p+2")()==2)', 1)
    check("load-operator-10", 'assert(load("return 0X12")()==18)', 1)
    check("load-operator-11", 'assert(load("return 1~=2")())', 1)
    check("load-operator-12", 'assert(load("return 2<=2 and 3>=3")())', 1)
    check("load-operator-13", 'assert(load("return 1==1")())', 1)
    check("load-operator-14", 'assert(load("return 13//5")()==2)', 1)
    check("load-operator-15", "assert(load(\"return 'a'..'b'\")()==\"ab\")", 1)
    check("load-operator-16", 'assert(load("return 1<<3")()==8)', 1)
    check("load-operator-17", 'assert(load("return 64>>2")()==16)', 1)
    check(
        "load-operator-18", 'local f,e=load("return 11abc") assert(not f and type(e)=="string")', 1
    )
    check(
        "load-operator-19", 'local f,e=load("return 0x3p-") assert(not f and type(e)=="string")', 1
    )
    check("load-operator-20", 'local f,e=load("return 0x") assert(not f and type(e)=="string")', 1)
    check("load-operator-21", 'assert(load("return 2", "d")()==2)', 1)
    check("load-operator-22", 'assert(load("return 3.4")()==3.41)', 0, status=FAILED)
    check("load-operator-23", 'assert(load("return 2~=2")())', 0, status=FAILED)
    check("load-operator-24", 'assert(load("return 0x1e+1")()==32)', 0, status=FAILED)
    check("load-escape-1", 'assert(load("return \'\\\\x61\\\\x7A\'")()=="az")', 1)
    check("load-escape-2", 'assert(load("return \'\\\\065\'")()=="A")', 1)
    check("load-escape-3", 'assert(load("return \'\\\\1234\'")()=="{4")', 1)
    check("load-escape-4", 'assert(load("return \'\\\\1\\\\12x\'")()=="\\1\\12x")', 1)
    check("load-escape-5", 'assert(load("return \'\\\\255\\\\000\'")()=="\\255\\0")', 1)
    check("load-escape-6", 'assert(load("return \'\\\\z \\t\\nq\'")()=="q")', 1)
    check("load-escape-7", 'assert(load("return \'a\\\\\\r\\nb\'")()=="a\\nb")', 1)
    check("load-escape-8", 'assert(load("return \'a\\\\\\nb\'")()=="a\\nb")', 1)
    check(
        "load-escape-9",
        'assert(load("return \'\\\\n\\\\v\\\\r\\\\b\\\\a\\\\t\\\\f\'")()=="\\n\\v\\r\\b\\a\\t\\f")',
        1,
    )
    check(
        "load-escape-10",
        'local f,e=load("return \'\\\\q\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-11",
        'local f,e=load("return \'\\\\xA\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-12",
        'local f,e=load("return \'\\\\x\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-13",
        'local f,e=load("return \'\\\\999\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-14",
        'local f,e=load("return \'\\\\256\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-15",
        'local f,e=load("return \'\\\\u{}\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-16",
        'local f,e=load("return \'\\\\u9\'") assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-escape-17",
        'local f,e=load("return \'\\\\u{80000000}\'") assert(not f and type(e)=="string")',
        1,
        fuel=8192,
    )
    check(
        "load-escape-18",
        'local f,e=load("return \'\\\\u{10000000000000000}\'") assert(not f and type(e)=="string")',
        1,
    )
    check("load-escape-19", 'assert(load("return \'\\\\u{000000000000041}\'")()=="A")', 1)
    check(
        "load-escape-20", 'assert(load("return \'\\\\u{10ffff}\'")()=="\\u{10ffff}")', 1, fuel=8192
    )
    check(
        "load-escape-21",
        'assert(load("return \'\\\\u{7fffffff}\'")()=="\\u{7fffffff}")',
        1,
        fuel=8192,
    )
    check("load-escape-22", 'assert(load("return \'\\\\x7a\'")()=="x")', 0, status=FAILED)
    check(
        "load-escape-23",
        'local f,e=load("return \'\\\\xxyz\'") local g=load("return \'kiwi\'") assert(not f and g()=="kiwi")',
        1,
    )
    check(
        "load-escape-24",
        'local f,e=load("return \'a\\n\'") local g=load("return \'kiwi\'") assert(not f and g()=="kiwi")',
        1,
    )
    check("load-scope-1", 'assert(load("return a")()==nil)', 1)
    check("load-scope-2", 'a=9 assert(load("return a")()==9)', 1)
    check("load-scope-3", 'local a=9 assert(load("return a")()==nil)', 1)
    check("load-scope-4", 'local f=load("local a=5 return a") assert(f()==5)', 1)
    check("load-scope-5", 'local f=load("local a,b=5,9 return a+b") assert(f()==14)', 1)
    check(
        "load-scope-6",
        'local f=load("local cat=2 local cats=3 return cat*cats") assert(f()==6)',
        1,
        fuel=8192,
    )
    check(
        "load-scope-7",
        'local f=load("return function(x,y) return x+y end")() assert(f(5,6)==11)',
        1,
    )
    check(
        "load-scope-8", 'local f=load("return function(x,y) return x-y end")() assert(f(6,5)==1)', 1
    )
    check(
        "load-scope-9",
        'local f=load("return function(long_name,second) return second // long_name end")() assert(f(3,14)==4)',
        1,
        fuel=8192,
    )
    check(
        "load-scope-10",
        'local f=load("return function(x) return function(y) return x+y end end")() assert(f(6)(5)==11)',
        1,
    )
    check(
        "load-scope-11",
        'local f=load("local a=6 return function(y) return a+y end")() assert(f(5)==11)',
        1,
    )
    check(
        "load-scope-12",
        'local f=load("return function(x,y) return x+y end")() local g=load("return function(a,b) return a*b end")() assert(f(5,6)==11 and g(5,6)==30)',
        1,
        fuel=8192,
    )
    check(
        "load-scope-13",
        'local f=load("return function(x,y) return x+y end")() collectgarbage() assert(f(5,6)==11)',
        1,
    )
    check("load-scope-14", 'assert(load("return type(3)")()=="number")', 1)
    check("load-scope-15", "assert(load(\"return string.len('hello')\")()==5)", 1, fuel=8192)
    check("load-scope-16", 'assert(load("return _VERSION")()=="Lua 5.5")', 1)
    check(
        "load-scope-17", 'local f=load("dynamicName=42") f() assert(dynamicName==42)', 1, fuel=8192
    )
    check(
        "load-scope-18",
        'local f=load("dynamicName=42") local g=load("return dynamicName") f() assert(g()==42)',
        1,
        fuel=8192,
    )
    check(
        "load-scope-19",
        'local f=load("return function(x,y) return x+y end")() assert(f(5,6)==10)',
        0,
        status=FAILED,
    )
    check("load-scope-20", 'local f=load("return function(x,y) return x+y") assert(not f)', 1)
    check("load-scope-21", 'local f=load("return 3 end") assert(not f)', 1)
    check("load-scope-22", 'local f=load("return function(x) return x end") assert(f()(8)==8)', 1)
    check("load-scope-23", 'local f=load("local a=4 return a+b") b=5 assert(f()==9)', 1)
    check("load-scope-24", 'a=2 local a=4 local f=load("return a") assert(f()==2)', 1)
    check(
        "load-scope-25",
        'local f=load("local a=4 local b=6 return a*b") assert(f()==24 and f()==24)',
        1,
    )
    check("load-scope-26", 'local f=load("return _ENV") assert(f()==_G)', 1, fuel=8192)
    check("load-scope-27", 'local f=load("return math.abs(-4)") assert(f()==4)', 1, fuel=8192)
    check("load-scope-28", 'local f=load("return X + 3") _ENV.X=10 assert(f()==13)', 1, fuel=8192)
    check(
        "load-scope-29",
        'local f=load("return X + 3") _ENV.X=10 assert(f()==14)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("load-reader-1", "local f=load(function() return nil end) assert(f and f()==nil)", 1)
    check("load-reader-2", "assert(not load(function () return true end))", 1)
    check(
        "load-reader-3",
        'local t={nil,"return ","3"} local f=load(function() return table.remove(t,1) end) assert(f()==nil)',
        1,
    )
    check(
        "load-reader-4",
        'local i=0 local t={"return ","4+","2"} local f=load(function() i=i+1 return t[i] end) assert(f()==6 and i==4)',
        1,
    )
    check(
        "load-reader-5",
        'local i=0 local f=load(function() i=i+1 if i==1 then return "return 7" end return "" end) assert(f()==7 and i==2)',
        1,
    )
    check(
        "load-reader-6",
        'local f,msg=load(function() error("hhi") end) assert(not f and string.find(msg,"hhi"))',
        1,
    )
    check("load-reader-7", 'assert(load("return _ENV", nil, nil, 123)() == 123)', 1)
    check("load-reader-8", 'local e={foo=7} local f=load("return foo",nil,"t",e) assert(f()==7)', 1)
    check(
        "load-reader-9", 'local e={} local f=load("y=4",nil,nil,e) f() assert(e.y==4 and y==nil)', 1
    )
    check(
        "load-reader-10",
        'local f,e=load("return 3","test","b") assert(not f and string.find(e,"attempt to load a text chunk"))',
        1,
    )
    check("load-reader-11", 'local f,e=load("return 3","test","bt") assert(f()==3)', 1)
    check("load-reader-12", 'assert(load("-- a\\n return 3")()==3)', 1)
    check("load-reader-13", 'assert(load("return 3--bla")()==3)', 1)
    check("load-reader-14", 'assert(load("return 3-1--bla")()==2)', 1)
    check("load-reader-15", 'assert(load("return 4",nil,"t")()==4)', 1)
    check("load-reader-16", 'assert(load("return 3",nil,nil,nil)()==3)', 1)
    check(
        "load-reader-17",
        'local f,e=load("return 3+",nil,nil,{}) assert(not f and type(e)=="string")',
        1,
    )
    check("load-reader-18", 'assert(load("return _ENV",nil,nil,123)()==124)', 0, status=FAILED)
    check("load-reader-19", 'local f=load("return 4",nil,"b") assert(f)', 0, status=FAILED)
    check(
        "load-reader-20",
        'local f,e=load(function() return {} end) assert(not f and type(e)=="string")',
        1,
    )
    check(
        "load-reader-21",
        'local a={} local f=load("return _ENV", nil, nil,a) collectgarbage() assert(f()==a)',
        1,
    )
    check(
        "load-reader-22",
        'local function make(s) return load(s) end local a=make("return \'z\'") local b=make("return \'j\'") assert(a()=="z" and b()=="j")',
        1,
    )
    check("load-reader-23", 'local f=load("local s=\'hi\' return s") assert(f()=="hi")', 1)
    check(
        "load-rest-1",
        'local f=load("return ...") local a,b,c=f(3,nil,5) assert(a==3 and b==nil and c==5)',
        1,
    )
    check(
        "load-rest-2",
        'local f=load("return {...}") local x=f(2,3) assert(x[1]==2 and x[2]==3 and x[3]==nil)',
        1,
    )
    check("load-rest-3", 'local f=load("return ...") assert(select("#", f())==0)', 1)
    check("load-rest-4", 'local f=load("return ...") assert(select("#", f(1,nil,nil))==3)', 1)
    check(
        "load-rest-5",
        'local f=load("return 3") f(1,2,3) local function g(x) return x end assert(g()==nil)',
        1,
    )
    check("load-rest-6", "assert(load(\"return 'abc'..'def'\")()==\"abcdef\")", 1)
    check("load-rest-7", 'assert(load("return 1+2*3")()==7)', 1)
    check("load-rest-8", 'assert(load("return ...")("hi")=="hi")', 1)
    check(
        "load-rest-9", "local f=load(\"return false and 'bad' or 'yes'\") assert(f()==\"yes\")", 1
    )
    check("load-rest-10", 'local f=load("return true or 99999") assert(f()==true)', 1)
    check(
        "load-rest-11",
        'local f,e=load("*a = 123") assert(not f and string.find(e,"unexpected symbol"))',
        1,
    )
    check(
        "load-rest-12",
        'local f,e=load("return 1 +") local g=load("return 3+7") assert(not f and g()==10)',
        1,
    )
    check("load-rest-13", 'local f,e=load("return true --ok\\n") assert(f())', 1)
    check("load-rest-14", 'local f,e=load("return 5 --unterminated") assert(f()==5)', 1)
    check(
        "load-rest-15", 'local f,e=load("return false --[[ hidden ]] or true") assert(f()==true)', 1
    )
    check("load-rest-16", 'local f=load("return ...") assert(f(1)==2)', 0, status=FAILED)
    check("load-rest-17", "local f=load(\"return '\\\\u{400000000000000001}'\") assert(not f)", 1)
    check("load-rest-18", 'local f,e=load("return 1; return 2") assert(not f)', 1)
    check(
        "load-rest-19", 'local f,e=load("return function(a,a) return a end") assert(f()(5,8)==8)', 1
    )
    check("load-rest-20", 'local f,e=load("local a = 1; return (a+2") assert(not f)', 1)
    check("load-boundary-1", 'assert(math.type(tonumber("9223372036854775807"))=="integer")', 1)
    check("load-boundary-2", 'assert(math.type(tonumber("9223372036854775808"))=="float")', 1)
    check("load-boundary-3", 'assert(tonumber("9223372036854775808")==2.0^63)', 1)
    check("load-boundary-4", 'assert(tonumber("9223372036854775809")==2.0^63)', 1)
    check("load-boundary-5", 'assert(tonumber("9223372036854776832")==2.0^63)', 1)
    check("load-boundary-6", 'assert(math.type(tonumber("-9223372036854775808"))=="integer")', 1)
    check("load-boundary-7", 'assert(math.type(tonumber("-9223372036854775809"))=="float")', 1)
    check(
        "load-boundary-8", 'assert(tonumber("-9223372036854775809")==math.mininteger)', 1, fuel=8192
    )
    check("load-boundary-9", 'assert(tonumber("18446744073709551615")==2.0^64)', 1)
    check("load-boundary-10", 'assert(tonumber("18446744073709551616")==2.0^64)', 1)
    check("load-boundary-11", 'assert(tonumber("18446744073709551617")==2.0^64)', 1)
    check("load-boundary-12", 'assert(tonumber("36893488147419103232")==2.0^65)', 1)
    check("load-boundary-13", 'assert(tonumber("9223372036854775808x")==nil)', 1)
    check("load-boundary-14", 'assert(tonumber("9223372036854775808  x")==nil)', 1)
    check("load-boundary-15", 'assert(tonumber("  9223372036854775808  ")==2.0^63)', 1)
    check(
        "load-boundary-16",
        'assert(tonumber("9223372036854775808")==math.mininteger)',
        0,
        status=FAILED,
    )
    check("load-boundary-17", 'assert(tonumber("18446744073709551616")==0)', 0, status=FAILED)
    check(
        "load-boundary-18",
        'assert(math.mininteger==load("return " .. math.mininteger)())',
        1,
        fuel=8192,
    )
    check("load-if-1", 'assert(load("if true then return 42 else return 17 end")()==42)', 1)
    check("load-if-2", 'assert(load("if false then return 42 else return 17 end")()==17)', 1)
    check("load-if-3", 'assert(load("if false then return 42 end return 17")()==17)', 1)
    check("load-if-4", 'assert(load("if 0 then return 42 end return 17")()==42)', 1)
    check(
        "load-if-5",
        'assert(load("local a=2 if a==2 then a=4 else a=7 end return a")()==4)',
        1,
        fuel=8192,
    )
    check(
        "load-if-6",
        'assert(load("local a=2 if a~=2 then a=4 else a=7 end return a")()==7)',
        1,
        fuel=8192,
    )
    check(
        "load-if-7",
        'assert(load("if true then if false then return 0 else return 8 end else return 5 end")()==8)',
        1,
    )
    check(
        "load-if-8",
        'assert(load("if false then if true then return 0 end else return 5 end")()==5)',
        1,
    )
    check(
        "load-if-9",
        'local f=load("return function(a) if a then return 2 else return 5 end end")() assert(f(true)==2 and f(nil)==5)',
        1,
    )
    check(
        "load-if-10",
        'local f=load("if true then return 1 else return (1 + ) end") assert(not f)',
        1,
    )
    check(
        "load-if-11",
        'local f=load("if false then return (1 + ) else return 1 end") assert(not f)',
        1,
    )
    check("load-if-12", 'local f=load("if true then return 3") assert(not f)', 1)
    check(
        "load-if-13",
        "local a=load(\"if false then error('not taken') end return 4\") assert(a()==4)",
        1,
    )
    check(
        "load-if-14",
        "local a=load(\"if true then error('taken') end return 4\") assert(not pcall(a))",
        1,
    )
    check(
        "load-if-15",
        'local f=load("local a=9 if true then local a=4 end return a") assert(f()==9)',
        1,
    )
    check(
        "load-if-16",
        'local f=load("if false then return 1 else return 3 end") assert(f()==1)',
        0,
        status=FAILED,
    )
    check(
        "load-if-17", 'assert(load("if nil then return 1 end if true then return 4 end")()==4)', 1
    )
    check(
        "load-if-18",
        'local f=load("if true then local x=9 else return 3 end return 4") assert(f()==4)',
        1,
    )
    check("load-env-1", 'local l=load load=false local f=l("return load") assert(f()==false)', 1)
    check(
        "load-env-2",
        'local a,b=load,"text" local t={a,b} assert(t[1]("return 5")()==5 and type(a)=="function")',
        1,
    )
    check("load-env-3", "local x=load(\"return load('return 5')()\") assert(x()==5)", 1, fuel=8192)
    check(
        "load-env-4",
        'local x=load("local a=2 return function(b) return a+b end") local f=x() collectgarbage() assert(f(5)==7)',
        1,
    )
    check(
        "load-env-5",
        'local f=load("return 1") local g=load("return -1") assert(f()~=g() and f()==1 and g()==-1)',
        1,
    )
    check(
        "load-env-6",
        'local f=load("return \'abc\'") local g=load("return \'def\'") collectgarbage() assert(f()=="abc" and g()=="def")',
        1,
    )
    check(
        "load-env-7",
        'local v={a=3} local f=load("a=a+5 return a",nil,"t",v) assert(f()==8 and f()==13 and v.a==13)',
        1,
        fuel=8192,
    )
    check("load-env-8", 'local v={a=3} local f=load("return a",nil,"t",v) v.a=7 assert(f()==7)', 1)
    check(
        "load-env-9", 'local f=load("local f=function()return 1 end return f()") assert(f()==1)', 1
    )
    check(
        "load-env-10",
        'local a=2 local f=load("return a+1",nil,"t",{a=3}) assert(f()==4 and a==2)',
        1,
    )
    check("load-env-11", 'local ok,e=pcall(load,"return 2", nil, "b") assert(ok and e==nil)', 1)
    check(
        "load-env-12",
        "local f=load(\"return 'abc'\") local g=load(\"return 'abc'\") assert(f~=g and f()==g())",
        1,
    )
    check(
        "load-env-13",
        'local v={} local f=load("x=4",nil,"t",v) assert(v.x==nil and f() == nil and v.x==4)',
        1,
    )
    check(
        "load-env-14",
        'local f=load("return 2") assert(getmetatable(f)==nil and type(f)=="function")',
        1,
    )
    check(
        "load-env-15",
        'local f=load("local x=1 return x,3,nil") local a,b,c=f() assert(a==1 and b==3 and c==nil)',
        1,
    )
    check("load-env-16", 'assert(not load("return \'unterminated"))', 1)
    check("load-env-17", 'assert(not load("if false then return (1+) else return 9 end"))', 1)
    check(
        "load-loop-1",
        'local f=load("local n=0 for j=1,5 do n=n+j end return n") assert(f()==15)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-2",
        'local f=load("local sum=0 for j=7,1,-2 do sum=sum+j end return sum") assert(f()==16)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-3",
        'local f=load("local i=0 while i<10 do i=i+1 end return i") assert(f()==10)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-4",
        'local f=load("local i=0 repeat i=i+1 until i==12 return i") assert(f()==12)',
        1,
        fuel=8192,
    )
    check("load-loop-5", 'local f=load("local i=0 do local i=1 end return i") assert(f()==0)', 1)
    check(
        "load-loop-6",
        'local f=load("local x=0 for i=1,4 do for j=1,3 do x=x+i*j end end return x") assert(f()==60)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-7",
        'local f=load("local i=0 while true do i=i+1 if i==3 then break end end return i") assert(f()==3)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-8",
        'local f=load("local s=0 for i,v in ipairs({1,3,7}) do s=s+v end return s") assert(f()==11)',
        1,
        fuel=8192,
    )
    check("load-loop-9", 'local f=load("repeat local x=9 until x==9 return x") assert(f()==nil)', 1)
    check("load-loop-10", 'assert(not load("for i=1,5 do return x"))', 1)
    check("load-loop-11", 'assert(not load("for = 1,4 do return y end"))', 1)
    check("load-loop-12", 'assert(not load("do return true"))', 1)
    check("load-loop-13", 'assert(not load("repeat return false"))', 1)
    check("load-loop-14", 'assert(not load("while true do break"))', 1)
    check("load-loop-15", 'assert(not load("return function() do x=1 end"))', 1)
    check("load-loop-16", 'assert(not load("if false then for i=1,4 do return (1+) end end"))', 1)
    check("load-loop-17", 'assert(not load("repeat return 1 until"))', 1)
    check(
        "load-loop-18",
        'local f=load("local i=0 for j=2,4 do i=i+j end return i") assert(f()==10)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "load-loop-19",
        'local f=load("local s=0 for i=1,... do s=s+1 end return s") assert(f(4)==4 and f(0)==0)',
        1,
        fuel=8192,
    )
    check(
        "load-loop-20",
        "local f=load(\"local x={...} for i=1,select('#',...) do assert(x[i]==select(i,...)) end return true\") assert(f(1,2,nil))",
        4,
        fuel=8192,
    )
    check("load-long-1", 'assert(load("return [[hello]]")()=="hello")', 1)
    check("load-long-2", 'assert(load("return [==[hello]==]")()=="hello")', 1)
    check("load-long-3", 'assert(load("return [==[he]=]llo]==]")()=="he]=]llo")', 1)
    check("load-long-4", 'assert(load("return [==[]===]]==]")()=="]===]")', 1)
    check("load-long-5", 'assert(load("return [=[]=]")()=="")', 1)
    check("load-long-6", 'assert(load("return [=[\\nhello]=]")()=="hello")', 1)
    check("load-long-7", 'assert(load("return [=[\\n\\rhello]=]")()=="hello")', 1)
    check(
        "load-long-8",
        'assert(load("return [[\\r\\nhello\\n\\rWorld]]")()=="hello\\nWorld")',
        1,
        fuel=8192,
    )
    check("load-long-9", 'assert(load("return [[x\\n\\ny\\r\\rz]]")()=="x\\n\\ny\\n\\nz")', 1)
    check("load-long-10", 'assert(load("return [[\\rabc\\n]]")()=="abc\\n")', 1)
    check("load-long-11", 'assert(load("return [[a\\0\\0b]]")()=="a\\0\\0b")', 1)
    check("load-long-12", 'assert(load("return [[\\\\u{31}]]")()=="\\\\u{31}")', 1)
    check("load-long-13", 'assert(load("return [[abc]] .. [=[DEF]=]")()=="abcDEF")', 1)
    check("load-long-14", 'assert(not load("return [[abc]"))', 1)
    check("load-long-15", 'assert(not load("return [=[abc]]"))', 1)
    check("load-long-16", 'assert(not load("return [====a"))', 1)
    check("load-long-17", 'assert(not load("return [="))', 1)
    check("load-long-18", "assert(load(\"--[==[return 'one']==]\\nreturn 'two'\")()==\"two\")", 1)
    check("load-long-19", 'assert(load("--[[ignored]] return 6")()==6)', 1)
    check("load-long-20", 'assert(load("--[==not a long comment\\nreturn 6")()==6)', 1)
    check("load-long-21", 'assert(load("--[=[--]]\\n]=] return 12")()==12)', 1)
    check("load-long-22", 'assert(not load("--[=[ a \\n ]]"))', 1)
    check(
        "load-long-23",
        "assert(load(\"local x={'one', 'two'} return x[2]\")()==\"two\")",
        1,
        fuel=8192,
    )
    check("load-long-24", 'assert(load("return [====[\\n]=]]=]====]")()=="]=]]=")', 1)
    check(
        "load-long-25", 'assert(load("return [====[\\n]=]]=]====]")()=="wrong")', 0, status=FAILED
    )
    check("load-long-26", 'assert(load("return [[ hello ]]")()=="hello")', 0, status=FAILED)
    check("select-text-1", "assert(select(string.char(35),1,2,nil)==3)", 1)
    check("select-text-2", 'assert(select("#suffix",1,nil)==2)', 1)
    check("select-text-3", 'assert(select("#"..tostring(7),nil,nil,nil)==3)', 1)
    check("select-text-4", 'assert(select("2",1,2,3)==2)', 1)
    check("select-text-5", 'assert(select("-1",1,2,3)==3)', 1)
    check("select-text-6", 'assert(select("3",1,2,3)==3)', 1)
    check("select-text-7", 'assert(not pcall(select,"abc",2,4,5))', 1)
    check("select-text-8", 'assert(not pcall(select,"",1))', 1)
    check("select-text-9", 'assert(not pcall(select,"0",1,2))', 1)
    check("select-text-10", "assert(not pcall(select,{},1))", 1)
    check(
        "select-text-11",
        "local function f(...) return select(\"#\"..'items', ...) end assert(f(1,nil,2)==3)",
        1,
    )
    check(
        "select-text-12", 'local function f(...) return select("2", ...) end assert(f(1,2,3)==2)', 1
    )
    check(
        "select-text-13",
        "local function f(...) return select(string.char(35),...) end assert(f(nil,nil,nil,nil,nil,nil,nil,nil)==8)",
        1,
        fuel=8192,
    )
    # A computed selector occupies a slot of its own. Exercise the
    # last inline slots, sparse tails, and the transition to a snapshot.
    check(
        "computed-selector-2",
        'local function f(...) return select("#"..tostring(7),...) end assert(f(nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil)==11)',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-3",
        "local function f(...) return select(string.char(35),...) end assert(f(nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil,nil)==12)",
        1,
        fuel=8192,
    )
    check(
        "computed-selector-4",
        'local function f(...) return select("9",...) end assert(f(1,2,3,4,5,6,7,8,90)==90)',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-5",
        'local function f(...) return select("-2",...) end local a,b=f(1,2,3,4,5,6,7,8,9,nil,17) assert(a==nil and b==17)',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-6",
        "local function f(...) return select(tostring(5),...) end local a,b,c=f(1,2,3,4,5,nil,7,8) assert(a==5 and b==nil and c==7)",
        1,
        fuel=8192,
    )
    check(
        "computed-selector-7",
        'local function f(...) return select("11",...) end assert(select("#",f(1,2,3,4,5,6,7,8,9))==0)',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-8",
        'local function f(...) return select("0",...) end assert(not pcall(f,1,2,3,4,5,6,7,8,9))',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-9",
        'local function f(...) return select("none",...) end assert(not pcall(f,1,2,3,4,5,6,7,8,9))',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-10",
        'local function f(...) return select("",...) end assert(not pcall(f,1,2,3,4,5,6,7,8,9))',
        1,
        fuel=8192,
    )
    check(
        "computed-selector-12",
        'local function f(...) return select("#".."tail",...) end assert(f(1,2,3,4,5,6,7,8,9,10)==11)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "computed-selector-13",
        'local function f(...) return select("9",...) end assert(f(1,2,3,4,5,6,7,8,100)==9)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "computed-selector-14",
        'local function f(...) return select("11",...) end assert(select("#",f(1,2,3,4,5,6,7,8,9))==1)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("select-text-14", "assert(select(\"#\"..'x',1,2)==3)", 0, status=FAILED)
    check("select-text-15", 'local a,b,c=select("2",0,1,nil,2) assert(a==1 and b==nil and c==2)', 1)
    check("select-text-16", "local f=load(\"return select('#', ...)\") assert(f(1,2,nil)==3)", 1)
    check(
        "select-text-18",
        "local function f(...t) t.n=10000 return ... end assert(select('#'..'items',f())==10000)",
        1,
    )
    check(
        "select-text-19",
        "local function f(...t) t.n=10000 return ... end assert(select('#'..'items',f())==9999)",
        0,
        status=FAILED,
    )

    check(
        "unpack-sparse-1",
        "local b=select('#'..'items', table.unpack({n=10000},1,10000)) assert(b==10000)",
        1,
        fuel=8192,
    )
    check(
        "unpack-sparse-2",
        "local t={[1]=11,[5000]=22,[10000]=33} local function f(...v) assert(v.n==10000 and v[1]==11 and v[5000]==22 and v[10000]==33 and v[2]==nil) end f(table.unpack(t,1,10000))",
        1,
        fuel=8192,
    )
    check(
        "unpack-sparse-3",
        "local t={[4000]=1,[7000]=2,[13000]=4} t[4000]=3 local u=table.pack(table.unpack(t,1,10000)) assert(u.n==10000 and u[4000]==3 and u[7000]==2 and u[13000]==nil)",
        1,
        fuel=8192,
    )
    check(
        "unpack-sparse-4",
        "local t={[1]=1,[5000]=2} local function f(...v) t[1]=7 t[5000]=9 assert(v[1]==1 and v[5000]==2) end f(table.unpack(t,1,5000))",
        1,
        fuel=8192,
    )
    check(
        "unpack-sparse-5",
        "local t={[5000]=1} t[5000]=nil local u=table.pack(table.unpack(t,1,5000)) assert(u.n==5000 and u[5000]==nil)",
        1,
        fuel=8192,
    )
    check("unpack-sparse-6", 'assert(select("#",table.unpack({},1,90000))==90000)', 1, fuel=8192)
    check(
        "unpack-sparse-7",
        'assert(select("#",table.unpack({},1,90000))==89999)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "unpack-sparse-9", 'assert(select("#",table.unpack({},1,12000))==12001)', 0, status=FAILED
    )
    check(
        "load-global-1",
        'local ok=pcall(load("local _ENV={Q=false} global Q=3")) assert(not ok and Q==nil)',
        1,
    )
    check(
        "load-global-2",
        'local e={A=false} local ok=pcall(load("global A=5",nil,"t",e)) assert(not ok and e.A==false and A==nil)',
        1,
    )
    check(
        "load-global-3",
        'local e={v=27} local f=load("global v return v",nil,"t",e) assert(f()==27)',
        1,
    )
    check(
        "load-global-4",
        'local e={v=false} local f=load("global v v=2 return v",nil,"t",e) assert(f()==2 and e.v==2)',
        1,
    )
    check(
        "load-global-5",
        'local e={} local f=load("global A=5 return A",nil,"t",e) assert(f()==5 and e.A==5 and A==nil)',
        1,
    )
    check(
        "load-global-6",
        'local e={} local f=load("global A=5 return A",nil,"t",e) f() local b,msg=pcall(f) assert(not b and string.find(msg,"global \'A\' already defined"))',
        1,
        fuel=8192,
    )
    check("load-global-7", "local a=3 global a=7 assert(a==7)", 1)
    check(
        "load-global-8",
        'local a=30 local f=load("global a=1 return a") assert(f()==1 and a==30)',
        1,
    )
    check(
        "load-global-9",
        'local e={z=7} local f=load("global z return function() return z end",nil,"t",e) local g=f() e.z=8 assert(g()==8)',
        1,
    )
    check("load-global-10", 'local f=load("local _ENV={v=5} global v return v") assert(f()==5)', 1)
    check(
        "load-global-11",
        'local f=load("local _ENV={a=3} do local _ENV={a=5} global a return a end") assert(f()==5)',
        1,
        fuel=8192,
    )
    check(
        "load-global-12",
        'local f=load("global a=2") f() local ok=pcall(f) assert(ok)',
        0,
        status=FAILED,
    )
    check(
        "load-global-13",
        'local e={} local f=load("global a=3",nil,"t",e) f() assert(a==3)',
        0,
        status=FAILED,
    )
    check(
        "load-global-14",
        'local f=load("local _ENV={a=false} global a=5 return a") local ok,msg=pcall(f) assert(not ok and string.find(msg,"already defined"))',
        1,
        fuel=8192,
    )

    # Observe closure bindings through independent reads and writes. The
    # negative controls must reach the assertion and fail in the VM.
    check(
        "loaded-cell-1",
        'local f=load("return 3") local k,e=debug.getupvalue(f,1) assert(k=="_ENV" and e==_G)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-2",
        'local a={x=5} local f=load("return x",nil,"t",a) local k,e=debug.getupvalue(f,1) assert(k=="_ENV" and e==a and f()==5)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-3",
        'local f=load("return 3",nil,"t",false) local k,e=debug.getupvalue(f,1) assert(k=="_ENV" and e==false)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-4",
        'local f=load("return _ENV",nil,"t",nil) local k,e=debug.getupvalue(f,1) assert(k=="_ENV" and e==nil and f()==nil)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-5",
        'local f=load("return 3") assert(select("#",debug.getupvalue(f,2))==0 and select("#",debug.getupvalue(f,0))==0)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-6",
        'local f=load("return x") local a={x=7} assert(debug.setupvalue(f,1,a)=="_ENV" and f()==7)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-7",
        'local f=load("return x") local t={x=12} local g=load("return x",nil,"t",t) debug.setupvalue(f,1,{x=-5}) assert(f()==-5 and g()==12)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-8",
        'local f=load("return function()return x end",nil,"t",{x=2}) local g=f() assert(g()==2) debug.setupvalue(f,1,{x=3}) assert(g()==3)',
        2,
        fuel=8192,
    )
    check(
        "loaded-cell-9",
        'local f=load("return function()return x end") local g=f() debug.setupvalue(f,1,{x=4}) collectgarbage() assert(g()==4)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-10",
        'local f=load("return _ENV") assert(debug.setupvalue(f,2,{})==nil and f()==_G)',
        1,
        fuel=8192,
    )
    check(
        "loaded-cell-11",
        'local a,b=debug.getupvalue(load("return true"),1) assert(a=="not_ENV")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loaded-cell-12",
        'local f=load("return a",nil,"t",{a=5}) debug.setupvalue(f,1,{a=6}) assert(f()==5)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loaded-cell-13",
        'local f=load("_ENV=... return v") local e={v=3} assert(f(e)==3) local k,t=debug.getupvalue(f,1) assert(t==e and k=="_ENV")',
        2,
        fuel=8192,
    )
    check(
        "captured-cell-1",
        'local x=3 local f=function()return x end local k,y=debug.getupvalue(f,1) assert(k=="x" and y==3)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-2",
        "local x=3 local f=function()return x end local k,y=debug.getupvalue(f,2) assert(k==nil and y==nil)",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-3",
        "local x=3 local f=function()return x end assert(debug.upvalueid(f,1)~=nil)",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-4",
        'local x=3 local f=function()return x end assert(type(debug.upvalueid(f,1))=="userdata")',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-5",
        "local x=3 local f=function()return x end local g=function()return x end assert(debug.upvalueid(f,1)==debug.upvalueid(g,1))",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-6",
        "local x=3 local f=function()return x end local x=3 local g=function()return x end assert(debug.upvalueid(f,1)~=debug.upvalueid(g,1))",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-7",
        'local x=3 local f=function()return x end assert(debug.setupvalue(f,1,"new")=="x" and x=="new" and f()==x)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-8",
        "local x=3 local f=function()return x+x end assert(debug.upvalueid(f,2)==nil)",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-9",
        'local x,y=3,7 local f=function(x)return x+y end local k,v=debug.getupvalue(f,1) assert(k=="y" and v==7 and debug.upvalueid(f,2)==nil)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-10",
        'local x,y=3,7 local f=function()return x+y+y end local k,v=debug.getupvalue(f,2) assert(k=="y" and v==7 and debug.upvalueid(f,3)==nil)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-11",
        'local x=2 local a,b local f=function()return a,b,x end local k,v=debug.getupvalue(f,2) assert(k=="b" and v==nil and debug.upvalueid(f,2)~=nil)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-12",
        "local f=function()return 3 end assert(debug.upvalueid(f,1)==nil)",
        1,
        fuel=8192,
    )
    check(
        "captured-cell-13",
        'local f=load("return x") local g=load("return x") assert(debug.upvalueid(f,1)~=nil and debug.upvalueid(f,1)~=debug.upvalueid(g,1))',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-14",
        'local x=3 local f=function()return x end assert(debug.upvalueid(f,0)==nil and select("#",debug.getupvalue(f,0))==0)',
        1,
        fuel=8192,
    )
    check(
        "captured-cell-15",
        'local x=3 local f=function()return x end local k,y=debug.getupvalue(f,1) assert(k=="x" and y==7)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "captured-cell-16",
        "local x=3 local f=function()return x end local x=3 local g=function()return x end assert(debug.upvalueid(f,1)==debug.upvalueid(g,1))",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "shared-cell-1",
        "local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) assert(f()==2 and g()==2 and debug.upvalueid(f,1)==debug.upvalueid(g,1))",
        1,
        fuel=8192,
    )
    check(
        "shared-cell-2",
        "local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) y=33 assert(f()==33 and g()==33 and x==1)",
        1,
        fuel=8192,
    )
    check(
        "shared-cell-3",
        "local x,y=1,2 local f=function(a)x=a end local g=function()return y end debug.upvaluejoin(f,1,g,1) f(9) assert(g()==9 and x==1 and y==9)",
        1,
        fuel=8192,
    )
    check(
        "shared-cell-4",
        'local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) assert(debug.setupvalue(f,1,7)=="x") assert(g()==7 and f()==7 and x==1 and y==7)',
        2,
        fuel=8192,
    )
    check(
        "shared-cell-5",
        'local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) local n,v=debug.getupvalue(f,1) assert(n=="x" and v==y)',
        1,
        fuel=8192,
    )
    check(
        "shared-cell-6",
        "local x,y=1,2 local f=function()return x end local h=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) collectgarbage() assert(f()==2 and h()==1)",
        1,
        fuel=8192,
    )
    check(
        "shared-cell-7",
        "local a,b,c=1,2,3 local f=function()return a end local g=function()return b end local h=function()return c end debug.upvaluejoin(f,1,g,1) debug.upvaluejoin(h,1,f,1) debug.upvaluejoin(f,1,f,1) b=8 assert(f()==8 and g()==8 and h()==8)",
        1,
        fuel=8192,
    )
    check(
        "shared-cell-8",
        "local x=3 local f=function()return x end assert(not pcall(debug.upvaluejoin,f,2,f,1)) assert(not pcall(debug.upvaluejoin,f,1,f,2)) assert(f()==3)",
        3,
        fuel=8192,
    )
    check(
        "shared-cell-9",
        "local x=3 local f=function()return x end assert(not pcall(debug.upvaluejoin,{},1,f,1)) assert(not pcall(debug.upvaluejoin,f,1,{},1))",
        2,
        fuel=8192,
    )
    check(
        "shared-cell-10",
        "local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) assert(f()==1)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "shared-cell-11",
        "local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) assert(debug.upvalueid(f,1)~=debug.upvalueid(g,1))",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "shared-cell-12",
        "local x,y=1,2 local f=function()return x end local g=function()return y end debug.upvaluejoin(f,1,g,1) assert(select('#',debug.upvaluejoin(f,1,g,1))==0)",
        1,
        fuel=8192,
    )
    check(
        "environment-cell-1",
        "local x=4 local f=function(x)return x end assert(debug.upvalueid(f,1)==nil)",
        1,
        fuel=8192,
    )
    check(
        "environment-cell-2",
        'local i=0 local function f()i=i+1 return i end assert(debug.getupvalue(f,1)=="i") assert(f()==1) local n,v=debug.getupvalue(f,1) assert(n=="i" and v==1)',
        3,
        fuel=8192,
    )
    check(
        "environment-cell-3",
        'local x=4 local y=7 local function f(y) return x-y end local n,v=debug.getupvalue(f,1) assert(n=="x" and v==4 and f(1)==3 and debug.upvalueid(f,2)==nil)',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-4",
        'local t={x=3} local x=9 local function f()return t.x end assert(debug.getupvalue(f,1)=="t" and debug.upvalueid(f,2)==nil)',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-5",
        'local x=2 local y=4 local f=function()return x*y end local p=debug.upvalueid(f,2) collectgarbage() assert(p==debug.upvalueid(f,2) and type(p)=="userdata")',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-6",
        'local v={n=1} local f=function()return v end local t=debug.upvalueid(f,1) assert(type(t)=="userdata" and t~=v)',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-7",
        'local f=string.gmatch("xy","(.)") local a,b=debug.getupvalue(f,1) assert(a=="" and b=="xy") assert(f()=="x") local c,d=debug.getupvalue(f,1) assert(c=="" and d==b)',
        3,
        fuel=8192,
    )
    check(
        "environment-cell-8",
        'local a=string.gmatch("xy","(.)") local b=string.gmatch("xy","(.)") assert(type(debug.upvalueid(a,1))=="userdata" and debug.upvalueid(a,1)~=debug.upvalueid(b,1))',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-9",
        "local function f() return 1 end assert(not pcall(debug.getupvalue,{},1))",
        1,
        fuel=8192,
    )
    check(
        "environment-cell-10",
        "local function f() return 1 end assert(not pcall(debug.upvalueid,{},1))",
        1,
        fuel=8192,
    )
    check(
        "environment-cell-11",
        'local f=function()return _ENV end assert(debug.getupvalue(f,1)=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-13",
        'local function f()return tostring(x) end assert(debug.getupvalue(f,1)=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "environment-cell-14",
        "local function f(x) return x end local n=select('#',debug.getupvalue(f,1)) assert(n==0)",
        1,
        fuel=8192,
    )
    check(
        "environment-cell-15",
        'local f=assert(load("local x = 7 return function()return x end"))() local n,v=debug.getupvalue(f,1) assert(n=="x" and v==7)',
        2,
        fuel=8192,
    )
    check(
        "info-params-1",
        'local t=debug.getinfo(print,"u") assert(t.isvararg and t.nparams==0 and t.nups==0)',
        1,
        fuel=8192,
    )
    check(
        "info-params-2",
        'local f=function(a,b,c) end local t=debug.getinfo(f,"u") assert(not t.isvararg and t.nparams==3 and t.nups==0)',
        1,
        fuel=8192,
    )
    check(
        "info-params-3",
        'local x=3 local t=debug.getinfo(function(a,b,...)return x+a+x end,"u") assert(t.isvararg and t.nparams==2 and t.nups==1)',
        1,
        fuel=8192,
    )
    check(
        "info-params-4",
        'local x=3 local z=12 local t=debug.getinfo(function(a,b,...x)return x[1]+z end,"u") assert(t.isvararg and t.nparams==2 and t.nups==1)',
        1,
        fuel=8192,
    )
    check(
        "info-params-5",
        "local f=load('return 4') local t=debug.getinfo(f,'u') assert(t.isvararg and t.nparams==0 and t.nups==1)",
        1,
        fuel=8192,
    )
    check(
        "info-params-6",
        "local y=3 local f=function(x) return x+y end local a=debug.getupvalue(f,1) local b=debug.getinfo(f,'u') assert(a==\"y\" and b.nups==1 and b.nparams==1)",
        1,
        fuel=8192,
    )
    check(
        "info-params-7",
        "local y=3 local f=function(x) return x+y end local a=debug.getupvalue(f,2) local b=debug.getinfo(f,'u') assert(a==nil and b.nups==1 and b.nparams==1)",
        1,
        fuel=8192,
    )
    check(
        "info-params-8",
        "local y=3 local f=function(x) return x+y end local a=debug.getinfo(f,'u') local b=debug.getinfo(f,'u') assert(a~=b and a.nparams==1 and b.nparams==1)",
        1,
        fuel=8192,
    )
    check(
        "info-params-9",
        "local x=3 local f=function(y) return x+y end local t=debug.getinfo(f,'u') assert(t.nups==0)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "info-params-10",
        "local f=function(...) return ... end local t=debug.getinfo(f,'u') assert(t.nparams==1)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "info-identity-1",
        'local dbg,check=debug,assert local t={} local _ENV=t local f=function()return foo end local k,e=dbg.getupvalue(f,1) check(k=="_ENV" and e==t)',
        1,
        fuel=8192,
    )
    check(
        "info-identity-2",
        "local dbg,check=debug,assert local function f()return x end local _ENV={} local function g()return x end check(dbg.upvalueid(f,1)~=dbg.upvalueid(g,1))",
        1,
        fuel=8192,
    )
    check(
        "info-identity-3",
        'local debug,assert=debug,assert local _ENV={} local f=function()return x end local n,v=debug.getupvalue(f,1) assert(n=="_ENV" and v==_ENV)',
        1,
        fuel=8192,
    )
    check(
        "info-identity-4",
        'local assert,debug=assert,debug local _ENV={} local function f()return x,y,_ENV end local t=debug.getinfo(f,"u") assert(t.nups==1) assert(debug.getupvalue(f,1)=="_ENV" and debug.upvalueid(f,2)==nil)',
        2,
        fuel=8192,
    )
    check(
        "info-identity-5",
        'local table1={};local t=load("return a",nil,"t",table1) local t2=load("return a",nil,"t",table1) assert(debug.upvalueid(t,1)~=debug.upvalueid(t2,1))',
        1,
        fuel=8192,
    )
    check(
        "info-identity-6",
        'local x=1 local f=function()return x end local y=2 local g=function() return y end debug.upvaluejoin(f,1,g,1) assert(debug.getinfo(f,"u").nups==1) assert(debug.getupvalue(f,1)=="x")',
        2,
        fuel=8192,
    )
    check(
        "info-identity-7",
        "local f=function()return 1 end assert(not pcall(debug.upvaluejoin, f,1,f,1))",
        1,
        fuel=8192,
    )
    check(
        "info-identity-8",
        'local x=5 local f=function()return x end local v=debug.upvalueid(f,1) assert(type(v)=="userdata") assert(not pcall(debug.getupvalue,v,1))',
        2,
        fuel=8192,
    )
    check(
        "info-identity-9",
        'local sum=0 local function step(a)sum=sum+a return sum end local f=step for i=1,5 do assert(f(1)==i) local k,n=debug.getupvalue(f,1) assert(k=="sum" and n==i) end',
        10,
        fuel=8192,
    )
    check(
        "info-identity-10",
        "local f=function()return _ENV end local x=debug.upvalueid(f,1) assert(type(x)=='userdata' and x~=nil) assert(debug.upvalueid(f,2)==nil)",
        2,
        fuel=8192,
    )
    check(
        "info-identity-11",
        "local x=2 local f=function(z)return x+z end local g=function()return x end local a=debug.upvalueid(f,1) collectgarbage() assert(debug.upvalueid(g,1)==a)",
        1,
        fuel=8192,
    )
    check(
        "info-identity-12",
        'local function f(a,b,...)return a end local t=debug.getinfo(f,"u") assert(t.nups==0 and t.nparams==2 and t.isvararg)',
        1,
        fuel=8192,
    )
    check(
        "info-identity-13",
        'local localName="unchanged" local f=function()return localName end assert(debug.setupvalue(f,2,1)==nil and f()=="unchanged")',
        1,
        fuel=8192,
    )
    check(
        "info-identity-14",
        'local _ENV=_ENV local f=function()return math.type(1) end local n,v=debug.getupvalue(f,1) assert(n=="_ENV" and v==_ENV)',
        1,
        fuel=8192,
    )
    check(
        "info-identity-15",
        'local x=7 local function f()return x end local n,v=debug.getupvalue(f,0) assert(n=="x")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "info-identity-16",
        "local x=7 local function f()return x end local y=9 local function g()return y end debug.upvaluejoin(g,1,f,1) x=40 assert(g()==7)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "call-name-2",
        'local function g() local n=debug.getinfo(1,"n") assert(n.name=="g" and n.namewhat=="local") end g()',
        1,
        fuel=8192,
    )
    check(
        "call-name-3",
        'function hello() local n=debug.getinfo(1,"n") assert(n.name=="hello" and n.namewhat=="global") end hello()',
        1,
        fuel=8192,
    )
    check(
        "call-name-4",
        'local t={} t.x=function() local n=debug.getinfo(1,"n") assert(n.name=="x" and n.namewhat=="field") end t.x()',
        1,
        fuel=8192,
    )
    check(
        "call-name-5",
        'local t={} t.sample=function(self) local n=debug.getinfo(1,"n") assert(n.name=="sample" and n.namewhat=="method") end t:sample()',
        1,
        fuel=8192,
    )
    check(
        "call-name-6",
        'local function f()return debug.getinfo(1,\'n\').name end local g=f assert(f()=="f" and g()=="g")',
        1,
        fuel=8192,
    )
    check(
        "call-name-7",
        'local function id(x)return x end local function test(a) local n=debug.getinfo(1,"n") assert(n.name=="test") end test(id(123))',
        1,
        fuel=8192,
    )
    check(
        "call-name-8",
        "local function f()return debug.getinfo(1,'n').name end assert(f()==\"g\")",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "call-name-9",
        "local function f()return debug.getinfo(1,'n').namewhat end assert(f()==\"global\")",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "call-name-10",
        "local function f()return debug.getinfo(1,'n').name end assert(({run=f}).run()==\"run\")",
        1,
        fuel=8192,
    )
    check(
        "call-name-11",
        "local t=debug.getinfo(1,'n') assert(t.name==nil and t.namewhat==\"\")",
        1,
        fuel=8192,
    )
    check(
        "call-name-12",
        "local t=debug.getinfo(print,'n') assert(t.name==nil and t.namewhat==\"\")",
        1,
        fuel=8192,
    )
    check(
        "call-name-13",
        'local function hello()return debug.getinfo(1,"n") end local f=hello local a=f() local b=hello() assert(a.name=="f" and b.name=="hello")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-1",
        'function greeting() return debug.getinfo(1,"n").name end assert(greeting()=="greeting")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-2",
        'local f=function()return debug.getinfo(1,"n").name end local x=f() assert(x=="f")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-3",
        "local function f(n) local t=debug.getinfo(1,\"n\") assert(t.name=='f') if n>0 then f(n-1) end end f(3)",
        4,
        fuel=8192,
    )
    check(
        "call-nested-4",
        'local function f(n) local t=debug.getinfo(1,"n") return t.name end local function a() return 1 end local b=f(a()) assert(b=="f")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-5",
        'local function f()local t=debug.getinfo(1,"n") return t.name end local g=f local x=g() assert(x=="g")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-6",
        'local function f() return debug.getinfo(1,"n").name end local function g()local h=f return (h()) end assert(g()=="h")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-7",
        'local function f(x) return debug.getinfo(1,"n").name end local t={a=f,b=f} local x,y=t.a(1),t.b(2) assert(x=="a" and y=="b")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-8",
        'local function f() local t=debug.getinfo(1,"n") return t.namewhat end local t={f=f} assert(t.f()=="field") assert(t:f()=="method")',
        2,
        fuel=8192,
    )
    check(
        "call-nested-9",
        'local g=function() local t=debug.getinfo(1,"n") return t.name end function h()local x=g() return x end assert(h()=="g")',
        1,
        fuel=8192,
    )
    check(
        "call-nested-10",
        "local t={} t.x=function() local y=debug.getinfo(1,'n') return y.name end assert(t.x()=='t')",
        0,
        status=FAILED,
        fuel=8192,
    )

    check(
        "native-info-1",
        'assert(not pcall(debug.getinfo, print,"X")) assert(not pcall(debug.getinfo,0,">")) assert(not debug.getinfo(1000)) assert(not debug.getinfo(-1))',
        4,
        fuel=8192,
    )
    check(
        "native-info-2",
        'local v=debug.getinfo(print) assert(v.what=="C" and v.short_src=="[C]" and v.source=="=[C]" and v.func==print and v.name==nil and v.namewhat=="") assert(v.linedefined==-1 and v.lastlinedefined==-1 and v.currentline==-1)',
        2,
        fuel=8192,
    )
    check(
        "native-info-3",
        'local v=debug.getinfo(assert,"L") assert(v.activelines==nil and next(v)==nil)',
        1,
        fuel=8192,
    )
    check(
        "native-info-4",
        'local v=debug.getinfo(print,"SfL") assert(v.func==print and v.what=="C" and v.activelines==nil and v.nparams==nil)',
        1,
        fuel=8192,
    )
    check(
        "native-info-5",
        "local v=debug.getinfo(math.sin) assert(v.isvararg and v.nparams==0 and v.nups==0 and v.extraargs==0 and v.istailcall==false)",
        1,
        fuel=8192,
    )
    check(
        "native-info-6",
        'local g=string.gmatch("x","x") local v=debug.getinfo(g) assert(v.nups>0 and v.func==g and v.what=="C") assert(g()=="x")',
        2,
        fuel=8192,
    )
    check(
        "native-info-7",
        'local x="u" local v=debug.getinfo(assert,x.."t") assert(v.isvararg and v.istailcall==false and v.currentline==nil)',
        1,
        fuel=8192,
    )
    check(
        "native-info-8",
        'assert(not pcall(debug.getinfo, print,"uQ")) assert(not pcall(debug.getinfo, false))',
        2,
        fuel=8192,
    )
    check("native-info-9", 'local v=debug.getinfo(rawget,"") assert(next(v)==nil)', 1, fuel=8192)
    check(
        "native-info-10",
        'local v=debug.getinfo(string.char,"f") assert(v.func==string.char and v.name==nil and v.source==nil)',
        1,
        fuel=8192,
    )
    check(
        "native-info-11",
        'local v=debug.getinfo(print,"u") assert(v.namewhat==nil and v.func==nil and v.nparams==0)',
        1,
        fuel=8192,
    )
    check(
        "native-info-12",
        'local v=debug.getinfo(print,"n") assert(v.namewhat=="" and v.what==nil and v.name==nil)',
        1,
        fuel=8192,
    )
    check(
        "native-info-13",
        'local v=debug.getinfo(print,"rt") assert(v.ftransfer==0 and v.ntransfer==0 and v.extraargs==0 and not v.istailcall)',
        1,
        fuel=8192,
    )
    check(
        "native-info-14",
        'local v=debug.getinfo(print,"u") assert(v.what=="C")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "native-info-15",
        'local v=debug.getinfo(print) assert(v.what=="Lua")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "global-capture-1",
        'global A local function f()return A end local n,v=debug.getupvalue(f,1) assert(n=="_ENV" and v==_ENV)',
        1,
        fuel=8192,
    )
    check(
        "global-capture-2",
        'global X; local t={X=3} local get=debug.getupvalue local check=assert local _ENV=t local function f()return X end local n,v=get(f,1) check(n=="_ENV" and v==t and f()==3)',
        1,
        fuel=8192,
    )
    check(
        "global-capture-3",
        'local x=4 global X local function f()return X+x end local n,v=debug.getupvalue(f,2) assert(n=="x" and v==4)',
        1,
        fuel=8192,
    )
    check(
        "global-capture-4",
        'local y=9 local x=7 global A local function f()return y*x+A end assert(debug.getupvalue(f,1)=="y" and debug.getupvalue(f,2)=="x" and debug.getupvalue(f,3)=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "global-capture-5",
        'global A,B local f=function()return A+B end assert(debug.getinfo(f,"u").nups==1) assert(debug.upvalueid(f,2)==nil)',
        2,
        fuel=8192,
    )
    check(
        "global-capture-6",
        'local f=load("return Y",nil,"t",{Y=2}) local n,v=debug.getupvalue(f,1) assert(n=="_ENV" and v.Y==2) assert(debug.upvalueid(f,0)==nil)',
        2,
        fuel=8192,
    )
    check(
        "global-capture-7",
        "global A; local function f()return A end local get=debug.getupvalue local check=assert local t={} local _ENV=t local n,v=get(f,1) check(v==t)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "member-identity-1",
        'local t={source=1} assert(t.source==1 and t["source"]==1)',
        1,
        fuel=8192,
    )
    check(
        "member-identity-2",
        'local t={source=1} t.source=2 assert(t.source==2 and t["source"]==2)',
        1,
        fuel=8192,
    )
    check(
        "member-identity-3",
        'local t={source=1,axis=2} local k="so".."urce" assert(t[k]==1 and t.axis==2)',
        1,
        fuel=8192,
    )
    check(
        "member-identity-4",
        'local t=debug.getinfo(print) assert(t["source"]=="=[C]" and t.source=="=[C]")',
        1,
        fuel=8192,
    )
    check(
        "member-identity-5",
        'local t=debug.getinfo(print,"S") local k="so".."urce" assert(t[k]==t.source)',
        1,
        fuel=8192,
    )
    check(
        "member-identity-6",
        'local x=debug.getinfo(print,"uSf") assert(x.func==print and x.source=="=[C]" and x.namewhat==nil)',
        1,
        fuel=8192,
    )
    check(
        "member-identity-7", "local t={label=3,gap=2} assert(t.gap==2 and t.label==3)", 1, fuel=8192
    )
    check(
        "member-identity-8",
        'local t={source=1} local k="source" assert(t[k]==3)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "member-method",
        'local t={source=function(self)return self.label end,label="ok"} assert(t:source()=="ok")',
        1,
        fuel=8192,
    )
    check(
        "member-dead",
        "local t={label=3} assert(true or t.label==4) assert(not(false and t.label==5))",
        2,
        fuel=8192,
    )
    check(
        "member-in-index",
        'local t=setmetatable({},{__index=function(t,k) return k end}) assert(t.source=="source" and t.label=="label")',
        1,
        fuel=8192,
    )
    check(
        "member-parameters",
        "local function f(source,label) local v={source=source,label=label} return v.source+v.label end assert(f(20,22)==42)",
        1,
        fuel=8192,
    )
    check(
        "member-path",
        'local t={source={gap=3}} assert(t.source.gap==3) t.source.gap=7 assert(t["source"]["gap"]==7)',
        2,
        fuel=8192,
    )
    check(
        "member-key",
        'local t={source=3,axis=false} t["source"]=8 local n=0 for k,v in pairs(t) do assert(k=="source" or k=="axis") n=n+1 end assert(n==2 and t.source==8 and t.axis==false)',
        3,
        fuel=8192,
    )
    check(
        "member-write",
        'local t={} t.source=2 t.label=3 assert(rawget(t,"source")==2 and t.label==3) t["label"]=nil assert(t.label==nil)',
        2,
        fuel=8192,
    )
    check(
        "member-call-site",
        'local t={} t.source=function()local n=debug.getinfo(1,"n") return n.name,n.namewhat end local a,b=t:source() assert(a=="source" and b=="method")',
        1,
        fuel=8192,
    )
    check(
        "member-calculated",
        'local k="s".."ource" local t={[k]=5} assert(t.source==5)',
        1,
        fuel=8192,
    )
    check(
        "member-byte-nul", 'local t={label=3} assert(t["label"..string.char(0)]==nil)', 1, fuel=8192
    )
    check(
        "concat-binary",
        'local a=string.char(0,255) local x=a.."x" local y=x..a assert(y==a.."x"..a and string.byte(y,5)==255)',
        1,
        fuel=8192,
    )
    check(
        "concat-sides",
        'local a="ax".."b" local b="y"..a local c=a.."z" assert(b..c=="yaxbaxbz") assert(a=="axb")',
        2,
        fuel=8192,
    )
    check(
        "concat-wrong", 'local x="ab" local y="c" assert(x..y==y..x)', 0, status=FAILED, fuel=8192
    )

    check(
        "member-context-1",
        'local t={} function t:source(x) return self.label..x end t.label="a" assert(t:source("b")=="ab")',
        1,
        fuel=8192,
    )
    check(
        "member-context-2",
        "local t={source={}} function t.source.gap(x)return x+1 end assert(t.source.gap(2)==3)",
        1,
        fuel=8192,
    )
    check("member-context-3", 'local source="xy" assert(("ab"..source)=="abxy")', 1, fuel=8192)
    check("member-context-4", 'local source="xy" assert(("ab".. source)=="abxy")', 1, fuel=8192)
    check(
        "member-context-5",
        'local label="abc" local a={} a.gap=label assert(a.gap==label)',
        1,
        fuel=8192,
    )
    check(
        "member-context-6",
        'local label="a" local t={label=label} assert(t.label==label)',
        1,
        fuel=8192,
    )
    check("member-context-7", "local v=0 goto source v=1 ::source:: assert(v==0)", 1, fuel=8192)
    check(
        "member-context-8",
        'local f=load("local t={source=5} return t.source") assert(f()==5)',
        1,
        fuel=8192,
    )
    check(
        "member-context-9",
        'local f=load("return t.source",nil,"t",{t={source=4}}) assert(f()==4)',
        1,
        fuel=8192,
    )
    check(
        "member-context-10", 'local f=load("return {source=6}") assert(f().source==6)', 1, fuel=8192
    )
    check(
        "member-context-11",
        'local source="z" local r={a="c"..source} assert(r.a=="cz")',
        1,
        fuel=8192,
    )
    check("member-context-12", 'local t={source="ok"} assert(t.source.."!"=="ok!")', 1, fuel=8192)
    check("member-context-13", 'local axis="y" local a="A" ..axis assert(a=="Ay")', 1, fuel=8192)
    check(
        "member-context-14",
        'local t = {foo=2} local x="first." .. t.foo assert(x=="first.2")',
        1,
        fuel=8192,
    )
    check(
        "loader-boundary-1",
        'local c=string.char(0) local a,b=load(c.."=1") assert(a==nil and type(b)=="string")',
        1,
        fuel=8192,
    )
    check(
        "loader-boundary-2",
        'local c=string.char(255) local a,b=load("a"..c.."1 = 1") assert(a==nil and type(b)=="string")',
        1,
        fuel=8192,
    )
    check(
        "loader-boundary-3",
        'local c=string.char(4) assert(not load("return "..c)) assert(assert(load("return 2"))()==2)',
        3,
        fuel=8192,
    )
    check(
        "loader-boundary-4",
        'assert(not load("return @")) assert(not load("!")) assert(not load("local q=?")) assert(not load("a=3$"))',
        4,
        fuel=8192,
    )
    check(
        "loader-boundary-5",
        'local a=string.char(127) assert(not load("if true then return "..a.." end")) assert(assert(load("return 4"))()==4)',
        3,
        fuel=8192,
    )
    check(
        "loader-boundary-6",
        'local c=string.char(255,0,9) assert(assert(load("return \'"..c.."\'"))()==c)',
        2,
        fuel=8192,
    )
    check(
        "loader-boundary-7",
        'local c=string.char(9,10,11,12,13,32) assert(assert(load("return"..c.."5"))()==5)',
        2,
        fuel=8192,
    )
    check(
        "loader-boundary-8",
        'local c=string.char(0) assert(assert(load("--"..c.."\\nreturn 8"))()==8)',
        2,
        fuel=8192,
    )
    check(
        "loader-boundary-9",
        'for i=1,26 do local a,b=load("1+2") assert(a==nil and type(b)=="string") end assert(assert(load("return 7"))()==7)',
        28,
        fuel=16384,
    )
    check(
        "loader-boundary-10",
        'local x=assert(load("return 1")) for i=1,26 do assert(not load("return +")) end local y=assert(load("return 2")) assert(x()==1 and y()==2)',
        29,
        fuel=16384,
    )
    check(
        "loader-boundary-11",
        'for i=1,26 do assert(not load("return unfinished +")) end',
        26,
        fuel=32768,
    )
    check(
        "loader-boundary-12", 'for i=1,26 do assert(not load("return \'\\\\")) end', 26, fuel=16384
    )
    check(
        "loader-boundary-14",
        'local function f(n) return load("return "..n) end local a,b=f(1),f(2) assert(a()~=b() and a()==1 and b()==2)',
        1,
        fuel=8192,
    )
    check("loader-boundary-15", 'local ok=load("return !") assert(ok)', 0, status=FAILED, fuel=8192)
    check("loader-boundary-16", 'assert(load("z$ = 3"))', 0, status=FAILED, fuel=8192)
    check(
        "loader-boundary-17",
        'local s=string.char(255) assert(load("a"..s.."1 = 1"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loader-boundary-18",
        'local v=string.char(10) assert(not load("return 1"..v.."@"))',
        1,
        fuel=8192,
    )
    check(
        "loader-boundary-19",
        'local f=load("return 37") for i=1,25 do assert(not load("..")) end assert(f()==37)',
        26,
        fuel=16384,
    )
    check(
        "loader-boundary-20",
        'local f=load("a=2",nil,"t",{}) local s=string.char(3) for i=1,24 do assert(not load("a"..s.."z=2")) end assert(pcall(f))',
        25,
        fuel=16384,
    )
    check(
        "main-frame-1",
        'local t=debug.getinfo(1) assert(t.isvararg==true and t.nparams==0 and t.nups==1 and debug.getupvalue(t.func,1)=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "main-frame-2",
        'local t=debug.getinfo(1) assert(t.what=="main" and t.name==nil and t.linedefined==0 and t.lastlinedefined==0 and not t.istailcall)',
        1,
        fuel=8192,
    )
    check(
        "main-frame-3",
        'local f=debug.getinfo(1).func local g=debug.getinfo(1,"f").func assert(f==g) assert(type(f)=="function") assert(debug.getinfo(f,"u").nups==1)',
        3,
        fuel=8192,
    )
    check(
        "main-frame-4",
        'local f=debug.getinfo(1).func local n,v=debug.getupvalue(f,1) assert(n=="_ENV" and v==_ENV) assert(debug.getupvalue(f,2)==nil)',
        2,
        fuel=8192,
    )
    check(
        "main-frame-5",
        'local f=debug.getinfo(1,"f").func local function env()return _ENV end assert(debug.upvalueid(f,1)==debug.upvalueid(env,1))',
        1,
        fuel=8192,
    )
    check(
        "main-frame-6",
        'local f=debug.getinfo(1,"f").func local check=assert local d=debug local saved=_ENV local t={x=2} d.setupvalue(f,1,t) check(_ENV==t and x==2) d.setupvalue(f,1,saved) assert(_ENV==saved)',
        2,
        fuel=8192,
    )
    check(
        "main-frame-7",
        "local f=debug.getinfo(1).func local check=assert local d=debug local saved=_ENV local _ENV={} local n,v=d.getupvalue(f,1) check(v==saved and v~=_ENV)",
        1,
        fuel=8192,
    )
    check(
        "main-frame-8",
        'local t=debug.getinfo(1,"u") assert(t.isvararg and t.nparams==0 and t.nups==1 and t.func==nil)',
        1,
        fuel=8192,
    )
    check(
        "main-frame-9",
        'if ... then return ... end local f=debug.getinfo(1,"f").func assert(f(72)==72) assert(f("hello")=="hello")',
        2,
        fuel=8192,
    )
    check(
        "main-frame-10",
        "if _G.entered then return 42 end _G.entered=true local f=debug.getinfo(1).func assert(f()==42)",
        1,
        fuel=8192,
    )
    check(
        "main-frame-11",
        'local f=debug.getinfo(1,"f").func collectgarbage() assert(f==debug.getinfo(1).func)',
        1,
        fuel=8192,
    )
    check(
        "main-frame-12", "local t=debug.getinfo(1) assert(t.nups==0)", 0, status=FAILED, fuel=8192
    )
    check(
        "main-frame-13",
        "local t=debug.getinfo(1) assert(t.func==print)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "main-frame-14",
        'local t=debug.getinfo(1) assert(debug.getupvalue(t.func,1)=="wrong")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "main-frame-computed-debug",
        'local get=debug["get".."info"] local f=get(1).func assert(type(f)=="function" and f==get(1).func)',
        1,
        fuel=8192,
    )
    check(
        "main-frame-computed-env",
        'local d=require("debug") local get=d["get".."info"] local f=get(1).func local g=d["get".."upvalue"] local n,v=g(f,1) assert(v==_G and n=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "main-frame-computed-rebind",
        'local d=require("debug") local get=d["get".."info"] local check=assert local f=get(1).func local set=d["set".."upvalue"] set(f,1,{x=76}) check(x==76)',
        1,
        fuel=8192,
    )
    check(
        "main-frame-loaded-global",
        'local t={x=99} local f=assert(load("global x;return x",nil,"t",t)) assert(f()==99)',
        2,
        fuel=8192,
    )
    check(
        "main-frame-root-loaded-read",
        'local stub=_G local t={x=99} local f=assert(load("global x;return x",nil,"t",t)) assert(f()==99)',
        2,
        fuel=8192,
    )
    check(
        "main-frame-root-loaded-write",
        'local stub=_G local t={x=99} local f=assert(load("global x;x=17",nil,"t",t)) f() assert(t.x==17 and stub.x==nil)',
        2,
        fuel=8192,
    )
    check(
        "main-frame-shadow-env",
        "local g=_G local check=assert local a=45 local _ENV={a=3,b=5} check(a==45 and b==5)",
        1,
        fuel=8192,
    )
    check(
        "main-frame-shadow-wrong",
        "local g=_G local check=assert g.x=16 local _ENV={x=17} check(x==16)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "main-frame-computed-cell",
        'local d=debug local get=d["get".."info"] local f=get(1).func local g=d["get".."upvalue"] local n,v=g(f,1) assert(type(v)=="table" and n=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "main-frame-rebind-wrong",
        'local g=_G local save=assert local d=g.debug local f=d["get".."info"](1).func d["set".."upvalue"](f,1,{z=30}) save(z==31)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "concat-bound-last",
        'local m=math.maxinteger local t={[m]="xyz"} assert(table.concat(t," / ",m,m)=="xyz")',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-first",
        'local m=math.mininteger local t={[m]="x",[m+1]="y"} assert(table.concat(t,"|",m,m+1)=="x|y")',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-less",
        'local m=math.mininteger local t=setmetatable({},{__index=function()error("no")end}) assert(table.concat(t," ",m+1,m)=="")',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-signed",
        'local t={[-1]="x",[0]=3,"z"} assert(table.concat(t,"!",-1,1)=="x!3!z")',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-sparse",
        'local t={[4095]="x",[4096]="y"} assert(table.concat(t,":",4095,4096)=="x:y")',
        1,
        fuel=8192,
    )
    check("concat-bound-same", 'local t={1,2,3} assert(table.concat(t,"-",2,2)=="2")', 1, fuel=8192)
    check(
        "concat-bound-nil",
        'local t={"x"} local ok,e=pcall(table.concat,t,"/",1,2) assert(not ok and string.find(e,"at index 2"))',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-false",
        'local t={"x",false} local ok,e=pcall(table.concat,t) assert(not ok and string.find(e,"boolean") and string.find(e,"at index 2"))',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-meta",
        'local m=math.maxinteger local a={} local t=setmetatable({},{__index=function(_,k) a[#a+1]=k return #a end}) assert(table.concat(t,".",m-1,m)=="1.2") assert(a[1]==m-1 and a[2]==m)',
        2,
        fuel=8192,
    )
    check(
        "concat-bound-bad",
        'local m=math.maxinteger local t={[m]="xyz"} assert(table.concat(t," / ",m,m)=="xy")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "concat-bound-wrong-type",
        'local ok,e=pcall(table.concat,{2,{}},":") assert(not ok and string.find(e,"boolean"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "concat-bound-wrong-index",
        'local m=math.mininteger local ok,e=pcall(table.concat,{},"|",m,m) assert(not ok and string.find(e,"at index 1"))',
        0,
        status=FAILED,
        fuel=32768,
    )
    check(
        "concat-bound-cross",
        'local t={[1279]="a",[1280]="b"} assert(table.concat(t,":",1279,1280)=="a:b")',
        1,
        fuel=8192,
    )
    check(
        "concat-bound-long",
        'local m=math.maxinteger local t={[m]=m} assert(table.concat(t,"",m,m)==tostring(m))',
        1,
        fuel=32768,
    )
    check("script-arguments-1", 'assert(select("#",...)==0)', 1, fuel=8192)
    check("script-arguments-2", "assert(...==nil)", 1, fuel=8192)
    check("script-arguments-3", "local t={...} assert(#t==0)", 1, fuel=8192)
    check(
        "script-arguments-5",
        'local inspect=debug["get".."info"] local f=inspect(1).func assert(type(f)=="function" and debug.getupvalue(f,1)=="_ENV")',
        1,
        fuel=8192,
    )
    check(
        "script-arguments-6",
        'local inspect=require("debug")["get".."info"] local f=inspect(1).func assert(type(f)=="function" and inspect(1).func==f)',
        1,
        fuel=8192,
    )
    check(
        "script-arguments-7",
        'local t=_G["deb".."ug"]["get".."info"](1) assert(type(t.func)=="function")',
        1,
        fuel=8192,
    )
    check(
        "script-arguments-8",
        'local x=assert(load("return ...")) assert(x(1)==1 and x()==nil)',
        2,
        fuel=8192,
    )
    check("script-arguments-9", 'assert(select("#",...)==1)', 0, status=FAILED, fuel=8192)
    check(
        "script-arguments-10",
        "local function f()return ... end",
        0,
        "syntax.error.vararg",
        REJECTED,
        fuel=8192,
    )
    check(
        "script-validity-1",
        "local function f(...) return ... end local a,b=f(1,2) assert(a==1 and b==2)",
        1,
        fuel=8192,
    )
    check(
        "script-validity-2",
        "local function f(...) local function g() return ... end end",
        0,
        "syntax.error.vararg",
        REJECTED,
        fuel=8192,
    )
    check(
        "script-validity-3",
        "local function f(...) local function g() return 7 end return ... end assert(f(41)==41)",
        1,
        fuel=8192,
    )
    check(
        "script-validity-4",
        "local function f(x) return ... end",
        0,
        "syntax.error.vararg",
        REJECTED,
        fuel=8192,
    )
    check(
        "script-validity-5",
        "if false then local function f()return ... end end",
        0,
        "syntax.error.vararg",
        REJECTED,
        fuel=8192,
    )
    check("script-validity-6", 'assert(not load("return function()return ... end"))', 1, fuel=8192)
    check(
        "script-validity-7",
        'assert(assert(load("return function(...)return ... end"))()(9)==9)',
        2,
        fuel=8192,
    )
    check(
        "script-validity-8",
        'local function f(x,...t) return select("#",...),t.n end local a,b=f(1,2,3) assert(a==2 and b==2)',
        1,
        fuel=8192,
    )
    check(
        "script-validity-9",
        "local function f(x,...t) if false then return ... end return t.n end assert(f(1,2,3)==2)",
        1,
        fuel=8192,
    )
    check(
        "script-validity-10",
        'local function f(...) local g=load("return ...") return g(...) end assert(f(17)==17)',
        1,
        fuel=8192,
    )
    check("script-validity-11", 'assert(not load("a 2 = 4"))', 1, fuel=8192)
    check("script-validity-12", 'assert(not load("a=1 = 1"))', 1, fuel=8192)
    check("script-validity-13", 'assert(not load("a(1=1"))', 1, fuel=8192)
    check("script-validity-14", 'assert(not load("=2"))', 1, fuel=8192)
    check("script-validity-15", 'assert(not load("a:1=3"))', 1, fuel=8192)
    check(
        "script-validity-16",
        'local a=assert(load("return \'hi\'")) local b=load("local a=?") assert(b==nil and a()=="hi")',
        2,
        fuel=8192,
    )
    check("format-precision-1", 'assert(string.format("%+.3G",1.5)=="+1.5")', 1, fuel=8192)
    check(
        "format-precision-2",
        'assert(string.match(string.format("% 1.0E",100),"^ 1E%+0+2$"))',
        1,
        fuel=8192,
    )
    check(
        "format-precision-3",
        'assert(string.match(string.format("% .1g",2^10),"^ 1e%+0+3$"))',
        1,
        fuel=8192,
    )
    check("format-precision-4", 'assert(string.format("%e",0)=="0.000000e+00")', 1, fuel=8192)
    check("format-precision-5", 'assert(string.format("%E",-2.5)=="-2.500000E+00")', 1, fuel=8192)
    check("format-precision-6", 'assert(string.format("%.1e",123)=="1.2e+02")', 1, fuel=8192)
    check("format-precision-7", 'assert(string.format("%.2E",999.5)=="1.00E+03")', 1, fuel=8192)
    check("format-precision-8", 'assert(string.format("%.0e",9.5)=="1e+01")', 1, fuel=8192)
    check("format-precision-9", 'assert(string.format("%#.0e",8.5)=="8.e+00")', 1, fuel=8192)
    check("format-precision-10", 'assert(string.format("%.0G",9.5)=="1E+01")', 1, fuel=8192)
    check("format-precision-11", 'assert(string.format("%.3g",.001)=="0.001")', 1, fuel=8192)
    check("format-precision-12", 'assert(string.format("%#.3g",.005)=="0.00500")', 1, fuel=8192)
    check("format-precision-13", 'assert(string.format("%g",1100)=="1100")', 1, fuel=8192)
    check("format-precision-14", 'assert(string.format("%.2g",1100)=="1.1e+03")', 1, fuel=8192)
    check("format-precision-15", 'assert(string.format("%#g",100)=="100.000")', 1, fuel=8192)
    check("format-precision-16", 'assert(string.format("%.2g",100)=="1e+02")', 1, fuel=8192)
    check("format-precision-17", 'assert(string.format("%.2g",105)=="1e+02")', 1, fuel=8192)
    check("format-precision-18", 'assert(string.format("%.2g",115)=="1.2e+02")', 1, fuel=8192)
    check("format-precision-19", 'assert(string.format("%.2g",105.5)=="1.1e+02")', 1, fuel=8192)
    check("format-precision-20", 'assert(string.format("%#.3G",0)=="0.00")', 1, fuel=8192)
    check("format-precision-21", 'assert(string.format("%.3G",0.125)=="0.125")', 1, fuel=8192)
    check(
        "format-precision-22", 'assert(string.format("%.6E",0.125)=="1.250000E-01")', 1, fuel=8192
    )
    check("format-precision-23", 'assert(string.format("%.1e",0.125)=="1.2e-01")', 1, fuel=8192)
    check("format-precision-24", 'assert(string.format("%010.2e",1.5)=="001.50e+00")', 1, fuel=8192)
    check("format-precision-25", 'assert(string.format("|%-8g|",1)=="|1       |")', 1, fuel=8192)
    check("format-precision-26", 'assert(string.format("%+9G",1.312)=="   +1.312")', 1, fuel=8192)
    check(
        "format-precision-27",
        'assert(string.format("%g %.1E",0.01,-50)=="0.01 -5.0E+01")',
        1,
        fuel=8192,
    )
    check("format-precision-28", 'assert(string.format("%.2g",0.999)=="1")', 1, fuel=8192)
    check("format-precision-29", 'assert(string.format("%.2g",9.999)=="10")', 1, fuel=8192)
    check("format-precision-30", 'assert(string.format("%#.2g",9.999)=="10.")', 1, fuel=8192)
    check("format-precision-31", 'assert(string.format("%#.2e",9.999)=="1.00e+01")', 1, fuel=8192)
    check(
        "format-precision-32",
        'assert(string.format("%.1g",125)=="2e+02")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "format-precision-33",
        'assert(string.format("%.1E",10)=="1.0E+00")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "format-precision-34",
        'assert(string.format("%.4g",0.1)=="0.1000")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("format-precision-35", 'assert(string.format("%.2e",.001)=="1.00e-03")', 1, fuel=8192)
    check("format-precision-36", 'assert(string.format("%+.1E",-.025)=="-2.5E-02")', 1, fuel=8192)
    check("format-precision-37", 'assert(string.format("%.0E",.099)=="1E-01")', 1, fuel=8192)
    check("format-precision-38", 'assert(string.format("%.0e",.999)=="1e+00")', 1, fuel=8192)
    check("format-precision-39", 'assert(string.format("%#.0G",.005)=="0.005")', 1, fuel=8192)
    check("format-precision-40", 'assert(string.format("%g",-.009)=="-0.009")', 1, fuel=8192)
    check("format-precision-41", 'assert(string.format("%.2g",.075)=="0.075")', 1, fuel=8192)
    check("format-precision-42", 'assert(string.format("%-#.3E",.08)=="8.000E-02")', 1, fuel=8192)
    check(
        "format-precision-43",
        'assert(string.format("%.1e",.005)=="5.0e-02")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check("format-precision-44", 'assert(string.format("%.0g",.025)=="0.03")', 1, fuel=8192)
    check("zero-tail-1", 'assert(math.type(3586.0)=="float" and 3586.0==3586)', 1)
    check("zero-tail-2", "assert(8193.000000==8193)", 1)
    check("zero-tail-3", "assert(123456789012345.0==123456789012345)", 1, fuel=8192)
    check("zero-tail-4", "assert(-0.10000000==-0.1)", 1)
    check("zero-tail-5", "assert(-18456.0==-18456)", 1, fuel=8192)
    check("zero-tail-6", 'assert(tonumber("1.000000009000")==1.000000009)', 1)
    check("zero-tail-7", 'assert(math.type(10000000000.0)=="integer")', 0, status=FAILED, fuel=8192)
    check("zero-tail-8", "assert(math.maxinteger < math.mininteger * -1.0)", 1, fuel=8192)
    check(
        "zero-tail-9",
        "assert(math.mininteger * -1.0<=math.maxinteger)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "long-tail-1",
        "local function f()return 1,2,3,4,5,6,7,8,9,table.unpack({101,102},1,15) end local s=table.pack(f()) assert(s.n==24 and s[10]==101 and s[11]==102 and s[24]==nil)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-2",
        "local function f()return 1,2,3,4,5,6,7,8,9,table.unpack({[14]=2},1,15) end local s=table.pack(f()) assert(s.n==24 and s[23]==2 and s[24]==nil)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-3",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,table.unpack({},1,2000) end assert(select('#',f())==2010)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-4",
        "local function f()return 1,2,3,4,5,6,7,8,9,10,table.unpack({},1,2000) end assert(select('#',f())==10)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "long-tail-5",
        "local function f()return 1,2,3,4,5,6,7,8,nil,table.unpack({},1,14) end local a=table.pack(f()) assert(a.n==23 and a[8]==8 and a[9]==nil)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-6",
        "local function g()return 10,11,12,13,14,15,16,17,18 end local function f()return 1,2,3,4,5,6,7,8,9,g(),99 end local a=table.pack(f()) assert(a.n==11 and a[10]==10 and a[11]==99)",
        1,
    )
    check(
        "long-tail-7",
        "local function g()return 10,11,12,13,14,15,16,17,18 end local function f()return 1,2,3,4,5,6,7,8,9,(g()) end local a=table.pack(f()) assert(a.n==10 and a[10]==10)",
        1,
    )
    check(
        "long-tail-8",
        "local function g()return 10,11,12,13,14,15,16,17,18 end local function f()return 1,2,3,4,5,6,7,8,9,g() end local a=table.pack(f()) assert(a.n==18 and a[10]==10 and a[18]==18)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-9",
        "local function f(...)return 1,2,3,4,5,6,7,8,9,... end local a=table.pack(f(table.unpack({[15]=7},1,16))) assert(a.n==25 and a[24]==7 and a[25]==nil)",
        1,
        fuel=8192,
    )
    check(
        "long-tail-10",
        "local function f()return 1,2,3,4,5,6,7,8,9,table.unpack({[14]=2},1,15) end local s=table.pack(f()) assert(s[14]==2)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check("long-tail-11", "assert(2.0^25*3.0==100663296)", 1, fuel=8192)
    check("long-tail-12", "assert(3.0*2.0^25==100663296)", 1, fuel=8192)
    check("long-tail-13", "assert(2.0^25*-1.0==-33554432)", 1, fuel=8192)
    check("long-tail-14", "assert(-1.0*2.0^25==-33554432)", 1, fuel=8192)
    check("long-tail-15", "assert(2.0^25*0.0==0.0)", 1, fuel=8192)
    check("long-tail-16", 'assert(math.type(2.0^25*2.0)=="float")', 1)
    check("long-tail-17", "assert((2.0^25*2.0)~=2.0^26)", 0, status=FAILED)
    check("long-tail-18", "assert(2.0*1.25==2.5 and 1.25*2.0==2.5)", 1)
    check("long-tail-19", 'assert(tonumber("1"..string.rep("0",24).."z")==nil)', 1, fuel=8192)
    check("large-float-1", "assert(2.0^24*2.0==2.0^25)", 1, fuel=8192)
    check("large-float-2", "assert(2.0*2.0^24==2.0^25)", 1, fuel=8192)
    check("large-float-3", "assert((2.0^50)*2.0==2.0^51)", 1, fuel=8192)
    check("large-float-4", "assert(2.0*(2.0^50)==2.0^51)", 1, fuel=8192)
    check("large-float-5", "assert(2.0^24*2.0==2^24)", 0, status=FAILED)
    check(
        "large-float-6",
        "local p=2.0^24 local n=24 while p<p+1.0 do p=p*2.0 n=n+1 end assert(n==53)",
        1,
        fuel=8192,
    )
    check(
        "large-float-8",
        "local function t()return 1,2,3,4,5,6,7,8,9,10 end assert(select('#',t())==10)",
        1,
    )
    check(
        "large-float-9",
        "local function t()return 1,2,3,4,5,6,7,8,9,10,11,12,13,14 end local function a()return 1,2,3,4,5,6,7,8,9,t() end local s=table.pack(a()) assert(s.n==23 and s[10]==1 and s[23]==14)",
        1,
        fuel=8192,
    )
    check(
        "pairs-suspend-1",
        'local t=setmetatable({a=1},{__pairs=function(s) local z=coroutine.yield("begin") return next,{a=z} end}) local co=coroutine.wrap(function()local n=0 for k,v in pairs(t)do n=n+v end return n end) assert(co()=="begin") assert(co(8)==8)',
        2,
    )
    check(
        "pairs-suspend-2",
        'local t=setmetatable({a=1},{__pairs=function(s) local z=coroutine.yield("begin") return next,{a=z} end}) local co=coroutine.wrap(function()local n=0 for k,v in pairs(t)do n=n+v end return n end) assert(co()=="begin") assert(co(8)==1)',
        1,
        status=FAILED,
    )
    check(
        "pairs-suspend-3",
        'local t=setmetatable({},{__pairs=function(s) local z=coroutine.yield("begin") return ipairs({z,9}) end}) local co=coroutine.wrap(function()local n=0 for k,v in pairs(t)do n=n+v end return n end) assert(co()=="begin") assert(co(8)==17)',
        2,
    )
    check(
        "pairs-suspend-4",
        'local t=setmetatable({},{__pairs=function(s) return function(s,i) if i==0 then return 1,coroutine.yield("one") end end,s,0 end}) local co=coroutine.wrap(function()local n=0 for k,v in pairs(t)do n=n+v end return n end) assert(co()=="one") assert(co(7)==7)',
        2,
    )
    check(
        "pairs-suspend-5",
        "local t=setmetatable({},{__pairs=function(s) local z=coroutine.yield(2) local x=coroutine.yield(z) return next,{a=x} end}) local co=coroutine.wrap(function()local n=0 for k,v in pairs(t)do n=n+v end return n end) assert(co()==2) assert(co(4)==4) assert(co(9)==9)",
        3,
    )
    check(
        "pairs-suspend-6",
        "local t=setmetatable({},{__pairs=function(s) local v=coroutine.yield(1) return next,{a=v} end}) local co=coroutine.wrap(function()local f,s=pairs(t) return s.a end) assert(co()==1) assert(co(7)==7)",
        2,
    )
    check("iterator-arity-1", 'assert(select("#",pairs({}))==4)', 1)
    check("iterator-arity-2", 'assert(select("#",ipairs({}))==3)', 1)
    check(
        "iterator-arity-3",
        "local f,t,c,x=pairs({1}) assert(f==next and t[1]==1 and c==nil and x==nil)",
        1,
    )
    check(
        "iterator-arity-4",
        "local f,t,c,x=pairs(nil) assert(f==next and t==nil and c==nil and x==nil)",
        1,
    )
    check(
        "iterator-arity-5",
        "local f,t,c,x=pairs(false) assert(f==next and t==false and c==nil and x==nil)",
        1,
    )
    check(
        "iterator-arity-6",
        "local t=setmetatable({},{__pairs=function()return 1,2,3,4,5 end}) local a,b,c,d,e=pairs(t) assert(a==1 and b==2 and c==3 and d==4 and e==nil)",
        1,
    )
    check(
        "iterator-arity-7",
        "local t=setmetatable({},{__pairs=function()return 1,2 end}) local a,b,c,d=pairs(t) assert(a==1 and b==2 and c==nil and d==nil)",
        1,
    )
    check(
        "iterator-arity-8",
        "local t=setmetatable({},{__pairs=function()return end}) local a,b,c,d=pairs(t) assert(a==nil and b==nil and c==nil and d==nil)",
        1,
    )
    check(
        "iterator-arity-9", 'local t={a=1} local f,s,i,d=pairs(t) assert(f(s,i)=="a" and d==nil)', 1
    )
    check(
        "iterator-arity-10",
        "local t={a=2,b=3} local function iter()return pairs(t)end local n=0 for k,v in iter() do n=n+v end assert(n==5)",
        1,
    )
    check(
        "iterator-arity-11",
        "local n=0 local c=setmetatable({},{__close=function()n=n+1 end}) local t=setmetatable({},{__pairs=function()return next,{z=3},nil,c end}) for k,v in pairs(t) do n=n+v end assert(n==4)",
        1,
    )
    check(
        "iterator-arity-12",
        "local n=0 local c=setmetatable({},{__close=function()n=n+1 end}) local t=setmetatable({},{__pairs=function()return next,{z=3},nil,c end}) for k,v in pairs(t) do break end assert(n==1)",
        1,
    )
    check(
        "iterator-arity-13",
        "local n=0 local c=setmetatable({},{__close=function()n=n+1 end}) local t=setmetatable({},{__pairs=function()return next,{z=3},nil,c end}) local f,s,k,v=pairs(t) assert(v==c and n==0)",
        1,
    )
    check(
        "decimal-overflow-14",
        'assert(math.type(tonumber("1"..string.rep("0",30)))=="float")',
        1,
        fuel=8192,
    )
    check("decimal-overflow-15", 'assert(tonumber("1"..string.rep("0",30))==1e30)', 1, fuel=8192)
    check("decimal-overflow-16", 'assert(tonumber(" -12300000000000000000000 ")==-1.23e22)', 1)
    check("decimal-overflow-17", 'assert(tonumber("12000000000000000000000")==1.2e22)', 1)
    check("decimal-overflow-18", 'assert(tonumber("23000000000000000000000")==23e21)', 1)
    check("decimal-overflow-19", 'assert(tonumber("12000000000000000000000a")==nil)', 1)
    check("decimal-overflow-20", "assert(10000000000000000000000.0==1e22)", 1, fuel=8192)
    check("decimal-overflow-21", "assert(10000000000000000000000==1e22)", 1, fuel=8192)
    check(
        "decimal-overflow-22",
        "assert(10000000000000000000000==10000000000000000000000.0)",
        1,
        fuel=8192,
    )
    check("decimal-overflow-23", "assert(12300000000000000000000==123e20)", 1, fuel=8192)
    check("decimal-overflow-24", "assert(-12300000000000000000000==-123e20)", 1, fuel=8192)
    check("iterator-control-25", 'assert(select("#",pairs({}))==3)', 0, status=FAILED)
    check("iterator-control-26", 'assert(select("#",ipairs({}))==4)', 0, status=FAILED)
    check(
        "decimal-overflow-27",
        'assert(tonumber("1"..string.rep("0",30))==1e29)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "decimal-overflow-28", "assert(12000000000000000000000==12e20)", 0, status=FAILED, fuel=8192
    )
    check("concat-border-29", 'local t={} t[2]="B" t[1]="A" assert(table.concat(t,",")=="A,B")', 1)
    check(
        "concat-border-30", 'local t={} t[2]="B" t[1]="A" t[2]=nil assert(table.concat(t)=="A")', 1
    )
    check(
        "iterator-control-31",
        'local f=ipairs{} local ok,e=pcall(f,{},false) assert(not ok and e:find("#2"))',
        1,
    )
    check(
        "iterator-control-32",
        "local t={1,2} local x=0 for k,v in ipairs(t) do x=x+v end assert(x==3)",
        1,
    )
    check("sequence-key-1", "local t={} t[1.0]=1 assert(t[1]==1 and #t==1)", 1)
    check("sequence-key-2", 'local t={} t[1.0]=1 assert(math.type(next(t))=="integer")', 1)
    check("sequence-key-3", "local t={} t[2^0]=1 assert(t[1]==1)", 1)
    check("sequence-key-4", "local t={} t[2^0]=1 assert(#t==1)", 1)
    check("sequence-key-5", "local t={} t[2^0]=1 t[2^1]=2 assert(#t==2)", 1)
    check("sequence-key-6", "local t={} t[2^1]=2 t[2^0]=1 assert(#t==2)", 1)
    check("sequence-key-7", "local t={[1]=false} assert(#t==1)", 1)
    check("sequence-key-8", "local t={[1]=false,2} assert(t[1]==2 and #t==1)", 1)
    check("sequence-key-9", 'local t={[1.0]=false} assert(math.type(next(t))=="integer")', 1)
    check("sequence-key-10", "local t={[1.0]=false} assert(t[1]==false and #t==1)", 1)
    check("sequence-key-11", "local t={[1]=true,[2]=true} assert(#t==2)", 1)
    check("sequence-key-12", "local t={} t[3]=3 t[2]=2 t[1]=1 assert(#t==3)", 1)
    check("sequence-key-13", "local t={} t[3]=3 t[2]=2 t[1]=1 assert(rawlen(t)==3)", 1)
    check("sequence-key-14", "local t={[2]=true,[1]=false} assert(#t==2)", 1)
    check("sequence-key-15", "local t={} t[2]=true t[1.0]=false assert(#t==2)", 1)
    check("sequence-key-16", "local t={} rawset(t,1.0,12) assert(t[1]==12 and #t==1)", 1)
    check(
        "sequence-key-17", 'local t={} t[1.25]="x" assert(t[1.25]=="x" and t[1]==nil and #t==0)', 1
    )
    check("sequence-key-18", 'local t={} t[1.25]="x" assert(math.type(next(t))=="float")', 1)
    check(
        "sequence-key-19",
        'local t={} t[-0.0]=true assert(t[0] and math.type(next(t))=="integer")',
        1,
    )
    check("sequence-key-20", "local t={} local k={} t[k]=true assert(t[k] and next(t)==k)", 1)
    check("sequence-key-21", "local t={} t[1]=5 t[2]=7 t[3]=1 t[3]=nil assert(#t==2)", 1)
    check("sequence-key-22", "local t={1,2,3} t[1]=nil t[2]=nil t[3]=nil assert(#t==0)", 1)
    check("sequence-key-23", 'local t={} t[2]="B" t[1]="A" assert(table.concat(t)=="AB")', 1)
    check(
        "sequence-key-24",
        'local t={} t[2]="B" t[1]="A" table.insert(t,"C") assert(t[3]=="C" and t[2]=="B")',
        1,
    )
    check(
        "sequence-key-25",
        "local t=setmetatable({[1]=true},{__index=function()return true end}) assert(#t==1)",
        1,
    )
    check(
        "sequence-key-26", "local t={} t[3]=false t[1]=true t[2]=1 assert(#t==2)", 0, status=FAILED
    )
    check("sequence-key-27", "local t={} t[1.5]=true assert(t[1])", 0, status=FAILED)
    check("library-lookup-1", "assert(math.pi==0x1.921fb54442d18p1)", 1, fuel=8192)
    check("library-lookup-2", 'local p=math.pi assert(rawget(math,"pi")==p)', 1, fuel=8192)
    check("library-lookup-3", 'local t=require("math") assert(t.pi==math.pi)', 1, fuel=8192)
    check(
        "library-lookup-4", 'local t=require("math") t.pi=3 assert(rawget(t,"pi")==3)', 1, fuel=8192
    )
    check("library-lookup-5", 'local t=math rawset(t,"pi",nil) assert(t.pi==nil)', 1)
    check(
        "library-lookup-6",
        "local t=math local p=t.pi t.pi=0 collectgarbage() assert(p==0x1.921fb54442d18p1 and t.pi==0)",
        1,
        fuel=8192,
    )
    check(
        "library-lookup-7",
        "local t=math local p=t.pi collectgarbage() assert(p==math.pi)",
        1,
        fuel=8192,
    )
    check(
        "library-lookup-8",
        'local t=math collectgarbage() assert(rawget(t,"mininteger")==math.mininteger)',
        1,
        fuel=8192,
    )
    check(
        "library-lookup-9",
        "local t=math local p=t.maxinteger collectgarbage() assert(p==t.maxinteger)",
        1,
        fuel=8192,
    )
    check(
        "library-lookup-10",
        'local c=0 for k,v in pairs(math) do if k=="pi" then c=c+1 assert(v==math.pi) end end assert(c==1)',
        2,
        fuel=8192,
    )
    check(
        "library-lookup-11",
        'local c=0 for k,v in pairs(math) do if k=="mininteger" or k=="maxinteger" then c=c+1 assert(math[k]==v) end end assert(c==2)',
        3,
        fuel=8192,
    )
    check(
        "library-lookup-12",
        'local t=math t.pi=1 local c=0 for k,v in pairs(t) do if k=="pi" then c=c+1 assert(v==1) end end assert(c==1)',
        2,
        fuel=8192,
    )
    check(
        "library-lookup-13",
        'local t=math t.pi=nil local c=0 for k,v in pairs(t) do if k=="pi" then c=c+1 end end assert(c==0)',
        1,
        fuel=8192,
    )
    check(
        "library-lookup-14",
        "local a,b,c=math.pi,math.maxinteger,math.mininteger assert(a~=b and b>c and a>3)",
        1,
        fuel=8192,
    )
    check(
        "library-lookup-15",
        "local p=math.pi math.pi=1 assert(math.pi==p)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "pairs-hook-16",
        "local t=setmetatable({},{__pairs=function()return next,{a=1},nil end}) local s=0 for k,v in pairs(t) do s=s+v end assert(s==1)",
        1,
    )
    check(
        "pairs-hook-17",
        "local t=setmetatable({},{__pairs=function()return next,{a=1},nil end}) local f,s,k=pairs(t) assert(f==next and s.a==1 and k==nil)",
        1,
    )
    check(
        "pairs-hook-18",
        'local t=setmetatable({},{__pairs=function()return next,{a=1},nil,42 end}) assert(select("#",pairs(t))==4)',
        1,
    )
    check(
        "pairs-hook-19",
        'local t=setmetatable({},{__pairs=function()return next end}) assert(select("#",pairs(t))==4)',
        1,
    )
    check(
        "pairs-hook-20",
        'local t=setmetatable({},{__pairs=function()error("bad")end}) local ok,e=pcall(pairs,t) assert(not ok and e=="bad")',
        1,
    )
    check(
        "pairs-hook-21",
        "local t=setmetatable({1,2},{__pairs=function()return ipairs({2,3,4})end}) local s=0 for k,v in pairs(t) do s=s+v end assert(s==9)",
        1,
    )
    check(
        "pairs-hook-22",
        "local t=setmetatable({1,2},{__pairs=function()return next,{a=1},nil end}) local s=0 for k,v in next,t do s=s+v end assert(s==3)",
        1,
    )
    check(
        "pairs-hook-23",
        'local t=setmetatable({},{__pairs=function()return function(_,k) if not k then return "x",4 end end end}) local s=0 for k,v in pairs(t) do s=s+v end assert(s==4)',
        1,
    )
    check(
        "pairs-hook-24",
        "local t=setmetatable({},{__pairs=function()return next,{a=1},nil end}) local s=0 for k,v in pairs(t) do s=s+v end assert(s==0)",
        0,
        status=FAILED,
    )
    check(
        "iterator-call-1",
        'local t={true,false,"a"} local f,s,i=ipairs(t) assert(type(f)=="function" and s==t and i==0)',
        1,
    )
    check("iterator-call-2", "local f=ipairs{} local i,v=f({false},0) assert(i==1 and v==false)", 1)
    check("iterator-call-3", 'local f=ipairs{} assert(select("#",f({},0))==1 and f({},0)==nil)', 1)
    check(
        "iterator-call-4", "local f=ipairs{} local i,v=f({[-4]=32},-5) assert(i==-4 and v==32)", 1
    )
    check(
        "iterator-call-5",
        "local f=ipairs{} local i,v=f({[math.mininteger]=32},math.maxinteger) assert(i==math.mininteger and v==32)",
        1,
        fuel=8192,
    )
    check(
        "iterator-call-6",
        "local f=ipairs{} local i,v=f({[math.maxinteger]=16},math.maxinteger-1) assert(i==math.maxinteger and v==16)",
        1,
        fuel=8192,
    )
    check(
        "iterator-call-7",
        "local f,s=ipairs(setmetatable({},{__index=function(t,n) return n+3 end})) local i,v=f(s,7) assert(i==8 and v==11)",
        1,
    )
    check(
        "iterator-call-8",
        'local f,s=ipairs(setmetatable({},{__index=function() error("boom") end})) local ok,msg=pcall(f,s,0) assert(not ok and msg=="boom")',
        1,
    )
    check(
        "iterator-call-9",
        "local f=ipairs{} local t={7,false,8} local n=0 for i,v in f,t,0 do n=n+1 end assert(n==3)",
        1,
    )
    check(
        "iterator-call-10",
        "local t={1,false,3} local n=0 local function iter()return ipairs(t)end for i,v in iter() do n=n+1 end assert(n==3)",
        1,
    )
    check(
        "iterator-call-11",
        'local f,s,k=pairs({x="a"}) local i,v=f(s,k) assert(i=="x" and v=="a")',
        1,
    )
    check("iterator-call-12", "assert(not pcall(pairs) and not pcall(ipairs))", 1)
    check(
        "iterator-call-13",
        'local good,msg=pcall(next,{x=1},7) assert(not good and msg:find("invalid key"))',
        1,
    )
    check(
        "iterator-call-14",
        "local n=0 local t=setmetatable({},{__index=function(_,k)if k<4 then return false end end}) for k,v in ipairs(t) do n=k end assert(n==3)",
        1,
    )
    check(
        "iterator-call-15",
        "local t=setmetatable({},{__pairs=function()return next,{a=1},nil end}) local s=0 for _,v in pairs(t) do s=s+v end assert(s==1)",
        1,
    )
    check("iterator-call-16", "local f=ipairs{} assert(not pcall(f,{},false))", 1)
    check("iterator-call-17", "local f,s=ipairs({4}) assert(f(s,0)==2)", 0, status=FAILED)
    check(
        "iterator-call-18",
        'local f,s,k=pairs({m=3}) local i,v=f(s,k) assert(i=="n")',
        0,
        status=FAILED,
    )
    check("zero-and-rounding-19", "assert(1/(-0.0)==-math.huge)", 1)
    check("zero-and-rounding-20", "assert(-1/(-0.0)==math.huge)", 1)
    check("zero-and-rounding-21", "assert(1/(-2/math.huge)==-math.huge)", 1)
    check("zero-and-rounding-22", "assert(1/(2/-math.huge)==-math.huge)", 1)
    check("zero-and-rounding-23", "assert(1/(2/math.huge)==math.huge)", 1, fuel=8192)
    check("zero-and-rounding-24", "assert(1/(0/-1)==-math.huge)", 1)
    check("zero-and-rounding-25", "assert(-0.0==0 and 1*-0.0==0)", 1)
    check("zero-and-rounding-26", "assert((-0.0)+1==1)", 1)
    check("zero-and-rounding-27", "assert(-0.0 < 1 and not (0 < -0.0))", 1)
    check("zero-and-rounding-28", "assert(math.floor(-0.0)==0 and math.ceil(-0.0)==0)", 1)
    check("zero-and-rounding-29", "assert(not pcall(math.floor,print))", 1)
    check("zero-and-rounding-30", "assert(not pcall(math.ceil,{}))", 1)
    check("zero-and-rounding-31", "assert(1/(-0.0)>0)", 0, status=FAILED)
    check(
        "iterator-call-32",
        'local f=ipairs{} assert(type(SequenceStep)=="nil" and type(f)=="function")',
        1,
    )
    check("decimal-groups-1", "assert(tonumber(' -1.00000000000001 ') == -1.00000000000001)", 1)
    check("decimal-groups-2", "assert(tonumber(' 1.00000000000001 ') == 1.00000000000001)", 1)
    check("decimal-groups-3", "assert(tonumber('-0.00005') == -0.00005)", 1)
    check("decimal-groups-4", "assert(tonumber('-0.00005') ~= 0)", 1)
    check("decimal-groups-5", "assert(tonumber('-1.00005') < -1)", 1)
    check("decimal-groups-6", "assert(-1 > tonumber('-1.00005'))", 1)
    check("decimal-groups-7", "assert(tonumber('1.00005') > 1)", 1)
    check("decimal-groups-8", "assert(1 < tonumber('1.00005'))", 1)
    check("decimal-groups-9", "assert(tonumber('0.12301')<0.1231)", 1)
    check("decimal-groups-10", "assert(-0.12301 > -0.1231)", 1)
    check("decimal-groups-11", "assert(tonumber('-0.12301') > -0.1231)", 1)
    check("decimal-groups-12", "assert(tonumber('0.123400')==0.1234)", 1)
    check("decimal-groups-13", "assert(tonumber('1.000000000000')==1.0)", 1)
    check("decimal-groups-14", "assert(1.000000000000==1)", 1)
    check("decimal-groups-15", "assert(tonumber('0.1234000000')==0.1234)", 1)
    check("decimal-groups-16", "assert(tonumber('1.00000000000001 x')==nil)", 1)
    check("decimal-groups-17", "assert(tonumber('1.0000e3')==1000)", 1)
    check("decimal-groups-18", "assert(tonumber('-0.1230000000')==-0.123)", 1)
    check("decimal-groups-19", "assert(tonumber('1.123456789a')==nil)", 1)
    check("decimal-groups-20", "assert(tonumber(' .321004')==0.321004)", 1)
    check("decimal-groups-21", "assert(tonumber(' -0.321004')==-0.321004)", 1)
    check("decimal-groups-22", "assert(tonumber('0.00000001')==0.00000001)", 1)
    check("decimal-groups-23", "assert(math.type(tonumber('0.00000001'))=='float')", 1)
    check("decimal-groups-24", "assert(math.type(-0.00000001)=='float')", 1)
    check(
        "decimal-groups-25",
        "assert(tonumber('-1.00000000000001')==-1.00000000000002)",
        0,
        status=FAILED,
    )
    check("decimal-groups-26", "assert(-0.00001>=0)", 0, status=FAILED)
    check("decimal-groups-27", "assert(tonumber('0.1234')==0.123)", 0, status=FAILED)
    check("decimal-groups-28", "assert(tonumber('-0.00005') < 0)", 1)
    check("decimal-groups-29", "assert(0 > tonumber('-0.00005'))", 1)
    check("decimal-groups-30", "assert(tonumber('-1.10005') < -1.10)", 1)
    check("decimal-groups-31", "assert(-1.10 > tonumber('-1.10005'))", 1)
    check("decimal-groups-32", "assert(-(-1.00001)==1.00001)", 1)
    check("decimal-groups-33", "assert(tonumber(' .123456789 ') == .123456789)", 1)
    check("scaled-binary-1", "assert(math.pi*100==0x1.3a28c59d5433bp+8)", 1, fuel=8192)
    check("scaled-binary-2", "assert(100*math.pi==0x1.3a28c59d5433bp+8)", 1, fuel=8192)
    check("scaled-binary-3", "assert(-100*math.pi==-0x1.3a28c59d5433bp+8)", 1, fuel=8192)
    check("scaled-binary-4", "assert(-math.pi*100==-0x1.3a28c59d5433bp+8)", 1, fuel=8192)
    check("scaled-binary-5", "assert(-math.pi*-100==0x1.3a28c59d5433bp+8)", 1, fuel=8192)
    check("scaled-binary-6", "assert(0*math.pi==0.0)", 1, fuel=8192)
    check("scaled-binary-7", "assert(1*math.pi==math.pi)", 1, fuel=8192)
    check("scaled-binary-8", "assert(2*math.pi==0x1.921fb54442d18p2)", 1, fuel=8192)
    check("scaled-binary-9", "assert(math.pi*1023==1023*math.pi)", 1, fuel=8192)
    check("scaled-binary-10", "assert(3*0x1.fffffffffffffp0==0x1.7ffffffffffffp2)", 1, fuel=8192)
    check("scaled-binary-11", "assert(4*0x1p-12==0x1p-10)", 1)
    check("scaled-binary-12", "assert(8*0x1p-12==0x1p-9)", 1)
    check("scaled-binary-13", "assert(2*0x1p-12==0x1p-11)", 1)
    check("scaled-binary-14", "assert(8*0x1.0001p0==0x1.0001p3)", 1, fuel=8192)
    check(
        "scaled-binary-15", "assert(100*math.pi==0x1.3a28c59d5433ap+8)", 0, status=FAILED, fuel=8192
    )
    check(
        "scaled-binary-16", "assert(2*math.pi==-0x1.921fb54442d18p2)", 0, status=FAILED, fuel=8192
    )
    check("scaled-binary-17", "assert(math.type(100*math.pi)=='float')", 1, fuel=8192)
    check("scaled-binary-18", "assert(math.pi*100>314 and math.pi*100<315)", 1, fuel=8192)
    check("scaled-binary-19", "assert(math.max(10,math.pi*100)==math.pi*100)", 1, fuel=8192)
    check("scaled-binary-20", "assert(math.pi*100==math.pi*100)", 1, fuel=8192)
    # Loaded label names.
    check(
        "loaded-label-names-1",
        'local f,e=load("::l1:: ::l1::") assert(not f and string.find(e,"label \'l1\'"))',
        1,
    )
    check(
        "loaded-label-names-2",
        'local f,e=load("::l1:: do ::l1:: end") assert(not f and string.find(e,"label \'l1\'"))',
        1,
    )
    check(
        "loaded-label-names-3",
        'local f,e=load("::two:: do ::three:: ::two:: end") assert(not f and string.find(e,"label \'two\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-label-names-4",
        'local f,e=load("::cat:: do ::dog:: end ::cat::") assert(not f and string.find(e,"label \'cat\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-label-names-5",
        'local f,e=load("::red:: ::blue:: ::red::") assert(not f and string.find(e,"label \'red\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-label-names-6",
        'local f,e=load("::fox::\\n::fox::") assert(not f and string.find(e,"label \'fox\'") and string.find(e,":2:"))',
        1,
    )
    check(
        "loaded-label-names-7",
        'local f,e=load("::print::\\n::print::") assert(not f and string.find(e,"label \'print\'"))',
        1,
    )
    check(
        "loaded-label-names-8",
        'local f,e=load("::x:: ::x::") assert(not f and string.find(e,"label \'y\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loaded-label-names-9",
        'local f,e=load("::bar:: ::baz:: ::baz::") assert(not f and string.find(e,"label \'bar\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    # Loaded forward jumps.
    check(
        "loaded-forward-jumps-1",
        "local f=assert(load(\"goto here error('no') ::here:: return 11\")) assert(f()==11)",
        2,
    )
    check(
        "loaded-forward-jumps-2",
        "local f=assert(load(\"goto here ::other:: error('no') ::here:: return 11\")) assert(f()==11)",
        2,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-3",
        'local f=assert(load("local x=1 do local y=5; x=y; goto done end ::done:: return x")) assert(f()==5)',
        2,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-4",
        'local f,e=load("goto nowhere; return 3") assert(not f and e:find("label \'nowhere\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-5",
        'local f,e=load("goto left; do ::left:: end") assert(not f and e:find("label \'left\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-6",
        'local f,e=load("do ::left:: end goto left") assert(not f and e:find("label \'left\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-7",
        'local f,e=load("goto here local x ::here:: print(1)") assert(not f and e:find("scope of \'x\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-8",
        'local f,e=load("goto go global * ::go:: print(1)") assert(not f and e:find("scope of \'*\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-9",
        'local f,e=load("goto go local a ::go:: ::more:: print(1)") assert(not f and e:find("scope of \'a\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-10",
        'local f=assert(load("goto done local x=9 ::done:: ::another::")) f() assert(true)',
        2,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-11",
        'local f,e=load("goto x\\nlocal x=1\\n::x:: return 2") assert(not f and e:find("scope of \'x\'"))',
        1,
    )
    check(
        "loaded-forward-jumps-12",
        'local f=assert(load("goto print error() ::print:: return 21")) assert(f()==21)',
        2,
    )
    check(
        "loaded-forward-jumps-13",
        'local f,e=load("goto a do ::a:: end");local g=assert(load("goto a ::a:: return 12"));assert(not f and g()==12)',
        2,
    )
    check(
        "loaded-forward-jumps-14",
        'local f,e=load("if true then goto stop end error() ::stop:: return 3") assert(f and f()==3)',
        1,
    )
    check(
        "loaded-forward-jumps-15",
        'local f,e=load("goto z function f() ::z:: end") assert(not f and e:find("label \'z\'"))',
        1,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-16",
        'local f,e=load("goto x local a ::x:: ::y::") assert(f and not e)',
        1,
    )
    check(
        "loaded-forward-jumps-17",
        'local f,e=load("goto done; local a ::done::; return 3") assert(not f and e:find("scope of \'a\'"))',
        1,
        fuel=8192,
    )
    check("loaded-forward-jumps-18", 'local f,e=load("goto 3") assert(not f and e)', 1)
    check(
        "loaded-forward-jumps-19",
        'local f,e=load("goto go if true then 3=5 end ::go::") assert(not f and e)',
        1,
    )
    check(
        "loaded-forward-jumps-20",
        'local f,e=load("goto missing; ::other::") assert(not f and e:find("label \'other\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-21",
        'local f,e=load("goto a local yes ::a:: return 3") assert(not f and e:find("scope of \'no\'"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "loaded-forward-jumps-22",
        'local f=assert(load("goto finish error() ::finish:: return 21")) assert(f()==34)',
        1,
        status=FAILED,
    )
    # Division remainders.
    check("division-remainders-1", "assert(.0625 == 1/16)", 1, fuel=8192)
    check("division-remainders-2", "assert(.125/2 == 1/16)", 1, fuel=8192)
    check("division-remainders-3", "assert(.125/2 == .0625)", 1, fuel=8192)
    check("division-remainders-4", "assert(2.5/3 == 5/6)", 1, fuel=8192)
    check("division-remainders-5", "assert(3.75/1.5==2.5)", 1, fuel=8192)
    check("division-remainders-6", "assert(.75/1.5==.5)", 1, fuel=8192)
    check("division-remainders-7", "assert(.5/-.25==-2)", 1, fuel=8192)
    check("division-remainders-8", "assert(0.0/0.125==0)", 1)
    check("division-remainders-9", "assert(4/.75==16/3)", 1, fuel=8192)
    check("division-remainders-10", "assert(3.15/2.5==1.26)", 1, fuel=8192)
    check("division-remainders-11", "assert(2.5/3==2.5/3)", 1, fuel=16384)
    check("division-remainders-12", "assert(99.125/53==793/424)", 1, fuel=8192)
    check("division-remainders-13", "assert(.0625+.0625==.125)", 1)
    check("division-remainders-14", "assert(.05/2==.025)", 1)
    check("division-remainders-15", "assert(7.5/3.75==2)", 1, fuel=8192)
    check("division-remainders-16", "assert(1/0.0==math.huge)", 1)
    check("division-remainders-17", "assert(1.0/0.0==math.huge)", 1)
    check("division-remainders-18", "assert(-1.0/-0.0==math.huge)", 1)
    check("division-remainders-19", "assert(1.5/0==math.huge)", 1)
    check("division-remainders-20", "assert(-.125/2~=-1/16)", 0, status=FAILED, fuel=8192)
    check("division-remainders-21", "assert(1/.125~=8)", 0, status=FAILED, fuel=8192)
    # Operator exceptions.
    check(
        "operator-exceptions-1",
        'local ok,e=pcall(function() return 7//0 end) assert(not ok and e:find("divide by zero"))',
        1,
    )
    check(
        "operator-exceptions-2",
        'local ok,e=pcall(function() return -3%0 end) assert(not ok and e:find("n%%0"))',
        1,
        fuel=8192,
    )
    check(
        "operator-exceptions-3",
        'local ok,e=pcall(function() return 1+2//0 end) assert(not ok and e:find("divide by zero"))',
        1,
    )
    check(
        "operator-exceptions-4",
        'local ok,e=pcall(function() return 1+(2%0) end) assert(not ok and e:find("n%%0"))',
        1,
        fuel=8192,
    )
    check(
        "operator-exceptions-5",
        'local ok,e=pcall(function() return 1<<(3//0) end) assert(not ok and e:find("divide by zero"))',
        1,
    )
    check(
        "operator-exceptions-6",
        'local ok,e=pcall(function() return ({}+1) end) assert(not ok and e:find("arithmetic"))',
        1,
    )
    check(
        "operator-exceptions-7",
        'local ok,e=pcall(function() return ({}|3) end) assert(not ok and e:find("bitwise") and (29&7)==5)',
        1,
    )
    check(
        "operator-exceptions-8",
        'local ok,e=pcall(function() return 3&{} end) assert(not ok and e:find("bitwise") and (2|9)==11)',
        1,
    )
    check(
        "operator-exceptions-9",
        'local ok,e=pcall(function() return (2.0^63|5) end) assert(not ok and e:find("no integer") and (29&7)==5)',
        1,
    )
    check(
        "operator-exceptions-10",
        'local ok,e=pcall(function() return 5|2.0^63 end) assert(not ok and e:find("no integer") and (2|9)==11)',
        1,
    )
    check(
        "operator-exceptions-11",
        'local ok,e=pcall(function() return math.huge>>1 end) assert(not ok and e:find("no integer"))',
        1,
        fuel=8192,
    )
    check(
        "operator-exceptions-12",
        'local ok,e=pcall(function() return 1<<math.huge end) assert(not ok and e:find("no integer"))',
        1,
        fuel=8192,
    )
    check(
        "operator-exceptions-13",
        'local ok,e=pcall(function() return 0/0&1 end) assert(not ok and e:find("no integer"))',
        1,
    )
    check(
        "operator-exceptions-14",
        'local ok,e=pcall(function() return 3>( {} ) end) assert(not ok and e:find("attempt to compare"))',
        1,
    )
    check(
        "operator-exceptions-15",
        'local ok,e=pcall(function() return #123 end) assert(not ok and e:find("length of a number"))',
        1,
    )
    check(
        "operator-exceptions-16",
        'local ok,e=pcall(function() return #print end) assert(not ok and e:find("length of a function"))',
        1,
    )
    check(
        "operator-exceptions-17",
        'local ok,e=pcall(function() local a=123 return a(2) end) assert(not ok and e:find("number"))',
        1,
    )
    check(
        "operator-exceptions-18",
        "local t=setmetatable({},{__add=function(t,v) return v+4 end}) assert(t+7==11)",
        1,
    )
    check(
        "operator-exceptions-19",
        "local t=setmetatable({},{__band=function(t,v) return v+4 end}) assert(t&7==11)",
        1,
    )
    check(
        "operator-exceptions-20",
        "local t=setmetatable({},{__lt=function(t,v) return v>2 end}) assert(t<4)",
        1,
    )
    check("operator-exceptions-21", "assert(3.0//0==math.huge and 1//0.0==math.huge)", 1)
    check(
        "operator-exceptions-22",
        "local ok,e=pcall(function() return 4//0 end) assert(ok)",
        0,
        status=FAILED,
    )
    check(
        "operator-exceptions-23",
        'local ok,e=pcall(function() return math.huge|1 end) assert(not ok and e:find("divide by zero"))',
        0,
        status=FAILED,
    )
    check(
        "operator-exceptions-24",
        'local ok,e=pcall(function() return {}+4 end) assert(not ok and e:find("bitwise"))',
        0,
        status=FAILED,
    )
    # Fraction carries.
    check("fraction-carries-2", "assert(.015625+.484375==.5)", 1)
    check("fraction-carries-3", "assert(.00390625+.00390625==.0078125)", 1)
    check("fraction-carries-4", "assert(.9999847412109375+.0000152587890625==1.0)", 1)
    check("fraction-carries-6", "assert(.126953125+.873046875==1)", 1)
    check("fraction-carries-7", "assert(-.0625+(-.0625)==-.125)", 1)
    check(
        "fraction-carries-8", "assert(-1.9999847412109375+(-.0000152587890625)==-2.0)", 1, fuel=8192
    )
    check("fraction-carries-9", "assert(-.015625+(-.484375)==-.5)", 1)
    check("fraction-carries-10", "assert(math.type(.015625+.984375)=='float')", 1)
    check("fraction-carries-11", "assert(.0625+.0625==.126)", 0, status=FAILED)
    check("fraction-carries-12", "assert(.001953125+.001953125==.00390624)", 0, status=FAILED)
    check("fraction-carries-14", "assert(1/32==.03125)", 1, fuel=8192)
    check("fraction-carries-15", "assert(1.0/128.0==.0078125)", 1, fuel=8192)
    check("fraction-carries-16", "assert(-.0625==-1/16)", 1, fuel=8192)
    check("fraction-carries-17", "assert(1.0/64<.02)", 1)
    check("fraction-carries-18", "assert(1.0/64>.01)", 1)
    check("fraction-carries-19", "assert(2.5/6==5/12)", 1, fuel=8192)
    check("fraction-carries-20", "assert(1.875/11==15/88)", 1, fuel=8192)
    check("fraction-carries-21", "assert(-1.875/11==-15/88)", 1, fuel=8192)
    check("fraction-carries-22", "assert(-1.875/-11==15/88)", 1, fuel=8192)
    check("fraction-carries-23", "assert(1.0/-0.0==-math.huge)", 1)
    check("fraction-carries-24", "assert(1.0/-0.0==math.huge)", 0, status=FAILED)
    check("fraction-carries-30", "assert(.0000152587890625+.0000152587890625==.000030517578125)", 1)
    check("fraction-carries-31", "assert(1/128==.0078125)", 1, fuel=8192)
    check("fraction-carries-32", "assert(1.0/128.0==1/128)", 1)
    check("fraction-carries-33", "assert(.125/(-2)==-.0625)", 1, fuel=8192)
    check("fraction-carries-34", "assert(-.125/2==-.0625)", 1, fuel=8192)
    check("fraction-carries-35", "assert(.125/(-2)==.0625)", 0, status=FAILED, fuel=8192)

    # Call diagnostics.
    check(
        "call-diagnostics-1",
        "local ok,e=pcall(function() local a={} a.bbb(1) end) assert(not ok and e:find(\"field 'bbb'\"))",
        1,
    )
    check(
        "call-diagnostics-2",
        "local ok,e=pcall(function() local a={} return a.bbb(1) end) assert(not ok and e:find(\"field 'bbb'\"))",
        1,
    )
    check(
        "call-diagnostics-3",
        "local ok,e=pcall(function() local a={} return a:bbb(1) end) assert(not ok and e:find(\"method 'bbb'\"))",
        1,
    )
    check(
        "call-diagnostics-4",
        "local ok,e=pcall(function() local a=nil a(1) end) assert(not ok and e:find(\"local 'a'\"))",
        1,
        fuel=8192,
    )
    check(
        "call-diagnostics-5",
        "local ok,e=pcall(function() a(1) end) assert(not ok and e:find(\"global 'a'\"))",
        1,
    )
    check(
        "call-diagnostics-6",
        'local ok,e=pcall(function() a=4 a(1) end) assert(not ok and e:find("global \'a\'") and e:find("number"))',
        1,
    )
    check(
        "call-diagnostics-7",
        'local ok,e=pcall(function() local a={x=3} a.x() end) assert(not ok and e:find("field \'x\'") and e:find("number"))',
        1,
    )
    check(
        "call-diagnostics-8",
        'local ok,e=pcall(function() local a={x=3} a:x() end) assert(not ok and e:find("method \'x\'") and e:find("number"))',
        1,
        fuel=8192,
    )
    check(
        "call-diagnostics-9",
        "local t={} local k=0 local function step() k=k+1 return 3 end local ok,e=pcall(function() t:bad(step(), step()) end) assert(not ok and k==2 and e:find(\"method 'bad'\"))",
        1,
    )
    check(
        "call-diagnostics-10",
        'local ok,e=pcall(function() local a={} a.f(error(\'inner\')) end) assert(not ok and e:find("inner") and not e:find("field"))',
        1,
    )
    check(
        "call-diagnostics-11",
        'local ok,e=pcall(function() local a={x=2} return a["x"]() end) assert(not ok and e:find("number") and not e:find("local \'a\'"))',
        1,
    )
    check(
        "call-diagnostics-12",
        'local ok,e=pcall(nil,1) assert(not ok and e:find("nil") and not e:find("pcall"))',
        1,
    )
    check(
        "call-diagnostics-13",
        "local ok,e=pcall(function() local a={} return a:zzz(1) end) assert(not ok and e:find(\"field 'zzz'\"))",
        0,
        status=FAILED,
    )
    check(
        "call-diagnostics-14",
        "local ok,e=pcall(function() local a=nil a(1) end) assert(not ok and e:find(\"global 'a'\"))",
        0,
        status=FAILED,
    )
    check(
        "call-diagnostics-15",
        "local ok,e=pcall(function() local a={} return a.x(1) end) assert(not ok and e:find(\"field 'y'\"))",
        0,
        status=FAILED,
    )

    # Decimal alignment.
    check("decimal-alignment-1", "assert(.0625+1/16==.125)", 1, fuel=8192)
    check("decimal-alignment-2", "assert(1/16+.0625==.125)", 1, fuel=8192)
    check("decimal-alignment-3", "assert(1/32+.0625==.09375)", 1, fuel=8192)
    check("decimal-alignment-4", "assert(1/32+.0009765625==.0322265625)", 1, fuel=8192)
    check("decimal-alignment-5", "assert(.0009765625+1/32==.0322265625)", 1, fuel=8192)
    check("decimal-alignment-6", "assert(-1/16+(-.0625)==-.125)", 1, fuel=8192)
    check("decimal-alignment-7", "assert(-.0625+(-1/16)==-.125)", 1, fuel=8192)
    check("decimal-alignment-8", "assert(.0078125+.125==.1328125)", 1)
    check("decimal-alignment-9", "assert(.0078125+.50==.5078125)", 1)
    check("decimal-alignment-10", "assert(.0078125+.000030517578125==.007843017578125)", 1)
    check("decimal-alignment-11", "assert(.000030517578125+.0078125==.007843017578125)", 1)
    check(
        "decimal-alignment-12",
        "local x=.015625 local y=.0009765625 local z=x+y assert(x==.015625 and y==.0009765625 and z==.0166015625)",
        1,
    )
    check("decimal-alignment-13", "assert(1/16+.0625==.25)", 0, status=FAILED, fuel=8192)
    check("decimal-alignment-14", "assert(.0078125+.50==.5078126)", 0, status=FAILED)
    # Unequal scales.
    check("unequal-scales-5", "assert(.0009765625+.0019531250==.0029296875)", 1)
    check("unequal-scales-27", "assert(.125+.0625==.1875)", 1)
    check("unequal-scales-28", "assert(1.25+.0625==1.3125)", 1)
    check("unequal-scales-29", "assert(0.0+.0000000009765625==.0000000009765625)", 1, fuel=8192)

    # Fixed-argument calls use the live locals of the current function.
    # Compile only, so the callee and the argument names need no value.
    for index, (prefix, argc, accepted, budget) in enumerate(
        [
            ("local a; ", 253, True, 65536),
            ("", 254, True, 65536),
            ("local x,y; ", 253, False, 32768),
            ("local x,y; ", 252, True, 32768),
            ("", 255, False, 65536),
            ("do local x end ", 254, True, 32768),
            ("global a; ", 254, True, 65536),
            ("local a; ", 254, True, 65536),  # Deliberately expect acceptance.
            ("local a; global b; ", 254, False, 65536),
            ("local a; global <const> b; ", 254, False, 65536),
            ("local a; global b; local c; ", 253, False, 131072),
            ("local a; global b; local c; ", 252, True, 131072),
            ("local a; do local b end ", 253, True, 65536),
            ("local a; global b; ", 253, True, 65536),
        ],
        1,
    ):
        expected = "f and not e" if accepted else 'not f and e:find("too many registers")'
        check(
            f"arg-limits-{index}",
            f'local f,e=load("{prefix}return z("..string.rep("x, ",{argc - 1}).."x)") assert({expected})',
            0 if index == 8 else 1,
            status=FAILED if index == 8 else RETURNED,
            fuel=budget,
        )

    # Iterator identity and the underlying thread survive a transfer to wrap.
    check(
        "caller-boundary-1",
        'local f=string.gmatch("x y","%a") local co=coroutine.wrap(f) assert(co()=="x" and f()=="y")',
        1,
    )
    check(
        "caller-boundary-2",
        'local f=string.gmatch("one two","%a+") assert(f()=="one") local co=coroutine.create(f) local ok,v=coroutine.resume(co) assert(ok and v=="two" and coroutine.status(co)=="dead")',
        2,
    )
    check(
        "caller-boundary-3",
        'local f=string.gmatch("Q42","(%u)(%d+)") local a,b=coroutine.wrap(f)() assert(a=="Q" and b=="42")',
        1,
    )
    check(
        "caller-boundary-4",
        'local f=string.gmatch("a b c","%a") local a,b=coroutine.wrap(f),coroutine.wrap(f) assert(a()=="a" and b()=="b" and f()=="c")',
        1,
    )
    check(
        "caller-boundary-5",
        'local f=string.gmatch("","%a") local co=coroutine.wrap(f) assert(select("#",co())==0)',
        1,
    )
    check("caller-boundary-6", "assert(not pcall(coroutine.create,{}))", 1)
    check("caller-boundary-7", "assert(not pcall(coroutine.wrap,{}))", 1)
    check(
        "caller-boundary-8",
        'local f=string.gmatch("AB","%a") assert(f()=="A") assert(coroutine.wrap(f)()=="A")',
        1,
        status=FAILED,
    )
    # A protected caller can have a local or field alias, including on unwind.
    check(
        "caller-boundary-9",
        'local function g() local a=debug.getinfo(2) return a.name,a.namewhat,a.func,a.what end local ok,n,w,f,k=pcall(g) assert(ok and n=="pcall" and w=="global" and f==pcall and k=="C")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-10",
        'local test=pcall local function g() return debug.getinfo(2,"n").name end local ok,name=test(g) assert(ok and name=="test")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-11",
        'local t={go=pcall} local function g() return debug.getinfo(2,"n").name end local ok,name=t.go(g) assert(ok and name=="go")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-12",
        'local t={go=xpcall} local function g() return debug.getinfo(2,"nf") end local ok,i=t.go(g,print) assert(ok and i.func==xpcall and i.namewhat=="field" and i.name=="go")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-13",
        'local function g() local t=debug.getinfo(2,"S") assert(t.name==nil and t.what=="C" and t.func==nil) end assert(pcall(g))',
        2,
        fuel=8192,
    )
    check(
        "caller-boundary-14",
        'local function g() local t=debug.getinfo(2,"n") assert(t.name=="pcall" and t.what==nil and t.func==nil) end assert(pcall(g))',
        2,
        fuel=8192,
    )
    check(
        "caller-boundary-15",
        'local function g() local t=debug.getinfo(2) return t.name end local ok,n=xpcall(g,print) assert(ok and n=="xpcall")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-16",
        'local n local function f() local a <close> = setmetatable({},{__close=function() n=debug.getinfo(2).name end}) error(4) end local ok,e=pcall(f) assert(not ok and e==4 and n=="pcall")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-17",
        'local n local try=pcall local function f() local a <close> = setmetatable({},{__close=function() n=debug.getinfo(2,"n").name end}) error(4) end local ok,e=try(f) assert(not ok and e==4 and n=="try")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-18",
        'local i local t={go=pcall} local function f() local a <close> = setmetatable({},{__close=function() i=debug.getinfo(2,"nS") end}) error(4) end local ok,e=t.go(f) assert(i.name=="go" and i.namewhat=="field" and i.what=="C" and not i.func)',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-19",
        'local t=debug.getinfo(pcall) assert(t.name==nil and t.namewhat=="" and t.what=="C")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-20",
        'local n local function g() n=debug.getinfo(2,"n").name end local try=pcall try(g) assert(n=="pcall")',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "caller-boundary-21",
        'local n local function g() n=debug.getinfo(2,"n").name end local try=pcall try(g) assert(n=="try")',
        1,
        fuel=8192,
    )
    check(
        "caller-boundary-22",
        'local t=debug.getinfo(pcall) assert(t.name=="pcall")',
        0,
        status=FAILED,
        fuel=8192,
    )

    # A nested function can finish pairing in the middle of a loop header.
    check(
        "loop-header-1",
        'local s="" for x in coroutine.wrap(function() coroutine.yield("a") coroutine.yield("b") end) do s=s..x end assert(s=="ab")',
        1,
    )
    check(
        "loop-header-2",
        'local s="" local wrap=coroutine.wrap for x in wrap(function() coroutine.yield("a") coroutine.yield("b") end) do s=s..x end assert(s=="ab")',
        1,
    )
    check(
        "loop-header-3",
        "local s=0 for x,y in coroutine.wrap(function() coroutine.yield(2,5) coroutine.yield(3,8) end) do s=s+x*y end assert(s==34)",
        1,
    )
    check(
        "loop-header-4",
        'local a,b local f=coroutine.wrap(function(...) a=select("#",...) local c,x=coroutine.yield(10) b=x end) for x in f do assert(x==10) end assert(a==2 and b==10)',
        2,
    )
    check(
        "loop-header-5",
        'local s="" for x in (coroutine.wrap(function() coroutine.yield("a") end)) do s=s..x end assert(s=="a")',
        1,
    )
    check(
        "loop-header-6",
        'local s="" for x in coroutine.wrap(function() if true then coroutine.yield("aa") end end) do s=s..x end assert(s=="aa")',
        1,
    )
    check(
        "loop-header-7",
        "local t={} for x in coroutine.wrap(function() coroutine.yield(1) coroutine.yield(2) end) do t[x]=function()return x end end assert(t[1]()==1 and t[2]()==2)",
        1,
    )
    check(
        "loop-header-8",
        "local ok,e=pcall(function() for x in coroutine.wrap(function() error(114) end) do error(2) end end) assert(not ok and e==114)",
        1,
    )
    check(
        "loop-header-9",
        'local s="" for x in coroutine.wrap(function() coroutine.yield("a") coroutine.yield("b") end) do s=s..x break end assert(s=="a")',
        1,
    )
    check(
        "loop-header-10",
        'local s="" for x in coroutine.wrap(function() coroutine.yield("a") coroutine.yield("b") end) do s=s..x end assert(s=="ba")',
        0,
        status=FAILED,
    )
    check(
        "loop-header-11",
        'for x in coroutine.wrap(function() coroutine.yield("x") end) do assert(x=="y") end',
        0,
        status=FAILED,
    )
    check(
        "loop-header-12",
        'local f=coroutine.wrap(function() coroutine.yield("x") end) for x in f do assert(x=="x") end',
        1,
    )
    check(
        "loop-header-13",
        "local n=0 while (function() n=n+1 return n<3 end)() do end assert(n==3)",
        1,
    )
    check(
        "loop-header-14",
        "local x=0 for i=1,(function() return 5 end)() do x=x+i end assert(x==15)",
        1,
    )
    check(
        "loop-header-15",
        "local x=0 for i in (function() local y=0 return function() y=y+1 if y<=3 then return y end end end)() do x=x+i end assert(x==6)",
        1,
    )
    check("loop-header-16", "local x=0 do do x=1 end x=x+2 end assert(x==3)", 1)
    check("loop-header-17", "local x=0 for i=1,3 do do x=x+i end end assert(x==6)", 1)
    check(
        "loop-header-18",
        "local f=coroutine.wrap(function() coroutine.yield(2) return end) local i=0 for x in f do i=i+x end assert(i==2)",
        1,
    )
    check(
        "loop-header-19",
        "local ok,e=pcall(function() for x in coroutine.wrap(function() error(114) end) do end end) assert(not ok and e==114)",
        1,
    )

    # Opposite operand orders and odd/even depths of shared decimal prefixes.
    check("fraction-mismatch-1", "assert(.015625+.0009765625==.0166015625)", 1)
    check("fraction-mismatch-2", "assert(.0009765625+.015625==.0166015625)", 1)
    check("fraction-mismatch-3", "assert(-.015625+(-.0009765625)==-.0166015625)", 1, fuel=8192)
    check("fraction-mismatch-4", "assert(-.0009765625+(-.015625)==-.0166015625)", 1, fuel=8192)
    check(
        "fraction-mismatch-5",
        "local x=.015625 local y=.0009765625 local z=y+x assert(x==.015625 and y==.0009765625 and z==.0166015625)",
        1,
    )
    check(
        "fraction-mismatch-6", "assert(.03125+.0000152587890625==.0312652587890625)", 1, fuel=8192
    )
    check(
        "fraction-mismatch-7", "assert(.0000152587890625+.03125==.0312652587890625)", 1, fuel=8192
    )
    check(
        "fraction-mismatch-8",
        "assert(.0009765625+.0000152587890625==.0009918212890625)",
        1,
        fuel=8192,
    )
    check(
        "fraction-mismatch-9",
        "assert(.0000152587890625+.0009765625==.0009918212890625)",
        1,
        fuel=8192,
    )
    check(
        "fraction-mismatch-10",
        "assert(.03125+.0000152587890625==.0312652587890624)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check("fraction-mismatch-11", "assert(.0009765625+.015625==.0166015626)", 0, status=FAILED)
    check("fraction-mismatch-12", "assert(.0078125+.0009765625==.0087890625)", 1)
    check("fraction-mismatch-13", "assert(.0009765625+.0078125==.0087890625)", 1)
    check(
        "fraction-mismatch-14",
        "assert(.0000152587890625+.000030517578125==.0000457763671875)",
        1,
        fuel=8192,
    )
    check(
        "fraction-mismatch-15",
        "assert(.000030517578125+.0000152587890625==.0000457763671875)",
        1,
        fuel=8192,
    )
    check("fraction-mismatch-16", "assert(.987654+.01234567==.99999967)", 1)

    # The count crosses both an immediate and several base-64 limbs.
    check("wide-length-1", 'assert(#string.rep("abc",81919)==245757)', 1, fuel=8192)
    check("wide-length-2", 'assert(#string.rep("abc",81920)==245760)', 1, fuel=8192)
    check("wide-length-3", 'assert(#string.rep("abc",81921)==245763)', 1, fuel=8192)
    check("wide-length-4", 'assert(#string.rep("a",300000)==300000)', 1, fuel=8192)
    check("wide-length-5", 'assert(string.len(string.rep("ab",300000))==600000)', 1, fuel=8192)
    check("wide-length-6", 'assert(rawlen(string.rep("abc",300000))==900000)', 1, fuel=8192)
    check("wide-length-7", 'assert(#string.rep("abc",300001)==900003)', 1, fuel=8192)
    check("wide-length-8", 'assert(#string.rep("a",5000001)==5000001)', 1, fuel=8192)
    check("wide-length-9", 'assert(#string.rep(string.rep("a",300000),3)==900000)', 1, fuel=8192)
    check(
        "wide-length-10",
        'assert(#(string.rep("a",300000)..string.rep("ab",81921))==463842)',
        1,
        fuel=8192,
    )
    check(
        "wide-length-11", 'local a=string.rep("1234",300000) assert(#(a..a)==2400000)', 1, fuel=8192
    )
    check("wide-length-12", 'assert(#string.rep("",300000)==0)', 1, fuel=8192)
    check("wide-length-13", 'assert(#string.rep("a",-300000)==0)', 1)
    check("wide-length-14", 'assert(#string.rep("a",300000)==299999)', 0, status=FAILED, fuel=8192)
    check("wide-length-15", 'assert(#string.rep("x\\0y",123456)==370368)', 1, fuel=8192)
    check("wide-length-16", 'assert(#string.rep(string.rep("abc",239),199)==142683)', 1, fuel=8192)
    check("wide-length-17", 'assert(#string.rep("a",8192)==8192)', 1, fuel=8192)
    check("wide-length-18", "assert(#(string.rep('x',10)..string.rep('ab',4))==18)", 1)
    check("wide-length-19", "assert(#(string.rep('x',10)..string.rep('x',10))==20)", 1)
    # Check the unpack receiver before evaluating the length operation.
    check(
        "unpack-operand-2",
        'local s,e=pcall(table.unpack,print) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-3",
        'local s,e=pcall(table.unpack,false) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-4",
        'local s,e=pcall(table.unpack,nil) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-5",
        'local s,e=pcall(table.unpack,12,1,1) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-7",
        'local s,e=pcall(function() return #print end) assert(not s and e:find("length of a function value"))',
        1,
    )
    check(
        "unpack-operand-8",
        'local s,e=pcall(function() return #12 end) assert(not s and e:find("length of a number value"))',
        1,
    )
    check(
        "unpack-operand-9",
        'local u=table.unpack local x,e=pcall(u,-17) assert(not x and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-10",
        'local s,e=pcall(table.unpack,12) assert(not s and e:find("length of a number"))',
        0,
        status=FAILED,
    )
    check(
        "unpack-operand-11",
        'local s,e=pcall(function() return #12 end) assert(not s and e:find("table expected"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "unpack-operand-12",
        "local t=setmetatable({},{__len=function() return 2 end,__index=function(_,k) return k*7 end}) local a,b=table.unpack(t) assert(a==7 and b==14)",
        1,
    )
    check(
        "unpack-operand-13",
        "local t=setmetatable({},{__len=function() error(72) end}) local s,e=pcall(table.unpack,t) assert(not s and e==72)",
        1,
    )
    check(
        "unpack-operand-14",
        "local t={1,false,3} local a,b,c=table.unpack(t) assert(a==1 and b==false and c==3)",
        1,
    )
    check(
        "unpack-operand-15",
        "local t={1,false,3} local a,b,c=table.unpack(t,2,3) assert(a==false and b==3 and c==nil)",
        1,
    )
    check(
        "unpack-operand-16",
        'local s,e=pcall(table.unpack,1.25) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-17",
        'local s,e=pcall(table.unpack,function() end) assert(not s and e:find("table expected"))',
        1,
    )
    check(
        "unpack-operand-18",
        'local s,e=pcall(table.unpack,300000) assert(not s and e:find("table expected"))',
        1,
    )
    # Lua 5.5 requires __index for strings, but uses the byte length even
    # if __len exists. Keep the former table-only expectation as a negative.
    check(
        "array-unpack-text-wrong",
        'local s,e=pcall(table.unpack,"abc") assert(not s and e:find("table expected"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "unpack-string-2",
        'local a,b,c,d=table.unpack("abc") assert(a==nil and b==nil and c==nil and d==nil and select("#",table.unpack("abc"))==3)',
        1,
        fuel=8192,
    )
    check("unpack-string-4", 'local t=table.pack(table.unpack("")) assert(t.n==0)', 1)
    check(
        "unpack-string-5",
        'local t=table.pack(table.unpack("ab".."cd")) assert(t.n==4)',
        1,
        fuel=8192,
    )
    check(
        "unpack-string-6",
        'local t=table.pack(table.unpack("abc",1,2)) assert(t.n==2)',
        1,
        fuel=8192,
    )
    check("unpack-string-7", 'local t=table.pack(table.unpack("abc",3,2)) assert(t.n==0)', 1)
    check(
        "unpack-string-8", 'local t=table.pack(table.unpack("\u00e9")) assert(t.n==2)', 1, fuel=8192
    )
    check(
        "unpack-string-9",
        'local m=debug.getmetatable("") debug.setmetatable("",{}) local ok,e=pcall(table.unpack,"abc") debug.setmetatable("",m) assert(not ok and e:find("table expected"))',
        1,
    )
    check(
        "unpack-string-10",
        'local m=debug.getmetatable("") debug.setmetatable("",nil) local ok,e=pcall(table.unpack,"abc") debug.setmetatable("",m) assert(not ok and e:find("table expected"))',
        1,
    )
    check(
        "unpack-string-11",
        'local m=debug.getmetatable("") debug.setmetatable("",{__index=function(_,k)return 12*k end,__len=function()error("bad")end}) local t=table.pack(table.unpack("ab")) debug.setmetatable("",m) assert(t.n==2 and t[1]==12 and t[2]==24)',
        1,
    )
    check(
        "unpack-string-12",
        'local m=debug.getmetatable("") debug.setmetatable("",{__index={44,55,66}}) local t=table.pack(table.unpack("abc")) debug.setmetatable("",m) assert(t.n==3 and t[2]==55)',
        1,
    )
    check(
        "unpack-string-13",
        'local t=table.pack(table.unpack("abc")) assert(t.n==4)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "unpack-string-14",
        'local ok,e=pcall(function()return false..{} end) assert(not ok and e:find("concatenate a boolean"))',
        1,
    )
    check(
        "unpack-string-15",
        'local ok,e=pcall(function()return {}..false end) assert(not ok and e:find("concatenate a table"))',
        1,
    )
    # Both operands, callable proxies, handler names and invalid operators.
    check(
        "binary-method-1",
        'local n=0 debug.setmetatable(0,{__len=function() n=n+1 return 2 end}) local s,e=pcall(table.unpack,0) debug.setmetatable(0,nil) assert(not s and e:find("table expected") and n==0)',
        1,
    )
    check(
        "binary-method-2",
        'local n=0 debug.setmetatable(0,{__index=function() n=n+1 return 2 end}) local s,e=pcall(table.unpack,0) debug.setmetatable(0,nil) assert(not s and e:find("table expected") and n==0)',
        1,
    )
    check(
        "binary-method-3",
        "debug.setmetatable(0,{__len=function()return 2 end,__index=function(o,i)return i*3 end}) local a,b=table.unpack(2) debug.setmetatable(0,nil) assert(a==3 and b==6)",
        1,
    )
    check(
        "binary-method-4",
        "debug.setmetatable(0,{__len=function()return 2 end,__index=function(o,i)return i*3 end}) local a,b=table.unpack(2.5) debug.setmetatable(0,nil) assert(a==3 and b==6)",
        1,
    )
    check("binary-method-5", "local t={1,2} local x,y=table.unpack(t) assert(x==1 and y==2)", 1)
    check(
        "binary-method-6",
        "local ok,e=pcall(function() return 'a'..{} end) assert(not ok and e:find(\"concatenate a table\"))",
        1,
    )
    check(
        "binary-method-7",
        "local ok,e=pcall(function() return {}..'a' end) assert(not ok and e:find(\"concatenate a table\"))",
        1,
    )
    check(
        "binary-method-8",
        "local ok,e=pcall(function() return 'x'..nil end) assert(not ok and e:find(\"concatenate a nil\"))",
        1,
    )
    check(
        "binary-method-9",
        "local ok,e=pcall(function() return false..'x' end) assert(not ok and e:find(\"concatenate a boolean\"))",
        1,
    )
    check(
        "binary-method-10",
        "local ok,e=pcall(function() return (function()end)..'a' end) assert(not ok and e:find(\"concatenate a function\"))",
        1,
    )
    check(
        "binary-method-11",
        "local t=setmetatable({},{__concat=function(a,b)return 44 end}) assert(t..3==44 and 'x'..t==44)",
        1,
    )
    check(
        "binary-method-12",
        "local ok,e=pcall(function() local a=setmetatable({},{__add=24}) return a+1 end) assert(not ok and e:find(\"metamethod 'add'\"))",
        1,
        fuel=8192,
    )
    check(
        "binary-method-13",
        "local ok,e=pcall(function() local a=setmetatable({},{__lt={}}) return a>a end) assert(not ok and e:find(\"metamethod 'lt'\"))",
        1,
    )
    check(
        "binary-method-14",
        "local ok,e=pcall(function() local a=setmetatable({},{__mul=42}) return 7*a end) assert(not ok and e:find(\"metamethod 'mul'\"))",
        1,
        fuel=8192,
    )
    check(
        "binary-method-15",
        "local ok,e=pcall(function() local a=setmetatable({},{__mod={}}) return 7%a end) assert(not ok and e:find(\"metamethod 'mod'\"))",
        1,
        fuel=8192,
    )
    check(
        "binary-method-16",
        "local ok,e=pcall(function() local a=setmetatable({},{__add=42}) return 7+a end) assert(not ok and e:find(\"metamethod 'lt'\"))",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "binary-method-17",
        "local ok,e=pcall(function() return 'a'..{} end) assert(not ok and e:find(\"a number\"))",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "binary-method-18",
        "local t=setmetatable({},{__lt=function()return true end}) assert(t>t)",
        1,
    )
    check(
        "binary-method-19",
        "local t=setmetatable({},{__add=setmetatable({},{__call=function(_,x,y)return y end})}) assert(t+7==7)",
        1,
    )
    check(
        "binary-method-20", 'local s="abcd" local n=13 assert(s..n=="abcd13" and n..s=="13abcd")', 1
    )
    # Skip method arguments without calling the receiver or evaluating the arguments.
    check(
        "skipped-call-1",
        "local t={} function t:run()error(1)end assert((true or t:run())==true and (false and t:run())==false)",
        1,
    )
    check(
        "skipped-call-2", 'local t={} function t:run(s)error(1)end assert(true or t:run "bare")', 1
    )
    check("skipped-call-3", "local t=nil assert(not(false and t:custom{}))", 1)
    check("skipped-call-4", 'local t=false assert(true or t:find("bad") and error(1))', 1)
    check(
        "skipped-call-5",
        'local t=0 local function f() t=t+1 return "" end local s=true or f():gsub("","a"):match("a") assert(t==0 and s==true)',
        1,
    )
    check(
        "skipped-call-6",
        'local t=0 local function f() t=t+1 return "" end local s=false or f():gsub("","a"):match("a") assert(t==1 and s=="a")',
        1,
    )
    check(
        "skipped-call-7",
        'local x=nil assert(true or x:gsub("a",function() error(1) end):find("b"))',
        1,
    )
    check("skipped-call-8", 'local x=nil assert((false and x:find"abc" or 8)==8)', 1)
    check("skipped-call-9", "local x=false assert(1 or x.foo:bar({[1]=7})[2].x)", 1)
    check(
        "skipped-call-10",
        "local t={} function t:f()return false end assert(false or t:f())",
        0,
        status=FAILED,
    )
    check("skipped-call-11", 'local s="abc" assert(false or s:find("z"))', 0, status=FAILED)
    check("skipped-call-12", 'local t=nil assert(false and t:find("bad"))', 0, status=FAILED)
    # Numeric loop conversions report the first incompatible operand.
    check(
        "loop-conversion-13",
        'local s,e=pcall(function()for i = {},false,nil do end end) assert(not s and e:find("limit") and e:find("boolean"))',
        1,
    )
    check(
        "loop-conversion-14",
        'local s,e=pcall(function()for i = {},4,nil do end end) assert(not s and e:find("step") and e:find("nil"))',
        1,
    )
    check(
        "loop-conversion-15",
        'local s,e=pcall(function()for i = {},4,1 do end end) assert(not s and e:find("initial value") and e:find("table"))',
        1,
    )
    check(
        "loop-conversion-16",
        'local s,e=pcall(function()for i = 3,false,0 do end end) assert(not s and e:find("zero"))',
        1,
    )
    check(
        "loop-conversion-17",
        'local s,e=pcall(function()for i = 4,nil,1 do end end) assert(not s and e:find("initial value"))',
        0,
        status=FAILED,
    )
    check("loop-conversion-18", 'local n=0 for i = "3",7,2 do n=n+i end assert(n==15)', 1)
    check(
        "loop-conversion-19",
        'local n=0 for i = 6,"2","-2" do n=n+i end assert(n==12)',
        1,
        fuel=8192,
    )
    check("loop-conversion-20", "local n=0 for i = 3,1,-1 do n=n+i end assert(n==6)", 1)
    check("loop-conversion-21", 'local n=0 for i = "0.5","2","0.5" do n=n+1 end assert(n==4)', 1)
    check(
        "loop-conversion-22",
        'local s,e=pcall(function()for i = "3",10,"0" do end end) assert(not s and e:find("zero"))',
        1,
    )
    check(
        "loop-conversion-23",
        'local s,e=pcall(function()for i = false,10,"bad" do end end) assert(not s and e:find("step") and e:find("string"))',
        1,
    )

    # The unmodified cases are deliberately independent of the file driver.
    for category, file, first, last, passed, branches in [
        *(("language", "strings", n, n, 1, []) for n in range(21, 38)),
        *(
            ("library", "strings", n, n, 1, [])
            for n in [
                *range(40, 51),
                54,
                55,
                119,
                120,
                121,
                122,
                72,
                73,
                74,
                76,
                77,
                78,
                *range(81, 98),
                107,
                108,
                109,
                111,
                126,
                127,
                128,
                132,
                133,
                136,
            ]
        ),
        *(("library", "strings", n, n, 1, []) for n in (401, 402, 403)),
        ("library", "strings", 419, 425, 6, []),
        ("language", "attrib", 421, 424, 1, []),
        ("language", "events", 24, 31, 4, []),
        ("language", "calls", 27, 38, 2, None),
        ("language", "closure", 8, 13, 1, []),
        ("library", "events", 21, 23, 3, []),
        ("library", "events", 33, 38, 5, []),
        ("library", "math", 60, 61, 1, []),
        ("library", "errors", 623, 641, 2, None),
        ("library", "coroutine", 10, 14, 4, []),
        ("library", "coroutine", 18, 19, 2, []),
        ("library", "utf8", 196, 196, 1, []),
        ("library", "pm", 22, 23, 1, []),
        ("library", "pm", 36, 37, 2, []),
        ("library", "strings", 59, 60, 1, []),
        *(("library", "strings", n, n, 1, []) for n in [58, *range(61, 71)]),
        ("library", "utf8", 195, 195, 1, []),
        *(("language", "constructs", n, n, 1, []) for n in (26, 27, 31, 32, 33, 34, 40)),
        *(("language", "literals", n, n, 1, []) for n in (25, 26, 27, 28, 29, 31, 34)),
        *(("language", "math", n, n, 2, []) for n in range(220, 226)),
        *(("language", "math", n, n, 1, []) for n in range(548, 557)),
        *(("language", "nextvar", n, n, 1, []) for n in [*range(325, 331), 446, 447]),
        ("language", "locals", 24, 35, 4, ["if0.false.else"]),
        ("language", "calls", 505, 507, 3, []),
        ("library", "calls", 12, 23, 6, []),
        ("language", "constructs", 101, 102, 0, []),
        ("language", "constructs", 104, 106, 0, []),
        ("language", "constructs", 149, 156, 1, None),
        ("language", "constructs", 158, 158, 0, []),
        ("language", "constructs", 185, 193, 1, None),
        ("language", "constructs", 205, 219, 0, None),
        ("library", "strings", 130, 130, 31, []),
        ("language", "attrib", 416, 416, 1, []),
        ("language", "attrib", 415, 415, 1, []),
        ("language", "constructs", 29, 29, 1, []),
        ("language", "constructs", 30, 30, 1, []),
        ("language", "constructs", 300, 303, 1, ["if0.false.else"]),
        ("language", "constructs", 301, 302, 1, ["if0.false.else"]),
        ("language", "constructs", 20, 21, 0, ["if0.false.skip"]),
        ("language", "attrib", 395, 403, 9, []),
        ("language", "attrib", 404, 405, 2, []),
        ("language", "attrib", 406, 408, 3, []),
        ("language", "attrib", 410, 414, 5, []),
        ("language", "constructs", 44, 49, 4, []),
        ("language", "attrib", 418, 418, 1, []),
        ("library", "strings", 137, 138, 2, []),
        ("language", "constructs", 295, 295, 1, []),
        ("library", "strings", 139, 139, 1, []),
        ("library", "strings", 140, 140, 1, []),
        ("library", "strings", 141, 141, 1, []),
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
            VALID if passed is not None else UNCHECKED,
            RETURNED if passed is not None else INCOMPLETE,
            origin=origin,
            branches=branches,
            fuel=131072
            if (file, first) == ("errors", 623)
            else 8192
            if (file, first)
            in {("strings", 130), ("constructs", 205), ("strings", 62), ("strings", 63)}
            else 0,
        )

    # Exact quoted payloads. Validate rejection only, not the driver's
    # diagnostic text, line number or dynamic load implementation.
    for file, line, payload, cause in [
        ("constructs", 403, b"for x do", "for"),
        ("constructs", 404, b"x:call", "arguments"),
        ("literals", 303, b"a = (3,4)", "paren"),
        ("errors", 686, b"syntax error", "statement"),
        ("errors", 687, b"1.000", "statement"),
        ("errors", 688, b"[[a]]", "statement"),
        ("errors", 689, b"'aa'", "statement"),
        ("errors", 690, b"while << do end", "operand"),
        ("errors", 691, b"for >> do end", "for"),
    ]:
        raw = excerpt(file, line, line)
        start = raw.index(b'"' + payload + b'"') + 1
        check(
            f"{file}-{line}-reject",
            raw[start : start + len(payload)],
            0,
            "syntax.error." + cause,
            REJECTED,
            origin={
                "category": "reject",
                "file": file + ".lua",
                "sha256": FILES[file],
                "lines": [line, line],
                "byte_range_in_line": [start, start + len(payload)],
            },
        )

    # Missing table brace in the literal chunk passed to checksyntax.
    check(
        "errors-66-reject",
        excerpt("errors", 66, 67),
        0,
        "syntax.error.table",
        REJECTED,
        origin={
            "category": "reject",
            "file": "errors.lua",
            "sha256": FILES["errors"],
            "lines": [66, 67],
        },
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
    check(
        "bitwise-variables", "local x,y=0xa9,0x52 assert(x & y==0 and x | y==251 and ~x == -170)", 1
    )
    check("shift-inverted", "assert(3 >> -4 == 12)", 0, status=FAILED)
    check("parallel-rebind", "local a,b=1,2 a,b=b,a assert(a==2 and b==1)", 1)
    check(
        "plain-method-string",
        'local t={c="!"} function t:f(x) return x..self.c end assert(t:f"ok"=="ok!")',
        1,
    )
    check(
        "plain-method-table",
        "local t={c=7} function t:f(x) return x[1]+self.c end assert(t:f{1}==8)",
        1,
    )
    check(
        "plain-method-statement",
        "local t={n=1} function t:f(x) self.n=self.n+x[1] end t:f{2} assert(t.n==3)",
        1,
    )
    check("plain-method-builtin", 'assert(("open"):find"en"==3)', 1)
    check(
        "plain-method-invalid",
        "if false then local t={} t:m{3,4+} end",
        0,
        "syntax.error.operand",
        REJECTED,
    )
    pair_results = "local function f() return 7,8 end "
    for name, expr in [
        ("result-and", "local a,b=1 and f() assert(a==7 and b==nil)"),
        ("result-or", "local a,b=nil or f() assert(a==7 and b==nil)"),
        ("result-separator", "local a={1,f(),} assert(a[2]==7 and a[3]==8)"),
        ("result-before-last", "local a={f(),2} assert(a[1]==7 and a[2]==2 and a[3]==nil)"),
        ("result-semicolon", "local a={1,f();} assert(a[2]==7 and a[3]==8)"),
        ("result-paren", "local a={1,(f());} assert(a[2]==7 and a[3]==nil)"),
    ]:
        check(name, pair_results + expr, 1)
    check("result-and-wrong", pair_results + "local a,b=1 and f() assert(b==8)", 0, VALID, FAILED)
    check(
        "result-spread-wrong", pair_results + "local t={1,f();} assert(t[3]==nil)", 0, VALID, FAILED
    )
    for name, statement, n in [
        ("explicit", "return", 0),
        ("implicit", "", 0),
        ("nil", "return nil", 1),
    ]:
        check(
            "zero-results-" + name,
            f'local function f() {statement} end assert(select("#",f())=={n})',
            1,
        )
    check(
        "spread-nil",
        "local function f() return 2,nil,4 end local function g() return 1,f() end local a,b,c,d=g() assert(a==1 and b==2 and c==nil and d==4)",
        1,
    )
    check(
        "spread-operator",
        "local function f() return 2,nil,4 end local function g() return 1,f()+3 end local a,b,c,d=g() assert(a==1 and b==5 and c==nil and d==nil)",
        1,
    )
    check(
        "spread-loop",
        "local function f() for i=1,2 do return i,i+1 end end local a,b=f() assert(a==1 and b==2)",
        1,
    )
    check("select-invalid", "assert(not pcall(select,0,1)) assert(not pcall(select,-3,1,2))", 2)
    check(
        "loop-addresses",
        "local n=0 " + "for i=1,2 do n=n+i end " * 32 + "assert(n==96)",
        1,
        fuel=8192,
    )
    check(
        "function-addresses",
        "local f; "
        + "".join(f"f=function() return {i} end;" for i in range(64))
        + "assert(f()==63)",
        1,
        fuel=8192,
    )
    check(
        "literal-addresses",
        "local s; " + "".join(f's="{i + 100}";' for i in range(319)) + 'assert(s=="418")',
        1,
        fuel=8192,
    )
    check(
        "condition-addresses",
        "local n=0 " + "if n==0 then n=1 else n=n+1 end " * 32 + "assert(n==32)",
        1,
    )
    check("repeat-addresses", "local n=0 " + "repeat n=n+1 until true; " * 12 + "assert(n==12)", 1)
    check("while-addresses", "local n=0 " + "while n<2 do n=n+1 end; " * 8 + "assert(n==2)", 1)
    for name, src, count in [
        ("decimal-boundary", 'assert(tonumber("1279")==1279 and tonumber("1280")==1280)', 1),
        (
            "signed-decimal-wide",
            'assert(tonumber("-129012")<0 and tonumber("  +54321  ")==54321)',
            1,
        ),
        (
            "decimal-trailing",
            'assert(tonumber("  50003  b")==nil and tonumber("  50003b")==nil)',
            1,
        ),
        (
            "radix-trailing",
            'assert(tonumber("  50003  b",10)==nil and tonumber("  50003b",10)==nil)',
            1,
        ),
        ("radix-sign", 'assert(tonumber("-0x"..string.rep("f",16))==1)', 1),
        ("radix-nil", 'assert(tonumber("  999",nil)==999 and not pcall(tonumber,{} ,2))', 1),
        ("radix-wrong", 'assert(tonumber("ffffFFFF",16)==-1)', 0),
        ("decimal-limit-wrong", 'assert(tonumber("-9223372036854775808")==math.maxinteger)', 0),
    ]:
        check(name, src, count, status=RETURNED if count else FAILED, fuel=8192)
    check("numeral-prefix", 'assert(tonumber("00xF")==nil and tonumber("0xF")==15)', 1)
    check("numeric-bases", 'assert(tonumber("25",6)==17 and tonumber("z",36)==35)', 1)
    check("wrong-radix", 'assert(tonumber("25",6)==25)', 0, status=FAILED)
    check("bad-radix", 'assert(not pcall(tonumber,"11",37))', 1)
    check("numeric-string-tree", 'assert(tonumber(" -".. "4 ")==-4)', 1)
    check("wrong-coercion", 'assert("4" + "2" == 42)', 0, status=FAILED)
    check(
        "fraction-groups",
        "assert(0.12301<0.1231 and 0.1234==0.123400) assert(0.00001 < 0.00010)",
        2,
    )
    check(
        "fraction-order", "assert(0.999<0.99999 and 0.99999>0.999 and 1>0.99999 and 0.99999<1)", 1
    )
    check("fraction-extra", "assert(0.0000001>0 and 0<0.0000001 and 0.999999999>0.999)", 1)
    check("fraction-wrong-order", "assert(0.12301>=0.1231)", 0, status=FAILED)
    check(
        "scientific-integral-order",
        "assert(1e4>1e3 and 1e3<1e4 and 1e3<=1e4 and 1e4>=1e3)",
        1,
        fuel=8192,
    )
    check("scientific-integral-wrong", "assert(1e4<1e3)", 0, status=FAILED)
    for i, malformed in enumerate(
        [
            "3..9",
            "2.0.",
            ".2.3",
            "1.200001.3",
            "1e+abc",
            "23e",
            "0x",
            "0x.Prof",
            "0x2aP-",
            "0xFez",
            "2xyz",
            "9_12",
            "24.5e2.0",
            "24.5e2x",
            "1.and",
        ]
    ):
        check(
            "malformed-numeral-" + str(i),
            f"if false then local x={malformed} end",
            0,
            "syntax.error.number",
            REJECTED,
        )
    check(
        "numeral-boundaries",
        'local foo12e3=0xE+1 local p1="2.4.5" -- 1p-\nassert(foo12e3==15 and #p1==5 and .5==0.5 and 1.e2==100.0)',
        1,
        fuel=8192,
    )
    check("numeral-name", "local k23x0=0x7f local z_02=1e+2 assert(k23x0-z_02==27)", 1, fuel=8192)
    # Shift the physical order of the four-cell filter groups by
    # overwriting table fields, closure captures and cyclic references.
    check(
        "page-field-replacement",
        """
        local t = {}
        for i = 1,16 do t[i] = {x=i} end
        for j = 1,4 do
          for i = 16,1,-1 do t[i].x = t[i].x + j end
        end
        for i = 1,16 do assert(t[i].x == i+10) end
        """,
        16,
        fuel=32768,
    )
    check(
        "page-upvalues",
        """
        local function f(n) return function(m) n=n+m return n end end
        local a,b,c,d = f(10),f(20),f(30),f(40)
        for i=1,6 do
          assert(b(3)==20+3*i and a(-2)==10-i*2 and d(1)==40+i and c(-1)==30-i)
        end
        """,
        6,
        fuel=16384,
    )
    check(
        "page-cycle",
        """
        local a,b,c,d = {},{},{},{}
        a[1]=b b[1]=c c[1]=d d[1]=a
        for i=1,8 do
          c.x,a.x,d.x,b.x=i+1,i+2,i+3,i+4
          assert(c[1].x==i+3 and b[1].x==i+1 and a[1].x==i+4 and d[1].x==i+2)
        end
        """,
        8,
        fuel=16384,
    )
    # The source lexer and the string conversion routine enter the
    # same binary scaling path from different byte streams.
    for index, src in enumerate(
        [
            'assert(math.type(0x10)=="integer" and math.type(0x10.)=="float" and math.type(0x10p0)=="float")',
            "assert(0x.1==1/16 and 0x0.eP+4 == 14)",
            "assert(0xe+1==15 and 0xep+1==28 and 0Xe.0P0+1==15)",
            "assert(0x8p-03==1 and -0x.9p+4^2==-81)",
            "assert(0x2.5==37/16 and 0x2.5p4==37 and 0x2.5p3==18.5)",
            "assert(0x7.P-1==3.5 and 0x.2p1==0.25 and 0xFFp1==510)",
            "assert(0x1p20==1048576 and 0x1p-1+0x1P-1==1)",
            "assert(0x1P-9==0x.008 and 0x1P-5==0x.08)",
            "assert(0x1.000000000000000000p0==1.0 and 0x.000000000000000000p-77==0.0)",
            "assert(0x1p1280==math.huge and 0x1p-1280==0.0)",
            "assert(tonumber('0x1p40000')==math.huge and tonumber('-0x1p40000')==-math.huge)",
            "assert(tonumber('0x1p-40000')==0 and tonumber('0x1p40000z')==nil)",
            "assert(tonumber('0x0.00000000000000000000p40000')==0)",
            "assert(0x.ffffffffff==1-'0x.0000000001' and 0x1.00000001==1+'0x.00000001')",
            "assert(0x.ffffffff~=1-'0x.00000002')",
            "assert(0x.00000001==0x.00000002p-1 and -0x.00000001 ~= 0x.00000001)",
            "assert(math.type(0x.00000001)=='float' and math.tointeger(0x.00000001)==nil)",
            "assert(tonumber('0x1.A'..'P-1')==26/32 and tonumber('-0x1.8P+1')==-3)",
            "assert(tonumber('0x1p0',16)==nil and tonumber('1.0',16)==nil and tonumber('1p2',16)==nil)",
            "assert(tonumber('0x10000000000000001')==1 and 0x10000000000000000==0)",
            "assert(tonumber('0x10000000000000000')==0)",
            # Ties round to even. A nonzero trailing bit must change the decision.
            "assert(tonumber('0x1000000000000080.0')==0x1000000000000000)",
            "assert(tonumber('0x1000000000000081.0')==0x1000000000000100)",
            "assert(tonumber('0xFFFFFFFFFFFFFF.0')==0x100000000000000)",
            "assert(tonumber('0x1FFFFFFFFFFFFFF.0')==0x200000000000000)",
            "assert(tonumber('0x3'..string.rep('0',200)..'1')==1)",
            "assert(tonumber('0x1'..string.rep('0',30)..'p-120')==1)",
            "assert(tonumber('0x123456789abcde.0X')==nil)",
            "assert(-37/16==-(37/16) and 170/16==10+10/16 and 10/16+10==170/16)",
            "assert(4.25%4==0.25 and -4.25%4==3.75 and 4.25%-4==-3.75 and -4.25%-4==-0.25)",
            "assert(5.25%-4==-2.75 and -5.25%4==2.75)",
        ]
    ):
        check(f"hex-scale-{index}", src, 1, fuel=16384)
    for index, bad in enumerate(["0x1.P+", "0x.p+1", "0x1.2.3", "0x1..1", "0x."]):
        check(
            f"hex-malformed-{index}",
            f"if false then v={bad} end",
            0,
            "syntax.error.number",
            REJECTED,
        )
    for index, bad in enumerate(["0x1.p", "0x.1e+1", "0x.", "0x1.1.1", "0x1.p+-2", "0x1p1 w"]):
        check(f"hex-string-invalid-{index}", f"assert(not tonumber('{bad}'))", 1, fuel=8192)
    check(
        "hex-tie-wrong",
        "assert(tonumber('0x1000000000000080.0')==0x1000000000000100)",
        0,
        status=FAILED,
        fuel=16384,
    )
    check("hex-shift-wrong", "assert(0x4p-2==4)", 0, status=FAILED)
    check("hex-conversion-wrong", "assert(tonumber('-0x1.8P+1')~=-3)", 0, status=FAILED, fuel=8192)
    check("dyadic-wrong", "assert(0x.ffffffff==1-'0x.00000002')", 0, status=FAILED, fuel=8192)
    # Decimal products from converted data, quoting through load(), and
    # the exact high bit at the binary64 precision boundary.
    check("fixed-product-1", 'assert(math.floor(tonumber("7.5")*2)==15)', 1, fuel=8192)
    check("fixed-product-2", 'assert(math.type(2*7.5)=="float")', 1, fuel=8192)
    check("fixed-product-3", "assert(7.5*2==15)", 1, fuel=8192)
    check("fixed-product-4", "assert(7.5*0==0.0)", 1, fuel=8192)
    check("fixed-product-5", "assert(0*1.25==0.0)", 1, fuel=8192)
    check("fixed-product-6", "assert(2.5*3==7.5)", 1, fuel=8192)
    check("fixed-product-7", "assert(3*2.5==7.5)", 1, fuel=8192)
    check("fixed-product-8", "assert(0.125*8==1.0)", 1, fuel=8192)
    check("fixed-product-9", "assert(0.375*8==3.0)", 1, fuel=8192)
    check("fixed-product-10", "assert(16*0.25==4)", 1, fuel=8192)
    check("fixed-product-11", "assert(0.5*100==50)", 1, fuel=8192)
    check("fixed-product-12", "assert(3.125*100==312.5)", 1, fuel=8192)
    check("fixed-product-13", "assert(0.75*800==600)", 1, fuel=8192)
    check("fixed-product-14", "assert(0.1*320==32)", 1, fuel=8192)
    check("fixed-product-15", "assert(0.001*1000==1.0)", 1, fuel=8192)
    check("fixed-product-16", "assert(-2.5*3==-7.5)", 1, fuel=8192)
    check("fixed-product-17", "assert(2.5*-3==-7.5)", 1, fuel=8192)
    check("fixed-product-18", "assert(-2.5*-3==7.5)", 1, fuel=8192)
    check("fixed-product-19", "assert(3*-2.5==-7.5)", 1, fuel=8192)
    check("fixed-product-20", "assert(2.5*3.0==7.5)", 1, fuel=8192)
    check("fixed-product-21", "assert(3.0*2.5==7.5)", 1, fuel=8192)
    check("fixed-product-22", 'assert(tonumber("007.5")*2==14)', 0, status=FAILED, fuel=8192)
    check("fixed-product-23", "assert(3*2.5==7)", 0, status=FAILED, fuel=8192)
    check("fixed-product-24", "assert(3*2.5==-7.5)", 0, status=FAILED, fuel=8192)
    check("fixed-product-25", "assert(2.5*800==2000.0)", 1, fuel=8192)
    check("fixed-product-26", "assert(math.floor(3.125*400)==1250)", 1, fuel=8192)
    check("fixed-product-27", "assert(0.875*1024==896)", 1, fuel=8192)
    check("fixed-product-28", "assert(1.25*2.5==3.125)", 1, fuel=8192)
    check("fixed-product-29", "assert(math.floor(1024*0.625)==640)", 1, fuel=8192)
    check("fixed-product-30", "assert(math.floor(0.7*100)==70)", 1, fuel=8192)
    check("quoted-float-1", 'assert(string.format("%q",0.1)=="0x1.999999999999ap-4")', 1, fuel=8192)
    check("quoted-float-2", 'assert(string.format("%q",-0.0)=="-0x0p+0")', 1, fuel=8192)
    check("quoted-float-3", 'assert(string.format("%q",-1.5)=="-0x1.8p+0")', 1, fuel=8192)
    check("quoted-float-4", 'assert(string.format("%q",1/0)=="1e9999")', 1, fuel=8192)
    check("quoted-float-5", 'assert(string.format("%q",-1/0)=="-1e9999")', 1, fuel=8192)
    check("quoted-float-6", 'assert(string.format("%q",0/0)=="(0/0)")', 1, fuel=8192)
    check(
        "quoted-float-7",
        'assert(string.format("a%qz",1/3)=="a0x1.5555555555555p-2z")',
        1,
        fuel=8192,
    )
    check(
        "quoted-float-8",
        'assert(math.type(math.pi)=="float" and math.pi>3 and 4>math.pi)',
        1,
        fuel=8192,
    )
    check("quoted-float-9", "assert(math.pi==0x1.921fb54442d18p1)", 1, fuel=8192)
    check("quoted-float-10", "assert(math.pi~=0x1.921fb54442d19p1)", 1, fuel=8192)
    check(
        "quoted-float-11",
        'assert(string.format("%a",math.pi)=="0x1.921fb54442d18p+1")',
        1,
        fuel=8192,
    )
    check(
        "quoted-float-12",
        'local n=math.pi local t=require"math" t.pi=4 assert(math.pi==4 and n~=4)',
        1,
        fuel=8192,
    )
    check("quoted-float-13", 'assert(tonumber("1e9999")==math.huge)', 1, fuel=8192)
    check("quoted-float-14", 'assert(load("return 1e9999")()==math.huge)', 1, fuel=8192)
    check("quoted-float-15", 'assert(load("return -1e9999")()==-math.huge)', 1, fuel=8192)
    check(
        "quoted-float-16",
        'local n=0.1 assert(load("return "..string.format("%q",n))()==n)',
        1,
        fuel=8192,
    )
    check(
        "quoted-float-17",
        'local n=math.pi assert(load("return "..string.format("%q",n))()==n)',
        1,
        fuel=8192,
    )
    check(
        "quoted-float-18", 'assert(string.format("%q",math.pi)=="3")', 0, status=FAILED, fuel=8192
    )
    check(
        "quoted-float-19", 'assert(string.format("%q",0.5)=="0x1p+0")', 0, status=FAILED, fuel=8192
    )
    check("quoted-float-20", 'assert(string.format("%q",0/0)=="nan")', 0, status=FAILED, fuel=8192)
    check("quoted-float-21", "assert(math.pi==nil)", 0, status=FAILED, fuel=8192)
    check(
        "precision-bound-2",
        'assert(math.type(0x11111111111111.0)=="float" and 0x11111111111111.0==0x11111111111111)',
        1,
        fuel=8192,
    )
    check("precision-bound-3", "assert(0x1FFFFFFFFFFFFFp0==0x1FFFFFFFFFFFFF)", 1, fuel=8192)
    check("precision-bound-4", "assert(0x1FFFFFFFFFFFFFp-52<2)", 1, fuel=8192)
    check("precision-bound-9", "assert(0x1.fffffffffffffp0==1.999)", 0, status=FAILED, fuel=8192)
    check("precision-bound-10", 'assert(tonumber("1e9999b")==nil)', 1, fuel=8192)
    check("precision-bound-11", 'assert(tonumber("001e-9999")==0.0)', 1, fuel=8192)
    check("precision-bound-12", 'assert(tonumber("0.0e9999")==0.0)', 1, fuel=8192)
    check("precision-bound-13", 'assert(tonumber("1e99999")==math.huge)', 1, fuel=8192)
    check("precision-bound-14", 'assert(tonumber("-1e99999")==-math.huge)', 1, fuel=8192)
    check("precision-bound-15", "assert(1e9999==math.huge)", 1, fuel=8192)
    check("precision-bound-16", "assert(0e9999==0.0)", 1, fuel=8192)
    check("precision-bound-17", "assert(1e-9999==0.0)", 1, fuel=8192)
    check("precision-bound-18", 'assert(tonumber("1e9999.1")==nil)', 1, fuel=8192)
    check("precision-bound-19", "assert(0x1.0000000000001p0~=1.0)", 1, fuel=8192)
    check("precision-bound-20", 'assert(tonumber("0x1.921fb54442d18p1")==math.pi)', 1, fuel=8192)
    check(
        "precision-bound-21",
        'assert(tonumber("0x11111111111111.0")==0x11111111111111)',
        1,
        fuel=8192,
    )
    check(
        "precision-bound-22",
        'assert(tonumber("0x1.fffffffffffffp0")==0x1.fffffffffffffp0)',
        1,
        fuel=8192,
    )
    check("precision-bound-23", 'assert(tonumber("1e1279")==math.huge)', 1, fuel=8192)
    check("precision-bound-24", 'assert(tonumber("1e1280")==math.huge)', 1, fuel=8192)
    # A significand outside the supported bound must never wrap like
    # a hexadecimal integer. Keep these separate from official passes.
    check("hex-precision-1", "assert(math.type(0x2FFFFFFFFFFFFFp0)=='float')", 1, fuel=8192)
    for index, expr in [(0, "0x10000000000000000p0"), (2, "0x.0000000000000000001p1")]:
        check(
            f"hex-precision-{index}",
            f"assert({expr}~=0)",
            0,
            status=INCOMPLETE,
            fuel=8192,
            required_glyph="binaryPrecision",
        )
    # The scanner discards exactly one initial newline and normalizes
    # interior line endings for each delimiter depth. A repeated LF or
    # CR is two breaks. Opposite pairs consume just one logical line.
    for depth in range(5):
        edge = "=" * depth
        for line, nl in enumerate(("\n", "\r", "\r\n", "\n\r")):
            literal = "[" + edge + "[" + nl + nl + "a" + nl + "b]" + edge + "]"
            check(f"bracket-newline-{depth}-{line}", "assert(" + literal + '=="\\na\\nb")', 1)
    check("bracket-newline-wrong", 'assert([=[\r\n\na]=]=="a")', 0, status=FAILED)
    check("bracket-content-start", 'assert([==[ x\n]==]==" x\\n")', 1)
    # Cross the single-glyph counter boundary in both directions. Use
    # raw literals so that the repetition fast path cannot answer these.
    for n in (1279, 1280, 1281, 2560):
        payload = "ac" * (n // 2) + "d" * (n % 2)
        check(f"literal-size-{n}", f'assert(#"{payload}"=={n})', 1, fuel=32768)
    check(
        "literal-size-wrong",
        'assert(string.len("' + "q" * 1280 + '")==1279)',
        0,
        status=FAILED,
        fuel=32768,
    )
    # A plain chunk can return arbitrary references. No event port means
    # no extra call, even if a table has a __call hook or a closure throws.
    for name, body in [
        ("decimal", "return 1e4+1"),
        ("word", "return 0x10000"),
        ("string", 'return "a" .. "bc"'),
        ("table", "return {k=1}"),
        ("thread", 'return coroutine.create(function() error("unexpected") end)'),
        ("hook", 'return setmetatable({}, {__call=function() error("unexpected") end})'),
        ("closure", 'return function() error("unexpected") end'),
    ]:
        check("chunk-return-" + name, body, 0)
    check("chunk-return-padded", 'return function() error("unexpected") end', 0, fuel=8192)
    for name, body, tail in [
        ("nils", "return nil,2,nil", ["nil", "num2", "nil"]),
        ("tail", "local function f()return 11,22,33 end return f()", ["num33", "num22", "num11"]),
        (
            "mixed",
            "local function f()return 11,22,33 end return 1,f()",
            ["num33", "num22", "num11", "num1"],
        ),
    ]:
        tag = "chunk-return-" + name
        check(tag, body, 0, tail=tail)
    check("scientific-integral", "assert(1e4==10000 and 1e6+1==1000001)", 1, fuel=8192)
    check("ratio-compare", "assert(1/3==2/6 and 2/3~=1/3)", 1)
    check("wrong-ratio", "assert(1/3==1/2)", 0, status=FAILED)
    check("scientific-order", "assert(4e-30 > 3e-31 and 9e12 < 3e14)", 1, fuel=8192)
    check("sign-extension", "assert(0xfffffffffffffffe==-2 and 0xFFFFFFFFFFFFFFFF & 238==238)", 1)
    check("utf8-bytes", r'assert(utf8.char(0x10ffff)=="\xF4\x8F\xBF\xBF")', 1)
    check("utf8-strict", r'assert(not pcall(utf8.codepoint,"\u{D800}"))', 1)
    check("utf8-lax", r'assert(utf8.codepoint("\u{D800}",1,1,true)==0xD800)', 1)
    check(
        "wrong-codepoint", r'assert(utf8.codepoint("\xF4\x8F\xBF\xBF")==0x10fffe)', 0, status=FAILED
    )
    check("utf8-literal", 'assert(#"汉字"==6 and utf8.codepoint("汉字")==0x6C49)', 1, fuel=8192)
    check("escaped-newline", b'assert("a\\\nb"=="a\\nb")', 1)
    check("literal-tab", b'assert("a\tb"=="a\\tb")', 1)
    check("extended-mask", "assert(0x1234567890abcdef & 0xFFFFFFFF == 0x90abcdef)", 1, fuel=8192)
    check(
        "extended-inverted",
        "assert(0x1234567890abcdef & 0xFFFFFFFF == 0x90abcdee)",
        0,
        status=FAILED,
        fuel=8192,
    )
    # Exercise multiple transfers and error handlers without relying on
    # a return status alone. Changing the expected values must fail.
    for name, program, count, status in [
        (
            "wrapped-type",
            'local f=coroutine.wrap(function(a) return a*2 end) assert(type(f)=="function" and f(8)==16)',
            1,
            RETURNED,
        ),
        (
            "wrapped-dead",
            "local f=coroutine.wrap(function() return 7 end) assert(f()==7 and not pcall(f))",
            1,
            RETURNED,
        ),
        (
            "wrapped-arguments",
            "local f=coroutine.wrap(function(a,b) return a-b end) assert(f(17,5)==12)",
            1,
            RETURNED,
        ),
        (
            "wrapped-yield",
            "local f=coroutine.wrap(function() coroutine.yield(2) return 7 end) assert(f()==2) assert(f()==7)",
            2,
            RETURNED,
        ),
        (
            "wrapped-nil-slots",
            "local f=coroutine.wrap(function(a,b) local x=coroutine.yield(a+b,nil,b) return x*2 end) local a,b,c=f(5,3) assert(a==8 and b==nil and c==3) assert(f(9)==18)",
            2,
            RETURNED,
        ),
        (
            "wrapped-error",
            'local f=coroutine.wrap(function() error("boom",0) end) local ok,err=pcall(f) assert(not ok and err=="boom")',
            1,
            RETURNED,
        ),
        (
            "wrapped-collection",
            "local f=coroutine.wrap(function(t) coroutine.yield(t) return 7 end) local x={3} assert(f(x)==x) collectgarbage() assert(f()==7)",
            2,
            RETURNED,
        ),
        (
            "wrapped-wrong",
            "local f=coroutine.wrap(function() coroutine.yield(2) return 7 end) assert(f()==7)",
            0,
            FAILED,
        ),
        (
            "wrapped-collect-inside",
            "local f=coroutine.wrap(function() collectgarbage() return 8 end) assert(f()==8)",
            1,
            RETURNED,
        ),
        (
            "wrapped-suspended",
            "local t={1} local f=coroutine.wrap(function() coroutine.yield() return t end) f() collectgarbage() assert(f()==t)",
            1,
            RETURNED,
        ),
        (
            "invalid-option",
            'local ok,e=pcall(collectgarbage,"bad") assert(not ok and string.find(e,"invalid option"))',
            1,
            RETURNED,
        ),
        ("step-zero", 'assert(collectgarbage("step",0))', 1, RETURNED),
        (
            "wrapped-alias",
            "local w=coroutine.wrap local f=w(function(x) return x*2 end) local g=w(function(x) return x*3 end) assert(g(f(7))==42)",
            1,
            RETURNED,
        ),
        (
            "wrapped-iterator",
            "local f=coroutine.wrap(function() for i=1,3 do coroutine.yield(i) end end) local n=0 for j in f do n=n+j end assert(n==6)",
            1,
            RETURNED,
        ),
        (
            "wrapped-protected",
            "local f=coroutine.wrap(function() coroutine.yield(3) return 9 end) local a,b=pcall(f) assert(a and b==3)",
            1,
            RETURNED,
        ),
        (
            "coroutine-errors",
            'local t=coroutine.create(function() error("abc",0) end) local ok,err=coroutine.resume(t) assert(not ok and err=="abc" and coroutine.status(t)=="dead")',
            1,
            RETURNED,
        ),
        (
            "protected-arguments",
            "local a,b,c=xpcall(function(x,y) return x-y, nil end,error,13,6) assert(a and b==7 and c==nil)",
            1,
            RETURNED,
        ),
        (
            "protected-table",
            "local a,b=xpcall(function(x) error(x) end,function(t) return t.x end,{x=8}) assert(not a and b==8)",
            1,
            RETURNED,
        ),
        (
            "handler-reentry",
            "local n=0 local a,b=xpcall(error,function(e) n=n+1 if n<3 then error(e+1) end return e end,6) assert(not a and b==8 and n==3)",
            1,
            RETURNED,
        ),
        (
            "handler-boundary",
            'local a,b=xpcall(error,error) assert(not a and b=="error in error handling")',
            1,
            RETURNED,
        ),
        (
            "wrong-success",
            "local a,b=xpcall(function() return 7 end,function() error(2) end) assert(not a)",
            0,
            FAILED,
        ),
        (
            "wrong-handler-result",
            "local a,b=xpcall(error,function(e) return e+1 end,6) assert(not a and b==8)",
            0,
            FAILED,
        ),
        (
            "nested-park",
            "local c=coroutine.wrap(function() local function f() local a=coroutine.yield(7) return a*2 end return f() end) assert(c()==7) collectgarbage() assert(c(6)==12)",
            2,
            RETURNED,
        ),
        (
            "nested-return",
            "local f=coroutine.wrap(function() local function g() coroutine.yield(3) end g() return 9 end) assert(f()==3) assert(f()==9)",
            2,
            RETURNED,
        ),
    ]:
        check(name, program, count, status=status, fuel=8192)

    # Adversarial controls are independent of the official ledger.
    for name, source, passed in [
        ("ratio-1", "assert(math.floor(-14/16)==-1)", 1),
        ("ratio-2", "assert(math.ceil(-14/16)==0)", 1),
        ("ratio-3", "assert(math.floor(55/7)==7)", 1),
        ("ratio-4", "assert(math.ceil(55/7)==8)", 1),
        ("ratio-5", "assert(math.abs(-14/16)==14/16)", 1),
        ("ratio-6", "assert(math.tointeger(-14/16)==nil)", 1),
        ("ratio-7", "assert(math.tointeger(1/7)==nil)", 1),
        ("integral-power-float", "assert(10.0^18==1000000000000000000)", 1),
        ("integral-power", "assert(10^18==1000000000000000000)", 1),
        ("decimal-positive", "assert(tonumber('+1.23E18')==1230000000000000000)", 1),
        ("decimal-negative", "assert(tonumber('-1.23E18')==-1230000000000000000)", 1),
        (
            "backward-after-loop",
            "local n=0 ::again:: for i=1,2 do n=n+1 end if n<4 then goto again end assert(n==4)",
            1,
        ),
        (
            "backward-after-local",
            "local n=0 ::again:: for i=1,2 do local a=i n=n+1 end if n<4 then goto again end assert(n==4)",
            1,
        ),
        (
            "backward-unwind-for",
            "local n=0 ::again:: for i=1,3 do n=n+1 if n<3 then goto again end end assert(n==5)",
            1,
        ),
        (
            "backward-sibling",
            "local n=0 ::again:: if false then goto again end local a=7 for i=1,3 do n=n+1 if n<3 then goto again end end assert(n==5 and a==7)",
            1,
        ),
        (
            "backward-unwind-while",
            "local n=0 ::again:: while n<4 do n=n+1 if n<3 then goto again end end assert(n==4)",
            1,
        ),
        ("float-add-1", "local p=2.0 for i=1,62 do p=p+p end assert(p==2^63)", 1),
        ("float-add-2", "local p=2.0 for i=1,63 do p=p+p end assert(p==2^64)", 1),
        ("float-add-4", "assert(2^62+2^62 == 2^63)", 1),
        ("float-add-5", "assert(2^63+2^63 == 2^64)", 1),
        ("float-add-6", "assert(2^100+2^100 == 2^101)", 1),
        ("float-add-7", "assert(2^1023+2^1023 == math.huge)", 1),
        ("float-add-8", "assert(-2^1023-0 < 0)", 1),
        ("float-add-9", "assert(-2^100 + -2^100 == -2^101)", 1),
        ("float-add-10", "assert(-2^100 + 2^100 == 0)", 1),
        ("float-add-11", "assert(2^54 + 2^54 == 2^55)", 1),
        ("float-add-12", "assert(-2^54 + -2^54 == -2^55)", 1),
        ("float-add-13", "assert(2^100 < math.huge)", 1),
        ("float-add-14", "assert(math.mininteger+math.mininteger==0)", 1),
        ("float-add-15", "assert(math.maxinteger+1==math.mininteger)", 1),
        ("float-add-16", "assert(4096.0+8192.0==12288)", 1),
        ("float-add-17", "assert(-4096.0+8192.0==4096)", 1),
        ("float-add-18", "assert(-4096.0-0==-4096)", 1),
        ("float-add-19", "assert(-4096.0 + -8192.0 == -12288)", 1),
        ("request-collection", "assert(collectgarbage()==0)", 1),
        ("collector-state", 'assert(collectgarbage("isrunning"))', 1),
        (
            "collector-name-expression",
            'local f=collectgarbage assert(f()==0 and f("col".."lect")==0)',
            1,
        ),
        (
            "collector-stop-restart",
            'assert(collectgarbage"stop"==0 and not collectgarbage"isrunning") assert(collectgarbage"restart"==0 and collectgarbage"isrunning")',
            2,
        ),
        (
            "collect-cycle",
            "local t={17,23} t[t]=t collectgarbage() assert(t[t]==t and t[1]==17 and t[2]==23)",
            1,
        ),
        (
            "collect-closure",
            "local function outer(x) return function(y) return x+y end end local f=outer(7) collectgarbage() assert(f(5)==12)",
            1,
        ),
        (
            "collect-reuse",
            "local t={17} do local a={1,2,3} end collectgarbage() local b={4,5} assert(b[2]==5 and t[1]==17) collectgarbage() assert(t[1]==17 and b[1]==4)",
            2,
        ),
        (
            "collect-table-key",
            "local k={a=3} local t={[k]=k} k=nil collectgarbage() local a,b=next(t) assert(a==b and a.a==3)",
            1,
        ),
        ("collect-step", 'assert(collectgarbage("step",0)==true)', 1),
        (
            "collector-shadow",
            "local f=collectgarbage local collectgarbage=function() return 7 end assert(collectgarbage()==7 and f()==0)",
            1,
        ),
        (
            "collect-nested-frame",
            "local t={99} local function f(n) local x={y=n} collectgarbage() return x.y+t[1] end assert(f(4)==103)",
            1,
        ),
        (
            "collect-stopped",
            'local a={5} collectgarbage("stop") collectgarbage("collect") assert(a[1]==5 and not collectgarbage("isrunning"))',
            1,
        ),
        (
            "collect-on-index",
            'local t={x=10} local k="x" local function f() collectgarbage() return "x" end assert(t[f()]==10)',
            1,
        ),
        (
            "collect-arg",
            "local t={12} local function f(a,b) return a[1] end local function g() collectgarbage() end assert(f(t,g())==12)",
            1,
        ),
        (
            "collect-registry",
            'local t=math local f=require"math" collectgarbage() assert(f==math and f==t and t.abs(-7)==7)',
            1,
        ),
        (
            "collect-repeated",
            "local t={i=0} for i=1,5 do local temp={1,2,3} t.i=i collectgarbage() assert(t.i==i) end",
            5,
        ),
    ]:
        check(name, source, passed, fuel=32768)
    check(
        "no-jump-into-for",
        "goto x for i=1,3 do ::x:: end",
        0,
        syntax="syntax.error.label",
        status=REJECTED,
        fuel=32768,
    )
    check(
        "no-hidden-jump-over-local",
        "if false then goto x local a=1 ::x:: a=0 end",
        0,
        syntax="syntax.error.label",
        status=REJECTED,
        fuel=32768,
    )
    check(
        "float-add-3",
        "local p=2.0 for i=1,64 do p=p+p end assert(p==0)",
        0,
        syntax=VALID,
        status=FAILED,
        fuel=32768,
    )
    check(
        "collect-wrong-value",
        "local a={5} collectgarbage() assert(a[1]==6)",
        0,
        syntax=VALID,
        status=FAILED,
        fuel=32768,
    )
    check(
        "collect-wrong-identity",
        'local t={x=10} local k="x" local function f() collectgarbage() return {x=10} end assert(t==f())',
        0,
        syntax=VALID,
        status=FAILED,
        fuel=32768,
    )

    # More allocations than distinct addresses. Keep a cycle alive and
    # then retain the entire chain in a separate run. A memory failure
    # or a lost record cannot count as a successful collection.
    for name, program, status, count in [
        (
            "collect-auto-cycle",
            "local t={17,23} t[t]=t for i=1,155 do local a={t,t,t,t,t,t} end assert(t[t]==t and t[1]==17 and t[2]==23)",
            RETURNED,
            1,
        ),
        (
            "collect-all-live",
            "local t={} for i=1,130 do t={t,t,t,t,t,t,t,t} end assert(false)",
            INCOMPLETE,
            0,
        ),
    ]:
        check(name, program, count, status=status, fuel=262144, inspect_heap=True)

    check("extended-wrap", "assert(0x1234567890abcdef01==0x34567890abcdef01)", 1, fuel=8192)
    check("shift-to-top", "assert((1<<63)>>63 == 1)", 1, fuel=8192)
    co = (
        "local t=coroutine.create(function(a,b) local c=coroutine.yield(b,a) return c end) "
        "local ok,n,v=coroutine.resume(t,7,9) assert(n==9 and v==7) "
        "local x,y=coroutine.resume(t,4) assert(y==4)"
    )
    check("thread-expression", co, 2, fuel=8192)
    check("thread-inverted", co.replace("y==4", "y==9"), 1, status=FAILED, fuel=8192)
    series = 'local a={} for i=1,7 do a[i]="kit" end '
    check(
        "series-range",
        series + 'assert(#a==7 and a[1]=="kit" and a[6]=="kit" and not a[8])',
        1,
        fuel=8192,
    )
    check(
        "series-write",
        series + 'local b=a b[4]="cat" assert(table.concat(a,";")=="kit;kit;kit;cat;kit;kit;kit")',
        1,
        fuel=8192,
    )
    check(
        "series-unequal",
        series + 'assert(table.concat(a,",")..","==string.rep("kid,",7))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "series-suffix",
        series + 'assert(table.concat(a,",").."!"==string.rep("kit,",7))',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "series-alias",
        series
        + 'local s=table.concat(a,"!") table.remove(a) assert(#a==6 and s==string.rep("kit",7,"!"))',
        1,
        fuel=8192,
    )
    check("series-periods", 'assert(string.rep("ab",4)==string.rep("abab",2))', 1, fuel=8192)
    check("series-separator", 'assert(string.rep("ab",3,"X").."Y"=="abXabXabY")', 1, fuel=8192)
    check("len-utf8", 'assert(utf8.len("汉字4")==3)', 1, fuel=8192)
    check("len-utf8-invalid", r'local a,b=utf8.len("AB\xff") assert(a==nil and b==3)', 1)
    check("len-utf8-negative", 'assert(utf8.len("汉字4")==7)', 0, status=FAILED, fuel=8192)
    check(
        "pack-table",
        "local a=table.pack(3,nil,5,nil) assert(a.n==4 and a[1]==3 and a[3]==5)",
        1,
        fuel=8192,
    )
    check("pack-table-negative", "assert(table.pack(nil,5,nil).n==2)", 0, status=FAILED, fuel=8192)
    check("binary-order", r'assert(string.pack("H",0x4567)=="\x67\x45")', 1, fuel=8192)
    check(
        "wrong-binary", r'assert(string.pack("H",0x4567)=="\x45\x67")', 0, status=FAILED, fuel=8192
    )
    check(
        "binary-index",
        r'local x,n=string.unpack("h","\xff\x7f!") assert(x==0x7fff and n==3)',
        1,
        fuel=8192,
    )
    check("binary-overflow", 'assert(not pcall(string.pack,"B",256))', 1, fuel=8192)
    check("binary-negative", r'assert(string.pack("h",-0x8000)=="\0\x80")', 1, fuel=8192)
    check(
        "binary-sizes",
        'assert(string.packsize("!8 bhd")==16 and string.packsize("c5I")==9)',
        1,
        fuel=8192,
    )
    check("wrong-alignment", 'assert(string.packsize("!8 bhd")==14)', 0, status=FAILED, fuel=8192)
    check("dot-colon", "local t={x=3} function t:get() return self.x end assert(t:get()==3)", 1)
    check("named-varargs", "local function v(...t) return t end assert(v(nil,nil).n==2)", 1)
    check(
        "missing-vararg",
        "local function v(...) return select('#',...) end assert(v(1,nil)==1)",
        0,
        status=FAILED,
    )
    check("wrong-escape", r'assert("\u{00ff}"=="\xC3\xBE")', 0, status=FAILED)
    check(
        "bad-dead-escape",
        r'if false then local s="\u{80000000}" end',
        0,
        "syntax.error.escape",
        REJECTED,
    )
    check(
        "dead-const", "local a<const> = 7 if false then a=9 end", 0, "syntax.error.const", REJECTED
    )
    check("shadow-const", "local a<const> = 7 do local a=9 a=a+1 assert(a==10) end assert(a==7)", 2)
    check(
        "param-const",
        "local a<const> = 1 local f=function(a) a=a+1 return a end assert(f(1)==2)",
        1,
    )
    check("missing-end", "if false then assert(true)", 0, "syntax.error.block", REJECTED)
    check("missing-then", "if true end", 0, "syntax.error.then", REJECTED)
    check("extra-else", "if true then else else end", 0, "syntax.error.block", REJECTED)
    check("missing-binding", "assert(unassigned == 2)", 0, status=FAILED)
    check("unsupported-dead", "if false then x = other.field end assert(true)", 1)
    check("zero-divisor", "if true then x = 3 // 0 end", 0, status="runtime-error")
    # Explicit, independently computed products (modulo 2^64), floor
    # quotients and remainders. These controls have no official origin.
    for i, (x, y, product, quotient, remainder) in enumerate(
        [
            (33947133190812553, -123456, -3566370472886326336, -274973538677, -95159),
            (9223372036854775807, -24859716918083, -9223347177137857725, -371017, -5554941624604),
            (-6643318899553391267, 4624189246412, -6339390939714656996, -1436646, 4084547422885),
            (-90154592602282, -7569188553717, 8838663990052833458, 11, -6893518511395),
        ]
    ):
        check(
            "mixed-digits-" + str(i),
            f"local x,y={x},{y} assert(x*y=={product}) assert(x//y=={quotient}) assert(x%y=={remainder})",
            3,
            fuel=32768,
        )
    check("float-floor-wrong", "assert(3.5 // -1.5 == -2.0)", 0, status=FAILED, fuel=8192)
    check("floor-type-wrong", 'assert(math.type(3.5 // 1)=="integer")', 0, status=FAILED, fuel=8192)
    check("wrong-integer-conversion", 'assert(math.tointeger("34.3")==34)', 0, status=FAILED)
    check("wrong-wide-print", 'assert(tostring(1279+1279)=="2557")', 0, status=FAILED, fuel=8192)
    check("unavailable-value", "assert(1279 + 1 == 0)", 0, status=FAILED)
    check(
        "jump-shadow",
        "local x=4 local i=0 ::L:: assert(x==4) local x=9 if i==0 then i=1 goto L end assert(x==9)",
        3,
    )
    check(
        "jump-captured",
        "local i=0 local f ::L:: local x=i if i==0 then f=function()return x end i=1 goto L end assert(f()==0 and x==1)",
        1,
    )
    check(
        "jump-captured-wrong",
        "local i=0 local f ::L:: local x=i if i==0 then f=function()return x end i=1 goto L end assert(f()==x)",
        0,
        status=FAILED,
    )
    check("immediate-carry", "assert(1279+1==1280 and ~1279==-1280 and 3*512==1536)", 1, fuel=8192)
    check("wide-maximum", "assert(9223372036854775807==math.maxinteger)", 1, fuel=8192)
    check(
        "wide-print-min", 'assert(tostring(math.mininteger)=="-9223372036854775808")', 1, fuel=8192
    )
    check(
        "wide-print-max", 'assert(tostring(math.maxinteger)=="9223372036854775807")', 1, fuel=8192
    )
    check("wide-abs", "assert(math.abs(math.mininteger)==math.mininteger)", 1, fuel=8192)
    check("wide-product", "assert(0x1234*0x5678==0x6260060)", 1, fuel=8192)
    check("wide-product-wrong", "assert(0x1234*0x5678==0x6260061)", 0, status=FAILED, fuel=8192)
    check("wide-zero", "assert(not pcall(function()return 0x1000//0 end))", 1, fuel=8192)
    check("wide-floor-wrong", "assert(-10001//10==-1000)", 0, status=FAILED, fuel=8192)
    check("wide-rem-wrong", "assert(-10000%9==-1)", 0, status=FAILED, fuel=8192)
    for i, expr in enumerate(
        [
            "-10001//10==-1001",
            "-10001//-10==1000",
            "10001//-10==-1001",
            "10001//10==1000",
            "10//-10001==-1",
            "0//-10001==0",
            "math.fmod(-10000,9)==-1 and -10000%9==8",
            "math.fmod(10000,-9)==1 and 10000%-9==-8",
        ]
    ):
        check("signed-wide-" + str(i), f"assert({expr})", 1, fuel=8192)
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
    )
    check("fields", "local a={x=5} assert(a.x==5) a.x=7 assert(a.x==7)", 2)
    check("short-circuit", "assert(true or assert(false)) assert(not (false and assert(false)))", 2)
    check("short-circuit-selected", "assert(false or assert(false))", 0, status=FAILED)

    check("while", "local n=0 while n<4 do n=n+1 end assert(n==4)", 1)
    check("for-sum", "local s=0 for i=1,5 do s=s+i end assert(s==15)", 1)
    check(
        "pair-shadow",
        "local t={1,2,3} t[1]=5 t[2]=nil local s=0 for k,v in pairs(t) do s=s+v end assert(s==8)",
        1,
        fuel=8192,
    )
    check(
        "pair-strings",
        'local t={xy=1} t["x".."y"]=2 local i=0 for k,v in pairs(t) do assert(k=="xy" and v==2) i=i+1 end assert(i==1)',
        2,
        fuel=8192,
    )
    check(
        "pair-false",
        "local t={[false]=7} for k,v in pairs(t) do assert(k==false and v==7) end",
        1,
    )
    check("pair-next", "local t={x=1} for k,v in next,t do assert(v==1) end", 1)
    check(
        "pair-key-only",
        "local s=0 for k in pairs({1,2,3}) do s=s+k end assert(s==6)",
        1,
        fuel=8192,
    )
    check(
        "move-wrong-order",
        "local a=table.move({1,2,3},1,3,2) assert(a[4]==1)",
        0,
        status=FAILED,
    )
    check(
        "move-nil",
        "local a={2,4,6} table.move({[2]=7},1,2,2,a) assert(a[2]==nil and a[3]==7)",
        1,
        fuel=8192,
    )
    check(
        "unpack-range",
        "local a={[-2]=4,[0]=3} local x,y,z=table.unpack(a,-2,0) assert(x==4 and y==nil and z==3)",
        1,
    )
    check("empty-range", "local x,y=table.unpack({1,2},2,1) assert(x==nil and y==nil)", 1)
    check("for-pairs", "local s=0 for i,v in ipairs({1,3,4}) do s=s+v end assert(s==8)", 1)
    check(
        "for-closures",
        "local t={} for i=1,3 do t[i]=function() return i end end assert(t[2]()==2)",
        1,
    )
    check(
        "break-repeat-skip",
        "local n=0 local function step() n=n+1 return false end "
        "repeat if n==0 then do break end end until step() or error('dead') "
        "assert(n==0)",
        1,
    )
    check(
        "break-repeat-nested",
        "local n=0 for i=1,3 do repeat repeat break until error('inner') "
        "n=n+i break until (function() error('outer') end)() end assert(n==6)",
        1,
        fuel=8192,
    )
    check(
        "break-repeat-scope",
        "local x=false local f repeat local x=9 f=function() return x end "
        "if x then break end until x>7 assert(x==false and f()==9)",
        1,
    )
    check(
        "break-repeat-checked",
        "repeat break until (true and ) assert(false)",
        0,
        "syntax.error.operand",
        REJECTED,
    )
    check(
        "break-repeat-selected",
        "local i=0 repeat i=i+1 if i==3 then break end until i==4 assert(i==3)",
        1,
    )
    check(
        "break-repeat-wrong",
        "local i=0 repeat i=i+1 if i==3 then break end until i==4 assert(i==4)",
        0,
        status=FAILED,
    )
    for opening, closing in [
        ("repeat", "until error('dead')"),
        ("while true do", "end"),
        ("for i=1,2 do", "end"),
        ("do", "end"),
    ]:
        check(
            "empty-return-" + opening.split()[0],
            f"local function f() {opening} return {closing} end assert(select('#',f())==0)",
            1,
        )
    check(
        "repeat-results",
        "local function f() repeat return 4,nil,3 until error('dead') end "
        "local a,b,c=f() assert(a==4 and b==nil and c==3)",
        1,
    )
    check(
        "long-name-difference",
        "local " + "x" * 79 + "A=9 local " + "x" * 79 + "B=7 "
        "local t={" + "x" * 79 + "A=" + "x" * 79 + "B} "
        "assert(t['" + "x" * 79 + "A']==7 and " + "x" * 79 + "A==9)",
        1,
        fuel=8192,
    )
    check(
        "many-names",
        " ".join(f"local variable{i}={i}" for i in range(112))
        + " assert(variable0+variable111==111)",
        1,
        fuel=32768,
    )
    check(
        "trigonometry",
        "local f=math.sin assert(f(1)>0.84 and f(1)<0.85) "
        "assert(f(-1)<0 and math.type(f(0))=='float') "
        "assert(math.cos(0.0)==1 and math.cos(2)<0 and f(0-4)>0)",
        3,
        fuel=8192,
    )
    check("trig-wrong", "assert(math.sin(-4)==0)", 0, status=FAILED, fuel=8192)
    check(
        "elementary",
        "local log=math.log assert(log(625.0,5)==4 and math.type(log(2,2))=='float') "
        "assert(log(3<<42,2)>43.58 and log(3<<42,2)<43.59) "
        "assert(log(65536,2)==16 and log(1<<32,2)==32) "
        "assert(log(1)==0 and log(2)>0.69 and log(2)<0.7) "
        "assert(math.sqrt(49)==7 and math.sqrt(2)>1.41 and math.sqrt(2)<1.42) "
        "assert(math.exp(0)==1 and math.exp(1)>2.71 and math.exp(1)<2.72)",
        6,
        fuel=16384,
    )
    check("log-wrong", "assert(math.log(0x8000000000,2)==38)", 0, status=FAILED, fuel=8192)
    check(
        "log-range",
        "assert(math.log(0)==-math.huge) local y=math.log(-1) assert(y~=y)",
        2,
        fuel=8192,
    )
    check(
        "integral-float-round",
        "local x=2.0^53 assert(x+1.0==x) assert(x+2.0~=x) assert(x+3.0==x+4.0) "
        "local y=2.0^61 assert(y+255==y and y+257==y+512) "
        "local z=-(2.0^53) assert(z-1==z and z-2~=z)",
        5,
        fuel=32768,
    )
    check("integer-pair", "assert(math.tointeger('12'..'34')==1234)", 1)
    check(
        "non-final-list",
        "local a,b local function f()return 1,2,3 end a,b=f(),5 assert(a==1 and b==5)",
        1,
        fuel=8192,
    )
    check(
        "assign-tail",
        "local a,b,c,d local function f()return 1,nil,3 end a,b,c,d=7,f() assert(a==7 and b==1 and c==nil and d==3)",
        1,
        fuel=8192,
    )
    check(
        "side-effect-after-last",
        "local n=0 local function f() n=n+1 return 4,5 end local a,b a,b=1,2,3,4,5,f(),f() assert(a==1 and b==2 and n==2)",
        1,
        fuel=8192,
    )
    check(
        "nil-index",
        'local ok,e=pcall(function() local a={} a[nil]=1 end) assert(not ok and e=="table index is nil")',
        1,
        fuel=8192,
    )
    check(
        "nan-index",
        'local ok,e=pcall(rawset,{},0/0,1) assert(not ok and e=="table index is NaN")',
        1,
        fuel=8192,
    )
    check(
        "index-rhs-before-error",
        "local a={} local n=0 local function f() n=1 return n end assert(not pcall(function() a[nil]=f() end)) assert(n==1 and a[nil]==nil)",
        2,
        fuel=8192,
    )
    check(
        "repeat-error",
        'local ok,e=pcall(function() repeat if true then error("test") end until false end) assert(not ok and e=="test")',
        1,
        fuel=8192,
    )
    check("power-order", "assert(2^64>2^63 and 2^63==2^63) assert(-2^64< -2^63)", 2, fuel=8192)
    check(
        "power-limit",
        "assert(2^63>math.maxinteger and 2^63~=math.maxinteger and 2^63==math.maxinteger+0.0)",
        1,
        fuel=8192,
    )
    check("overflow-infinity", "assert(math.huge==2^1024)", 1, fuel=8192)
    check(
        "mantissa-bits",
        excerpt("math", 23, 30) + b"assert(floatbits==53)",
        1,
        fuel=32768,
    )
    check(
        "while-break",
        "local n=0 while true do n=n+1 if n==3 then break end end assert(n==3)",
        1,
    )
    check(
        "dead-function",
        "if false then local f=function(x) return x + end end",
        0,
        "syntax.error.operand",
        REJECTED,
    )
    check("dead-table", "if true then else local t={x=,} end", 0, "syntax.error.operand", REJECTED)

    check("mathcases-0", "assert(-3%5==2) assert(3%-5==-2) assert(-3%-5==-3)", 3)
    check("mathcases-1", "assert(3//2==1) assert(-3//2==-2) assert(3//-2==-2) assert(-3//-2==1)", 4)
    for name, src, count in [
        ("power-reversed", "assert(0xfff==2^12-1 and 2^12-1==0xfff)", 1),
        ("power-types", 'assert(math.type(2^12)=="float" and math.type(3^2)=="float")', 1),
        ("power-format", 'assert(tostring(2^12)=="4096.0" and math.tointeger(2^13)==8192)', 1),
        ("power-limits", "assert(2^62==math.mininteger//-2 and 4096^0==1)", 1),
        ("power-signed", "assert(3^7==2187 and (-3)^7==-2187)", 1),
        ("power-mixed", "assert(2.0^12==4096 and 2^12.0==4096)", 1),
        ("power-wrong-type", 'assert(math.type(2^12-1)=="integer")', 0),
    ]:
        check(name, src, count, status=RETURNED if count else FAILED, fuel=8192)
    check("mathcases-2", "assert(2^3^2==512) assert(-2^2==-4) assert((-2)^2==4)", 3)
    check(
        "mathcases-3",
        "assert(math.abs(-35)==35 and math.floor(10)==10) assert(math.max(5,1,7,3)==7) assert(math.min(5,9,-2)==-2)",
        3,
    )
    check("mathcases-4", 'assert(math.type(2)=="integer")', 1)
    check("mathcases-5", 'assert(string.rep("ab",3,"_")=="ab_ab_ab")', 1)
    check(
        "fncases-0", "local f=function(a) return a,a+1 end local x,y=f(4) assert(x==4 and y==5)", 1
    )
    check(
        "fncases-1",
        "local f=function(a) if a then return 3,5,8 end end local x,y,z=f(true) assert(x==3 and y==5 and z==8)",
        1,
    )
    check("fncases-2", "local x,y,z=4,5,6 assert(x==4 and y==5 and z==6)", 1)
    check("fncases-3", "local f=function() return 1,2 end assert(f()==1)", 1)
    check("fncases-4", "local n=0 repeat local k=n n=n+1 until k==2 assert(n==3)", 1)
    check("fncases-5", 'assert(("abcdef"):sub(3,4)=="cd")', 1)
    check("fncases-6", 'local s="xyz" assert(s:upper()=="XYZ")', 1)
    check(
        "fncases-7",
        "local n=1 if n==0 then assert(false) elseif n==1 then assert(true) else assert(false) end",
        1,
    )
    check("fncases-8", 'local _,d,m=table.unpack({"1/2",700,520}) assert(d==700 and m==520)', 1)
    check("fncases-9", "local a,b=table.unpack({3}) assert(a==3 and b==nil)", 1)
    check("fncases-10", 'assert(string.rep("ab",3)=="ababab") assert(#string.rep("abc",4)==12)', 2)
    # Check skipped statements as well as the chosen jump target.
    for name, src in [
        (
            "jump-sibling",
            "local n=0 if true then goto Ok else ::Ok:: n=1 end n=3 ::Ok:: assert(n==0)",
        ),
        (
            "jump-nested",
            "local function f(n) if n==1 then goto x elseif n==2 then goto x ::x:: return 99 end ::x:: return 12 end assert(f(1)==12 and f(2)==99)",
        ),
        (
            "jump-inner-exit",
            "local n=3 do if n==3 then goto out end n=0 end n=2 ::out:: assert(n==3)",
        ),
        (
            "jump-conditional-label",
            "local n=9 if true then goto skip end if true then ::skip:: n=1 end ::skip:: assert(n==9)",
        ),
        (
            "jump-while",
            "local x=3 while x>0 do if x==1 then goto finish end x=x-1 end ::finish:: assert(x==1)",
        ),
        (
            "jump-numeric",
            "local x=0 for k=1,5 do if k==3 then goto done end x=x+k end ::done:: assert(x==3)",
        ),
        (
            "jump-nested-exit",
            "local n=0 ::outer:: local x=n do local y=x do local z=y n=n+1 if n<3 then goto outer end end end assert(n==3 and x==2)",
        ),
        (
            "jump-nested-shadow",
            "local x=3 local c=0 ::top:: local x=x+1 do local y=0 if c<0 then return end do local z=2 c=c+1 if c<3 then goto top end end end assert(x==4 and c==3)",
        ),
        (
            "jump-capture-iteration",
            "local t={} local n=1 ::label:: local x=n do local v=n t[n]=function()return x,v end do local y=7 n=n+1 if n<=2 then goto label end end end assert(t[1]()==1 and t[2]()==2)",
        ),
        ("jump-do-private", 'goto L do ::L:: error("no") end ::L:: assert(true)'),
        ("jump-outer-function", "goto L function g() ::L:: end assert(false) ::L:: assert(true)"),
        (
            "jump-repeat",
            "local i=0 repeat local q=2 if q==2 then goto done end until false ::done:: assert(i==0)",
        ),
        ("jump-do-end", "local i=0 do goto end1 do local y=0 end ::end1:: i=i+2 end assert(i==2)"),
        (
            "jump-pairs",
            "local n=0 for k,v in pairs({a=1}) do if v==1 then goto ok end n=8 end ::ok:: assert(n==0)",
        ),
    ]:
        check(name, src, 1)
    for name, src in [
        ("jump-outside-sibling", "local x=1 do ::hidden:: x=2 end do do goto hidden end end"),
        ("jump-forward-entry", "local x=0 do goto target local a=2 ::target:: x=a end"),
        (
            "jump-nested-absent",
            "local x=1 ::outer:: local x=x+1 do local b=2 do goto missing end end",
        ),
        ("jump-absent-dead", "if false then goto Missing end assert(true)"),
        ("jump-absent", "goto Missing"),
        ("jump-sibling-private", "if true then goto L else ::L:: print(123) end"),
        (
            "jump-jumps-over-local",
            "do local x=9 if x==9 then goto L end local x=7 ::L:: assert(x==7) end",
        ),
        (
            "jump-local-function",
            "local x=7 if true then goto L end local function g() ::L:: end x=0 ::L:: assert(x==7)",
        ),
        (
            "jump-hidden-declaration",
            "if false then goto x local x=5 ::x:: print(x) end assert(true)",
        ),
        ("jump-active-local", "goto L local x=4 ::L:: assert(false)"),
    ]:
        check(name, src, 0, "syntax.error.label", REJECTED)
    check(
        "jump-wrong-shadow",
        "local n=0 ::outer:: local x=n do local y=x do local z=y n=n+1 if n<3 then goto outer end end end assert(x==3)",
        0,
        status=FAILED,
    )
    check(
        "wrong-extreme-iteration",
        "local n=0 for i=math.mininteger,-10e100 do n=n+1 end assert(n==1)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check("jump-tail-label", "goto label local x=9 ::label::", 0)
    check(
        "jump-wrong-destination",
        "local x=0 if true then goto L else ::L:: x=1 end x=7 ::L:: assert(x==7)",
        0,
        status=FAILED,
    )
    check("jump-skipped-operand", "goto L local x = 1+ ::L::", 0, "syntax.error.operand", REJECTED)
    check("global-table", "assert(rawset(_G,'a',5)==_G and rawget(_G,'a')==5)", 1, fuel=8192)
    check(
        "env-numeric",
        'local ok,e=pcall(function() local _ENV <const> = 11 X="hi" end) assert(not ok) assert(string.find(e,"number"))',
        2,
        fuel=8192,
    )
    check("env-update", "local e={x=4} do local _ENV=e x=x+1 end assert(e.x==5)", 1, fuel=8192)
    check(
        "env-outer-local",
        "local e={} local x=7 do local _ENV=e y=x end assert(e.y==7)",
        1,
        fuel=8192,
    )
    check(
        "env-capture",
        "local e={x=4} local f do local _ENV=e f=function()return x end end assert(f()==4)",
        1,
        fuel=8192,
    )
    check(
        "env-replace",
        "local e={x=4} local f=function()return x end local old=_ENV _ENV=e x=x+1 _ENV=old assert(f()==nil) assert(e.x==5)",
        2,
        fuel=8192,
    )
    check(
        "env-replace-capture",
        "local e={x=4} local check=assert local f=function()return x end local old=_ENV _ENV=e check(f()==4) _ENV=old check(f()==nil)",
        2,
        fuel=8192,
    )
    check(
        "env-parameter",
        "local e={x=4} local function f(_ENV) x=x+2 return x end assert(f(e)==6 and e.x==6)",
        1,
        fuel=8192,
    )
    check(
        "env-global-init",
        "local e={x=nil} do local _ENV=e global x = 9 end assert(e.x==9 and x==nil)",
        1,
        fuel=8192,
    )
    check(
        "env-primitive",
        "local e={print=function(x) return x*2 end} do local check=assert local _ENV=e check(print(3)==6) end",
        1,
        fuel=8192,
    )
    check(
        "env-nested",
        "local e={x=4} do local _ENV=e do local _ENV={x=9} x=x+3 end x=x+1 end assert(e.x==5)",
        1,
        fuel=8192,
    )
    check(
        "env-index",
        "local e=setmetatable({},{__index={x=4}}) do local _ENV=e y=x+1 end assert(e.y==5)",
        1,
        fuel=8192,
    )
    check(
        "env-newindex",
        "local e={} local t=setmetatable({},{__newindex=e}) do local _ENV=t x=42 end assert(e.x==42)",
        1,
        fuel=8192,
    )
    check(
        "env-boolean",
        'local ok,e=pcall(function() local _ENV=true return x end) assert(not ok and string.find(e,"boolean"))',
        1,
        fuel=8192,
    )
    check(
        "env-nil",
        'local ok,e=pcall(function() local _ENV=nil x=11 end) assert(not ok and string.find(e,"nil"))',
        1,
        fuel=8192,
    )
    check(
        "env-decimal",
        'local ok,e=pcall(function() local _ENV=23.5 x=11 end) assert(not ok and string.find(e,"number"))',
        1,
        fuel=8192,
    )
    check(
        "env-closure",
        'local ok,e=pcall(function() local _ENV=function()end x=11 end) assert(not ok and string.find(e,"function"))',
        1,
        fuel=8192,
    )
    check(
        "env-number-handlers",
        "local e={} debug.setmetatable(0,{__index={x=4},__newindex=e}) do local _ENV=17 y=x+1 end assert(e.y==5)",
        1,
        fuel=8192,
    )
    check(
        "env-scalar-hooks",
        "local e={} debug.setmetatable(0,{__index=function(a,k)return a+1 end,__newindex=function(a,k,v)e[k]=a+v end}) do local _ENV=5 y=x end assert(e.y==11)",
        1,
        fuel=8192,
    )
    check(
        "env-missing-primitive",
        "local e={} local check=assert do local _ENV=e check(assert==nil) end",
        1,
        fuel=8192,
    )
    check(
        "env-wrong",
        "local e={x=4} local f do local _ENV=e f=function()return x end end assert(f()==nil)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "env-wrong-type",
        'local ok,e=pcall(function() local _ENV=11 x=5 end) assert(not ok and string.find(e,"string"))',
        0,
        status=FAILED,
        fuel=8192,
    )
    # Lua 5.5 rejects initialization of a field already holding a
    # non-nil value. A declaration with no initializer remains legal.
    check(
        "env-global-redefinition",
        "local e={x=4} do local _ENV=e global x = 9 end assert(e.x==9 and x==nil)",
        0,
        status="runtime-error",
        fuel=8192,
    )
    for name, src, count in [
        (
            "env-parallel-env",
            "local old=_ENV local a={value=4} local x=9 local t={} do local _ENV=a x,t.old,value=value,x,8 end assert(x==4 and t.old==9 and a.value==8 and old==_ENV)",
            1,
        ),
        (
            "env-outer-alias",
            "local e={foo=5} local t={} local check=assert do local _ENV=e local foo=8 global foo t.x=foo end check(t.x==5)",
            1,
        ),
        (
            "env-conflict-last",
            "local check=assert local a={x=4} local b={} do local _ENV=a x,_ENV=11,b end check(a.x==11 and b.x==nil)",
            1,
        ),
        (
            "env-conflict-first",
            "local check=assert local a={x=4} local b={} do local _ENV=a _ENV,x=b,11 end check(a.x==11 and b.x==nil)",
            1,
        ),
        (
            "env-rhs-changes-env",
            "local a={x=4} local b={} do local _ENV=a x=(function()_ENV=b return 11 end)() end assert(a.x==4 and b.x==11)",
            1,
        ),
        (
            "env-local-clear",
            "local env={assert=assert} do local _ENV=env if false then error() else assert(_G==nil) end end assert(_G==_ENV)",
            2,
        ),
        (
            "env-root-field",
            "local old=_G local check=assert do local _ENV=old assert(_ENV.assert==assert) end check(old==_G)",
            2,
        ),
        (
            "env-replace-g",
            "local check=assert local saved=_G _G={} check(_G~=saved and _ENV==saved)",
            1,
        ),
        (
            "env-replace-version",
            'local v=_VERSION _VERSION="x" assert(_VERSION=="x") _VERSION=v',
            1,
        ),
        (
            "env-fallback-index",
            "local check=assert local e=setmetatable({},{__index=_G}) do local _ENV=e check(assert==check) end",
            1,
        ),
        ("env-raw-assert", 'assert(rawget(_G,"assert")==assert)', 1),
        (
            "env-alias-switch",
            "local check=assert local t={} local a=_G do local _ENV=t global x=42 local _ENV=a x=3 end check(t.x==42 and a.x==3)",
            1,
        ),
        (
            "env-redefine-true",
            "local ok,e=pcall(function()local _ENV={abc=1} global abc=2 end) assert(not ok)",
            1,
        ),
        (
            "env-redefine-false",
            "local ok,e=pcall(function()local _ENV={abc=false} global abc=2 end) assert(not ok) assert(e==\"global 'abc' already defined\")",
            2,
        ),
        (
            "env-redefine-print",
            "local ok,e=pcall(function()global print=4 end) assert(not ok) assert(e==\"global 'print' already defined\")",
            2,
        ),
        (
            "env-redefine-message",
            "local ok,e=pcall(function()local _ENV={abc=1} global abc=2 end) assert(not ok) assert(string.find(e,\"global 'abc' already defined\"))",
            2,
        ),
        (
            "env-unwind-many",
            "local a={z=0} local ok,e=pcall(function()local _ENV=a global x,y,z=2,3,4 end) assert(not ok and a.z==0) local t,u,v=4,5,6 assert(t+u+v==15)",
            2,
        ),
        (
            "env-capture-before-rhs",
            "local check=assert local a={x=4} local b={} do local _ENV=a x,_ENV=11,(function()_ENV={} return b end)() end check(a.x==11 and b.x==nil)",
            1,
        ),
        (
            "env-mixed-env",
            "local check=assert local a,b={},{} local t={x=4} local n=5 do local _ENV=a q,n,t.x,_ENV,r=8,10,7,b,3 end check(a.q==8 and a.r==3 and t.x==7 and n==10 and b.r==nil)",
            1,
        ),
        (
            "env-alias-conflict",
            "local check=assert local a,b={},{} local n=4 do local _ENV=a global q q,n,_ENV=8,5,b end check(a.q==8 and n==5 and b.q==nil)",
            1,
        ),
        (
            "env-local-before-env",
            "local check=assert local a,b={},{} local n=4 do local _ENV=a _ENV,q,n=b,8,5 end check(a.q==8 and n==5 and b.q==nil)",
            1,
        ),
        (
            "env-deleted-builtin",
            "local a=_G local old=assert a.assert=nil old(assert==nil) a.assert=old assert(true)",
            2,
        ),
        ("env-raw-module", 'assert(rawget(_G,"math")==math)', 1),
        ("env-root-nil", "local old=_ENV old._G=nil assert(_G==nil and _ENV==old)", 1),
        ("env-root-self", 'assert(rawget(_G,"_G")==_G and _VERSION==_G._VERSION)', 1),
    ]:
        check(name, src, count, fuel=8192)
    check(
        "env-conflict-wrong",
        "local check=assert local a,b={},{} do local _ENV=a x,_ENV=11,b end check(b.x==11)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "env-error-wrong",
        """local ok,e=pcall(function()local _ENV={abc=false} global abc=2 end) assert(not ok and e=="global 'different' already defined")""",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "mixed-store-index-second",
        "local i=1 local t={} i,t[i]=2,9 assert(i==2 and t[1]==9 and t[2]==nil)",
        1,
    )
    check(
        "mixed-store-index-first",
        "local i=1 local t={} t[i],i=9,2 assert(i==2 and t[1]==9 and t[2]==nil)",
        1,
    )
    check(
        "mixed-store-old-table-first",
        "local t={} local q=t t,t.x={},7 assert(q.x==7 and t.x==nil)",
        1,
    )
    check(
        "mixed-store-old-table-last",
        "local t={} local q=t t.x,t=7,{} assert(q.x==7 and t.x==nil)",
        1,
    )
    check(
        "mixed-store-missing",
        "local t={} local z=3 t.x,z,t[1]=7 assert(t.x==7 and z==nil and t[1]==nil)",
        1,
    )
    check(
        "mixed-store-five",
        "local a={} local b={} local z=0 a.x,b.y,z,a[4],b.x=1,2,3,4,5 assert(a.x==1 and b.y==2 and z==3 and a[4]==4 and b.x==5)",
        1,
    )
    check(
        "mixed-store-duplicate", "local a={} local b=0 a.x,b,a.x=1,2,3 assert(a.x==1 and b==2)", 1
    )
    check(
        "mixed-store-order",
        "local t={} local n=0 local function k() n=n+1 return n end t[k()],t[k()],t[k()]=k(),k(),k() assert(t[1]==4 and t[2]==5 and t[3]==6 and n==6)",
        1,
    )
    check(
        "mixed-store-surplus",
        "local t={} local n=0 local function k() n=n+1 return n end t[k()],t[k()]=k(),k(),k() assert(t[1]==3 and t[2]==4 and n==5)",
        1,
    )
    check(
        "mixed-store-multiple",
        "local t={} local b=0 local function f()return 5,6,7 end t.x,b,t[1]=f() assert(t.x==5 and b==6 and t[1]==7)",
        1,
    )
    check(
        "mixed-store-nested-first",
        "local t={a={}} local b=0 b,t.a.x,t.a[2]=7,8,9 assert(t.a.x==8 and t.a[2]==9 and b==7)",
        1,
    )
    check(
        "mixed-store-nested-last",
        "local t={a={}} local b=0 t.a.x,t.a[2],b=8,9,7 assert(t.a.x==8 and t.a[2]==9 and b==7)",
        1,
    )
    check(
        "mixed-store-delegate",
        "local t={} local b=0 local q=setmetatable({},{__newindex=t}) q.x,b,q[1]=1,2,3 assert(t.x==1 and b==2 and t[1]==3)",
        1,
    )
    check(
        "mixed-store-hooks",
        "local t={} local b=0 local q=setmetatable({},{__newindex=function(t,k,v)b=b*10+v end}) q.x,t.x,q.y=1,2,3 assert(t.x==2 and b==31)",
        1,
    )
    check(
        "mixed-store-abort",
        "local t={} local i=0 local ok=pcall(function() t.x,t[nil],i=1,2,3 end) assert(not ok and i==3 and t.x==nil)",
        1,
    )
    check(
        "mixed-store-rhs",
        "local n=0 local t={} local function f() n=1 return 8 end t.x,n=n,f() assert(t.x==0 and n==8)",
        1,
    )
    check(
        "mixed-store-duplicate-name",
        "local t={} local a=0 a,t.a,a,t.b,a=1,2,3,4,5 assert(t.a==2 and t.b==4 and a==1)",
        1,
    )
    check(
        "mixed-store-empty-tail",
        "local x=0 local y=0 local f=function()return end x,y=1,f() assert(x==1 and y==nil)",
        1,
    )
    check(
        "mixed-store-call-last",
        "local function id(t)return t end local t={} local a=0 a,id(t).x=3,7 assert(a==3 and t.x==7)",
        1,
    )
    check(
        "mixed-store-call-first",
        "local function id(t)return t end local t={} local a=0 id(t)[1],a=3,7 assert(a==7 and t[1]==3)",
        1,
    )
    check(
        "mixed-store-wrong-index",
        "local t={} local i=1 t[i],i=9,2 assert(t[2]==9)",
        0,
        status=FAILED,
    )
    check(
        "mixed-store-wrong-order",
        "local t={} local b=0 local q=setmetatable({},{__newindex=function(t,k,v)b=b*10+v end}) q.x,t.x,q.y=1,2,3 assert(b==13)",
        0,
        status=FAILED,
    )
    check("boundary-constructor", "local t={} (function(a)t[a],a=10,20 end)(1) assert(t[1]==10)", 1)
    check("boundary-integer", "local t=42 (function()assert(t==42) end)()", 1)
    check("boundary-string", "local t='ok' (function()assert(t=='ok') end)()", 1)
    check("boundary-boolean", "local t=true (function()assert(t) end)()", 1)
    check("boundary-operator", "local t=2+3 (function()assert(t==5) end)()", 1)
    check("boundary-closure", "local t=function()return 7 end (function()assert(t()==7) end)()", 1)
    check(
        "boundary-chained-call",
        "local f=function()return function(x)return x+1 end end local x=f()(5) assert(x==6)",
        1,
    )
    check(
        "boundary-callable",
        "local q=setmetatable({},{__call=function(a,k)return k+1 end}) local s=q(4) assert(s==5)",
        1,
    )
    check(
        "boundary-bare-table",
        "local function f(t)return function(y)return t.x+y end end local r=f{x=3}(4) assert(r==7)",
        1,
    )
    check("boundary-list", "local a,b=true,{} (function()assert(a and type(b)=='table')end)()", 1)
    check("boundary-repeat", "local v=0 repeat v=v+1 until true (function()assert(v==1)end)()", 1)
    check(
        "boundary-unselected",
        "if false then local t={} (function()assert(false)end)() end assert(true)",
        1,
    )
    # These are controls, separate from the verbatim library source in
    # the ledger. A failure must be observable after installing the hooks.
    script = excerpt("bwcoercion", 1, 78)
    assert script == ALL.with_name("bwcoercion.lua").read_bytes()
    for name, expr in [
        ("and", '("3" & "6")==2'),
        ("or", '("1" | 4)==5'),
        ("xor", '("7" ~ "6")==1'),
        ("left", '("2" << "3")==16'),
        ("right", '("8" >> 2)==2'),
        ("not", '~"3" == -4'),
        ("wrong", '("1" | "1")==3'),
    ]:
        src = b"local check=assert\n" + script + b"check(" + expr.encode() + b")"
        check(
            "string-bit-" + name,
            src,
            int(name != "wrong"),
            status=FAILED if name == "wrong" else RETURNED,
        )
    # Registry identity, loader effects and return arity are different
    # observations. A cached call must not return the searcher data.
    for name, src, count in [
        ("root-require", 'local t=require("_G") assert(t.assert==assert and t["_G"]==t)', 1),
        ("root-loaded", 'local t=package.loaded["_G"] assert(t.assert==assert and t["_G"]==t)', 1),
        (
            "root-require-write",
            'local t=require("_G") local saved=assert t.assert=false saved(assert==false)',
            1,
        ),
        (
            "root-loaded-write",
            'local t=package.loaded["_G"] local check=assert t.assert=1 check(assert==1)',
            1,
        ),
        (
            "root-clear-library",
            'local check=assert local t=require("_G") t.string=nil check(string==nil and require("string").sub("ab",2)=="b")',
            1,
        ),
        ("root-raw-type", 'local t=require("_G") local a=rawget(t,"type") assert(a==type)', 1),
        (
            "root-clear-require",
            'local saved=assert local t=package.loaded["_G"] t.require=nil saved(require==nil)',
            1,
        ),
        (
            "root-set-version",
            'local saved=assert local t=require("_G") t._VERSION=10 saved(_VERSION==10)',
            1,
        ),
        ("wide-start", "local c=0 for i=2998,3000 do c=c+1 end assert(c==3)", 1),
        ("wide-descending", "local c=0 for i=1280,1278,-1 do c=c+i end assert(c==3837)", 1),
        ("counter-positive-carry", "local c=0 for i=1279,1281 do c=c+1 end assert(c==3)", 1),
        ("counter-negative-carry", "local c=0 for i=-1279,-1281,-1 do c=c+1 end assert(c==3)", 1),
        ("fractional-stride", "local c=0 for i=1,3,0.5 do c=c+1 end assert(c==5)", 1),
        ("floating-counter", 'local c=0 for i=1,3,0.5 do assert(math.type(i)=="float") end', 5),
        (
            "max-limit",
            "local c=0 for i=math.maxinteger,math.maxinteger do c=c+1 if c>2 then break end end assert(c==1)",
            1,
        ),
        (
            "min-limit",
            "local c=0 for i=math.mininteger,math.mininteger,-1 do c=c+1 if c>2 then break end end assert(c==1)",
            1,
        ),
        (
            "zero-float-stride",
            "local ok=pcall(function()for i=1,5,0.0 do end end) assert(not ok)",
            1,
        ),
        ("zero-int-stride", "local ok=pcall(function()for i=1,5,0 do end end) assert(not ok)", 1),
        (
            "wide-return",
            "local function t()for i=3000,3005 do return i end end assert(t()==3000)",
            1,
        ),
        (
            "wide-break",
            "local c=0 for i=3000,3010 do c=c+1 if i==3003 then break end end assert(c==4)",
            1,
        ),
        ("coerced-initial", 'for i="1",2 do assert(math.type(i)=="float") end', 2),
        ("coerced-stride", 'for i=1,2,"1" do assert(math.type(i)=="float") end', 2),
        ("coerced-joined-stride", 'for i=1,2,"1".."0" do assert(math.type(i)=="float") end', 1),
        ("string-limit", 'for i=1,"2" do assert(math.type(i)=="integer") end', 2),
        (
            "for-evaluate-before-type",
            "local x=false local function set()x=true return 1 end local ok=pcall(function()for i={},1,set() do end end) assert(not ok and x)",
            1,
        ),
        (
            "preload-types",
            'assert(type(package.path)=="string" and type(package.preload)=="table")',
            1,
        ),
        (
            "preload-identity",
            "assert(package.loaded.math==math and package.loaded.package==package)",
            1,
        ),
        (
            "preload-loaded",
            'assert(package.loaded["string"]==string and require"package"==package)',
            1,
        ),
        (
            "preload-first-call",
            'local x=0 package.preload.sum=function(k,t)x=x+1 return {k,t} end local a,e=require"sum" local b,f=require"sum" assert(a[1]=="sum" and a[2]==":preload:" and e==":preload:") assert(b==a and f==nil and x==1)',
            2,
        ),
        (
            "preload-hidden-package",
            'local p=package package={} p.preload.a=function()return 31 end assert(require("a")==31)',
            1,
        ),
        (
            "preload-default-true",
            'local p=package p.preload.foo=function() end assert(require"foo"==true and p.loaded.foo==true)',
            1,
        ),
        (
            "preload-explicit-cache",
            'local p=package p.preload.foo=function(k)p.loaded[k]=8 end assert(require"foo"==8 and p.loaded.foo==8)',
            1,
        ),
        (
            "preload-replace-cache",
            'local p=package p.loaded.table=123 assert(require"table"==123 and type(table)=="table")',
            1,
        ),
        (
            "preload-failure",
            'local p=package p.preload.test=function()error("test",0)end local ok,e=pcall(require,"test") assert(not ok and e=="test")',
            1,
        ),
        (
            "preload-retry-false",
            'local p=package local n=0 p.preload.t=function()n=n+1 return false end assert(require"t"==false) assert(require"t"==false and n==2)',
            2,
        ),
        (
            "preload-computed",
            'local p=package p.preload.abc=function(n) return n..n end assert(require("a".."bc")=="abcabc")',
            1,
        ),
        (
            "preload-varargs",
            'local p=package p.preload.try=function(...)return {...} end local a=require"try" assert(a[1]=="try" and a[2]==":preload:")',
            1,
        ),
        (
            "preload-discard-extra",
            'local p=package p.preload.two=function()return 1,2 end local x,y=require"two" assert(x==1 and y==":preload:")',
            1,
        ),
    ]:
        check(name, src, count, fuel=8192)
    check(
        "root-wrong-hidden",
        'local t=require("_G") assert(rawget(t,"type")==nil)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "wide-wrong-limit",
        "local n=0 for i=2998,3000 do n=n+1 end assert(n==2)",
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "wrong-integer-counter",
        'for i=1,2,"1" do assert(math.type(i)=="integer") end',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "preload-wrong-origin",
        'package.preload.a=function()return {} end local x,e=require"a" assert(e==nil)',
        0,
        status=FAILED,
        fuel=8192,
    )
    check(
        "preload-wrong-cached",
        'package.preload.b=function()return {} end local x=require"b" local y,e=require"b" assert(e==":preload:")',
        0,
        status=FAILED,
        fuel=8192,
    )
    for name, src, count in [
        ("computed-library", 'assert(require("ma".."th")==math)', 1),
        (
            "mutable-library",
            'local s=require"string";local f=s.len; s.len=function(x) return 7 end assert(string.len("a")==7) assert(f("ab")==2)',
            2,
        ),
        (
            "hidden-library",
            "local string={len=function(x)return 10 end}; assert(string.len(1)==10)",
            1,
        ),
        (
            "hidden-builtin",
            'do local type=function(x) return x end assert(type(3)==3) end assert(type(3)=="number")',
            2,
        ),
        (
            "library-cache",
            'local debugTable=require"debug";debug=nil;assert(require"debug"==debugTable and debug==nil)',
            1,
        ),
        (
            "module-method",
            'local debug=require"debug"; local t=setmetatable({},{__metatable=7}); assert(debug.getmetatable(t).__metatable==7)',
            1,
        ),
        (
            "string-meta",
            'local x=getmetatable(""); assert(x==getmetatable("abc") and x.__index==string)',
            1,
        ),
        (
            "primitive-meta",
            "local mt={__metatable=7} debug.setmetatable(true,mt) assert(getmetatable(false)==7 and debug.getmetatable(false)==mt)",
            1,
        ),
        (
            "primitive-meta-table",
            "debug.setmetatable(true,{__index={x=6}}) local b=false assert(b.x==6)",
            1,
        ),
        (
            "primitive-meta-heap",
            "local m={__index=function(x,y) return x+y end} debug.setmetatable(3,m) assert((10.0)[3]==13)",
            1,
        ),
        (
            "primitive-meta-clear",
            'local m=getmetatable("") debug.setmetatable("",nil) assert(not getmetatable("ab")) debug.setmetatable("a",m) assert(getmetatable("x")==m)',
            2,
        ),
        (
            "primitive-meta-functions",
            "local m={} debug.setmetatable(print,m) assert(getmetatable(function() end)==m)",
            1,
        ),
        (
            "primitive-meta-order",
            "debug.setmetatable(false,{__add=function() return 7 end}) debug.setmetatable(3,{__add=function() return 9 end}) assert(false+2==7 and 2+true==9)",
            1,
        ),
        (
            "primitive-meta-arithmetic",
            "debug.setmetatable(0,{__add=function() return 55 end}) assert(1+2.0==3 and 2.0+1==3 and 2.0+1.0==3) assert(nil+2.0==55 and 1.0+nil==55)",
            2,
        ),
        (
            "primitive-meta-invalid",
            'assert(not pcall(debug.setmetatable,3,"x")) assert(not pcall(debug.setmetatable,3,1.2))',
            2,
        ),
        (
            "primitive-meta-wrong",
            "local m={} debug.setmetatable(false,m) assert(getmetatable(0)==m)",
            0,
        ),
        (
            "primitive-meta-cleared-wrong",
            "local m={} debug.setmetatable(false,m) debug.setmetatable(true,nil) assert(getmetatable(false)==m)",
            0,
        ),
        ("parallel-fields", "local a,b={x=4},{y=6}; a.x,b.y=b.y,a.x assert(a.x==6 and b.y==4)", 1),
        (
            "extra-results",
            "local function f() return 1,nil,3 end local a,b,c,d=pcall(f) assert(a and b==1 and c==nil and d==3)",
            1,
        ),
        ("module-wrong", 'assert(require"table"==string)', 0),
        (
            "char-error-wrong",
            'local ok,msg=pcall(string.char,256) assert(not ok and string.find(msg,"negative"))',
            0,
        ),
    ]:
        check(name, src, count, status=RETURNED if count else FAILED, fuel=8192)
    check(
        "undeclared-read",
        "global none if false then local z=Y end",
        0,
        "syntax.error.global",
        REJECTED,
    )
    check(
        "undeclared-write", "global none if false then Y=2 end", 0, "syntax.error.global", REJECTED
    )
    for name, src, count in [
        ("reference-backtrack", 'assert(string.match("xx".."xx","(x+)x%1x")=="x")', 1),
        ("reference-wrong", 'assert(string.match("abc","(.)b%1")=="a")', 0),
        ("nested-reference", 'assert(string.match("ab ab","((a)b) %1")=="ab")', 1),
        (
            "iterator-identity",
            'local f=string.gmatch("a b","%w+") local g=f assert(f()=="a" and g()=="b" and f()==nil)',
            1,
        ),
        ("iterator-caret", 'local f=string.gmatch("^b","^.") assert(f()=="^b")', 1),
        ("iterator-wrong", 'local f=string.gmatch("a b","%w+") assert(f()=="b")', 0),
        (
            "replace-control",
            'local n=0 local function f(x) n=n+1 return n end local r,c=string.gsub("ab","(.)",f) assert(r=="12" and c==2 and n==2)',
            1,
        ),
        ("replace-wrong", 'local a,b=string.gsub("abc","b","xyz") assert(a=="axyzc" and b==2)', 0),
        ("replace-adjacent-wrong", 'assert(string.gsub("a b cd"," *","-")=="-a-b-c-d--")', 0),
        ("replace-percent", 'assert(string.gsub("ab",".","%%")=="%%")', 1),
        (
            "replace-limit",
            'local x,n=string.gsub("abc","(.)","%1%0",0) assert(x=="abc" and n==0)',
            1,
        ),
    ]:
        check(name, src, count, status=RETURNED if count else FAILED, fuel=8192)
    check(
        "meta-fallback-order",
        "local a={} local b=setmetatable({},{__eq=function() return true end}) assert(b==a and a==b and not rawequal(a,b))",
        1,
        fuel=8192,
    )
    check(
        "meta-self-call",
        "local a=setmetatable({},{__call=function(self,x,y) return x-y,self end}) local v,u=a(12,5) assert(v==7 and a==u)",
        1,
        fuel=8192,
    )
    check(
        "meta-parallel",
        "local x={} local z=setmetatable({},{__newindex=x}) z.a,z.b=3,7 assert(x.a==3 and x.b==7 and not z.a)",
        1,
        fuel=8192,
    )
    check(
        "meta-inherited-method",
        "local x={} local t=setmetatable({},{__index={f=function(self) return self end}}) assert(t:f()==t)",
        1,
        fuel=8192,
    )
    check(
        "meta-same-object",
        "local a=setmetatable({},{__eq=function() return false end}) assert(a==a)",
        1,
        fuel=8192,
    )
    check(
        "meta-raw-length",
        'local t=setmetatable({},{__index=function(a,k) return 7 end,__len=function(t) return 12 end}) assert(#t==12 and rawlen(t)==0 and t["hello"]==7)',
        1,
        fuel=8192,
    )
    check(
        "meta-eq-type",
        'local a=setmetatable({},{__eq=function() return true end}) assert(a~="x".."y")',
        1,
        fuel=8192,
    )
    check(
        "meta-add-once",
        "local n=0 local a=setmetatable({},{__add=function(a,b) n=n+1 return 8 end}) assert(a+2==8 and n==1)",
        1,
        fuel=8192,
    )
    for name, expr, hook in [
        ("delegate-read", "return a.x", "__index"),
        ("delegate-write", "a.x=2", "__newindex"),
    ]:
        cycle = (
            f"local a,b={{}},{{}} setmetatable(a,{{{hook}=b}}) setmetatable(b,{{{hook}=a}}) "
            f"local ok,e=pcall(function() {expr} end) "
        )
        check(
            name,
            cycle + f'assert(not ok and string.find(e,"{hook}") and string.find(e,"loop"))',
            1,
            fuel=8192,
        )
        check(name + "-wrong", cycle + "assert(ok)", 0, status=FAILED, fuel=8192)
    check(
        "delegate-present",
        "local a,b={},{x=12} setmetatable(a,{__index=b}) setmetatable(b,{__index=a}) assert(a.x==12)",
        1,
        fuel=8192,
    )
    check(
        "meta-wrong-equality",
        "local t=setmetatable({},{__eq=function() return true end}) assert(t~={})",
        0,
        status=FAILED,
    )
    check(
        "meta-wrong-raw",
        "local t=setmetatable({},{__eq=function() return true end}) assert(rawequal(t,{}))",
        0,
        status=FAILED,
    )
    check(
        "break-in-func",
        "while true do local function f() if true then break end end break end",
        0,
        "syntax.error.break",
        REJECTED,
    )
    check(
        "unsigned-small",
        "assert(math.ult(-2,-1) and not math.ult(-1,-1) and math.ult(0,-1))",
        1,
        fuel=8192,
    )
    check("wide-max-add", "assert(math.maxinteger+1==math.mininteger)", 1, fuel=8192)
    check("wide-min-sub", "assert(math.mininteger-1==math.maxinteger)", 1, fuel=8192)
    check("wide-min-order", "assert(math.mininteger<0 and 1>math.mininteger)", 1, fuel=8192)
    check("wide-max-order", "assert(math.maxinteger>0 and 0<math.maxinteger)", 1, fuel=8192)
    check("wide-inc", "assert(0x7fff+1==0x8000 and 0x7fff-1==0x7ffe)", 1, fuel=8192)
    check("wide-carry", "assert(0x1ffff+0x20000==0x3ffff and 0x20000-0x1ffff==1)", 1, fuel=8192)
    check("wide-cancel", "assert(0x1234-0x1235==-1)", 1, fuel=8192)
    check("wide-negate", "assert(-1-0xfff==-0x1000)", 1, fuel=8192)
    check("wide-max-wrap", "assert(math.maxinteger+math.maxinteger==-2)", 1, fuel=8192)
    check("wide-min-wrap", "assert(math.mininteger+math.mininteger==0)", 1, fuel=8192)
    check("unsigned-negative", "assert(not math.ult(-1,1))", 1, fuel=8192)
    check("infinity", "assert(1/0==math.huge and -1/0==-math.huge and 0/0~=0/0)", 1, fuel=8192)
    check(
        "nonfinite-type",
        'assert(math.type(0/0)=="float" and math.type(1/0)=="float")',
        1,
        fuel=8192,
    )
    check("infinity-order", 'assert(type(1/0)=="number" and 1/0>800 and not(-1/0>0))', 1, fuel=8192)
    check(
        "math-type-other",
        'assert(math.type({})==nil and math.type("abc".."def")==nil)',
        1,
        fuel=8192,
    )
    check(
        "raise-none",
        'local a,b=pcall(function() error() end) assert(not a and b=="<no error object>")',
        1,
        fuel=8192,
    )
    check(
        "raise-level",
        'local a,b=pcall(function() local a=2 if a==2 then error("err",0) end end) assert(not a and b=="err")',
        1,
        fuel=8192,
    )
    check(
        "raise-number",
        "local x,y=pcall(function() error(45) end) assert(not x and y==45)",
        1,
        fuel=8192,
    )
    check(
        "raise-nested",
        "local a,b=pcall(function() local function g() error(4) end g() end) assert(not a and b==4)",
        1,
        fuel=8192,
    )
    check("unsigned-wrong", "assert(math.ult(-1,1))", 0, status=FAILED, fuel=8192)
    check("nan-wrong", "local n=0/0 assert(n==n)", 0, status=FAILED)
    check("wide-carry-wrong", "assert(0x1ffff+0x20000==0x40000)", 0, status=FAILED, fuel=8192)
    check(
        "pcall-wrong",
        "local x,y=pcall(function() error(45) end) assert(not x and y==46)",
        0,
        status=FAILED,
    )
    check(
        "chained-statement",
        "local x=0 local function f() return function() x=x+3 end end f()() assert(x==3)",
        1,
    )
    check(
        "chained-statement-invalid", "if false then f()(,) end", 0, "syntax.error.operand", REJECTED
    )
    check("empty-paren", "if false then () end", 0, "syntax.error.operand", REJECTED)
    check(
        "generic-bindings",
        "local p,a=pairs,assert global none for k,v in p({7}) do a(k==1 and v==7) end",
        1,
        fuel=8192,
    )
    check(
        "generic-scope",
        "local p,a=pairs,assert global none for k,v in p({7}) do a(k==1) end a(v)",
        0,
        "syntax.error.global",
        REJECTED,
    )
    check("pattern-control", "assert(string.match('ab--ab','a.-b')=='ab--ab')", 0, status=FAILED)
    check("pattern-generated", "local p='%d'..'+' assert(string.match('ab63cd',p)=='63')", 1)
    check(
        "pattern-plain", "assert(string.find('a.b','.',1,true)==2 and string.find('a.b','.')==1)", 1
    )
    check("pattern-negative-start", "assert(string.match('a52','^%d+',-2)=='52')", 1)
    check(
        "pattern-capture",
        "local a,b,c=string.find('x42','(%d+)') assert(a==2 and b==3 and c=='42')",
        1,
    )
    check(
        "pattern-error-control",
        "local ok,why=pcall(string.find,'x','[x') assert(not ok and string.find(why,'missing'))",
        1,
        fuel=8192,
    )
    check(
        "pattern-error-wrong",
        "local ok,why=pcall(string.find,'x','[x') assert(not ok and string.find(why,'unfinished'))",
        0,
        status=FAILED,
        fuel=8192,
    )
    check("wrong-sub", "assert(string.sub('abc',2)=='a')", 0, status=FAILED)
    check("wrong-order", "assert(-1.1 > -1)", 0, status=FAILED)
    check("wrong-unpack", "local a,b=table.unpack({3,6}) assert(b==5)", 0, status=FAILED)
    check("wrong-math", "assert(math.min(-7,1)==1)", 0, status=FAILED)
    check("long-brackets", 'local s=[[hello]] --[=[ if false ]=] assert(s=="hello")', 1)
    check(
        "metacases-0",
        "local t={} local mt={} assert(setmetatable(t,mt)==t) assert(getmetatable(t)==mt)",
        2,
    )
    check(
        "metacases-1",
        'local a={name="YES"} setmetatable(a,{__tostring=function(o) return o.name end}) assert(tostring(a)=="YES")',
        1,
    )
    check("metacases-2", 'local ok,msg=pcall(error,"fail") assert(not ok and msg=="fail")', 1)
    check("metacases-3", "local ok,v=pcall(function(x) return x+1 end,5) assert(ok and v==6)", 1)
    check(
        "metacases-4",
        "local function fact(n) if n==0 then return 1 else return n*fact(n-1) end end assert(fact(5)==120)",
        1,
    )
    check(
        "cocases-0",
        'local main,ismain=coroutine.running() assert(type(main)=="thread" and ismain) assert(not coroutine.resume(main)) assert(not coroutine.isyieldable(main) and not coroutine.isyieldable()) assert(not pcall(coroutine.yield))',
        4,
    )
    check(
        "cocases-1",
        'local t=coroutine.create(function() return 7 end) assert(type(t)=="thread") assert(coroutine.status(t)=="suspended") local ok,n=coroutine.resume(t) assert(ok and n==7) assert(coroutine.status(t)=="dead")',
        4,
    )
    check(
        "cocases-2",
        "local t=coroutine.create(function() local a=4 coroutine.yield(a) a=a+5 return a end) local ok,n=coroutine.resume(t) assert(ok and n==4) local ok,b=coroutine.resume(t) assert(ok and b==9)",
        2,
    )
    check(
        "cocases-3",
        'local t=coroutine.create(function() local self,main=coroutine.running() assert(not main and coroutine.isyieldable() and coroutine.status(self)=="running") return 3 end) assert(coroutine.resume(t))',
        2,
    )
    check(
        "wrong-meta",
        excerpt("events", 24, 31).replace(b'== "NAME"', b'== "name"'),
        1,
        status=FAILED,
    )
    check(
        "wrong-thread",
        "local t=coroutine.create(function() coroutine.yield(2) return 7 end) local ok,n=coroutine.resume(t) assert(n==7)",
        0,
        status=FAILED,
    )
    check("wrong-find", "local a,b=string.find('xyz','yz') assert(a==2 and b==2)", 0, status=FAILED)
    check("wrong-recursion", excerpt("calls", 27, 38).replace(b"120", b"121"), 0, status=FAILED)
    check("wrong-pcall", "assert(pcall(error,'no'))", 0, status=FAILED)
    check(
        "wrong-unselected",
        "if true then assert(true) else local a={1",
        0,
        "syntax.error.table",
        REJECTED,
    )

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
    )
    return cases


def matrix(workers=1):
    (ROOT / "chunks").mkdir(parents=True, exist_ok=True)
    cases = cases_by_name()
    if workers == 1:
        records = [case() for case in cases.values()]
    else:
        # Start high-budget cases early. Each worker writes distinct raw
        # glyphs, while the summary and first failure retain source order.
        schedule = sorted(cases, key=lambda k: -cases[k].keywords.get("fuel", 0))
        with ProcessPoolExecutor(workers) as pool:
            jobs = {k: pool.submit(cases[k]) for k in schedule}
            records = [jobs[k].result() for k in cases]
    dump(
        "chunks.json",
        {"harfbuzz": hb.version_string(), "font_sha256": sha(FONT), "records": records},
    )
    print(len(records), "independent raw chunks")
    for record in records:
        if record["official"]:
            print(record["name"], record["syntax"], record["status"], record["trace"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1)
    matrix(parser.parse_args().workers)
