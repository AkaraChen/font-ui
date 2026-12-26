"""Case-level ledger, including unresolved cases, separate from line probes.

The release archive, signatures and ranges are fixed independently of the
implementation. Never infer expected Lua behaviour by evaluating the source.
"""

import json
from collections import Counter

import uharfbuzz as hb
from standard_chunks import FILES, REJECTED, RETURNED, VALID, excerpt

from standard import FONT, ROOT, dump, sha, shape, wire

# Legal inputs. An assertion count means the whole range must return with
# exactly that many successful calls. Additional ranges deliberately cover
# families that the current machine cannot finish. No driver rewriting.
RANGES = [
    # These continuous prefixes preserve declarations and repeated tests
    # already checked in isolation. Counts refer to assertion executions.
    ("library", "attrib", 4, 11, 4, "preloaded library identity", [(4, 8), (11, 11)]),
    ("library", "bwcoercion", 1, 78, 0, "complete string metatable installer (no assertions)"),
    (
        "library",
        "strings",
        4,
        122,
        86,
        "string operations with integer limits, error handlers and repetitions",
    ),
    ("library", "bitwise", 8, 12, 2, "sign-bit shift and integer representation"),
    ("library", "bitwise", 60, 63, 4, "full-width out-of-range shift counts"),
    (
        "language",
        "calls",
        4,
        78,
        15,
        "aliased builtins, calls, recursion, methods and argument adjustment",
    ),
    (
        "language",
        "constructs",
        4,
        59,
        24,
        "control flow, precedence, signed fractions and short circuit",
    ),
    (
        "language",
        "vararg",
        4,
        53,
        32,
        "tail results through assert, next, unpack and method arguments",
    ),
    ("language", "goto", 313, 318, 2, "an inner global shadows an outer local"),
    ("language", "goto", 336, 344, 3, "recursive global function and local restoration"),
    ("language", "goto", 376, 384, 2, "reopen a read-only global scope"),
    ("language", "goto", 415, 438, 5, "parallel global initialization and _ENV identity"),
    ("library", "tpack", 24, 25, 1, "native field sizes", [(4, 6), (13, 20), (24, 25)]),
    *(
        ("library", "tpack", n, n, 1, "integer pack/unpack boundaries", [(4, 6), (n, n)])
        for n in (45, 46, 47, 49, 50, 51, 53, 54, 55)
    ),
    *(
        ("library", "tpack", n, n, 1, "field width and alignment", [(5, 5), (n, n)])
        for n in (224, 227, 270, 276, 278, 280, 282, 284)
    ),
    (
        "language",
        "bitwise",
        22,
        22,
        1,
        "complement after logical right shift",
        [(16, 16), (19, 19), (22, 22)],
    ),
    ("language", "bitwise", 54, 54, 1, "logical shift from the sign bit", [(8, 8), (54, 54)]),
    ("language", "bitwise", 55, 58, 1, "shift by integer width", [(8, 8), (55, 58)]),
    (
        "library",
        "sort",
        70,
        73,
        2,
        "unpack one return and adjust arity",
        [(47, 47), (52, 52), (70, 73)],
    ),
    *(
        (
            "library",
            "sort",
            first,
            last,
            count,
            topic,
            [(139, 142), *([] if first == 144 else [(144, 144)]), (first, last)],
        )
        for first, last, count, topic in [
            (144, 145, 8, "move with overlap"),
            (148, 149, 10, "move with one overlapping key"),
            (152, 154, 10, "move to an explicit alias"),
            (156, 157, 6, "move towards the start"),
            (159, 161, 7, "move into a separate table"),
            (163, 165, 1, "empty move returns its destination"),
            (167, 168, 6, "move over absent keys"),
        ]
    ),
    *(
        (
            "library",
            "nextvar",
            n,
            n,
            (n - 436) * 2,
            "next and pairs over mixed keys",
            [(433, 438), (n, n)],
        )
        for n in range(440, 445)
    ),
    ("library", "nextvar", 708, 709, 2, "next on an empty table"),
    ("library", "nextvar", 711, 711, 0, "empty iteration skips error"),
    ("language", "nextvar", 712, 712, 0, "empty ascending range"),
    ("language", "nextvar", 713, 713, 0, "empty descending range"),
    ("language", "nextvar", 715, 715, 2, "descending singleton"),
    (
        "language",
        "nextvar",
        721,
        721,
        1,
        "explicit positive step",
        [(719, 719), (721, 721)],
    ),
    (
        "language",
        "nextvar",
        746,
        746,
        1,
        "convert numeric strings for a negative stride",
    ),
    ("language", "nextvar", 714, 714, 2, "singleton range"),
    ("library", "nextvar", 891, 895, 1, "pairs returns an iterator, state and control"),
    ("library", "sort", 124, 125, 1, "pack zero values", [(52, 52), (124, 125)]),
    ("library", "sort", 130, 131, 1, "pack trailing nils", [(52, 52), (130, 131)]),
    ("library", "utf8", 108, 123, 9, "invalid continuation bytes and first bad byte offset"),
    ("library", "utf8", 269, 269, 1, "malformed length"),
    *(
        ("library", "math", n, n, 1, "tonumber conversion")
        for n in (396, *range(402, 408), 414, 415, *range(422, 429))
    ),
    ("library", "math", 408, 410, 1, "conversion of signed decimals"),
    ("library", "math", 411, 413, 1, "rejection of malformed decimals"),
    *(
        (
            "library",
            "math",
            n,
            n,
            1,
            "failed conversion with exactly one return",
            [(459, 465), (n, n)],
        )
        for n in [*range(467, 474), *range(475, 479), *range(480, 490)]
    ),
    *(("library", "math", n, n, 1, "invalid hexadecimal syntax") for n in range(494, 506)),
    ("language", "math", 535, 535, 1, "positive and negative exponents"),
    ("language", "math", 534, 534, 1, "sum of decimal numbers"),
    ("language", "math", 537, 537, 1, "coercion from fractional strings"),
    ("language", "math", 541, 541, 1, "positive and negative exponents outside fixed scale"),
    ("language", "math", 92, 100, 5, "arithmetic with numeric strings"),
    ("language", "math", 102, 107, 1, "negative zero as table key"),
    ("language", "goto", 107, 121, 2, "cross-function labels and loop back-edge"),
    ("language", "goto", 98, 104, 0, "end labels with empty statements"),
    ("language", "bitwise", 17, 21, 3, "64-bit masks", [(16, 21)]),
    *(("library", "utf8", n, n, 1, "surrogate boundaries and lax decode") for n in range(188, 193)),
    ("library", "strings", 143, 145, 1, "32-bit decimal conversion"),
    ("library", "strings", 146, 149, 2, "large signed decimal conversion"),
    ("language", "goto", 82, 87, 0, "jump over a local to the end of a block"),
    ("language", "locals", 187, 189, 1, "mixed constant and mutable locals"),
    ("language", "literals", 52, 55, 1, "skip whitespace after escape"),
    ("language", "literals", 148, 150, 1, "long bracket line break"),
    ("language", "literals", 151, 153, 1, "initial newline in long brackets"),
    ("language", "literals", 154, 154, 1, "long bracket comparison"),
    ("library", "literals", 156, 157, 1, "960-byte string length"),
    ("library", "math", 679, 679, 1, "floating-point remainder"),
    ("language", "bitwise", 23, 24, 1, "hex operators on assigned values", [(16, 16), (23, 24)]),
    ("language", "constructs", 28, 28, 1, "negative powers and fractional operands"),
    ("language", "constructs", 36, 38, 3, "bitwise precedence"),
    ("language", "constructs", 42, 42, 1, "mixed precedence"),
    ("language", "constructs", 56, 59, 2, "parallel reassignment"),
    ("language", "constructs", 221, 227, 2, "multiple return adjustment"),
    ("language", "goto", 53, 60, 1, "jumps across scopes"),
    ("language", "vararg", 23, 31, 15, "named varargs", [(6, 13), (23, 23), (27, 31)]),
    ("language", "bitwise", 10, 10, 1, "integer complement"),
    ("language", "bitwise", 68, 68, 1, "negative shifts"),
    ("language", "math", 90, 90, 1, "exponent notation"),
    ("language", "math", 543, 543, 1, "small fractions"),
    ("language", "literals", 18, 20, 1, "multiline literal and escape sequences"),
    ("language", "literals", 59, 59, 1, "Unicode escapes"),
    ("language", "literals", 62, 62, 1, "Unicode boundary"),
    ("language", "literals", 65, 65, 1, "two-byte encoding"),
    ("language", "literals", 68, 68, 1, "three-byte encoding"),
    ("language", "literals", 71, 71, 1, "four-byte encoding"),
    ("language", "literals", 74, 74, 1, "five-byte encoding"),
    ("language", "literals", 77, 78, 1, "six-byte encoding"),
    ("language", "calls", 41, 46, 1, "method declaration and implicit receiver"),
    ("library", "strings", 142, 142, 1, "integer conversion outside small range"),
    ("library", "strings", 151, 158, 2, "numeric string conversion"),
    ("library", "strings", 417, 417, 1, "bad concat element"),
    ("library", "strings", 134, 134, 1, "table conversion"),
    ("library", "strings", 135, 135, 1, "function conversion"),
    ("library", "strings", 404, 409, 5, "large array join"),
    ("library", "strings", 98, 98, 1, "multiple byte results"),
    ("library", "strings", 99, 99, 1, "empty byte range"),
    ("library", "strings", 100, 100, 1, "clamping byte range"),
    ("library", "strings", 110, 110, 1, "non-ASCII repetition"),
    ("library", "utf8", 198, 198, 1, "code point boundary"),
    ("library", "utf8", 199, 199, 1, "lax UTF-8"),
    *(
        ("library", "pm", n, n, 1, "find and match with repeated or optional elements")
        for n in (38, 39, 41, 42, 43, 45, 46, 47, 49, 50, 51)
    ),
    *(
        ("library", "pm", n, n, 1, "match offsets via find and sub", [(17, 20), (n, n)])
        for n in (53, 54, 56, *range(72, 100), *range(103, 107))
    ),
    ("library", "pm", 161, 162, 1, "nested captures, empty span and position"),
    *(("library", "pm", n, n, 1, "frontier transitions at start or end") for n in range(369, 376)),
    *(("library", "pm", n, n + 1, 1, "frontiers in minimal matches") for n in (377, 379)),
    *(
        ("library", "pm", n, n, 1, "string captures and escaped parenthesis")
        for n in range(154, 159)
    ),
    *(
        (
            "library",
            "pm",
            n,
            n,
            1,
            "malformed pattern and diagnostic substring",
            [(390, 394), (n, n)],
        )
        for n in range(396, 407)
    ),
    *(
        ("library", "pm", n, n, 1, "NUL in patterns and ranges")
        for n in (409, 410, 411, 412, 413, 414, 415, 418, 419)
    ),
    ("library", "pm", 22, 37, 9, "empty and NUL searches with reassignments"),
    ("library", "nextvar", 580, 581, 1, "empty array with a zero key"),
    ("library", "nextvar", 583, 587, 5, "insert at head and pop", [(580, 581), (583, 587)]),
    ("library", "nextvar", 589, 597, 6, "insert and shift sequence left"),
    ("library", "nextvar", 599, 606, 7, "remove, invalid indices and length"),
    ("library", "nextvar", 547, 569, 14, "insert, remove and protected failures"),
    (
        "library",
        "coroutine",
        32,
        71,
        22,
        "yield, resume, multiple results and dead thread",
        [(8, 8), (24, 30), (32, 71)],
    ),
    ("library", "math", 674, 674, 1, "floating-point absolute value"),
]
# Half-open literal byte slices. No decoding of Lua escapes by the host.
INVALID = [
    ("constructs", 241, b"local x <XXX> = 10", "unknown attribute"),
    ("constructs", 244, b"local xxx <const> = 20; xxx = 10", "constant assignment"),
    ("errors", 61, b"function a (... , ...) end", "repeated vararg"),
    ("errors", 62, b"function a (, ...) end", "missing formal"),
    ("goto", 18, b" goto l1; do ::l1:: end ", "label in nested block"),
    ("goto", 19, b" do ::l1:: end goto l1; ", "label outside block"),
    ("goto", 22, b" ::l1:: ::l1:: ", "duplicate label"),
    ("goto", 23, b" ::l1:: do ::l1:: end", "label shadowing"),
    ("goto", 28, b" goto l1; local aa ::l1:: ::l2:: print(3) ", "jump past local"),
    ("goto", 30, b" goto l2; global *; ::l1:: ::l2:: print(3) ", "jump past global"),
    ("literals", 331, b"a = 'non-ending string", "unterminated string"),
    ("literals", 334, b"a = [=x]", "invalid long delimiter"),
]


def observe():
    reviewed = json.loads((ROOT / "chunks.json").read_text())
    assert reviewed["font_sha256"] == sha(FONT)
    rows = []

    def record(name, origin, d, count, topic):
        syntax = d.get("syntax", "unknown")
        status = d["status"]
        negative = origin["category"] == "reject"
        if syntax == VALID:
            grammar = "failed" if negative else "passed"
        elif status == REJECTED:
            grammar = (
                "passed" if negative and syntax in origin.get("diagnostics", [syntax]) else "failed"
            )
        else:
            grammar = "unsupported"
        verdicts = {"syntax-reject" if negative else "syntax-accept": grammar}
        if not negative:
            complete = (
                status == RETURNED
                and d.get("assertions_passed") == count
                and not d.get("assertions_failed")
            )
            if status in ("assertion-failed", "runtime-error", REJECTED) or (
                status == RETURNED and not complete
            ):
                result = "failed"
            elif not complete or grammar != "passed":
                result = "unsupported"
            else:
                result = "passed"
            verdicts[origin["category"]] = result
        rows.append(
            {
                "name": name,
                "topic": topic,
                "origin": origin,
                "expected": {
                    "syntax": "reject" if negative else "accept",
                    "status": REJECTED if negative else RETURNED,
                    "assertions": count,
                },
                "observed": {
                    k: d.get(k)
                    for k in (
                        "input_sha256",
                        "source_sha256",
                        "fuel",
                        "budget_failures",
                        "syntax",
                        "status",
                        "error",
                        "assertions_passed",
                        "assertions_failed",
                        "next",
                        "trace",
                        "stdout_hex",
                    )
                },
                "glyphs": f"chunks/{name}.json",
                "verdicts": verdicts,
            }
        )

    for row in reviewed["records"]:
        origin = row["official"]
        if origin:
            record(row["name"], origin, row, row["expected"]["assertions"], origin["file"])

    def probe(file, key, origin, src, count, topic):
        name = f"{file}-{key}-probe"
        origin.update(file=file + ".lua", sha256=FILES[file])
        (ROOT / "chunks" / (name + ".lua")).write_bytes(src)
        attempts = []
        for fuel in (0, 8192, 16384, 32768, 65536):
            data = wire(src, "", fuel) if fuel else src
            try:
                d = shape(data, lua_bytes=len(src))
                break
            except MemoryError:
                attempts.append(
                    {"fuel": fuel, "status": "budget-or-memory", "input_sha256": sha(data)}
                )
                d = {
                    "status": "budget-or-memory",
                    "input_sha256": sha(data),
                    "font_sha256": sha(FONT),
                }
        d.update(fuel=fuel, source_sha256=sha(src), budget_failures=attempts)
        dump(f"chunks/{name}.json", d)
        record(name, origin, d, count, topic)

    for category, file, first, last, count, topic, *context in RANGES:
        spans = context[0] if context else [(first, last)]
        src = b"".join(excerpt(file, a, b) for a, b in spans)
        probe(file, first, {"category": category, "ranges": spans}, src, count, topic)
    # Lexical errors from the test helper's long bracket payloads.
    # Require an actual lexical diagnostic. A bare string statement
    # being rejected by the parser would give a false positive here.
    for n in [*range(88, 101), 102, 103, 104, *range(107, 114)]:
        raw = excerpt("literals", n, n)
        i = len(b"lexerror([[")
        j = raw.index(b"]]", i)
        assert raw.startswith(b"lexerror([[")
        probe(
            "literals",
            n,
            {
                "category": "reject",
                "lines": [n, n],
                "byte_range_in_line": [i, j],
                "diagnostics": ["syntax.error.string", "syntax.error.escape"],
            },
            raw[i:j],
            0,
            "invalid escape sequence",
        )
    for first, last in [(248, 254), (258, 259)]:
        probe(
            "constructs",
            first,
            {
                "category": "reject",
                "ranges": [(first, last)],
                "diagnostics": ["syntax.error.const"],
            },
            excerpt("constructs", first, last),
            0,
            "captured or to-be-closed binding is immutable",
        )
    for n in (738, 741):
        line = excerpt("nextvar", n, n)
        i = line.index(b'load "') + 6
        j = line.index(b'"', i)
        probe(
            "nextvar",
            n,
            {
                "category": "reject",
                "lines": [n, n],
                "byte_range_in_line": [i, j],
                "diagnostics": ["syntax.error.const"],
            },
            line[i:j],
            0,
            "loop control variable is immutable",
        )
    for n in range(197, 205):
        line = excerpt("locals", n, n)
        i = line.index(b', "') + 3
        j = line.index(b'"', i)
        probe(
            "locals",
            n,
            {
                "category": "reject",
                "lines": [n, n],
                "byte_range_in_line": [i, j],
                "diagnostics": ["syntax.error.const"],
            },
            line[i:j],
            0,
            "assignment to constant",
        )
    for first in (207, 212, 217):
        probe(
            "locals",
            first,
            {
                "category": "reject",
                "ranges": [(first, first + 1)],
                "diagnostics": ["syntax.error.const"],
            },
            excerpt("locals", first, first + 1),
            0,
            "captured constant",
        )
    for first, last, payload, diagnostic in [
        (306, 306, b"global none; X = 1", "global"),
        (307, 307, b"global none; function XX() end", "global"),
        (310, 310, b"global X<close>", "attribute"),
        (311, 311, b"global <close> *", "attribute"),
        (325, 326, None, "global"),
        (352, 353, None, "const"),
        (357, 360, None, "const"),
        (364, 366, None, "global"),
        (370, 373, None, "global"),
    ]:
        raw = excerpt("goto", first, last)
        origin = {"category": "reject", "diagnostics": ["syntax.error." + diagnostic]}
        if payload:
            at = raw.index(payload)
            origin.update(lines=[first, last], byte_range_in_line=[at, at + len(payload)])
            raw = raw[at : at + len(payload)]
        else:
            origin.update(ranges=[(first, last)])
            if b"]]" in raw:
                end = raw.index(b"]]")
                origin["byte_range_in_ranges"] = [0, end]
                raw = raw[:end]
        probe("goto", first, origin, raw, 0, "global declarations and scope policies")
    for file, n, s, topic in INVALID:
        raw = excerpt(file, n, n)
        i = raw.index(s)
        probe(
            file,
            n,
            {"category": "reject", "lines": [n, n], "byte_range_in_line": [i, i + len(s)]},
            raw[i : i + len(s)],
            0,
            topic,
        )
    assert len({r["name"] for r in rows}) == len(rows)
    totals = {}
    for category in ("syntax-accept", "syntax-reject", "language", "library"):
        c = Counter(row["verdicts"][category] for row in rows if category in row["verdicts"])
        totals[category] = {
            "total": sum(c.values()),
            **{k: c[k] for k in ("passed", "failed", "unsupported", "unrun")},
        }
    ledger = {
        "version": "Lua 5.5.1",
        "font_sha256": sha(FONT),
        "harfbuzz": hb.version_string(),
        "suite_complete": False,
        "unit": "reviewed range or payload; syntax and execution axes overlap",
        "totals": totals,
        "records": rows,
    }
    dump("coverage.json", ledger)
    print(json.dumps(totals))
    # Enforce every reviewed case while retaining separate full-file
    # diagnostics. Budget failures remain available even after a retry.
    for row in rows:
        for axis, verdict in row["verdicts"].items():
            assert verdict == "passed", (row["name"], axis, verdict)
    print(
        "GAP: remaining file-level coverage and context are tracked in inventory.json, not counted here."
    )


if __name__ == "__main__":
    observe()
