"""Returned functions and direct nested calls through the same file shaper."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")


def run(name, program, passed):
    path = OUT / (name + ".lua")
    data = path.with_suffix(".json")
    path.write_text(program + "\n")
    result = shape(path, FACE, data)
    detail = json.loads(data.read_text())
    native = subprocess.run(
        ["dist/complete/src/lua", path], capture_output=True, text=True, check=False
    )
    print(name, native.returncode, repr(native.stdout), result, detail["assertions_passed"])
    assert native.returncode == 0 or "assertion failed!" in native.stderr
    assert result == ("completed" if native.returncode == 0 else "assertion failed"), detail
    assert detail["stdout"] == native.stdout, detail
    assert detail["assertions_passed"] == passed


closure = """local function F(x)
  local function G(y) return x end
  return G
end
local a=F(1)
local b=F(5)
print(a(2))
print(b(2))
assert(a(0)==1)
assert(b(0)==5)"""
run("nested", closure, 2)
run("nested-shadow", closure.replace("G(y)", "G(x)"), 0)
run("nested-capture", closure.replace("return x", "return y"), 0)
run(
    "nested-direct",
    "local function outer(x) local function inner(y) return y end return inner(x) end assert(outer(9)==9)",
    1,
)
run(
    "nested-const",
    "local function f(n) local function g(m) return n end return g(7) end print(f(5)) assert(f(false))",
    0,
)
run(
    "nested-immediate",
    "local function f(x) local function g(y) return x end return g end assert(f(true)(false))",
    1,
)
run(
    "nested-literal",
    "local function f(m) local function inner(n) return 7 end return inner end print(f(nil)(false))",
    0,
)
run(
    "identity",
    "local function identity(x) return x end assert(identity(2)==2) assert(identity(nil))",
    1,
)

collision = OUT / "alias-inner.lua"
collision.write_text("""local function f(x)
  local function x(y) return x end
  return x
end
assert(f(1)(0)==1)
""")
native = subprocess.run(["dist/complete/src/lua", collision], capture_output=True, check=False)
assert native.returncode == 1 and b"assertion failed!" in native.stderr
assert shape(collision, FACE, collision.with_suffix(".json")) == "incomplete"
