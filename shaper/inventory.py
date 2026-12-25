"""Audit the shaper's transcript after execution. Nothing here enters the font."""

import json
import re

PROFILES = ("complete", "internal", "internal-c99")
FORMAT_SKIP = ["strings.lua", "modifiers for format '%a' not available"]
SKIP_GAP = "incomplete or unexpected skip inventory"

FILES = [
    base + ".lua"
    for base in [
        "main",
        "gc",
        "db",
        "calls",
        "strings",
        "literals",
        "tpack",
        "attrib",
        "gengc",
        "locals",
        "constructs",
        "code",
        "big",
        "cstack",
        "nextvar",
        "pm",
        "utf8",
        "api",
        "memerr",
        "events",
        "vararg",
        "closure",
        "coroutine",
        "goto",
        "errors",
        "math",
        "sort",
        "bitwise",
        "verybig",
        "files",
    ]
]
# Lua's ordinary build has no T. Keep duplicate messages and their owning files.
NO_TEST_C = [
    (name + ".lua", "testC not active: skipping " + message)
    for name, message in [
        ("gc", "userdata GC tests"),
        ("strings", "'pushfstring' tests"),
        ("strings", "external strings tests"),
        ("gengc", "some generational tests"),
        ("code", "opcode tests"),
        ("nextvar", "tests for table sizes"),
        ("nextvar", "tests for table library on non-tables"),
        ("api", "API tests"),
        ("memerr", "memory error tests"),
        ("events", "tests for userdata"),
        ("coroutine", "coroutine API tests"),
        ("coroutine", "coroutine API tests"),
        ("errors", "tests for messages in C"),
    ]
]


def inventory(entry, probe_status, log, mode):
    files = {name: {"origin": [], "entered": 0, "returned": 0, "skips": []} for name in FILES}
    active = None
    nonblocking = False
    short_writes = []
    checkpoint = None
    skips, gaps, entered, completed = [], [], [], []
    recap, returning = [], None
    final = False
    cleanup = False
    for line in log.splitlines():
        # Keep VM observations separate from prefixed guest text.
        event = line.partition("╴: ")[2]
        origin = re.fullmatch(r"origin (file|dump|reload) @(.+)", event)
        if origin and origin[2] in files:
            files[origin[2]]["origin"].append(origin[1])
        if active == "files.lua":
            if event == "pipe nonblocking: 1":
                nonblocking = True
            if short := re.fullmatch(r"pipe short write: (\d+)", event):
                short_writes.append(int(short[1]))
        if event == "origin capacity exceeded":
            gaps.append(event)
        chunk = re.fullmatch(r"root (enter|return) @(.+)", event)
        if event == "root return @stdin":
            checkpoint = "stdin", "return"
        if chunk and chunk[2] in files:
            name = chunk[2]
            row = files[name]
            if chunk[1] == "enter":
                if active:
                    gaps.append(f"unexpected nested suite file {name} in {active}")
                entered.append(name)
                active = name
                row["entered"] += 1
            else:
                if active != name:
                    gaps.append(f"unmatched return for {name}")
                completed.append(name)
                active = None
                row["returned"] += 1
            checkpoint = name, chunk[1]
        point = re.fullmatch(r"snapshot steps=\d+ at @(.+):0 root=(\d+)/(\d+) child=\d+/\d+", event)
        if checkpoint and point and checkpoint[0] == point[1]:
            if point[1] == "stdin":
                returning = [int(point[2]), int(point[3])]
                checkpoint = None
                continue
            row = files[point[1]]
            row[checkpoint[1] + "_counters"] = [int(point[2]), int(point[3])]
            if checkpoint[1] == "return" and "enter_counters" in row:
                start, end = row["enter_counters"], row["return_counters"]
                row["assert_calls"], row["assert_returns"] = [b - a for a, b in zip(start, end)]
            checkpoint = None
        # lua_close runs finalizers after lua_pcall has produced a status.
        # Their banners remain in the transcript, outside the suite run.
        if event.startswith("lua status: "):
            cleanup = True
        if not cleanup and event.startswith("print "):
            message = event[6:].strip()
            if message == "final OK !!!":
                final = True
            # all.lua repeats messages via warn after the children return.
            # Its string.sub(m, 3, -3) removes the last '<' of each banner.
            if not active and message.startswith(">>>") and message.endswith("<<"):
                recap.append(message[3:].rstrip("<").strip())
                continue
            if message.startswith(">>>") and message.endswith("<<<"):
                text = message[3:-3].strip()
            elif "skipping " in message.lower():
                # files.lua also uses Message without the usual delimiters.
                text = message
            else:
                continue
            skips.append((active, text))
            if active:
                files[active]["skips"].append(text)

    for name, row in files.items():
        if row["entered"] and "file" not in row["origin"]:
            gaps.append(f"no file provenance for {name}")
        stripped = name in {"code.lua", "goto.lua", "sort.lua", "verybig.lua"}
        if stripped and row["entered"] and row["origin"] != ["file", "dump", "reload"]:
            gaps.append(f"no verified stripped reload for {name}")
        if row["returned"] and "assert_calls" not in row:
            gaps.append(f"no counter delta for {name}")
        if row.get("assert_calls") == 0 and (
            mode != "complete" or name not in ("code.lua", "api.lua", "memerr.lua")
        ):
            gaps.append(f"no assertions observed in {name}")
        if not row["entered"]:
            row["coverage"] = "not observed"
        elif not row["returned"]:
            row["coverage"] = "interrupted"
        elif row["skips"]:
            row["coverage"] = "partial" if row.get("assert_calls") else "skipped"
        else:
            row["coverage"] = "assertions observed" if row.get("assert_calls") else "unverified"
    if entered != FILES or completed != FILES:
        gaps.append(f"{len(entered)} enters and {len(completed)} returns, expected 30 in order")
    if skips != (NO_TEST_C if mode == "complete" else []):
        gaps.append(SKIP_GAP)
    if mode != "complete" and (probe_status != 0 or not files["code.lua"].get("assert_calls")):
        gaps.append("missing internal probe or opcode assertions")
    if mode != "complete" and not (nonblocking and 65432 in short_writes):
        gaps.append("nonblocking write branch not observed")
    if not {"libs/lib1.so", "libs/lib11.so", "libs/lib2-v2.so"}.issubset(entry["libraries"]):
        gaps.append("missing C library loads")
    if "no daylight saving information" in log or "locale not found" in log:
        gaps.append("unavailable locale or daylight saving test")
    if final:
        if not returning or any(
            entry[key] is None
            for key in (
                "assert_calls",
                "assert_returns",
                "child_assert_calls",
                "child_assert_returns",
            )
        ):
            gaps.append("missing final assertion counters")
        if entry["child_assert_calls"] != (8 if mode == "complete" else 10):
            gaps.append("unexpected child assertion count")
        if entry["child_assert_returns"] != entry["child_assert_calls"]:
            gaps.append("child assertion did not return")
        if mode == "complete" and recap != [text for _, text in skips]:
            gaps.append("warning recap does not match file messages")
        if entry["message"] != "LUA OK" or entry["glyphs"] != 6:
            gaps.append("unexpected final glyphs")
        markers = [
            "'collate' locale set to 'pt_BR.iso88591'",
            "'ctype' locale set to 'pt_BR.iso88591'",
            "testing strings and string library",
            "testing scanner",
            "testing external strings",
            "testing large programs",
            "testing bitwise library",
            "testing large files",
            "testing date/time",
        ]
        if mode != "complete":
            markers.extend(
                [
                    "testing C API",
                    "testing memory-allocation errors",
                    "testing code generation",
                    "testing failed write",
                ]
            )
            if log.count("testing coroutine API") != 2:
                gaps.append("missing coroutine API sections")
        for marker in markers:
            if marker not in log:
                gaps.append("missing " + marker)
    if not final or "@stdin" not in entry["returned"]:
        gaps.append("missing final OK or entry return")
    if entry["lua_status"] != 0 or entry["host_exit"] != 0:
        gaps.append("entry or shaper did not succeed")
    return {
        "entry": entry,
        "files": files,
        "entered": entered,
        "completed": completed,
        "not_observed": [name for name in FILES if name not in entered],
        "skips": skips,
        "warning_recap": recap,
        "root_return_snapshot": returning,
        "final_ok": final,
        "nonblocking": nonblocking,
        "short_writes": short_writes,
        "gaps": gaps,
        "linked_C_libraries_opened": sorted(set(entry["libraries"])),
        "internal_probe_status": probe_status,
        "heavy": "not invoked by all.lua (separate probe in shaper/heavy.sh)",
    }


def verify_profiles(directory, statuses):
    """The stock testC skip stays visible and requires a separate zero-skip run."""
    for mode, status in zip(PROFILES, statuses, strict=True):
        path = directory / mode
        ok = recheck(path)
        report = json.loads((path / "inventory.json").read_text())
        if mode == "internal":
            # ltests.h disables lua_number2strx. Never excuse another missing
            # branch, failed entry, or missing counter as this configuration.
            ok = (
                status == 3
                and report["entry"]["lua_status"] == 0
                and report["skips"] == [FORMAT_SKIP]
                and report["gaps"] == [SKIP_GAP]
            )
        else:
            ok = ok and status == 0
        if not ok:
            raise SystemExit(f"{mode}: profile audit failed, see {path}/inventory.json")
    print("All 30 files returned in each profile. Skip messages: 13 / 1 / 0.")


def recheck(directory):
    """Repeat the audit against saved outputs without running the shaper."""
    import hashlib

    results = json.loads((directory / "results.json").read_text())
    entry = results["entry"]
    log = (directory / "entry.log").read_text()
    report = inventory(entry, results["testC"]["lua_status"], log, directory.name)
    digest = hashlib.sha256((directory / "entry.lua").read_bytes()).hexdigest()
    if (
        digest != entry["input_sha256"]
        or digest != "f1b8b8075a71e7abc40260f6b9112e8d2a1057772f26374df4bc800d10296309"
    ):
        report["gaps"].append("wrong suite input")
    if results["ABA"]["font_sha256"] != entry["font_sha256"]:
        report["gaps"].append("different font for component")
    if entry["lua_status"] == 0:
        names = [line.split()[0] for line in (directory / "entry.glyphs").read_text().splitlines()]
        if names != ["u004C", "u0055", "u0041", "space", "u004F", "u004B"]:
            report["gaps"].append("missing LUA OK glyphs")
    (directory / "inventory.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        directory.name,
        len(report["entered"]),
        "entered,",
        len(report["completed"]),
        "returned,",
        len(report["skips"]),
        "skip messages",
        report["gaps"],
    )
    return not report["gaps"]


if __name__ == "__main__":
    import sys
    from pathlib import Path

    if len(sys.argv) < 2:
        raise SystemExit("usage: python shaper/inventory.py RESULT_DIRECTORY ...")
    passed = [recheck(Path(path)) for path in sys.argv[1:]]
    raise SystemExit(0 if all(passed) else 3)
