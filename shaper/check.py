"""Reproduce the two shaper controls and retain the actual suite failures.

This runner never calls a Lua executable. Inputs go to hb_shape_full.
Use --suite to propagate the failure of the official entry to the shell.
"""

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fontTools.ttLib import TTFont
from inventory import PROFILES, inventory, verify_profiles

BASE = Path("dist/shaper")
OUT = Path("test-results/shaper")
ENTRY = Path("dist/complete/suite/all.lua").read_bytes()
SOURCE = Path("shaper/double.lua").read_bytes()
ARGS = argparse.ArgumentParser(description=__doc__)
ARGS.add_argument("--suite", action="store_true")
ARGS.add_argument(
    "--all-profiles",
    action="store_true",
    help="audit complete, stock testC and supplemental testC/C99 together (requires --suite)",
)
ARGS.add_argument("--raster", action="store_true")
ARGS.add_argument("--large", action="store_true", help="use the 512 KiB operand stack build")
ARGS.add_argument(
    "--jobs",
    action="store_true",
    help="use the background CLI font with the larger stack",
)
ARGS.add_argument(
    "--cache",
    type=int,
    choices=(4096, 16384),
    help="use a larger WAMR block address cache",
)
ARGS.add_argument("--deep", action="store_true", help="use an 8192 KiB Wasm operand stack")
ARGS.add_argument("--slice", type=int, help="Lua instructions per shaping call for the suite")
ARGS.add_argument(
    "--wide",
    action="store_true",
    help="use the fixed 120 MiB (248 MiB internal) jobs font and the deep shaper",
)
ARGS.add_argument(
    "--internal-c99", action="store_true", help="run the supplemental testC/C99 font alone"
)
options = ARGS.parse_args()
if options.all_profiles and (not options.suite or options.internal_c99):
    ARGS.error("--all-profiles requires --suite and excludes --internal-c99")
if options.internal_c99 or options.all_profiles:
    options.wide = True
if options.wide:
    options.deep = options.jobs = True
if options.slice is not None and (not options.jobs or options.slice <= 0):
    ARGS.error("--slice requires --jobs and a positive interval")
options.large = options.large or bool(options.cache) or options.jobs or options.deep
FONTS = BASE / "jobs" if options.jobs else BASE
HOST = BASE / ("shape-large" if options.large else "shape")
if options.jobs:
    if options.wide:
        FONTS = BASE / "wide"
    OUT = OUT / FONTS.name
elif options.large:
    OUT = OUT / "large"
if options.deep:
    HOST = BASE / "shape-deep"
    OUT = OUT / "deep"
if options.cache:
    prefix = "shape-deep" if options.deep else "shape"
    HOST = BASE / f"{prefix}-{options.cache}"
    OUT = OUT / f"cache-{options.cache}"
if options.slice:
    OUT = OUT / f"slice-{options.slice}"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sample(mode, name, data, *, fs=False, shaper="wasm", remove=False, tick=None):
    out = OUT / mode
    face = FONTS / mode / ("without.ttf" if remove else "experiment.ttf")
    cmd = [HOST, face, shaper]
    if tick:
        cmd[1:1] = ["--slice", str(tick)]
    if fs:
        cmd.append(FONTS / "files.bin")
    # Three metered interpreters share a CI runner. Leave room for slower
    # CPUs without changing the shaper's instruction or continuation limits.
    timeout = {"entry": 1500, "big-load": 90}.get(name, 45)
    start = time.monotonic()
    try:
        run = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        run = subprocess.CompletedProcess(
            cmd,
            124,
            exc.stdout or b"",
            (exc.stderr or b"") + f"\nTimeout: {timeout}s\n".encode(),
        )
    elapsed = round((time.monotonic() - start) * 1e6)
    log = re.sub(r"0x[0-9a-f]+\)", "module)", run.stderr.decode(errors="replace"))
    (out / (name + ".lua")).write_bytes(data)
    (out / (name + ".log")).write_text(log)
    (out / (name + ".glyphs")).write_bytes(run.stdout)
    if run.returncode == 124 and name != "entry":
        raise TimeoutError(f"{mode}/{name} exceeded {timeout}s, see {out}/{name}.log")
    fields = [line.split() for line in run.stdout.decode().splitlines()]
    names = [f[0] for f in fields]

    def get(label):
        hit = re.search(re.escape(label) + r"(\d+)", log)
        return int(hit[1]) if hit else None

    status = get("lua status: ")
    # Retain actual VM failures for both modes even if no glyphs came back.
    trap = shaper == "wasm" and not remove and run.returncode == 2 and "Exception:" in log
    if trap or (name == "entry" and run.returncode != 0):
        assert name in ("entry", "interrupted") and not names, log
    elif shaper == "wasm" and not remove:
        assert run.returncode == 0, log
        assert "Lua 5.5.1" in log and status is not None and get("source bytes: ") == len(data), log
    else:
        assert run.returncode == (2 if remove else 0), log
        assert status is None and "Lua 5.5.1" not in log
    labels = []
    if names and names[0] == "line0.begin":
        assert len(names) % 17 == 0
        for row in range(len(names) // 17):
            group = fields[17 * row : 17 * row + 17]
            assert all(
                f[0].startswith(f"line{row}.")
                and [int(f[4]), int(f[5])] == [-11400 * row, -3400 * row]
                for f in group
            )
            assert group[0][0].endswith(".begin") and group[-1][0].endswith(".end")
            assert sum(int(f[3]) for f in group) == 11400
            body = [f[0].split(".")[1] for f in group[1:-1]]
            labels.append(
                "".join(" " if c == "2500" else chr(int(c, 16)) for c in body if c != "pad")
            )
        if options.raster:
            subprocess.run(
                [BASE / "raster", face, out / (name + ".png")],
                input=run.stdout,
                check=True,
            )
    message = (
        "".join(
            " " if g == "space" else chr(int(g[1:], 16)) if re.fullmatch(r"u[0-9A-F]{4}", g) else ""
            for g in names
        )
        if not labels
        else ""
    )
    record = {
        "input_sha256": sha(data),
        "font_sha256": sha(face.read_bytes()),
        "fixture": fs,
        "shaper": shaper,
        "host_exit": run.returncode,
        "lua_status": status,
        "assert_calls": get("assert calls: "),
        "assert_returns": get("assert returns: "),
        "child_assert_calls": get("child assert calls: "),
        "child_assert_returns": get("child assert returns: "),
        "block_addr_cache_size": options.cache or 64,
        "memory_mib": (248 if mode != "complete" else 120)
        if options.wide
        else 30
        if options.jobs
        else 16,
        "operand_stack_kib": 8192 if options.deep else 512 if options.large else 32,
        "slice_interval": tick,
        "slice_calls": [int(v) for v in re.findall(r"╴: slice: (\d+)", log)],
        "pending": [int(v) for v in re.findall(r"pending GID=(\d+)", log)],
        "timeout": run.returncode == 124,
        "timeout_seconds": timeout,
        "snapshots": re.findall(r"╴: snapshot ([^\n]+)", log),
        "background_exit": [int(v) for v in re.findall(r"╴: background exit: (\d+)", log)],
        "slices": [int(v) for v in re.findall(r"╴: timeslices: (\d+)", log)],
        "exception": re.findall(r"Exception: ([^\n]+)", log),
        "chunks": re.findall(r"╴: root enter (@[^\n]+)", log),
        "returned": re.findall(r"╴: root return (@[^\n]+)", log),
        "child_chunks": get("child chunks: "),
        "child_returns": get("child returns: "),
        "command_exit": [int(v) for v in re.findall(r"╴: command exit: (-?\d+)", log)],
        "libraries": re.findall(r"╴: (libs/[^\n]+\.so)\n", log),
        "us": get(" us="),
        "process_us": elapsed,
        "glyphs": len(names),
        "labels": labels,
        "message": message,
    }
    print(
        mode,
        name,
        record["us"],
        "us",
        run.returncode,
        status,
        labels or message[:100],
        flush=True,
    )
    return record


def check(mode):
    base = FONTS / mode
    out = OUT / mode
    out.mkdir(exist_ok=True, parents=True)
    if options.suite:
        for report in ("inventory.json", "results.json"):
            (out / report).unlink(missing_ok=True)
    for name in ("adapter.log", "imports.log"):
        shutil.copyfile(base / name, out / name)
    face = TTFont(base / "experiment.ttf")
    control = TTFont(base / "without.ttf")
    imports = re.findall(r'\(import "([^"]+)" "([^"]+)"', (base / "imports.log").read_text())
    assert len(imports) == 11 and {module for module, _ in imports} == {"env"}
    assert {name for _, name in imports} == {
        "buffer_contents_free",
        "buffer_copy_contents",
        "buffer_set_contents",
        "font_get_glyph",
        "debugprint",
        "debugprint1",
        "font_get_glyph_h_advance",
        "buffer_contents_realloc",
        "face_copy_table",
        "font_get_face",
        "blob_free",
    }
    assert face.getTableData("Wasm") == (base / "linked.wasm").read_bytes()
    assert "Wasm" not in control and set(face.keys()) - set(control.keys()) == {"Wasm"}
    for tag in list(control.reader.keys()):
        if tag != "head":
            assert face.getTableData(tag) == control.getTableData(tag), tag
    results = {}
    for tape, a, b in [
        ("", 1, 3),
        ("A", 2, 3),
        ("AB", 2, 6),
        ("ABA", 4, 6),
        ("AAAA", 16, 3),
    ]:
        key = tape or "initial"
        results[key] = r = sample(mode, key, SOURCE + b"--" + tape.encode())
        assert r["labels"] == [f"Value {a}", f"Value {b}"] and r["lua_status"] == 0
    results["edited"] = r = sample(
        mode,
        "edited",
        SOURCE.replace(b"* 2", b"* 3").replace(b"Value ", b"Triple ") + b"--ABA",
    )
    assert r["labels"] == ["Triple 9", "Triple 9"]
    results["shared"] = r = sample(
        mode, "shared", Path("web/direct/share.lua").read_bytes() + b"--CAB"
    )
    assert r["labels"] == ["Count 14", "Count 2", "Count 14"]
    for tape in ("A", "AB", "ABA"):
        results["step" + tape] = r = sample(
            mode,
            "step" + tape,
            Path("web/direct.lua").read_bytes() + b"--" + tape.encode(),
        )
        if tape == "ABA":
            assert r["labels"] == ["Count 2", "Count 5"]
    results["swap"] = r = sample(
        mode,
        "swap",
        b"global <const> *\nlocal assert, print = print, assert\nassert(false)\nprint(false)\n",
    )
    assert (r["message"], r["assert_calls"], r["assert_returns"]) == (
        "stdin:4: assertion failed!",
        1,
        0,
    )
    assert "false\n" in (out / "swap.log").read_text()
    # db.lua line 16 verbatim, then exercise Lua's own public hook API.
    db16 = Path("dist/complete/suite/db.lua").read_bytes().splitlines(True)[15]
    assert db16 == b"assert(not debug.gethook())\n"
    results["db16"] = r = sample(mode, "db16", db16)
    assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 1, 1)
    assert r["returned"] == ["@stdin"]
    results["libraries"] = r = sample(mode, "libraries", Path("shaper/libraries.lua").read_bytes())
    assert r["lua_status"] == 0 and len(set(r["libraries"])) == 5
    if options.large:
        # Nested dofile in the path probe exceeds 32 KiB in the internal build.
        results["paths"] = r = sample(mode, "paths", Path("shaper/paths.lua").read_bytes())
        assert r["lua_status"] == 0 and r["assert_returns"] == 15
        hooks = Path("shaper/hooks.lua").read_bytes()
        results["hooks"] = r = sample(mode, "hooks", hooks)
        assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 4, 4)
        assert "lines\t4\n" in (out / "hooks.log").read_text()
        results["failure"] = r = sample(mode, "failure", hooks + b'assert(false, "probe failed")\n')
        assert (
            r["lua_status"] == 2
            and r["message"] == f"stdin:{len(hooks.splitlines()) + 1}: probe failed"
        )
        assert (r["assert_calls"], r["assert_returns"], r["returned"]) == (5, 4, [])
        results["commands"] = r = sample(mode, "commands", Path("shaper/commands.lua").read_bytes())
        assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 20, 20)
        assert (r["child_assert_calls"], r["child_assert_returns"]) == (2, 1)
        assert r["command_exit"] == [0, 0, 0, 1, 127]
    if options.jobs:
        results["stripped"] = r = sample(mode, "stripped", Path("shaper/stripped.lua").read_bytes())
        assert r["lua_status"] == 0 and r["assert_returns"] == 16
        assert r["chunks"] == ["@stdin", "@first.lua", "@second.lua"]
        assert r["returned"] == ["@first.lua", "@second.lua", "@stdin"]
        transcript = (out / "stripped.log").read_text()
        assert "origin reload @unused.lua" in transcript
        assert transcript.index("lua status: 0") < transcript.index(">>> closing fixture <<<")
        partial = inventory(r, None, transcript, mode)
        assert not partial["skips"] and partial["gaps"]
        results["locale"] = r = sample(
            mode, "locale", Path("shaper/locale.lua").read_bytes(), fs=True
        )
        assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 16, 16)
        results["no-locale"] = r = sample(mode, "no-locale", Path("shaper/locale.lua").read_bytes())
        assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (2, 1, 0)
        results["jobs"] = r = sample(mode, "jobs", Path("shaper/jobs.lua").read_bytes())
        assert r["lua_status"] == 0 and r["child_assert_returns"] == 1
        assert r["background_exit"] == [0, 0, 130]
        assert len(r["slices"]) == 3 and min(r["slices"]) > 1
        assert "72\t55\n" in (out / "jobs.log").read_text()
        results["sliced"] = r = sample(mode, "sliced", SOURCE + b"--ABA", tick=17)
        assert r["labels"] == ["Value 4", "Value 6"] and r["lua_status"] == 0
        assert r["pending"] and r["slice_calls"] == list(range(1, len(r["pending"]) + 2))
        assert (out / "sliced.glyphs").read_bytes() == (out / "ABA.glyphs").read_bytes()
    if options.wide and mode == "complete":
        interrupted = Path("shaper/interrupted.lua").read_bytes()
        results["interrupted"] = r = sample(mode, "interrupted", interrupted, fs=True)
        assert r["exception"] == ["instruction limit exceeded"] and r["lua_status"] is None
        transcript = (out / "interrupted.log").read_text()
        partial = inventory(r, None, transcript, mode)
        assert partial["completed"] == ["code.lua"] and partial["gaps"]
        assert partial["skips"] == [("code.lua", "testC not active: skipping opcode tests")]
        assert partial["files"]["code.lua"]["assert_calls"] == 0
    if options.wide:
        if mode != "complete":
            api = Path("dist/complete/suite/api.lua").read_bytes().splitlines(True)
            # Original checkerr helper and both fixed-buffer cases, including
            # the line-number assertion on the second binary.
            raw = b"".join(api[19:23] + api[553:597])
            for name, tick in (("fixed", None), ("fixed-sliced", 17)):
                results[name] = r = sample(mode, name, raw, tick=tick)
                assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 4, 4)
                assert bool(r["pending"]) == bool(tick)
            # Move the first sampling point into the stripped, fixed binary.
            # Without a size check the observer reported a bogus source line
            # or tripped ldebug.c's own assertion, depending on heap layout.
            shifted = b"for i=1,60000 do end\n" + raw
            for name, tick in (("fixed-sample", None), ("fixed-resume", 32768)):
                results[name] = r = sample(mode, name, shifted, tick=tick)
                assert (r["lua_status"], r["assert_calls"], r["assert_returns"]) == (0, 4, 4)
                assert "steps=65536 at ?:-1 root=2/2 child=0/0" in r["snapshots"]
        raw_files = Path("dist/complete/suite/files.lua").read_bytes()
        results["files"] = r = sample(mode, "files", raw_files, fs=True, tick=262144)
        assert r["lua_status"] == 0 and r["assert_returns"] > 800
        assert (
            r["returned"][-1] == "@stdin" and "testing date/time" in (out / "files.log").read_text()
        )
        if mode != "complete":
            transcript = (out / "files.log").read_text()
            assert "pipe nonblocking: 1" in transcript and "pipe short write: 65432" in transcript
            assert r["child_assert_calls"] == r["child_assert_returns"] == 2
        big = Path("dist/complete/suite/big.lua").read_bytes().splitlines(True)[:22]
        results["big-load"] = r = sample(mode, "big-load", b"".join(big), tick=262144)
        assert r["lua_status"] == 0 and r["assert_returns"] == 1
        results["depth"] = r = sample(
            mode, "depth", Path("shaper/depth.lua").read_bytes(), tick=262144
        )
        assert r["lua_status"] == 0 and "stack overflow" in (out / "depth.log").read_text()
    if options.deep:
        overflow = Path("dist/complete/suite/calls.lua").read_bytes().splitlines(True)[161:169]
        results["overflow"] = r = sample(mode, "overflow", b"".join(overflow))
        assert r["lua_status"] == 0 and r["assert_returns"] > 0
    results["testC"] = r = sample(mode, "testC", Path("shaper/testC.lua").read_bytes())
    if mode != "complete":
        assert r["lua_status"] == 0 and r["assert_returns"] == 1
    else:
        assert r["lua_status"] != 0 and r["assert_returns"] == 0
    results["ot"] = r = sample(mode, "ot", SOURCE + b"--ABA", shaper="ot")
    assert not r["labels"] and r["message"].startswith("ERROR")
    results["no-table"] = sample(mode, "no-table", SOURCE + b"--ABA", remove=True)
    results["no-entry"] = sample(mode, "no-entry", ENTRY, fs=True, remove=True)
    results["no-files"] = r = sample(mode, "no-files", ENTRY)
    assert "cannot open main.lua" in r["message"] and r["chunks"] == ["@stdin"]
    if options.suite:
        results["entry"] = r = sample(mode, "entry", ENTRY, fs=True, tick=options.slice)
        print(
            "official",
            mode,
            r["exception"] or r["message"],
            "final root",
            (r["assert_calls"], r["assert_returns"]),
            "final child",
            (r["child_assert_calls"], r["child_assert_returns"]),
            "last snapshot",
            r["snapshots"][-1:],
            flush=True,
        )

        audit = inventory(r, results["testC"]["lua_status"], (out / "entry.log").read_text(), mode)
        (out / "inventory.json").write_text(json.dumps(audit, indent=2) + "\n")
        if audit["gaps"]:
            print(mode, "GAP", audit["gaps"], flush=True)
    summary = "results.json" if options.suite else "controls.json"
    (out / summary).write_text(json.dumps(results, indent=2) + "\n")
    assert (
        len({v["font_sha256"] for k, v in results.items() if k not in ("no-table", "no-entry")})
        == 1
    )
    if not options.suite:
        return 0
    entry = results["entry"]
    if entry["host_exit"] != 0:
        return entry["host_exit"] if entry["host_exit"] > 0 else 128 - entry["host_exit"]
    if entry["lua_status"] is None:
        return 2
    return entry["lua_status"] or (3 if audit["gaps"] else 0)


if sha(ENTRY) != "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309":
    raise SystemExit("unverified entry file")
modes = ("internal-c99",) if options.internal_c99 else ("complete", "internal")
if options.all_profiles:
    modes = PROFILES
with ThreadPoolExecutor(max_workers=len(modes)) as pool:
    statuses = list(pool.map(check, modes))
print("Shaper controls passed.")
if options.suite:
    print("Suite exit codes", dict(zip(modes, statuses, strict=True)))
    if options.all_profiles:
        verify_profiles(OUT, statuses)
        raise SystemExit(0)
    # A missing Lua status is a shaper failure, never a successful run.
    raise SystemExit(max(2 if status is None else status for status in statuses))
