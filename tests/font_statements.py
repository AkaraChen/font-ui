"""Small independent statements. Test expectations are not part of font input."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")


def check(name, source, status, stdout=""):
    path = OUT / (name + ".lua")
    data = OUT / (name + ".json")
    path.write_text(source)
    result = shape(path, FACE, data)
    detail = json.loads(data.read_text())
    assert result == status, detail
    assert detail["stdout"] == stdout, detail


check(
    "version",
    'local expected="Lua 5.5" if _VERSION ~= expected then assert(false) end assert(true)',
    "completed",
)
check(
    "version-change",
    'local expected="Lua 5.6" if _VERSION ~= expected then assert(false) end assert(true)',
    "assertion failed",
)
check("locals", "local x = 1 local y = 2 assert(y ~= x) assert(x == 1)", "completed")
check(
    "fields",
    """global <const> *
global x, foo
_G.copy = arg
assert(_G.copy == arg)
x = rawget(_G, "x") or false
assert(x == false)
foo = 7
assert(rawget(_G, "foo") == 7)
""",
    "completed",
)
check(
    "else",
    """
global <const> *
global x
local active = false
if active then x = true else x = rawget(_G, "x") end
assert(x == nil)
""",
    "completed",
)
check(
    "non-nil",
    """
global <const> *
global flag
flag = 0
assert(rawget(_G, "flag") == nil)
""",
    "assertion failed",
)
check(
    "quotes",
    '#! example\n-- header\n--[=[\ncomment\n]=]\nprint("Here\\n\\t--ok")',
    "completed",
    "Here\n\t--ok\n",
)
check("length", "-- " + "x" * 8192 + "\nassert(not not 0)", "completed")
check("unsupported", "assert(true)\nunknown()\nassert(false)", "incomplete")
check("block", 'do print("hi" .. "!" .. "\\n") end', "completed", "hi!\n\n")
check("unclosed", "do assert(true)", "incomplete")
check("path-bad", 'print("x" .. package.cpath)', "incomplete")
for name, source in [
    ("path-only", "print(package.path)"),
    ("path-joined", 'print("[" .. package.path .. "] " .. package.path)'),
    ("path-suite", Path("dist/complete/suite/all.lua").read_text().splitlines()[64]),
]:
    expected = subprocess.check_output(["dist/complete/src/lua", "-E", "-e", source], text=True)
    check(name, source, "completed", expected)

# Compare clock reads and chained local aliases against native Lua with the
# same frozen OS interface. The font receives only the two raw readings.
for cpu, wall in [(0, 0), (12, 4294967295), (1001203, 1798214400)]:
    path = OUT / f"clock-{cpu}.lua"
    path.write_text("""local y = os.clock()
local b = y
local a = b
local x = os.time()
print(a) print(x) print(os.clock())
assert(a == y)
""")
    data = path.with_suffix(".json")
    assert shape(path, FACE, data, clocks=(cpu, wall)) == "completed"
    expected = subprocess.check_output(
        [
            "dist/complete/src/lua",
            "-e",
            f"os.clock = function() return {cpu}.0 end os.time = function() return {wall} end",
            path,
        ],
        text=True,
    )
    assert json.loads(data.read_text())["stdout"] == expected
check("clock-missing", "local now = os.clock() assert(now)", "incomplete")
path = OUT / "clock-false.lua"
path.write_text("local old = os.time() local new = old assert(old ~= new)")
assert shape(path, FACE, path.with_suffix(".json"), clocks=(0, 100)) == "assertion failed"

check("block-nested", "do do if true then assert(0) end end end", "completed")
check("block-false", "do do if true then assert(false) end end end", "assertion failed")
check("block-prefix", "do if false then dofile('other') end assert(true) end", "completed")
check("block-keyword", "do if false then iffy() ending() functionName() end end", "completed")
check("block-broken", "do do assert(true) end", "incomplete")
check(
    "table", "local a={} local b={} local c=a assert(a~=b) assert(c==a) assert(#c==0)", "completed"
)
check("table-same", "local a={} local b={} assert(a==b)", "assertion failed")
check("table-length", "do local list={} assert(#list == 1) end", "assertion failed")
check("table-overflow", "local a={} local b={} local c={} local d={} local e={}", "incomplete")
