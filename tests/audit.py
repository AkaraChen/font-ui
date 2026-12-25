"""Audit the unmodified 5.5.1 suite, including messages printed before final OK."""

from pathlib import Path
import re

OUT = Path("test-results")
# all.lua uses olddofile for strings and literals (no FILE banner).
banners = """main gc db calls tpack attrib gengc locals constructs code big cstack
nextvar pm utf8 api memerr events vararg closure coroutine goto errors math sort
bitwise verybig files""".split()
skips = [
    "userdata GC tests",
    "'pushfstring' tests",
    "external strings tests",
    "some generational tests",
    "opcode tests",
    "tests for table sizes",
    "tests for table library on non-tables",
    "API tests",
    "memory error tests",
    "tests for userdata",
    "coroutine API tests",
    "coroutine API tests",
    "tests for messages in C",
]
expected = {
    "complete": ["testC not active: skipping " + s for s in skips],
    "internal": ["modifiers for format '%a' not available"],
    "internal-c99": [],
}
for mode, allowed in expected.items():
    log = (OUT / f"{mode}.log").read_text()
    assert re.findall(r"FILE '(\w+)\.lua'", log) == banners
    for marker in [
        "Lua 5.5.1",
        "pt_BR",
        "'collate' locale set to 'pt_BR.iso88591'",
        "'ctype' locale set to 'pt_BR.iso88591'",
        "testing strings and string library",
        "testing scanner",
        "testing external strings",
        "testing large programs",
        "testing bitwise library",
        "testing large files",
        "testing date/time",
        "final OK !!!",
    ]:
        assert marker in log, (mode, marker)
    if mode != "complete":
        for marker in [
            "testC\tfunction",
            "testing C API",
            "testing memory-allocation errors",
            "testing code generation",
            "testing failed write",
        ]:
            assert marker in log, (mode, marker)
        assert log.count("testing coroutine API") == 2
    else:
        assert "testC\tnil" in log
    notices = re.findall(r">>> (.*?) <<<", log)
    assert notices == allowed + ["closing state"], (mode, notices)
    assert "no daylight saving information" not in log and "locale not found" not in log
    assert "skipping file tests" not in log and "stack traceback:" not in log
    assert ("#tests not performed" in log) == (mode == "internal")
    heavy = (OUT / f"{mode}-heavy.log").read_text()
    assert "not enough memory" in heavy and heavy.strip().endswith("OK")
    print(f"{mode}: {len(banners)} FILE + strings + literals, {len(allowed)} skips")
    for item in allowed:
        print("  " + item)
