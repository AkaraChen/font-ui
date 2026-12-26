"""Negative controls on copies of an actual complete-mode transcript.

Usage: python shaper/test_inventory.py path/to/slice-32768/complete
The original evidence and the font's inputs are never modified.
"""

import json
import sys
from pathlib import Path

from inventory import NO_TEST_C, inventory


def check(directory):
    results = json.loads((directory / "results.json").read_text())
    log = (directory / "entry.log").read_text()

    def audit(text):
        return inventory(results["entry"], results["testC"]["lua_status"], text, "complete")

    actual = audit(log)
    assert not actual["gaps"], actual["gaps"]
    assert actual["skips"] == NO_TEST_C
    assert actual["files"]["code.lua"]["coverage"] == "skipped"
    assert actual["files"]["gc.lua"]["coverage"] == "partial"
    assert actual["files"]["goto.lua"]["coverage"] == "assertions observed"
    assert actual["files"]["verybig.lua"]["coverage"] == "assertions observed"
    checks = [
        "origin reload @goto.lua",
        "root enter @code.lua",
        "root return @verybig.lua",
        "root return @stdin",
        "print final OK !!!",
        "testing large programs",
    ]
    for marker in checks:
        changed = log.replace(marker, "[removed]", 1)
        assert changed != log and audit(changed)["gaps"], marker

    # Drop each occurrence separately. The summary alone cannot prove a skip
    # occurred in the expected file, or vice versa.
    message = NO_TEST_C[4][1]
    assert log.count(message) == 2
    for pos in (log.index(message), log.rindex(message)):
        changed = log[:pos] + "[changed]" + log[pos + len(message) :]
        assert audit(changed)["gaps"]
    print("Transcript audit rejected all eight missing or altered observations.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
