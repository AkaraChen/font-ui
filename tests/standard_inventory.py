"""Audit the entire pinned test archive without a host Lua parser.

Files and physical lines are inventory units, not counts of test cases.
Run every file unchanged and probe every line containing a test anchor.
Only separately reviewed ranges with context earn case-level credit.
"""

import argparse
import gzip
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import uharfbuzz as hb

from standard import ALL, FONT, ROOT, dump, sha, shape

ARCHIVE = Path("dist/tests.tar.gz")
HASH = "da07b543872dc0bb2ff12aabd0c248578d78df3eb6b67efdc537a46d455c7f31"
# Primary subjects, not exclusions. Even files testing host services are
# shaped, and their independent assertions are still available to probe.
SUBJECTS = {
    "all": "driver",
    "api": "C API",
    "attrib": "assignment, equality, tables",
    "big": "compiler limits",
    "bitwise": "bitwise arithmetic",
    "bwcoercion": "bitwise coercion",
    "calls": "functions, calls and load",
    "closure": "closures",
    "code": "compiler and bytecode",
    "constructs": "control flow",
    "coroutine": "coroutines",
    "cstack": "stack limits",
    "db": "debug",
    "errors": "syntax and runtime errors",
    "events": "metamethods",
    "files": "io and os",
    "gc": "garbage collection",
    "gengc": "generational GC",
    "goto": "labels and jumps",
    "heavy": "stress",
    "literals": "lexical syntax",
    "locals": "scope and close",
    "main": "CLI",
    "math": "numbers and math",
    "memerr": "allocation errors",
    "nextvar": "iteration and table",
    "pm": "string patterns",
    "sort": "table.sort",
    "strings": "string and base",
    "tpack": "binary pack",
    "tracegc": "GC helper",
    "utf8": "UTF-8",
    "vararg": "varargs",
    "verybig": "large programs",
}
DEPENDENCIES = {
    "api": "T / testC",
    "code": "T bytecode introspection",
    "db": "debug hooks",
    "cstack": "native stack limits",
    "gc": "collector, T",
    "gengc": "collector, T",
    "files": "filesystem, OS, locale",
    "main": "CLI and processes",
    "memerr": "T allocator",
    "tracegc": "collector",
    "heavy": "large allocations",
}
ANCHORS = (b"assert", b"check", b"load", b"pcall", b"error(", b"test(")


def probe(key, data, features=None):
    try:
        record = shape(data, features=features, lua_bytes=len(data))
    except MemoryError:
        return {"input_sha256": sha(data), "font_sha256": sha(FONT), "status": "budget-or-memory"}
    glyphs = record.pop("glyphs")
    record.pop("output")
    if key:
        path = ROOT / "inventory" / (key + ".json.gz")
        path.write_bytes(gzip.compress(json.dumps(glyphs).encode(), mtime=0))
        record["glyphs"] = str(path.relative_to(ROOT))
    return record


def trace_features(rounds):
    """Select a finite number of the same GSUB interpreter lookups."""
    assert 0 <= rounds < 256
    return {
        "calt": False,
        "TRCE": True,
        **{f"RUN{bit}": True for bit in range(8) if rounds & (1 << bit)},
    }


def checkpoints(name, data):
    # A shaper that runs out of operations discards *all* the glyphs.
    # Run a bounded search for a smaller trace on exactly the same bytes,
    # independent of the program and its results. Do not count the trace
    # as a return, a syntax verdict or coverage for the full input.
    attempts = []
    low, high = 0, 64
    # Resolve the interval down to adjacent pass counts. A coarser
    # search can leave several observable source transitions unrecorded.
    while high - low > 1:
        rounds = (low + high) // 2
        features = trace_features(rounds)
        row = probe(f"{name}.{rounds}", data, features)
        attempts.append({"rounds": rounds, "features": features, **row})
        if "glyphs" in row:
            low = rounds
        else:
            high = rounds
    return attempts


def verify_trace():
    # Calibrate with a counter independent of the official examples.
    # Its first round must still be in the loop. A sufficiently long
    # trace must agree with the default feature, including every glyph.
    from standard import wire

    program = b"local a=0 for i=1,20 do a=a+i end assert(a==210)"
    data = wire(program, None, 8192)
    ref = shape(data, lua_bytes=len(program))
    assert ref["status"] == "chunk-returned" and ref["assertions_passed"] == 1
    for rounds in (0, 1, 15, 128):
        record = shape(data, features=trace_features(rounds), lua_bytes=len(program))
        if rounds < 2:
            assert record["status"] == "incomplete" and not record["assertions_passed"]
            assert record["syntax"] == ("syntax.valid" if rounds else "unknown")
        else:
            assert record["glyphs"] == ref["glyphs"]
        dump(f"inventory/trace-{rounds}.json", record)


def audit(file):
    cases = json.loads((ROOT / "coverage.json").read_text())
    assert cases["font_sha256"] == sha(FONT)
    ranges = {}
    for case in cases["records"]:
        origin = case["origin"]
        if origin["file"] != file.name:
            continue
        for start, end in origin.get("ranges") or [origin["lines"]]:
            for line in range(start, end + 1):
                ranges.setdefault(line, []).append(case["name"])
    data = file.read_bytes()
    # Use Lua source line numbers (LF), including non-UTF-8 payloads.
    lines = [s + b"\n" for s in data.split(b"\n")[:-1]] + (
        [data.split(b"\n")[-1]] if not data.endswith(b"\n") else []
    )
    observations = []
    for line, raw in enumerate(lines, 1):
        row = {"line": line, "sha256": sha(raw)}
        if any(anchor in raw for anchor in ANCHORS):
            # A physical line may be a fragment, a comment, generated
            # code or a negative control. Never infer its expected value.
            row["isolated_probe"] = probe(None, raw)
        # A reviewed slice can cover a payload or setup only. Linking a
        # reviewed case never credits the whole line or adjacent cases.
        row["overlaps_cases"] = ranges.get(line, [])
        row["review"] = (
            "overlap"
            if line in ranges
            else "needs-context"
            if "isolated_probe" in row
            else "not-classified"
        )
        observations.append(row)
    whole = probe(file.name, data)
    outcome = whole["status"]
    if outcome == "chunk-returned":
        if (whole.get("next") or [None])[0] != "src.eof":
            outcome = "early-return"
        elif whole.get("syntax") != "syntax.valid":
            outcome = "unchecked-return"
        else:
            outcome = "validated-return"
    result = {
        "execution": outcome,
        "file": file.name,
        "subject": SUBJECTS[file.stem],
        "external_sections": DEPENDENCIES.get(file.stem),
        "bytes": len(data),
        "lines": len(lines),
        "whole": whole,
        "checkpoints": checkpoints(file.name, data) if outcome == "budget-or-memory" else [],
        "review_by_line": Counter(row["review"] for row in observations),
        "line_probes": Counter(
            row["isolated_probe"]["status"] for row in observations if "isolated_probe" in row
        ),
    }
    dump("inventory/" + file.name + ".json", {**result, "observations": observations})
    print(file.name, result["whole"]["status"], result["whole"].get("next"), flush=True)
    return result


def inventory(workers):
    import tarfile

    assert sha(ARCHIVE.read_bytes()) == HASH
    files = sorted(ALL.parent.glob("*.lua"), key=lambda f: -f.stat().st_size)
    assert {f.stem for f in files} == set(SUBJECTS)
    with tarfile.open(ARCHIVE) as archive:
        originals = {
            Path(m.name).name: archive.extractfile(m).read()
            for m in archive
            if m.isfile() and m.name.endswith(".lua")
        }
    assert originals == {f.name: f.read_bytes() for f in files}
    (ROOT / "inventory").mkdir(parents=True, exist_ok=True)
    verify_trace()
    with ProcessPoolExecutor(workers) as pool:
        results = sorted(pool.map(audit, files), key=lambda row: row["file"])
    summary = {
        "version": "Lua 5.5.1",
        "archive_sha256": HASH,
        "font_sha256": sha(FONT),
        "harfbuzz": hb.version_string(),
        "files": len(results),
        "whole_file_syntax": Counter(row["whole"].get("syntax", "no-glyphs") for row in results),
        "whole_file_outcomes": Counter(row["whole"]["status"] for row in results),
        "whole_file_execution": Counter(row["execution"] for row in results),
        "physical_lines": sum(row["lines"] for row in results),
        "diagnostic_lines": sum(sum(row["line_probes"].values()) for row in results),
        "review_by_line": sum((r["review_by_line"] for r in results), Counter()),
        "unreviewed_lines_count_as_pass": False,
        "total_official_cases": None,
    }
    dump("inventory.json", {**summary, "records": results})
    # Before the streaming format reader, this whole file exhausted the
    # shaper at byte 2105, even though smaller isolated cases passed.
    # Dynamic load now executes the generated operator tests. If the
    # default run exhausts HarfBuzz, still require actual glyph evidence
    # of the same progress from an unpadded prefix of that computation.
    audit_row = next(r for r in results if r["file"] == "constructs.lua")
    control = audit_row["whole"]
    if control["status"] == "budget-or-memory":
        traces = [r for r in audit_row["checkpoints"] if "glyphs" in r]
        assert traces, "no unpadded interpreter trace"
        control = max(traces, key=lambda row: row["rounds"])
        assert control["input_sha256"] == audit_row["whole"]["input_sha256"]
        assert control["font_sha256"] == audit_row["whole"]["font_sha256"]
    assert control.get("syntax") == "syntax.valid", control.get("status")
    assert control["assertions_passed"] >= 25 and control["assertions_failed"] == 0
    assert control["next"][1] >= 2106, control["next"]
    # Also require the normal feature to execute loaded code. Keep
    # the padded run separate from the unchanged archive statistics.
    from standard import wire

    program = ALL.with_name("constructs.lua").read_bytes()
    padded = shape(wire(program, None, 131072), lua_bytes=len(program))
    dump(
        "inventory/constructs-padded.json",
        {
            "source_sha256": sha(program),
            "fuel": 131072,
            **padded,
        },
    )
    assert padded["syntax"] == "syntax.valid"
    assert padded["assertions_passed"] >= 32 and padded["assertions_failed"] == 0
    assert padded["next"][1] > 2106
    print(json.dumps(summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=3)
    inventory(parser.parse_args().workers)
