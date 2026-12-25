"""Call scaled branches on both sides of integer and fractional boundaries."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite/division")
FACE = Path("web/fonts/LuaUI.ttf")
OUT.mkdir(parents=True, exist_ok=True)


def check(name, program, args, supported=True):
    path = OUT / (name + ".lua")
    data = path.with_suffix(".json")
    path.write_text(program + "\n" + "".join(f"print(F({v}))\n" for v in args))
    result = shape(path, FACE, data)
    actual = json.loads(data.read_text())
    native = subprocess.check_output(["dist/complete/src/lua", path], text=True)
    path.with_suffix(".txt").write_text(native)
    if supported:
        assert result == "completed" and native == actual["stdout"], (path, native, actual)
    else:
        assert result == "incomplete" and not actual["stdout"], (path, native, actual)


def division():
    for scale in [10, 100, 1000]:
        base = f"local function F(n) if n < 17 then return n else n=n/{scale} "
        check(
            f"plain-{scale}",
            base + "return n end end",
            [0, 16, 17, 100, 1000, 1234, 10000, 9999999],
        )
        for op, label in [("<", "lt"), (">", "gt"), ("==", "eq"), ("~=", "ne")]:
            for i, arms in enumerate([("7", "n"), ("n", "false"), ("true", "3")]):
                first, second = arms
                code = base + f"if n {op} 10 then return {first} else return {second} end end end"
                check(
                    f"nested-{scale}-{label}-{i}",
                    code,
                    [0, 16, 17, 10 * scale - 1, 10 * scale, 10 * scale + 1, 1234567, 9999999],
                )
    limited = "local function F(n) if n < 17 then return n else n=n/{} return n end end"
    for divisor in [1, 2, 0, 10000, "10.1"]:
        check(f"bad-{divisor}", limited.format(divisor), [18], False)
    check("bad-binding", limited.format(10).replace("n=n", "x=n"), [18], False)


if __name__ == "__main__":
    division()
