"""Supply raw entropy only. Compare the returned seed to an external oracle."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

out = Path("test-results/suite")
out.mkdir(parents=True, exist_ok=True)
source = out / "seed.lua"
source.write_text("local x, y = math.randomseed()\n")
face = Path("web/fonts/LuaUI.ttf")
for a, b in [(0, 0), (1007, 17), (3212510771, 4294967295), (12345678, 7777)]:
    path = out / f"seed-{a}.json"
    assert shape(source, face, path, (a, b)) == "completed"
    words = json.loads(path.read_text())["state_and_seeds"]
    # Independent reference, only after the actual shaping call. The first
    # value from Lua's initialized generator is randomseed's second seed.
    native = int(
        subprocess.check_output(
            ["dist/complete/src/lua", "-e", f"math.randomseed({a}) print(math.random(0))"]
        )
    )
    assert words[4:] == [b, native % (1 << 64)]
    for name, args in [("forward", "x,y"), ("reverse", "y,x"), ("repeat", "y,y")]:
        case = out / f"format-{a}-{name}.lua"
        output = case.with_suffix(".json")
        case.write_text(
            source.read_text() + 'print(string.format("Numbers %d and %d!", ' + args + "))\n"
        )
        assert shape(case, face, output, (a, b)) == "completed"
        expected = subprocess.check_output(
            [
                "dist/complete/src/lua",
                "-e",
                f"math.randomseed({a}) local x, y = {b}, math.random(0) "
                + 'print(string.format("Numbers %d and %d!", '
                + args
                + "))",
            ],
            text=True,
        )
        assert json.loads(output.read_text())["stdout"] == expected, expected
for name, tail in [
    ("unknown", 'print(string.format("%d %d", x,z))'),
    ("twice", 'print(string.format("%d %d", x,y))\n' * 2),
    ("reseed", "local u,v = math.randomseed()"),
]:
    case = out / f"bad-{name}.lua"
    case.write_text(source.read_text() + tail)
    assert shape(case, face, case.with_suffix(".json"), (1007, 17)) == "incomplete"
