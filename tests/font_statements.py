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
