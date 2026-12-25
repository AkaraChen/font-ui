"""Small non-tie fixed-point cases, run against unmodified Lua string.format."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
program = """local function outer(x)
  local function scale(n)
    n = n + OFFSET
    return FORMAT("%.1f", n)
  end
  return scale(x)
end
""" + "".join(f"print(outer({i}))\n" for i in range(10))
for i, offset in enumerate(
    ["0.04999", "0.05001", "0.1", "1.26", "3.899", "9.99999", "0.05", "0.05000", "0.123456"]
):
    alias = i % 2 == 1
    code = program.replace("OFFSET", offset).replace(
        "FORMAT", "format" if alias else "string.format"
    )
    if alias:
        code = "local p,format = print,string.format\n" + code
    source = OUT / ("offset-" + offset + ".lua")
    data = source.with_suffix(".json")
    source.write_text(code)
    result = shape(source, FACE, data)
    detail = json.loads(data.read_text())
    native = subprocess.check_output(["dist/complete/src/lua", source], text=True)
    if i < 6:
        assert result == "completed" and detail["stdout"] == native, detail
    else:
        assert result == "incomplete" and detail["stdout"] == "", detail

# A reference to the outer parameter after the child must remain untouched,
# even if the two parameters have the same spelling.
source = OUT / "offset-shadow.lua"
source.write_text(
    program.replace("OFFSET", "0.04999")
    .replace("FORMAT", "string.format")
    .replace("scale(n)", "scale(x)")
    .replace(" n ", " x ")
    .replace(", n)", ", x)")
)
data = source.with_suffix(".json")
assert shape(source, FACE, data) == "completed"
assert json.loads(data.read_text())["stdout"] == subprocess.check_output(
    ["dist/complete/src/lua", source], text=True
)
