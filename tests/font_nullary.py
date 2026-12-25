"""A selected branch closes over a scalar and returns it on invocation."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite/nullary")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
for condition, expected in [("true", 7), ("false", 3)]:
    for n in [7, 3]:
        code = f"""local readValue
if {condition} then
  local currentMax=7
  readValue=function () return currentMax end
else
  readValue=function () return 3 end
end
print(readValue())
assert(readValue()=={n})
"""
        path = OUT / f"{condition}-{n}.lua"
        path.write_text(code)
        data = path.with_suffix(".json")
        result = shape(path, FACE, data)
        actual = json.loads(data.read_text())
        native = subprocess.run(
            ["dist/complete/src/lua", path], capture_output=True, text=True, check=False
        )
        assert actual["stdout"] == native.stdout == f"{expected}\n" and actual[
            "exit"
        ] == native.returncode == int(n != expected), actual
        if n != expected:
            assert actual["line"] == 9 and ":9: assertion failed!" in native.stderr
