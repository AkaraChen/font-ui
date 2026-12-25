"""Differential test for simultaneous binding and callable local values."""

import json
import re
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite/parallel")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
suite = Path("dist/complete/suite/all.lua").read_text().splitlines()


def check(name, code, passed, stdout, failed=None):
    path = OUT / (name + ".lua")
    path.write_text("global <const> *\n" + code + "\n")
    data = path.with_suffix(".json")
    result = shape(path, FACE, data)
    detail = json.loads(data.read_text())
    native = subprocess.run(
        ["dist/complete/src/lua", path], capture_output=True, text=True, check=False
    )
    instrumented = subprocess.run(
        ["dist/complete/src/lua", "tests/count_assertions.lua", path],
        capture_output=True,
        text=True,
        check=False,
    )
    count = int(re.search(r"passed (\d+)", instrumented.stderr)[1])
    assert instrumented.stdout == native.stdout and instrumented.returncode == native.returncode
    match = re.search(r":(\d+): assertion failed!", native.stderr)
    print(
        name,
        "CLI",
        native.returncode,
        repr(native.stdout),
        "line",
        match and match[1],
        "returned asserts",
        count,
        "font",
        result,
        "passed",
        detail["assertions_passed"],
    )
    assert native.returncode == int(bool(failed)) and (int(match[1]) if match else None) == failed
    assert result == ("completed" if not failed else "assertion failed"), detail
    assert detail["stdout"] == native.stdout == stdout, detail
    assert detail["assertions_passed"] == passed == count and detail.get("line") == failed, detail


check("swap", "local assert, print = print, assert\nassert(false)\nprint(false)", 0, "false\n", 4)
check(
    "reverse",
    "local print, assert = assert, print\nprint(true)\nassert(false)\nprint(false)",
    1,
    "false\n",
    5,
)
check("normal", "local assert, print = assert, print\nassert(false)\nprint(false)", 0, "", 3)
check("ordinary", "local p, q = print, assert\np(false)\nq(false)", 0, "false\n", 4)
check("opposite", "local p, q = assert, print\np(true)\nq(7)\np(nil)", 1, "7\n", 5)
check("values", "local x = 7\nlocal x, y = 2, x\nassert(y==7)\nprint(x)", 1, "2\n")
check(
    "eight",
    "global T\n"
    + "\n".join(suite[86:88])
    + """
assert(T==nil)
assert(format==string.format)
assert(floor~=format)
assert(unpack==table.unpack)
assert(write==io.write)
assert(type~=print)
print(5)
assert(false)""",
    6,
    "5\n",
    12,
)
check("fn-prec", "local a,b = print, assert\nassert(not a == b)", 0, "", 3)
check(
    "fn-chain",
    "local a,b = print, assert\nassert(a == print and not false or false)\nassert(b == nil or false)",
    1,
    "",
    4,
)
check("both-call", "local x,y = print,print\nx(false)\ny(true)", 0, "false\ntrue\n")
check("earlier", "local x=7\nlocal y=8\nlocal x,y=y,x\nprint(x)\nprint(y)", 0, "8\n7\n")
