"""Differential checks. No native return value is passed to the font."""

import itertools
import subprocess
from pathlib import Path

import uharfbuzz as hb
from font_suite import shape

out = Path("test-results/suite/precedence")
out.mkdir(parents=True, exist_ok=True)
cases = {
    "eq": "assert(false == nil or false)",
    "not": "assert(not false or true)",
    "local": "local x = false assert(x == nil or false)",
    "global": "global <const> * global x x = false assert(x == nil or false)",
    "mixed": "assert(false or true and false)",
    "chained": "assert(false == nil == false == true)",
    "chain-negative": "assert(false == nil == false == false)",
    "truth": "assert(not nil and 0 or false)",
    "double": "assert(not not false == nil or not true)",
    "fields": "global <const> * global foo foo = nil or false == nil assert(foo == false)",
}
for name, source in cases.items():
    path = out / (name + ".lua")
    path.write_text(source + "\n")
    native = subprocess.run(["dist/complete/src/lua", path], capture_output=True, check=False)
    assert native.returncode == 0 or b"assertion failed!" in native.stderr
    result = shape(path, Path("web/fonts/LuaUI.ttf"), out / (name + ".json"))
    code = {"completed": 0, "assertion failed": 1, "incomplete": 2}[result]
    print(name, source, "native", native.returncode, "font", code)
    assert code == native.returncode
ops = ["==", "~=", "and", "or"]
vs = ["false", "nil", "true", "0", "not false", "not nil", "not true"]
srcs = [
    "assert(" + a + " " + op1 + " " + b + " " + op2 + " " + c + ")"
    for op1, op2 in itertools.product(ops, repeat=2)
    for a, b, c in itertools.product(vs, repeat=3)
]
out = subprocess.check_output(
    [
        "dist/complete/src/lua",
        "-e",
        "for s in io.lines() do local f=assert(load(s)); print((pcall(f))) end",
    ],
    input="\n".join(srcs),
    text=True,
)
f = hb.Font(hb.Face(Path("web/fonts/LuaUI.ttf").read_bytes()))
n = 0
for s, expected in zip(srcs, out.splitlines(), strict=True):
    b = hb.Buffer()
    b.add_str(s)
    b.guess_segment_properties()
    hb.shape(f, b)
    g = [f.glyph_to_string(v.codepoint) for v in b.glyph_infos]
    obs = "true" if "complete" in g else "false" if "assertionFailed" in g else "unknown"
    if obs != expected:
        n += 1
        if n < 12:
            print(s, expected, obs)
print(len(srcs), "compared", n, "differences")
assert n == 0
