"""Call-site side effects, scope barriers and the original locale assertion."""

import json
import subprocess
from pathlib import Path

from font_suite import shape

OUT = Path("test-results/suite")
OUT.mkdir(parents=True, exist_ok=True)
FACE = Path("web/fonts/LuaUI.ttf")
suite = Path("dist/complete/suite/all.lua").read_text().splitlines()


def check(name, code, *, unsupported=False):
    path = OUT / (name + ".lua")
    path.write_text("global <const> *\n" + code + "\n")
    data = path.with_suffix(".json")
    result = shape(path, FACE, data)
    detail = json.loads(data.read_text())
    native = subprocess.run(["dist/complete/src/lua", path], capture_output=True, text=True, check=False)
    print(name, "CLI", native.returncode, "font", result)
    if unsupported:
        assert result == "incomplete", detail
    else:
        assert native.returncode == 0 or "assertion failed!" in native.stderr, native.stderr
        assert result == ("completed" if native.returncode == 0 else "assertion failed"), detail
        assert detail["stdout"] == native.stdout, detail
    return detail


check("defer", "global function f(x) assert(false) end assert(f ~= nil)")
check("repeat", "global function show(y) print(y) end show(2) show(nil) show(true)")
failure = check("second-call", "global function check(x) assert(x) end\ncheck(true)\ncheck(false)")
assert failure["line"] == 4 and failure["assertions_passed"] == 1
check("capture", "local x=1 global function f(z) assert(x==z) end f(1) f(2)")
check("shadow", "local x=1 global function f(z) assert(x==z) end local x=2 f(2)", unsupported=True)
check("guard", "global function f(x) if not x then assert(false) end end f(true) f(nil)")
check("bad-body", "global function f(x) 1 1 end", unsupported=True)
check(
    "bad-prefix", "unknown() global function f(x) assert(false) end assert(true)", unsupported=True
)
check("bad-call", "global function f(x) assert(x) end f(1,2)", unsupported=True)
check("locale", suite[84])
check("locale-alt", 'local x=os.setlocale("POSIX") assert(x=="C") print(os.setlocale(nil))')
check("locale-false", 'assert(os.setlocale"C" ~= "C")')
check("locale-unknown", 'assert(os.setlocale("unknown"))', unsupported=True)
