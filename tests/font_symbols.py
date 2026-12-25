"""Names are resolved by spelling, including keyword prefixes and length."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite/symbols")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
original = Path("dist/complete/suite/all.lua").read_text().splitlines()


def check(name, code, status="completed"):
    source = OUT / (name + ".lua")
    data = source.with_suffix(".json")
    source.write_text(code + "\n")
    result = shape(source, FACE, data)
    detail = json.loads(data.read_text())
    native = subprocess.run(
        ["dist/complete/src/lua", source], capture_output=True, text=True, check=False
    )
    assert native.returncode == int(status == "assertion failed")
    expected = "" if status == "incomplete" else native.stdout
    assert result == status and detail["stdout"] == expected, (
        name,
        result,
        native.stdout,
        detail["glyphs"][:55],
    )


check("decl", "\n".join(original[105:108]) + "\nassert(Cstacklevel==nil) print(showmem)")
check("bare", "local r print(r) assert(not r)")
check(
    "alias", "local abcdefghij01=7 local afterOne=abcdefghij01 print(afterOne) assert(afterOne==7)"
)
check(
    "prefix",
    "local doSomething=1 local doSome=2 local doSome1=3 local doSomething2 print(doSome) print(doSomething2) print(doSomething) print(doSome1)",
)
check("repeated", "local recheck local recheck=2 assert(recheck==2) print(recheck)")
check(
    "case",
    "local color=1 local Color=3 local colOr=5 assert(Color==3) assert(colOr==color)",
    "assertion failed",
)
check("digits", "local _9x=2 local _9X=7 assert(_9x~=_9X) print(_9X)")
check(
    "function",
    "local function plusLimit(q) if q > 7 then return 1 else return q end end print(plusLimit(8))",
)
check(
    "capture",
    "local function outside(r) local function inside(s) return r end return inside end local captured=outside(3) print(captured(7))",
)
check("long", "local abcdefghijklm=7 print(abcdefghijklm)", "incomplete")
check("full", "local zz local zy local zx local zw local zv print(zz)", "incomplete")

check(
    "scope",
    "local shadow=2 if true then local shadow=3 assert(shadow==3) assert(shadow~=2) end print(shadow)",
)
check(
    "scope-else",
    "local smaller=4 if false then local smaller=7 assert(false) else local smaller=9 assert(smaller==9) end print(smaller)",
)
check(
    "scope-empty",
    "if false then local nope else local emptySlot assert(emptySlot==nil) end assert(true)",
)
check(
    "scope-failed",
    "local keep=2 if true then local keep=7 assert(keep==2) end print(keep)",
    "assertion failed",
)
