"""Audit the shaper's transcript after execution. Nothing here enters the font."""

import re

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
    if entered != FILES or completed != FILES:
        gaps.append(f"{len(entered)} enters and {len(completed)} returns, expected 30 in order")
    if skips != (NO_TEST_C if mode == "complete" else []):
        gaps.append("incomplete or unexpected skip inventory")
    if mode != "complete" and (probe_status != 0 or not files["code.lua"].get("assert_calls")):
        gaps.append("missing internal probe or opcode assertions")
    if mode != "complete" and not (nonblocking and short_writes):
        gaps.append("nonblocking write branch not observed")
    if not {"libs/lib1.so", "libs/lib11.so", "libs/lib2-v2.so"}.issubset(entry["libraries"]):
        gaps.append("missing C library loads")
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
        "final_ok": final,
        "nonblocking": nonblocking,
        "short_writes": short_writes,
        "gaps": gaps,
        "linked_C_libraries_opened": sorted(set(entry["libraries"])),
        "internal_probe_status": probe_status,
        "heavy": "not run",
    }
