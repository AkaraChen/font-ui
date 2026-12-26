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


def labels():
    original = Path("dist/complete/suite/all.lua").read_text().splitlines()
    # Lines 91-104 verbatim. The real entry defines the function; these
    # extra call sites exercise the saved code in independent chunks.
    program = "local p,format = print,string.format\n" + "\n".join(original[90:104])
    args = [0, 999, 1000, 1001, 1300, 999999, 1000000, 1000009, 1000011, 1234567, 9999999]
    check("original", program, args)
    altered = program.replace("1000", "100").replace('"K"', '" low"').replace('"M"', '" high"')
    check("alter", altered, [99, 100, 102, 9999, 10000, 11000, 11999])
    for i, offset in enumerate(["0.0", "0.04999", "0.05001", "0.44999", "1.26", "9.99999"]):
        # Independent thresholds, assignment and expression divisors.
        custom = (
            program.replace("round", "scale")
            .replace("0.04999", offset)
            .replace("m < 1000", "m < 47", 1)
            .replace("m < 1000", "m > 123")
            .replace("m / 1000", "m / 100")
            .replace("m/1000", "m/10")
            .replace('"K"', '"value!?"')
            .replace('"M"', '""')
        )
        check(f"custom-{i}", custom, [0, 46, 47, 1000, 1100, 12300, 12301, 99998, 9999998])
        if offset == "1.26":
            check("tie-after-add", custom, [99999], False)
    check("tie", program, [1000010], False)
    check("long-label", program.replace('"K"', '"123456789"'), [1000], False)
    check("other-binding", program.replace("round(m)..", "round(7).."), [1001], False)
    check("other-divisor", program.replace("m/1000", "m/3"), [1234567], False)


if __name__ == "__main__":
    division()
    labels()
