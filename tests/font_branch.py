"""Call either return path at and around decimal boundaries."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite/branches")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
failures = []
for op, label in [("<", "lt"), (">", "gt"), ("==", "eq"), ("~=", "ne")]:
    for k in (0, 1, 7, 10, 37, 99, 100, 999, 1000, 1234, 9999):
        for i, (a, b) in enumerate([("n", "7"), ("3", "n"), ("false", "true")]):
            args = sorted(
                {
                    0,
                    1,
                    9,
                    10,
                    99,
                    100,
                    101,
                    999,
                    1000,
                    1001,
                    9999,
                    max(0, k - 1),
                    k,
                    min(9999, k + 1),
                }
            )
            program = f"local function F(n) if n {op} {k} then return {a} else return {b} end end\n"
            program += "".join(f"print(F({v}))\n" for v in args)
            source = OUT / f"{label}-{k}-{i}.lua"
            source.write_text(program)
            data = source.with_suffix(".json")
            status = shape(source, FACE, data)
            actual = json.loads(data.read_text())
            expected = subprocess.check_output(["dist/complete/src/lua", source], text=True)
            if actual["stdout"] != expected or status != "completed":
                failures.append((source.name, status, actual["stdout"], expected))
print("branch differences", len(failures), failures[:3])
assert not failures
for value in ["99999999", "false", "1.5"]:
    path = OUT / "unsupported.lua"
    path.write_text(
        f"local function f(n) if n < 2 then return n else return false end end print(f({value}))"
    )
    assert shape(path, FACE, path.with_suffix(".json")) == "incomplete"

source = OUT / "zero.lua"
source.write_text("print(0005) print(0000) print(0101) print(10)")
data = source.with_suffix(".json")
assert shape(source, FACE, data) == "completed"
assert json.loads(data.read_text())["stdout"] == subprocess.check_output(
    ["dist/complete/src/lua", source], text=True
)
