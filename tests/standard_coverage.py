"""Case-level ledger, including unresolved cases, separate from line probes.

The release archive, signatures and ranges are fixed independently of the
implementation. Never infer expected Lua behaviour by evaluating the source.
"""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed

import uharfbuzz as hb
from standard_chunks import FILES, REJECTED, RETURNED, VALID, cases_by_name, excerpt

from standard import FONT, ROOT, dump, sha, shape, wire


def error_message(first, last=None):
    """Keep the original environment setup, doit, and checkmessage."""
    end = last or first
    return (
        "library",
        "errors",
        first,
        end,
        1,
        "protected call error text",
        [(9, 11), (19, 31), (first, end)],
    )


def compiled_operator(line):
    """Both assert(load(...)) and the runtime error check must pass."""
    context = [(14, 16)] if line in (311, 313) else []
    return (
        "library",
        "math",
        line,
        line,
        2,
        "compiled expression raises the expected error",
        [*context, (64, 69), (306, 308), (line, line)],
    )


# Legal inputs. An assertion count means the whole range must return with
# exactly that many successful calls. Additional ranges deliberately cover
# families that the current machine cannot finish. No driver rewriting.
# Known gaps are exercised with the same verdict rules and output paths
# as regressions. They never receive credit for an expected interruption.
# Remove an item from this set as soon as the real assertions succeed.
OPEN_RANGES = [
    (
        "language",
        "calls",
        173,
        190,
        1,
        "tail calls through fifteen __call handlers in a wrapped thread",
    ),
    ("library", "constructs", 109, 130, 4, "four operations after 257 constants in a loaded chunk"),
    (
        "language",
        "nextvar",
        46,
        55,
        100,
        "sequence length after inserting and removing string keys",
    ),
    compiled_operator(312),
    error_message(162, 163),
    error_message(166),
    error_message(169),
    error_message(193),
    error_message(194),
    error_message(196),
    error_message(200),
    error_message(201),
    error_message(203),
    error_message(205),
    error_message(206),
    error_message(207),
    error_message(208),
    error_message(211, 212),
    error_message(217),
    error_message(220),
    error_message(221),
    error_message(222),
    error_message(223),
    error_message(226),
    error_message(230),
    error_message(231),
    error_message(232),
    error_message(233),
    error_message(234),
    error_message(235),
    error_message(236),
    error_message(237),
    error_message(248, 249),
    (
        "library",
        "memerr",
        224,
        227,
        0,
        "round trip the test program through dump and load",
        [(194, 200), (224, 227)],
    ),
    # Include the assertion inside the generated chunk in big.lua.
    (
        "library",
        "big",
        12,
        25,
        3,
        "build and load the large array constructor into a separate environment",
    ),
    ("library", "heavy", 54, 64, 2, "load just below and above the instruction limit"),
    (
        "library",
        "errors",
        644,
        676,
        8,
        "protected assertions and source locations",
        [(6, 6), (644, 676)],
    ),
    (
        "library",
        "nextvar",
        702,
        706,
        1,
        "deleting the previous array element while extending to 1000",
    ),
    (
        "library",
        "sort",
        16,
        42,
        28,
        "capacity allocation and memory counters",
        [(10, 13), (16, 42)],
    ),
    (
        "library",
        "locals",
        516,
        535,
        3,
        "traceback for error leaving a nested scope",
        [(237, 244), (516, 535)],
    ),
    (
        "library",
        "locals",
        537,
        544,
        2,
        "traceback in a variadic closing method",
        [(237, 244), (537, 544)],
    ),
    (
        "library",
        "vararg",
        249,
        257,
        26,
        "vararg reads do not allocate and the argument table supports writes",
        [(234, 257)],
    ),
    ("library", "literals", 125, 130, 512, "identify letters and continuation bytes with load"),
    (
        "library",
        "literals",
        135,
        144,
        2,
        "load generated 15001-byte names and capture both",
        [(11, 11), (135, 144)],
    ),
    ("library", "literals", 282, 295, 256, "generated four-byte strings in bracketed load inputs"),
    (
        "language",
        "closure",
        16,
        52,
        13,
        "one thousand independent captures and weak table collection",
    ),
    ("language", "attrib", 428, 432, 6002, "integral float keys from 3000 down to -3000"),
    (
        "language",
        "constructs",
        158,
        167,
        2,
        "nested numeric loops and shadowing of control variables",
    ),
    (
        "library",
        "math",
        434,
        438,
        35,
        "iterated tenth powers and conversions in bases 2 through 36",
    ),
    (
        "language",
        "math",
        144,
        154,
        360,
        "integer floor division in nested loops with subtype conversions",
    ),
    ("library", "pm", 125, 151, 11, "charset construction with 128 return values"),
    ("library", "pm", 262, 272, 4, "large repetitions and backtracking"),
    (
        "library",
        "math",
        668,
        668,
        1,
        "trigonometric identity with fractional argument",
        [(23, 30), (72, 80), (668, 668)],
    ),
    (
        "library",
        "math",
        680,
        680,
        1,
        "square root to the measured float tolerance",
        [(23, 30), (72, 80), (680, 680)],
    ),
    ("library", "math", 681, 681, 1, "logarithm change of base", [(23, 30), (72, 80), (681, 681)]),
]
# These three complete blocks refer to upstream random state. They
# exercise jump validation only. Keep the actual runtime stop on file
# without crediting or penalizing any assertion in the random tests.
SYNTAX_RANGES = [
    ("syntax", "tracegc", 1, 45, None, "module syntax only, runtime depends on io.stderr"),
] + [
    ("syntax", "math", first, last, None, "control flow across a complete loop")
    for first, last in [(891, 925), (928, 960), (962, 978)]
]

RANGES = [
    # These protected calls intentionally ignore the two results. A
    # successful return proves only that control reaches the end.
    ("library", "vararg", 160, 161, 0, "protected select with indices outside the immediate range"),
    (
        "library",
        "code",
        468,
        471,
        1,
        "load rejects a generated call requiring the reserved register",
        [(4, 4), (462, 462), (468, 471)],
    ),
    ("library", "goto", 17, 19, 2, "label outside loaded block", [(4, 6), (12, 15), (17, 19)]),
    ("library", "goto", 21, 23, 2, "duplicate label diagnostic", [(4, 6), (12, 15), (21, 23)]),
    (
        "library",
        "goto",
        27,
        36,
        3,
        "scope of variable in jump diagnostic",
        [(4, 6), (12, 15), (27, 36)],
    ),
    ("library", "goto", 39, 41, 2, "cannot jump into a loaded block", [(4, 6), (12, 15), (39, 41)]),
    ("library", "goto", 43, 50, 1, "cannot jump into repeat scope", [(4, 6), (12, 15), (43, 50)]),
    *(compiled_operator(line) for line in (309, 310, 311, 313, 314)),
    *(
        (
            "library",
            "math",
            line,
            line,
            1,
            "nonfinite float has no integer representation",
            [(64, 69), (318, 318), (line, line)],
        )
        for line in (319, 320, 321)
    ),
    (
        "language",
        "math",
        346,
        346,
        1,
        "integer conversion of the exact lower bound",
        [(14, 14), (318, 318), (346, 346)],
    ),
    *(
        error_message(line)
        for line in (150, 151, 152, 153, 155, 156, 157, 158, 159, 174, 185, 186, 188, 189, 195)
    ),
    error_message(160),
    error_message(175, 178),
    error_message(179, 182),
    error_message(213, 214),
    error_message(215),
    error_message(216),
    error_message(218),
    error_message(227),
    error_message(228),
    error_message(229),
    error_message(238),
    error_message(239),
    error_message(240),
    error_message(241),
    error_message(242),
    error_message(253),
    error_message(255),
    error_message(256),
    error_message(257),
    error_message(258),
    error_message(259),
    error_message(260),
    ("library", "all", 1, 57, 0, "entry banner through the first print, before seeding"),
    # Only the bodies and their lexical dependencies. The outer testamem
    # calls require the C harness to set and count allocation failures.
    ("language", "memerr", 143, 150, 0, "inner scope closes before returning the flag"),
    ("library", "memerr", 219, 220, 0, "replacement function called on both captures"),
    (
        "language",
        "memerr",
        255,
        258,
        0,
        "returned closure captures its argument",
        [(253, 253), (255, 258)],
    ),
    ("library", "memerr", 262, 267, 1, "length of the first yield and a second resume"),
    (
        "library",
        "memerr",
        274,
        274,
        0,
        "concatenate 100 strings with 99 separators",
        [(271, 272), (274, 274)],
    ),
    ("language", "memerr", 279, 282, 0, "non-tail recursion returns 101"),
    (
        "library",
        "goto",
        297,
        385,
        18,
        "global diagnostics, name shadowing and redeclarations",
        [(4, 6), (297, 385)],
    ),
    ("library", "goto", 320, 321, 1, "_ENV cannot be global", [(4, 6), (297, 300), (320, 321)]),
    (
        "language",
        "code",
        12,
        21,
        1,
        "mixed local and constant initialization after constant expressions",
        [(4, 4), (12, 21)],
    ),
    (
        "library",
        "api",
        898,
        898,
        1,
        "load and call a table insertion without the surrounding C finalizer",
    ),
    (
        "library",
        "files",
        338,
        340,
        1,
        "string length after ten concatenations",
        [(4, 4), (338, 340)],
    ),
    (
        "library",
        "goto",
        328,
        334,
        1,
        "global is an identifier outside test mode",
        [(4, 6), (303, 303), (328, 334)],
    ),
    (
        "library",
        "goto",
        305,
        307,
        2,
        "global none in loaded source",
        [(4, 6), (297, 300), (305, 307)],
    ),
    (
        "library",
        "goto",
        309,
        311,
        2,
        "close attribute and globals in loaded source",
        [(4, 6), (297, 300), (309, 311)],
    ),
    (
        "library",
        "goto",
        323,
        326,
        1,
        "nested function rejects undeclared globals",
        [(4, 6), (297, 300), (323, 326)],
    ),
    (
        "library",
        "goto",
        351,
        354,
        1,
        "function body cannot reassign global constant",
        [(4, 6), (297, 300), (351, 354)],
    ),
    (
        "library",
        "goto",
        356,
        361,
        1,
        "line number in a dynamically loaded global error",
        [(4, 6), (297, 300), (356, 361)],
    ),
    (
        "library",
        "goto",
        363,
        367,
        1,
        "wildcard constant declaration",
        [(4, 6), (297, 300), (363, 367)],
    ),
    (
        "library",
        "goto",
        369,
        374,
        1,
        "wildcard constant hides earlier global",
        [(4, 6), (297, 300), (369, 374)],
    ),
    (
        "library",
        "errors",
        666,
        676,
        3,
        "assert rejects missing arguments and preserves table and nil errors",
        [(644, 647), (666, 676)],
    ),
    (
        "language",
        "code",
        150,
        154,
        1,
        "four adjacent local cells all return to nil",
        [(4, 4), (150, 154)],
    ),
    (
        "language",
        "code",
        442,
        452,
        1,
        "nested closures retain a string constant before the opcode checks",
        [(4, 4), (442, 452)],
    ),
    (
        "library",
        "code",
        476,
        478,
        1,
        "load accepts fifty list fields before inspecting generated code",
        [(4, 4), (476, 478)],
    ),
    (
        "library",
        "cstack",
        36,
        42,
        1,
        "match eighty optional characters before the large pattern error check",
    ),
    (
        "library",
        "cstack",
        113,
        129,
        1,
        "nested resume of yielded wrappers reports failure to pcall",
    ),
    (
        "language",
        "verybig",
        7,
        48,
        5,
        "method calls and decimal arithmetic after the 256-element constructor",
    ),
    ("library", "db", 705, 711, 7, "traceback messages, stack levels and non-string values"),
    ("library", "db", 713, 716, 1, "native protected caller name in a traceback"),
    *(
        ("library", "math", n, n, 1, "remainder with math.pi and an exact decimal divisor")
        for n in (575, 576)
    ),
    ("library", "coroutine", 539, 549, 4, "resume from another active coroutine reports normal"),
    (
        "language",
        "goto",
        262,
        289,
        4,
        "jumping within and across the lexical extent of a close binding",
    ),
    (
        "library",
        "coroutine",
        148,
        233,
        21,
        "thread lifetimes and error propagation",
        [(144, 146), (148, 233)],
    ),
    ("library", "coroutine", 557, 574, 2, "discarded xpcall protected boundary while closing"),
    (
        "library",
        "coroutine",
        252,
        287,
        4,
        "resume with a protected chain of closing methods",
        [(144, 146), (252, 287)],
    ),
    (
        "library",
        "coroutine",
        237,
        249,
        2,
        "debug metadata while closing across pcall",
        [(144, 146), (237, 249)],
    ),
    (
        "library",
        "coroutine",
        291,
        338,
        7,
        "self-close through a replacement function",
        [(144, 146), (291, 338)],
    ),
    ("library", "coroutine", 354, 368, 11, "iterator across xpcall and pcall"),
    ("library", "coroutine", 552, 554, 1, "recursive wrapping depth limit"),
    ("library", "coroutine", 383, 396, 3, "gsub prevents a yield inside the callback only"),
    (
        "library",
        "coroutine",
        506,
        519,
        2,
        "resuming the normal main thread and a running wrapper",
        [(144, 146), (506, 519)],
    ),
    (
        "library",
        "coroutine",
        523,
        535,
        2,
        "resume during close retains the original error",
        [(144, 146), (523, 535)],
    ),
    ("library", "coroutine", 577, 588, 4, "a failed resume keeps closed upvalues stable"),
    (
        "library",
        "coroutine",
        1255,
        1261,
        2,
        "nested protected calls in a wrapped thread after the testC section",
    ),
    (
        "library",
        "calls",
        210,
        219,
        32,
        "stack metadata counts callable-table receiver arguments",
        [(196, 196), (210, 219)],
    ),
    ("library", "gc", 12, 18, 4, "mode switching and returned previous mode"),
    ("library", "math", 545, 545, 1, "signed scientific conversion to a large float"),
    (
        "language",
        "events",
        453,
        455,
        5,
        "outer environment survives nested callable tables",
        [(8, 19), (433, 455)],
    ),
    # The find() helper in nextvar asserts once per visited non-nil
    # binding, plus one final identity check. The initial environment
    # has 30 entries, print is seventh and a newly written field is first.
    (
        "library",
        "nextvar",
        384,
        384,
        8,
        "next and pairs find print in the base environment",
        [(360, 360), (366, 384)],
    ),
    (
        "library",
        "nextvar",
        385,
        385,
        8,
        "next returns the print function",
        [(360, 360), (366, 374), (385, 385)],
    ),
    (
        "library",
        "nextvar",
        387,
        387,
        31,
        "enumerate global fields until missing name",
        [(360, 360), (366, 374), (387, 387)],
    ),
    (
        "library",
        "nextvar",
        390,
        390,
        31,
        "missing field after writing nil via computed key",
        [(360, 360), (366, 374), (389, 390)],
    ),
    (
        "library",
        "nextvar",
        392,
        392,
        2,
        "new field in global iteration",
        [(360, 360), (366, 374), (391, 392)],
    ),
    (
        "language",
        "math",
        253,
        254,
        2,
        "half unit either side of the integer precision boundary",
        [(23, 30), (244, 245), (253, 254)],
    ),
    (
        "language",
        "calls",
        283,
        315,
        18,
        "recursive unpack, holes, adjusted returns and table constructor tails",
    ),
    ("library", "calls", 319, 322, 1, "surplus arguments to raw operations, sine and sort"),
    ("language", "calls", 495, 501, 1, "long method name, implicit self and member access"),
    (
        "library",
        "nextvar",
        547,
        570,
        15,
        "insert and remove preserve explicit n and a negative key",
    ),
    (
        "library",
        "nextvar",
        572,
        574,
        15,
        "insert and remove keep an absent n and a negative key",
        [(547, 566), (572, 574)],
    ),
    (
        "library",
        "nextvar",
        576,
        578,
        15,
        "removing from the empty sequence leaves the minus-one key",
        [(547, 566), (576, 578)],
    ),
    (
        "language",
        "math",
        53,
        54,
        1,
        "near the significand boundary a unit step down is distinguishable",
        [(23, 30), (53, 54)],
    ),
    (
        "library",
        "pm",
        131,
        133,
        1,
        "string.char consumes two recursive lists of 128 bytes",
        [(125, 133)],
    ),
    ("language", "calls", 223, 238, 3, "__call chain overflow in regular and tail calls"),
    (
        "language",
        "calls",
        196,
        208,
        17,
        "15 chained __call receivers prepend to the packed argument list",
        [(196, 208)],
    ),
    (
        "library",
        "math",
        863,
        876,
        3,
        "random word and upper bits scaled to float precision",
        [(14, 16), (23, 30), (72, 80), (844, 844), (853, 877)],
    ),
    (
        "language",
        "calls",
        93,
        108,
        10,
        "nested caller catches recursive failures without executing exit",
    ),
    (
        "language",
        "calls",
        127,
        159,
        7,
        "tail call arguments, callable table, missing values and vararg forwarding",
    ),
    (
        "language",
        "calls",
        240,
        242,
        1,
        "call anonymous function in statement and expression position",
        [(240, 242)],
    ),
    (
        "language",
        "calls",
        248,
        267,
        1,
        "fixed point closures capture functions passed across nested calls",
    ),
    (
        "language",
        "calls",
        269,
        277,
        1,
        "return a closure capturing four arguments and an outer value",
    ),
    (
        "language",
        "math",
        190,
        190,
        1,
        "negative integer exponent and reciprocal",
        [(23, 30), (72, 80), (190, 190)],
    ),
    (
        "language",
        "math",
        246,
        251,
        6,
        "compare an integral float with neighboring integers",
        [(23, 30), (244, 251)],
    ),
    (
        "language",
        "nextvar",
        58,
        73,
        101,
        "sparse keys after deletion and a new high index (no T.querytab observation)",
        [(36, 43), (58, 73)],
    ),
    (
        "library",
        "nextvar",
        84,
        92,
        100,
        "append through #t after a sequence allocation hint (no T.querytab observation)",
        [(36, 43), (84, 92)],
    ),
    (
        "language",
        "nextvar",
        870,
        886,
        12,
        "generic loop unpacks results, supplies nil and calls without extra arguments",
    ),
    (
        "library",
        "sort",
        23,
        28,
        21,
        "fresh sequence capacity has no initial elements and supports append",
        [(17, 17), (20, 20), (23, 28)],
    ),
    (
        "library",
        "sort",
        39,
        41,
        3,
        "C int range and power of two hash overflow",
        [(10, 13), (38, 41)],
    ),
    ("language", "nextvar", 96, 102, 3, "ipairs visits the sequence and skips named keys"),
    ("language", "nextvar", 105, 112, 5, "false values do not stop ipairs", [(96, 96), (105, 112)]),
    ("library", "nextvar", 115, 115, 1, "ipairs returns a shared iterator function"),
    ("library", "nextvar", 118, 124, 2, "ipairs wraps at the maximum integer"),
    ("library", "nextvar", 364, 364, 1, "empty next results in a single-value comparison"),
    (
        "library",
        "nextvar",
        395,
        395,
        1,
        "next rejects an invalid initial key",
        [(8, 11), (395, 395)],
    ),
    (
        "library",
        "nextvar",
        398,
        399,
        2,
        "pairs and ipairs require an argument",
        [(8, 11), (398, 399)],
    ),
    (
        "library",
        "nextvar",
        463,
        466,
        4,
        "Lua maxn over empty, string and numeric keys",
        [(455, 461), (463, 466)],
    ),
    (
        "library",
        "nextvar",
        467,
        467,
        1,
        "order numeric and calculated floating keys",
        [(455, 461), (467, 467)],
    ),
    ("library", "nextvar", 472, 474, 1, "sparse keys at powers of two"),
    (
        "library",
        "math",
        732,
        733,
        2,
        "floor and ceil reject non-numeric objects",
        [(64, 67), (732, 733)],
    ),
    ("library", "math", 740, 741, 2, "non-integral math.pi and its negative"),
    ("language", "math", 802, 805, 2, "equality and division distinguish the signs of zero"),
    (
        "language",
        "math",
        806,
        809,
        2,
        "signed zero keys share the same table entry",
        [(802, 803), (806, 809)],
    ),
    ("language", "math", 810, 814, 2, "division by infinity produces signed zeros"),
    ("library", "math", 701, 701, 1, "parse a long decimal with leading and trailing spaces"),
    (
        "library",
        "math",
        378,
        379,
        2,
        "overflowing decimal integer conversion and result type",
        [(84, 86), (378, 379)],
    ),
    (
        "language",
        "math",
        388,
        389,
        2,
        "large decimal integer and float literals",
        [(84, 86), (388, 389)],
    ),
    (
        "language",
        "nextvar",
        386,
        386,
        1,
        "locate a base function through pairs and _G",
        [(376, 381), (386, 386)],
    ),
    (
        "language",
        "nextvar",
        388,
        388,
        1,
        "search for an absent keyword in _G",
        [(376, 381), (388, 388)],
    ),
    (
        "library",
        "nextvar",
        908,
        919,
        24,
        "pairs forwards the fourth result to the generic for close slot",
        [(891, 891), (897, 900), (908, 919)],
    ),
    ("library", "nextvar", 925, 934, 11, "ipairs reads the indexed sequence through a metatable"),
    (
        "library",
        "nextvar",
        938,
        955,
        1,
        "yield from a pairs metamethod before invoking its iterator",
    ),
    ("language", "nextvar", 448, 452, 41, "all sequence lengths through forty"),
    (
        "language",
        "nextvar",
        391,
        392,
        2,
        "next sees a newly written global",
        [(360, 360), (366, 374), (391, 392)],
    ),
    ("library", "nextvar", 738, 739, 1, "load rejects assignment to the numeric for control"),
    ("library", "nextvar", 741, 742, 1, "load rejects assignment to the iterator control"),
    (
        "language",
        "nextvar",
        349,
        358,
        1,
        "finite border of a sparse table indexed by descending powers of two",
    ),
    (
        "library",
        "errors",
        526,
        529,
        1,
        "line of duplicate label in a loaded chunk",
        [(520, 524), (526, 529)],
    ),
    (
        "library",
        "constructs",
        240,
        261,
        4,
        "attribute names and assignment locations in loaded errors",
        [(9, 11), (240, 261)],
    ),
    (
        "library",
        "errors",
        531,
        534,
        1,
        "line of undeclared read in a loaded chunk",
        [(520, 524), (531, 534)],
    ),
    (
        "library",
        "errors",
        536,
        538,
        1,
        "line of duplicate closing attribute in a loaded chunk",
        [(520, 524), (536, 538)],
    ),
    (
        "library",
        "strings",
        225,
        243,
        12,
        "reload quoted values including floats and infinities",
        [(14, 17), (225, 243)],
    ),
    ("library", "strings", 317, 329, 52, "exact hexadecimal floating conversions and round trips"),
    (
        "library",
        "vararg",
        199,
        209,
        2,
        "loaded read-only variadic parameters, including captured writes",
    ),
    (
        "library",
        "vararg",
        212,
        218,
        1,
        "read-only global with a named environment parameter",
        [(212, 218), (231, 231)],
    ),
    ("language", "calls", 592, 600, 3, "254 returned values and the compiler's 255-value limit"),
    ("library", "strings", 331, 332, 2, "hexadecimal floats preserve the sign of zero"),
    ("library", "strings", 334, 339, 4, "infinite, NaN and signed zero hexadecimal conversions"),
    ("library", "strings", 341, 346, 2, "optional hexadecimal precision and sign modifiers"),
    ("library", "locals", 227, 233, 2, "reject duplicate to-be-closed attributes"),
    (
        "language",
        "locals",
        247,
        262,
        3,
        "reverse close order, nil and false locals, adjusted initializer list",
        [(237, 244), (247, 262)],
    ),
    (
        "library",
        "locals",
        264,
        306,
        9,
        "close before returning, preserving caller and results",
        [(235, 244), (264, 306)],
    ),
    (
        "language",
        "locals",
        309,
        331,
        9,
        "close argument count on lexical, return and error exits",
        [(237, 244), (309, 331)],
    ),
    ("language", "locals", 337, 347, 2, "constant locals do not change the closing level"),
    (
        "language",
        "locals",
        349,
        367,
        2,
        "generic for closes even when the first iterator result is nil",
    ),
    (
        "language",
        "locals",
        371,
        390,
        2,
        "call before closing and preserve every result",
        [(237, 244), (371, 390)],
    ),
    (
        "language",
        "locals",
        393,
        413,
        2,
        "return expression evaluated before iterator close",
        [(237, 244), (393, 413)],
    ),
    ("language", "locals", 416, 433, 1, "generic for closes with a captured control variable"),
    (
        "language",
        "locals",
        436,
        470,
        5,
        "errors during closing propagate to remaining methods",
        [(237, 244), (436, 470), (545, 545)],
    ),
    (
        "library",
        "locals",
        473,
        514,
        9,
        "protected caller and error replacement during close",
        [(237, 244), (473, 514)],
    ),
    (
        "language",
        "locals",
        548,
        578,
        5,
        "non-closable values and removed or replaced metamethod",
        [(237, 244), (548, 578)],
    ),
    (
        "language",
        "locals",
        581,
        621,
        7,
        "nested close methods, results and error order",
        [(237, 244), (581, 621)],
    ),
    (
        "library",
        "locals",
        184,
        220,
        12,
        "loaded declarations report the actual constant name through nested scopes",
    ),
    (
        "library",
        "errors",
        699,
        701,
        1,
        "failed nested load returns nil and the surrounding chunk still runs",
        [(19, 24), (699, 701)],
    ),
    (
        "library",
        "strings",
        397,
        397,
        1,
        "reject a non-table concat argument",
        [(14, 17), (397, 397)],
    ),
    (
        "library",
        "strings",
        398,
        400,
        2,
        "concat errors identify both integer extremes",
        [(10, 17), (398, 400)],
    ),
    (
        "library",
        "strings",
        410,
        415,
        5,
        "concat checks empty and inclusive ranges at integer limits",
        [(10, 11), (410, 415)],
    ),
    ("library", "strings", 461, 466, 2, "wrapped coroutine continues the same pattern iterator"),
    ("library", "strings", 359, 359, 1, "general uppercase float conversion"),
    ("library", "strings", 366, 367, 2, "exponent alignment and leading zeroes"),
    (
        "library",
        "db",
        33,
        40,
        6,
        "reject bad options, check unavailable stack levels and native function metadata",
        [(6, 6), (33, 40)],
    ),
    (
        "library",
        "locals",
        169,
        169,
        8,
        "observe the defining environment through an explicit global declaration",
        [(8, 8), (77, 81), (155, 181)],
    ),
    (
        "library",
        "locals",
        77,
        89,
        6,
        "environment upvalue of a loaded chunk",
        [(8, 8), (77, 89)],
    ),
    ("library", "closure", 239, 277, 20, "upvalue identity and joining"),
    (
        "library",
        "constructs",
        305,
        311,
        4,
        "function name observed by the debug library in comparisons",
    ),
    ("language", "goto", 166, 227, 39, "jumps into fresh scopes retain distinct captured locals"),
    (
        "library",
        "db",
        571,
        597,
        13,
        "enumerate and update shared cells, then inspect an iterator",
        [(6, 6), (571, 597)],
    ),
    (
        "library",
        "db",
        720,
        740,
        7,
        "inspect parameter and capture counts on Lua functions, the main chunk and primitives",
        [(6, 6), (720, 740)],
    ),
    (
        "library",
        "literals",
        167,
        170,
        2,
        "compile and run a nested long-bracket literal",
        [(161, 161), (167, 170)],
    ),
    # These are complete calls to the archive's lexerror helper. A load
    # failure alone is insufficient: string.find must see the exact suffix.
    *(
        (
            "library",
            "literals",
            f"lex-{line}",
            line,
            1,
            topic,
            [(82, 86), (line, line)],
        )
        for first, last, topic in [
            (88, 100, "malformed escape and near-token spelling"),
            (102, 104, "decimal byte out of range and following character"),
            (107, 113, "Unicode escape range, digits and unmatched braces"),
            (116, 122, "end-of-input diagnostics in unfinished literals"),
        ]
        for line in range(first, last + 1)
    ),
    ("language", "goto", 463, 474, 4, "run-time errors on global redefinition via load"),
    (
        "library",
        "calls",
        342,
        343,
        2,
        "incremental reader and explicit global environment",
        [(326, 336), (342, 343)],
    ),
    ("library", "vararg", 142, 150, 9, "run a loaded vararg chunk with five arguments and none"),
    ("library", "pm", 213, 221, 2, "runtime loading from a replacement"),
    (
        "language",
        "constructs",
        263,
        293,
        8,
        "load a multiline function and compare short circuit results",
    ),
    ("library", "strings", 394, 394, 1, "comment ending at EOF in a loaded program", [(394, 394)]),
    ("library", "calls", 431, 431, 2, "environment and varargs", [(431, 431)]),
    (
        "library",
        "calls",
        435,
        445,
        2,
        "closures returned by a chunk assembled a byte at a time",
        [(329, 336), (435, 445)],
    ),
    ("library", "literals", 11, 15, 2, "load a chunk with whitespace and a NUL in a string"),
    ("library", "literals", 326, 328, 2, "string.format %q and load round trip"),
    ("library", "literals", "331-load", 331, 1, "unfinished dynamic string", [(331, 331)]),
    (
        "library",
        "literals",
        "332-load",
        332,
        1,
        "unescaped newline in a dynamic string",
        [(332, 332)],
    ),
    ("library", "literals", "333-load", 333, 1, "invalid decimal escape", [(333, 333)]),
    ("library", "literals", "334-load", 334, 1, "invalid bracket delimiter", [(334, 334)]),
    ("library", "literals", 336, 343, 3, "load diagnostics for malformed numerals"),
    (
        "library",
        "strings",
        207,
        207,
        1,
        "reload the quoted string containing a newline",
        [(204, 204), (207, 207)],
    ),
    ("library", "strings", 208, 209, 1, "reload adjacent decimal escapes and digits"),
    ("library", "math", 385, 385, 1, "load signed minimum as decimal text", [(14, 14), (385, 385)]),
    (
        "library",
        "math",
        386,
        386,
        1,
        "load integer maximum without losing precision",
        [(14, 14), (84, 86), (386, 386)],
    ),
    ("language", "locals", 44, 48, 1, "local in a dynamically loaded chunk"),
    ("library", "vararg", 137, 139, 2, "load a chunk returning the main vararg list"),
    (
        "library",
        "calls",
        87,
        90,
        1,
        "repeated dynamic lookup and multiple returns",
        [(80, 84), (87, 90)],
    ),
    ("library", "calls", 86, 86, 2, "load a nested call and recurse", [(80, 86)]),
    ("library", "calls", 346, 346, 1, "reader with binary-only mode", [(326, 340), (346, 346)]),
    (
        "library",
        "calls",
        347,
        347,
        1,
        "text with binary-only mode",
        [(326, 328), (338, 340), (347, 347)],
    ),
    ("library", "calls", 349, 350, 1, "reader immediately returning nil", [(349, 350)]),
    ("library", "calls", 352, 352, 1, "reader returning a boolean", [(352, 352)]),
    ("library", "calls", 356, 358, 1, "nil reader result terminates the chunk", [(356, 358)]),
    ("library", "calls", 410, 410, 1, "malformed reader input", [(329, 340), (410, 410)]),
    ("library", "calls", 411, 411, 1, "malformed text", [(338, 340), (411, 411)]),
    ("library", "calls", 412, 412, 1, "reader exception", [(338, 340), (412, 412)]),
    ("library", "calls", 415, 415, 1, "numeric environment", [(415, 415)]),
    ("library", "utf8", 37, 38, 2, "offset beyond the first and last byte"),
    (
        "library",
        "utf8",
        126,
        145,
        13,
        "codes rejects invalid UTF-8 and stops at invalid indices",
        [(13, 16), (126, 145)],
    ),
    *(
        ("library", "utf8", i, i, 1, "offset checks its starting byte", [(13, 16), (i, i)])
        for i in range(148, 156)
    ),
    (
        "library",
        "utf8",
        158,
        159,
        2,
        "length rejects both invalid endpoints",
        [(13, 16), (158, 159)],
    ),
    (
        "library",
        "utf8",
        161,
        167,
        2,
        "offset counts the bytes actually present in a truncated sequence",
    ),
    ("library", "utf8", 170, 172, 11, "expand every byte into an array, then check positions"),
    ("library", "utf8", 178, 180, 1, "decode the valid prefix of a damaged string"),
    *(
        (
            "library",
            "utf8",
            i,
            i,
            1,
            "diagnostic on a malformed sequence or an invalid byte range",
            [(13, 16), (178, 178), (i, i)],
        )
        for i in [181, 182, 185, 186]
    ),
    (
        "library",
        "utf8",
        183,
        184,
        1,
        "an empty codepoint range returns no values",
        [(178, 179), (183, 184)],
    ),
    (
        "library",
        "utf8",
        201,
        202,
        2,
        "character values outside the 31-bit encoding",
        [(13, 16), (201, 202)],
    ),
    *(
        (
            "library",
            "utf8",
            i,
            i,
            2,
            "invalid codepoint and length failure",
            [(13, 16), (204, 207), (i, i)],
        )
        for i in [210, 213, 214, 217, 218, 219, 220, 224, 225, 226, 227]
    ),
    ("library", "utf8", 251, 252, 1, "six-byte escape boundaries"),
    ("library", "utf8", 255, 256, 1, "five-byte escape lengths"),
    ("library", "utf8", 259, 260, 1, "four-byte escape lengths"),
    (
        "library",
        "utf8",
        280,
        289,
        35,
        "match positions and lengths in a mixed script string including NUL",
        [(264, 264), (280, 289)],
    ),
    *(
        ("library", "strings", i, i, 1, "character byte out of range", [(14, 17), (i, i)])
        for i in [102, 103, 104, 105]
    ),
    *(
        (
            "library",
            "strings",
            i,
            i,
            1,
            "repetition with an impossible result length",
            [(14, 17), (i, i)],
        )
        for i in [114, 115]
    ),
    (
        "language",
        "vararg",
        59,
        70,
        2,
        "twenty unpacked values sent to variadic and fixed-arity callees",
        [(25, 25), (55, 70)],
    ),
    (
        "library",
        "vararg",
        75,
        75,
        1,
        "forward all twenty unpacked arguments to math.max",
        [(25, 25), (55, 56), (72, 75)],
    ),
    (
        "language",
        "vararg",
        166,
        176,
        0,
        "call a function with 49 missing formal arguments and two local lists",
    ),
    ("language", "vararg", 187, 197, 2, "capture a named rest table from a nested function"),
    (
        "language",
        "vararg",
        220,
        230,
        2,
        "bind _ENV as the named parameter in two global declarations",
    ),
    (
        "language",
        "vararg",
        234,
        245,
        12,
        "read named argument slots with mixed keys",
        [(234, 245), (257, 257)],
    ),
    ("language", "vararg", 252, 256, 1, "write through a named vararg table"),
    # Keep the short pair as well as both complete callback loops. Returning
    # the matched bytes must still allocate a new long string, unlike nil.
    ("library", "pm", 422, 449, 206, "identity and reuse after substitution"),
    (
        "library",
        "pm",
        428,
        428,
        2,
        "reuse on no match and on absent replacement keys",
        [(422, 428), (449, 449)],
    ),
    (
        "library",
        "math",
        853,
        861,
        1,
        "first low bits after seed 1007",
        [(14, 16), (844, 844), (853, 861), (877, 877)],
    ),
    ("library", "math", 879, 889, 2, "replay both returned seed words"),
    (
        "library",
        "math",
        1051,
        1056,
        4,
        "wrong arity and empty intervals",
        [(14, 14), (844, 844), (1051, 1056)],
    ),
    ("library", "strings", 217, 217, 1, "decimal fixed precision round trip"),
    ("library", "strings", 357, 357, 1, "alternate fixed precision form with explicit sign"),
    (
        "library",
        "strings",
        255,
        259,
        3,
        "fallback name and invalid tostring results",
        [(14, 17), (252, 259)],
    ),
    ("library", "strings", 222, 223, 1, "quote a long string containing percent signs"),
    (
        "language",
        "vararg",
        114,
        117,
        3,
        "thirty values including holes from a named argument table",
        [(104, 117), (134, 134)],
    ),
    ("language", "vararg", 122, 124, 1, "expand ten thousand nil results after a prefix"),
    ("library", "coroutine", 343, 351, 4, "attempt to yield inside a sort comparator"),
    ("library", "sort", 50, 50, 1, "reject extra arguments to insert", [(10, 13), (50, 50)]),
    ("library", "sort", 76, 85, 1, "unpack through the numeric type's length and index methods"),
    (
        "library",
        "sort",
        88,
        114,
        15,
        "empty and huge return intervals, integer endpoints and holes",
        [(6, 7), (10, 13), (47, 47), (88, 114)],
    ),
    (
        "library",
        "sort",
        116,
        120,
        2,
        "reject a noninteger length in insert",
        [(10, 13), (116, 120)],
    ),
    ("library", "sort", 137, 137, 1, "reject an invalid source for move", [(10, 13), (137, 137)]),
    *(
        ("library", "sort", a, b, count, label, [(6, 7), (139, 142), (a, b)])
        for a, b, count, label in [
            (171, 173, 6, "copy the last three integer keys"),
            (175, 177, 6, "copy the first three integer keys"),
            (179, 180, 4, "copy to the upper signed limit"),
            (182, 183, 4, "copy from the upper limit to the lower limit"),
            (185, 186, 4, "copy from the lower limit to the upper limit"),
            (188, 203, 22, "read and write methods, formatting and interrupted copy"),
        ]
    ),
    (
        "library",
        "sort",
        206,
        223,
        6,
        "first reads and writes in huge, interrupted moves",
        [(6, 7), (206, 223)],
    ),
    (
        "library",
        "sort",
        225,
        228,
        4,
        "reject overlong source spans",
        [(6, 7), (10, 13), (225, 228)],
    ),
    ("library", "sort", 229, 231, 3, "reject destination overflow", [(6, 7), (10, 13), (229, 231)]),
    (
        "library",
        "sort",
        238,
        242,
        2,
        "negative and excessive array lengths",
        [(6, 6), (10, 13), (238, 242)],
    ),
    # Three checkerror calls. The additional assert calls in the comparator
    # depend on the sorting algorithm. Pin our call count for regressions.
    ("library", "sort", 245, 252, 9, "inconsistent order on three arrays", [(10, 13), (245, 252)]),
    ("library", "sort", 255, 266, 11, "sort month names and verify each neighboring pair"),
    ("library", "sort", 328, 328, 0, "bare table argument and empty sequence"),
    (
        "library",
        "sort",
        335,
        337,
        5,
        "sort strings containing zero and high bytes",
        [(255, 260), (335, 337)],
    ),
    *(
        ("library", "strings", n, n, 1, topic)
        for n, topic in [
            (212, "empty format string"),
            (215, "embedded zero bytes in format text"),
            (245, "zero bytes in both format text and argument"),
            (249, "nil and boolean string conversion"),
        ]
    ),
    (
        "language",
        "vararg",
        104,
        120,
        2,
        "raw integer slots after mutating a named argument table",
        [(104, 112), (119, 120), (134, 134)],
    ),
    (
        "language",
        "vararg",
        126,
        133,
        4,
        "reject a negative, overflowing or noninteger argument count",
        [(122, 122), (126, 133)],
    ),
    (
        "library",
        "nextvar",
        608,
        637,
        32,
        "all array operations through a virtual table",
        [(608, 637), (652, 652)],
    ),
    (
        "library",
        "nextvar",
        639,
        644,
        33,
        "new keys trigger exactly ten writes",
        [(608, 628), (631, 631), (639, 644), (652, 652)],
    ),
    (
        "library",
        "nextvar",
        647,
        650,
        1,
        "join using computed indices and length",
        [(608, 608), (631, 631), (647, 652)],
    ),
    ("library", "nextvar", 655, 662, 1, "insert wraps at the signed upper bound"),
    (
        "library",
        "strings",
        170,
        176,
        6,
        "pointer formatting of values without identities, tables, functions and threads",
    ),
    (
        "library",
        "strings",
        179,
        185,
        6,
        "pointer equality and left and right justification",
        [(170, 170), (179, 185)],
    ),
    *(
        ("library", "strings", first, last, 1, what, [(161, 163), (first, last)])
        for first, last, what in [
            (187, 190, "two table identities"),
            (192, 196, "interning equal short strings"),
            (198, 201, "distinct long strings"),
        ]
    ),
    ("library", "strings", 204, 205, 1, "quote, newline, backslash and high bytes"),
    ("library", "strings", 206, 206, 1, "quote a zero byte at the end of a string"),
    ("library", "strings", 210, 211, 1, "high bytes, characters and hex digits around zero bytes"),
    ("library", "strings", 213, 214, 1, "alignment flags on repeated character conversions"),
    (
        "library",
        "strings",
        216,
        216,
        1,
        "literal percent followed by a decimal and a zero padded field",
    ),
    ("library", "strings", 218, 218, 1, "long left aligned string field"),
    ("library", "strings", 220, 221, 1, "truncate a long run of percent signs"),
    (
        "library",
        "strings",
        242,
        242,
        1,
        "tables have no quoted literal form",
        [(14, 17), (242, 242)],
    ),
    ("library", "strings", 246, 246, 1, "reject embedded zero with width", [(14, 17), (246, 246)]),
    ("library", "strings", 250, 251, 2, "clip boolean string representations"),
    ("library", "strings", 262, 266, 5, "signed padding and upper-case hexadecimal"),
    ("library", "strings", 290, 313, 17, "format 32- and 64-bit limits, exact floats and shifts"),
    ("library", "strings", 351, 356, 6, "alternate forms, alignment, sign and integer precision"),
    ("library", "strings", 358, 358, 1, "left aligned character"),
    ("library", "strings", 360, 361, 2, "zero and empty precision"),
    (
        "library",
        "strings",
        372,
        391,
        15,
        "malformed and oversized conversions, argument and modifier errors",
        [(14, 17), (372, 391)],
    ),
    ("library", "strings", 401, 403, 3, "empty tables and a separator containing a zero byte"),
    ("library", "errors", 645, 659, 4, "non-string error objects through pcall and xpcall"),
    ("library", "coroutine", 371, 380, 2, "resume and transform a table error through xpcall"),
    ("library", "coroutine", 74, 84, 21, "yield in a nested tail call and supply resume arguments"),
    ("library", "coroutine", 87, 97, 10, "suspend a recursive chain in a wrapped thread"),
    ("library", "coroutine", 484, 501, 8, "resume the running thread and the dead thread"),
    ("library", "nextvar", 515, 544, 15, "collect between yields while deleting the current key"),
    ("library", "errors", 591, 592, 1, "error in the message handler"),
    (
        "library",
        "errors",
        679,
        682,
        2,
        "pass arguments through xpcall and catch an invalid subject",
    ),
    ("library", "gc", 8, 10, 1, "initial collector state and explicit full collection"),
    ("library", "gengc", 8, 10, 1, "collector state before requesting a generational mode"),
    ("language", "events", 8, 19, 3, "environment forwarding through a live metatable"),
    ("language", "nextvar", 501, 512, 11, "delete keys while iterating and collecting"),
    ("language", "events", 394, 402, 1, "write-through metatables across collection"),
    ("language", "events", 204, 248, 58, "ordered comparison and equality methods with GC"),
    *(
        (
            "library",
            "math",
            n,
            n,
            1,
            "convert a signed hexadecimal string at integer width",
            [(14, 16), (n, n)],
        )
        for n in (418, 419)
    ),
    ("library", "math", 442, 442, 1, "maximum exact 13-nibble significand and a trailing zero"),
    *(
        (
            "library",
            "math",
            n,
            n,
            1,
            "round a hexadecimal significand beyond the immediate accumulator",
        )
        for n in range(443, 446)
    ),
    *(
        ("library", "math", n, n, 1, "long runs of hexadecimal zeros and the binary exponent")
        for n in (446, 447, 448, 449, 450, 451, 453, 454)
    ),
    ("language", "math", 511, 511, 1, "zero hexadecimal significands with both exponent signs"),
    *(
        ("library", "math", n, n, 1, "signed hexadecimal fractions passed to tonumber")
        for n in (523, 524, 525)
    ),
    (
        "language",
        "math",
        526,
        526,
        1,
        "compare an exact binary fraction with a coerced subtraction",
    ),
    ("language", "math", 527, 527, 1, "convert a hexadecimal fraction during addition"),
    (
        "language",
        "math",
        528,
        528,
        1,
        "case-insensitive hexadecimal point and positive binary exponent",
    ),
    ("language", "math", 529, 529, 1, "negative binary exponent with integral result"),
    ("language", "math", 530, 530, 1, "coerce both leading-point and trailing-point strings"),
    ("language", "math", 531, 531, 1, "wide hexadecimal mantissas in different normalizations"),
    *(
        (
            "language",
            "math",
            n,
            n,
            1,
            "remainder with type and sign checked by eqT",
            [(84, 86), (n, n)],
        )
        for n in range(559, 575)
    ),
    *(
        (
            "library",
            "math",
            n,
            n,
            1,
            "check absolute value or rounding at an integer endpoint",
            [(14, 14), (84, 86), (n, n)],
        )
        for n in (675, 676, 677, 719, 721)
    ),
    ("library", "literals", 22, 22, 1, "match escaped control characters"),
    ("library", "literals", 161, 164, 1, "find embedded quotes in long string"),
    ("library", "literals", 172, 201, 3, "long string length and 40-byte prefix comparison"),
    ("language", "math", 536, 536, 1, "wide integer subtraction and scaled fraction"),
    ("library", "math", 538, 539, 1, "tonumber on a wide integer and a signed exponent"),
    ("language", "goto", 168, 193, 1, "jump across nested blocks and collect six closures"),
    ("language", "nextvar", 797, 798, 0, "empty ranges beyond both signed endpoints"),
    ("language", "nextvar", 719, 734, 12, "integer and floating bounds at either side of one"),
    ("language", "nextvar", 749, 759, 22, "floating control values with integer or float strides"),
    (
        "language",
        "nextvar",
        761,
        794,
        82,
        "integer counters with wide initial values, string and infinite limits",
        [(749, 749), (761, 794)],
    ),
    ("language", "nextvar", 805, 831, 28, "range reversal, signed endpoints and overflow"),
    (
        "language",
        "nextvar",
        833,
        844,
        42,
        "cross the signed domain in both directions",
        [(814, 815), (833, 844)],
    ),
    (
        "language",
        "nextvar",
        846,
        849,
        8,
        "singleton extremes with opposite strides",
        [(805, 815), (846, 849)],
    ),
    (
        "language",
        "nextvar",
        853,
        863,
        3,
        "zero integer and floating stride diagnostics",
        [(8, 11), (853, 863)],
    ),
    ("language", "locals", 15, 22, 3, "nil parameter writes and uninitialized slots"),
    (
        "language",
        "locals",
        50,
        74,
        5,
        "nested local names, assignments and repeat scope",
        [(41, 42), (50, 74)],
    ),
    (
        "language",
        "attrib",
        430,
        431,
        1,
        "scientific notation and boolean indices",
        [(428, 428), (430, 431)],
    ),
    (
        "language",
        "attrib",
        364,
        369,
        2,
        "mixed index and variable targets, RHS multiple results",
        [(362, 362), (364, 369)],
    ),
    (
        "language",
        "attrib",
        443,
        448,
        2,
        "function result as assignment receiver and surplus calls",
        [(426, 426), (443, 448)],
    ),
    ("language", "attrib", 502, 514, 2, "six destinations preserving former tables and keys"),
    ("language", "attrib", 517, 529, 2, "captured table aliases and parameter as index"),
    ("language", "attrib", 532, 542, 1, "same index for a local and an upvalue"),
    (
        "language",
        "attrib",
        473,
        498,
        3,
        "integer and integral float table keys at the precision boundary",
        [(428, 428), (473, 498)],
    ),
    ("language", "attrib", 362, 363, 1, "parallel local expressions"),
    (
        "language",
        "attrib",
        360,
        424,
        35,
        "continuous assignment, initializer and Boolean expression tests",
    ),
    ("language", "attrib", 459, 467, 1, "assignment through a captured non-table environment"),
    ("language", "locals", 152, 152, 1, "implicit environment identity"),
    ("language", "locals", 158, 158, 1, "assert supplied by a replacement environment"),
    (
        "language",
        "locals",
        155,
        181,
        6,
        "nested environments, captured global and outer locals (excludes getupvalue at 169)",
        [(155, 168), (170, 181)],
    ),
    ("language", "constructs", 169, 182, 1, "break and selected branches inside repeat"),
    (
        "library",
        "strings",
        6,
        149,
        136,
        "continuous string tests through signed decimal formatting",
    ),
    (
        "library",
        "math",
        16,
        20,
        3,
        "integer precision from log, floor and a shift",
        [(14, 14), (16, 20)],
    ),
    ("language", "closure", 164, 181, 1, "closures across break and do with a math call"),
    ("language", "attrib", 371, 383, 4, "final unpack, surplus and missing values"),
    (
        "language",
        "attrib",
        385,
        394,
        4,
        "logical initializers and truncating surplus calls",
        [(365, 365), (385, 394)],
    ),
    (
        "language",
        "attrib",
        395,
        418,
        23,
        "operand truthiness and fresh tables",
        [(362, 362), (395, 418)],
    ),
    (
        "language",
        "attrib",
        433,
        437,
        2,
        "functions and table identities as keys",
        [(426, 426), (428, 428), (433, 437)],
    ),
    (
        "language",
        "attrib",
        438,
        440,
        3,
        "nil keys in writes, constructors and reads",
        [(428, 428), (438, 440)],
    ),
    (
        "language",
        "attrib",
        450,
        456,
        1,
        "long field spelling captured by a local function",
        [(428, 428), (450, 456)],
    ),
    (
        "language",
        "math",
        183,
        183,
        1,
        "division by negative two near signed limit",
        [(14, 14), (16, 16), (183, 183)],
    ),
    (
        "language",
        "math",
        201,
        213,
        4,
        "derive mantissa bits and select integer/float comparisons",
        [(14, 14), (16, 16), (23, 30), (201, 213)],
    ),
    (
        "language",
        "math",
        214,
        216,
        3,
        "rounding and sign at the signed limit",
        [(14, 14), (16, 16), (214, 216)],
    ),
    (
        "language",
        "math",
        226,
        229,
        4,
        "compare minimum integer to floating conversion",
        [(14, 14), (226, 229)],
    ),
    (
        "language",
        "math",
        230,
        231,
        2,
        "multiplication by a negative float at the boundary",
        [(14, 14), (230, 231)],
    ),
    (
        "language",
        "math",
        233,
        240,
        5,
        "ordering exact powers outside the integer range",
        [(14, 14), (16, 16), (233, 240)],
    ),
    (
        "language",
        "math",
        256,
        259,
        4,
        "signed ordering against powers of the word size",
        [(14, 14), (16, 16), (256, 259)],
    ),
    (
        "library",
        "math",
        430,
        430,
        1,
        "base-two parsing with derived word size",
        [(14, 14), (16, 16), (430, 430)],
    ),
    (
        "library",
        "math",
        682,
        684,
        3,
        "logarithms and exponential within measured tolerance",
        [(23, 30), (72, 80), (682, 684)],
    ),
    (
        "library",
        "math",
        712,
        715,
        4,
        "floor and ceiling of positive and negative decimals",
        [(84, 86), (712, 715)],
    ),
    (
        "library",
        "math",
        735,
        735,
        1,
        "read minimum integer after concatenation",
        [(14, 14), (84, 86), (735, 735)],
    ),
    (
        "library",
        "math",
        737,
        739,
        3,
        "convert maximum integer text and boundary floats",
        [(14, 14), (84, 86), (737, 739)],
    ),
    (
        "language",
        "math",
        815,
        823,
        7,
        "NaN is unordered against itself and zero",
        [(810, 810), (815, 823)],
    ),
    (
        "library",
        "math",
        824,
        829,
        4,
        "NaN rejected by rawset on empty and populated tables",
        [(810, 810), (815, 815), (824, 829)],
    ),
    ("language", "math", 832, 834, 2, "binary zero strings and number constants"),
    ("language", "vararg", 82, 101, 33, "recursive expansion of varargs and missing arguments"),
    ("language", "constructs", 133, 146, 5, "tail expansion and separators in array constructors"),
    ("language", "constructs", 185, 203, 4, "short-circuit expressions in array and record fields"),
    ("language", "constructs", 295, 303, 4, "logical operators, ordering, nil branch"),
    ("library", "vararg", 152, 159, 4, "select with positive and negative offsets"),
    ("language", "vararg", 179, 184, 1, "missing parameters in a tail call"),
    ("language", "math", 510, 510, 1, "hexadecimal literals and exponentiation"),
    ("language", "math", 189, 189, 1, "negative integer exponent and reciprocal"),
    (
        "library",
        "strings",
        123,
        124,
        2,
        "repetition with too large a total size",
        [(10, 10), (123, 124)],
    ),
    (
        "library",
        "math",
        360,
        361,
        2,
        "decimal round trips at both signed limits",
        [(14, 14), (84, 86), (360, 361)],
    ),
    (
        "library",
        "math",
        382,
        382,
        1,
        "hexadecimal wraps after more than 64 bits",
        [(84, 86), (382, 382)],
    ),
    (
        "library",
        "math",
        397,
        399,
        3,
        "numeric identity including infinities",
        [(14, 14), (84, 86), (397, 399)],
    ),
    ("library", "math", 417, 417, 1, "convert twelve hexadecimal digits"),
    ("library", "math", 429, 429, 1, "signed mixed-case base-16 conversion"),
    ("library", "math", 431, 433, 3, "32- and 40-bit explicit bases"),
    ("library", "math", 512, 515, 4, "signed hexadecimal input and prefix"),
    ("language", "math", 518, 518, 1, "hexadecimal E before addition and subtraction"),
    ("library", "math", 700, 700, 1, "signed exponent after decimal digits"),
    ("language", "math", 350, 354, 4, "whitespace and signed hexadecimal coercion"),
    ("library", "events", 471, 498, 14, "metatables of primitive types", [(6, 6), (471, 498)]),
    ("language", "math", 705, 707, 3, "cancellation around the 23-bit boundary"),
    (
        "library",
        "math",
        109,
        128,
        9,
        "modf values and result types",
        [(14, 14), (44, 46), (84, 86), (109, 128)],
    ),
    ("library", "math", 722, 725, 4, "floor and ceil beyond the integer range"),
    ("language", "math", 794, 796, 2, "implicit coercions do not change the variables"),
    (
        "language",
        "math",
        158,
        159,
        2,
        "floating floor division and result types",
        [(84, 86), (158, 159)],
    ),
    (
        "language",
        "math",
        161,
        170,
        6,
        "mixed floor division with variables",
        [(84, 86), (161, 170)],
    ),
    (
        "library",
        "math",
        782,
        782,
        1,
        "large positive float vs integer maximum",
        [(14, 14), (782, 782)],
    ),
    (
        "library",
        "math",
        788,
        788,
        1,
        "large negative float vs integer minimum",
        [(14, 14), (788, 788)],
    ),
    ("library", "math", 748, 751, 4, "tointeger for strings, table and NaN"),
    ("language", "closure", 196, 223, 10, "different captures after forward and backward jumps"),
    ("language", "math", 138, 139, 2, "multiplication wraparound", [(14, 14), (138, 139)]),
    ("language", "math", 172, 182, 10, "floor division at integer bounds", [(14, 14), (172, 182)]),
    ("language", "goto", 232, 260, 5, "labels shadowing function-level destinations"),
    (
        "language",
        "goto",
        89,
        96,
        2,
        "loop exit and repeated labels, retaining the initialization of x",
        [(53, 60), (82, 104)],
    ),
    ("language", "goto", 124, 137, 3, "backward jump creates a fresh local"),
    ("language", "goto", 140, 154, 1, "two labels inside a conditional"),
    ("language", "goto", 156, 162, 0, "jump over a block of infinite loops"),
    ("language", "math", 184, 184, 1, "division by negative one", [(14, 14), (184, 184)]),
    (
        "language",
        "math",
        630,
        638,
        8,
        "integer remainders with signed limits",
        [(14, 14), (84, 86), (630, 638)],
    ),
    ("library", "math", 774, 774, 1, "fmod rejects integer zero", [(64, 67), (774, 774)]),
    ("library", "math", 778, 779, 2, "min and max need a value", [(64, 67), (778, 779)]),
    *(
        ("library", "math", a, b, n, topic, [(14, 14), (84, 86), (a, b)])
        for a, b, n, topic in [
            (124, 127, 2, "integer and fractional result types"),
            (716, 718, 3, "rounding an integer at either bound"),
            (720, 720, 1, "ceiling the lowest integer"),
            (734, 734, 1, "tointeger lower bound"),
            (736, 736, 1, "tointeger upper bound"),
            (769, 772, 4, "fmod keeps the sign of the dividend"),
            (780, 781, 2, "maximum of one or more arguments"),
            (783, 787, 5, "integer maximum and decimal minima"),
            (789, 790, 2, "minimum near the largest integer"),
        ]
    ),
    ("language", "events", 502, 504, 2, "recursive delegation must raise"),
    ("language", "literals", 261, 279, 4, "distinct long-bracket levels and comment delimiters"),
    ("language", "math", 20, 20, 1, "wrap below the signed lower bound", [(14, 14), (20, 20)]),
    ("language", "math", 135, 137, 3, "signed ordering and wraparound", [(14, 14), (135, 137)]),
    ("language", "math", 156, 157, 2, "floating floor division by zero"),
    ("language", "math", 162, 164, 2, "zero divisor and mixed numeric subtypes"),
    ("library", "math", 642, 655, 11, "nonfinite remainders", [(44, 46), (642, 655)]),
    (
        "library",
        "math",
        659,
        665,
        7,
        "unsigned order including both limits",
        [(14, 14), (659, 665)],
    ),
    # The helper loops through the entire argument tuple. The observable
    # type at each position matters, including nil for non-numeric operands.
    *(
        (
            "language",
            "events",
            n,
            n,
            8,
            "operator capture and argument order",
            [(33, 33), (71, 71), (120, 151), (n, n)],
        )
        for n in [*range(156, 184), *range(186, 190)]
    ),
    ("language", "math", 44, 49, 2, "NaN is unequal to itself"),
    ("library", "math", 110, 113, 2, "signed fractional parts"),
    ("library", "math", 118, 123, 3, "nonfinite components", [(44, 46), (118, 123)]),
    ("library", "math", 130, 131, 2, "huge and scientific literals"),
    ("language", "math", 291, 302, 9, "unordered NaN", [(14, 14), (291, 302)]),
    ("library", "math", 742, 747, 6, "rounding and integer conversion of infinities"),
    ("library", "math", 751, 751, 1, "NaN integer conversion"),
    # Upvalues survive loop exits and multiple calls of the same closure.
    *(
        ("language", "closure", a, b, count, topic)
        for a, b, count, topic in [
            (56, 59, 1, "closures for different loop iterations"),
            (61, 67, 1, "same function from separate calls"),
            (71, 78, 3, "loop closure at break"),
            (80, 112, 6, "paired upvalues and loop exits"),
            (117, 147, 8, "upvalues after return, break and a protected error"),
            (150, 160, 1, "three levels of capture"),
            (186, 192, 1, "repeat condition captures"),
            (229, 235, 1, "varargs and tail calls with closed values"),
        ]
    ),
    # Reuse the original table declarations wherever a case mutates a
    # metatable from an earlier block. Do not remove assertions in setup.
    ("language", "events", 33, 59, 9, "read and write fallback functions across collection"),
    ("language", "events", 61, 67, 1, "write fallback table"),
    ("language", "events", 70, 78, 19, "redirect to shared backing table", [(33, 33), (70, 78)]),
    ("language", "events", 81, 90, 11, "recursive three-stage index lookup"),
    ("language", "events", 93, 105, 6, "distinguish absent and present keys"),
    (
        "language",
        "events",
        108,
        117,
        2,
        "callable table and varargs",
        [(33, 33), (71, 71), (108, 117)],
    ),
    ("library", "events", 193, 195, 2, "raw length versus length handler"),
    ("library", "events", 197, 198, 2, "rawlen argument errors"),
    ("library", "events", 201, 201, 1, "raw length of a repetition"),
    (
        "language",
        "events",
        234,
        235,
        8,
        "less-or-equal callback",
        [(204, 204), (213, 227), (234, 235)],
    ),
    (
        "language",
        "events",
        238,
        243,
        22,
        "ordering and equality on wrappers",
        [(204, 204), (213, 227), (238, 243)],
    ),
    ("language", "events", 251, 257, 2, "nil from an equality handler"),
    ("language", "events", 287, 293, 7, "partial order", [(204, 204), (262, 285), (287, 293)]),
    (
        "language",
        "events",
        296,
        314,
        7,
        "set equality and raw keys",
        [(204, 204), (262, 270), (296, 314)],
    ),
    ("language", "events", 317, 325, 2, "delete and replace equality handler"),
    (
        "language",
        "events",
        357,
        379,
        17,
        "concatenation and operand types",
        [(204, 204), (357, 379)],
    ),
    ("language", "events", 406, 413, 10, "concatenation with numbers"),
    ("language", "events", 417, 429, 2, "comparisons across different metatables"),
    ("language", "events", 434, 450, 1, "nested table calls and varargs"),
    ("library", "events", 464, 466, 1, "surplus rawset and rawget arguments"),
    ("language", "events", 507, 517, 1, "parent receives newindex callback"),
    ("library", "pm", 291, 292, 1, "replacement table using index handler"),
    *(("library", "pm", n, n, 1, "frontier substitution") for n in range(362, 368)),
    # Patterns are passed as values. Keep the official helpers, including
    # nested replacement callbacks and their computed UTF-8 byte patterns.
    *(
        ("library", "pm", n, n, 1, "UTF-8 pattern construction", [(17, 20), (59, 69), (n, n)])
        for n in (100, 101, 102)
    ),
    *(
        ("library", "pm", n, n, 1, "backreferences in constructed patterns", [(110, 118), (n, n)])
        for n in (120, 121, 122)
    ),
    ("library", "pm", 123, 123, 1, "unsatisfiable anchored backreference"),
    ("library", "pm", 159, 160, 1, "UTF-8 capture groups", [(59, 69), (159, 160)]),
    ("library", "pm", 169, 173, 2, "replacement limits in bytes", [(59, 69), (169, 173)]),
    *(
        ("library", "pm", a, b, count, topic)
        for a, b, count, topic in [
            (165, 168, 4, "replace, trim and collapse whitespace"),
            (174, 174, 1, "position captures as text"),
            (175, 176, 1, "numbered captures and whole match"),
            (177, 181, 5, "default capture, NUL, empty subject and anchors"),
            (186, 186, 1, "adjacent empty replacements"),
            (188, 195, 1, "empty matches in iterator reconstruction"),
            (199, 200, 1, "builtin replacement function"),
            (202, 207, 1, "write globals from captures"),
            (209, 211, 1, "substitutions inside replacement callback"),
            (223, 229, 5, "callback span and no replacement"),
            (232, 238, 3, "balanced groups in replacements"),
            (241, 243, 1, "callback table state"),
            (245, 247, 1, "record all words in a callback"),
            (249, 252, 2, "stop callback at limit"),
            (275, 280, 1, "recursive substitutions"),
            (284, 289, 5, "table replacements by string and position"),
            (296, 298, 7, "iterate empty captures"),
            (300, 304, 1, "iterate words"),
            (306, 310, 4, "iterator capture references"),
            (312, 318, 4, "iterate pairs and convert captures"),
            (321, 347, 4, "iterator start and end positions"),
            (382, 386, 6, "frontier iterator"),
        ]
    ),
    *(
        ("library", "pm", n, last, 1, "replacement error message", [(11, 14), (n, last)])
        for n, last in [(254, 255), (256, 256), (257, 257), (258, 258), (259, 259)]
    ),
    # These continuous prefixes preserve declarations and repeated tests
    # already checked in isolation. Counts refer to assertion executions.
    ("library", "attrib", 316, 332, 4, "preload registry, extra results and module environment"),
    ("library", "attrib", 13, 18, 5, "package search fields, registry types and configuration"),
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
        61,
        25,
        "precedence, short circuit and wide decimal conversion",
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
    (
        "language",
        "constructs",
        221,
        236,
        5,
        "result adjustment in parentheses and logical expressions",
    ),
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


# Keep each original call to check with its actual input. For individual
# assertion groups, include the declaration, required locals and closing
# end verbatim. Separately keep the entire function including checksyntax,
# whose generated chunk requires load. Dynamic execution is never inferred
# from the success of the other groups.
UTF8_INPUTS = [
    # Code points, bytes, original lines that create and pass the input.
    (11, 11, [(170, 171), (173, 173)]),
    (5, 13, [(175, 175)]),
    (0, 0, [(231, 231)]),
    (8, 20, [(234, 239)]),
    (6, 30, [(243, 247)]),
    (2, 12, [(251, 251), (253, 253)]),
    (2, 10, [(255, 255), (257, 257)]),
    (2, 8, [(259, 259), (261, 261)]),
    (9, 17, [(264, 265)]),
    (8, 26, [(273, 274)]),
    (7, 28, [(276, 277)]),
]


def utf8_cases():
    for points, size, call in UTF8_INPUTS:
        line = call[-1][1]
        # The byte-position loop includes one assertion per byte in each
        # character and one per continuation, besides ten per character.
        groups = [
            (44, 47, 3, "length, reconstruction and initial offset"),
            (51, 54, 1 + points, "code point range"),
            (56, 76, 9 * points + 2 * size, "relative offsets and partial character ranges"),
            (78, 84, points + 2, "iterating offsets up to one past the end"),
            (86, 92, 2 * points + 1, "iterator yields byte positions and scalar values"),
            (94, 99, points + 1, "pattern and character reconstruction"),
            (101, 103, points, "agreement of forward and backward offsets"),
        ]
        for first, last, expected, topic in groups:
            if not expected:
                continue
            prefix = [(19, 24), (42, 43)]
            if first == 94:
                prefix.append((86, 86))  # local i
            spans = [*prefix, (first, last), (105, 105), *call]
            yield ("library", "utf8", f"{line}-{first}", last, expected, topic, spans)
        # Include the actual construction and invocation of the chunk
        # and both assertions inside checksyntax, not a decoded payload.
        yield (
            "library",
            "utf8",
            f"{line}-checksyntax",
            line,
            5,
            "compiled Unicode escapes after the three initial checks",
            [(19, 35), (40, 49), (105, 105), *call],
        )
        yield (
            "library",
            "utf8",
            f"{line}-full",
            line,
            sum(g[2] for g in groups) + 2,
            "complete check including compiled escapes",
            [(19, 35), (40, 105), *call],
        )


RANGES.extend(utf8_cases())

# A returned status and zero assertions alone cannot establish the value
# of a callback. Check its single immediate result or exact printed bytes.
OBSERVABLES = {
    ("all", 1): {"stdout_hex": b"\n\tStarting Tests\n".hex()},
    ("memerr", 143): {"single_result": "true"},
    ("memerr", 219): {"single_result": "true"},
    ("memerr", 224): {"single_result": "true"},
    ("memerr", 255): {"single_result": "true"},
    ("memerr", 274): {"single_result": "true"},
    ("memerr", 279): {"single_result": "num101"},
}


def run_probe(case):
    """Shape one independent input and keep the raw glyphs beside its source."""
    name, origin, src, count, topic = case
    (ROOT / "chunks" / (name + ".lua")).write_bytes(src)
    attempts = []
    # Retry only on missing glyphs. A semantic stop is a result, even if a
    # longer transport could have given the shaper more operations.
    # The next doubling (524288) fails even on a 12-byte assertion in
    # HarfBuzz 15. Leave room for the original chunk below that boundary.
    for fuel in (0, 8192, 16384, 32768, 65536, 131072, 262144, 516096):
        data = wire(src, None, fuel) if fuel else src
        try:
            d = shape(data, lua_bytes=len(src))
            break
        except MemoryError:
            attempts.append({"fuel": fuel, "status": "budget-or-memory", "input_sha256": sha(data)})
            d = {
                "status": "budget-or-memory",
                "input_sha256": sha(data),
                "font_sha256": sha(FONT),
            }
    if "single_result" in origin.get("observables", {}) and d["status"] == RETURNED:
        names = [name for _, name, _ in d["glyphs"]]
        at = names.index("chunk.done") + 1
        if names[at : at + 1] == ["argc1"]:
            at += 1
        if names[at + 1 : at + 2] == ["depth0"]:
            d["single_result"] = names[at]
    d.update(fuel=fuel, source_sha256=sha(src), budget_failures=attempts)
    dump(f"chunks/{name}.json", d)
    d.pop("glyphs", None)
    d.pop("output", None)
    return name, origin, d, count, topic


def additional_cases():
    pending = []

    def probe(file, key, origin, src, count, topic):
        name = f"{file}-{key}-probe"
        origin.update(file=file + ".lua", sha256=FILES[file])
        pending.append((name, origin, src, count, topic))

    for category, file, first, last, count, topic, *context in [
        *RANGES,
        *OPEN_RANGES,
        *SYNTAX_RANGES,
    ]:
        spans = context[0] if context else [(first, last)]
        src = b"".join(excerpt(file, a, b) for a, b in spans)
        origin = {"category": category, "ranges": spans}
        if (file, first) in OBSERVABLES:
            origin["observables"] = OBSERVABLES[file, first]
        probe(file, first, origin, src, count, topic)
    # Only the -e payload is Lua. Do not count this as a CLI check.
    raw = excerpt("main", 516, 516)
    start = raw.index(b"lua -e ") + len(b"lua -e ")
    assert raw[start : start + 2] == b'a"'
    probe(
        "main",
        516,
        {
            "category": "reject",
            "lines": [516, 516],
            "byte_range_in_line": [start, start + 1],
            "diagnostics": ["syntax.error.statement"],
        },
        raw[start : start + 1],
        0,
        "bare identifier passed to -e",
    )
    # Recover the exact load inputs from pinned byte spans. The two
    # helpers prepend a literal "return ". Decode only the documented
    # escapes in their quoted arguments. These probes test rejection,
    # not load's runtime result or the formatting of its error message.
    for n, cause in [
        *((n, "string") for n in range(116, 123)),
        (315, "number"),
        (332, "string"),
        (333, "escape"),
        (341, "operand"),
        (342, "number"),
        (343, "number"),
    ]:
        raw = excerpt("literals", n, n)
        begin, end = (b"[[", b"]]") if n == 122 else (b'"', b'"')
        i = raw.index(begin) + len(begin)
        j = raw.index(end, i)
        payload = raw[i:j]
        spans = [(n, n)]
        parts = [[n, i, j]]
        if n in (120, 121, 332, 333):
            payload = payload.replace(rb"\n", b"\n").replace(rb"\\", b"\\")
        if n <= 122 or n >= 341:
            line = 83 if n <= 122 else 337
            helper = excerpt("literals", line, line)
            at = helper.index(b"return ")
            payload = helper[at : at + 7] + payload
            spans.insert(0, (line, line))
            parts.insert(0, [line, at, at + 7])
        probe(
            "literals",
            n,
            {
                "category": "reject",
                "ranges": spans,
                "source_spans": parts,
                "diagnostics": ["syntax.error." + cause],
            },
            payload,
            0,
            "load payload rejected with " + cause + " diagnostic",
        )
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
    probe(
        "goto",
        33,
        {"category": "reject", "ranges": [(33, 35)], "diagnostics": ["syntax.error.label"]},
        excerpt("goto", 33, 35),
        0,
        "leaving a block cannot enter a local's scope",
    )
    probe(
        "goto",
        45,
        {"category": "reject", "ranges": [(45, 49)], "diagnostics": ["syntax.error.label"]},
        excerpt("goto", 45, 49),
        0,
        "forward edge enters a local used by until",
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
    for n in (40, 41):
        raw = excerpt("goto", n, n)
        i = raw.index(b"[[") + 2
        j = raw.index(b"]]", i)
        probe(
            "goto",
            n,
            {
                "category": "reject",
                "lines": [n, n],
                "byte_range_in_line": [i, j],
                "diagnostics": ["syntax.error.label"],
            },
            raw[i:j],
            0,
            "jump target belongs to another block",
        )
    for n in (738, 741):
        line = excerpt("nextvar", n, n)
        i = line.index(b'load "') + 6
        j = line.index(b'"', i)
        probe(
            "nextvar",
            f"{n}-payload",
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
    # Load's negative examples are also useful as bare syntax inputs.
    # Preserve the payload after the long bracket's initial newline.
    for start, finish, topic in [
        (200, 200, "write to a named vararg parameter"),
        (204, 207, "write to the captured vararg parameter"),
        (214, 217, "write to a constant global with a named vararg environment"),
    ]:
        raw = excerpt("vararg", start, finish)
        if start == finish:
            begin = raw.index(b'"') + 1
            end = raw.index(b'"', begin)
        else:
            begin, end = 0, raw.index(b"]]")
        probe(
            "vararg",
            start,
            {
                "category": "reject",
                "ranges": [(start, finish)],
                "byte_range_in_ranges": [begin, end],
                "diagnostics": ["syntax.error.const"],
            },
            raw[begin:end],
            0,
            topic,
        )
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
    return pending


AXES = ("syntax-accept", "syntax-reject", "language", "library")


def planned_axes(origin):
    topic = origin["category"]
    if topic == "reject":
        return ["syntax-reject"]
    if topic == "syntax":
        return ["syntax-accept"]
    assert topic in ("language", "library"), topic
    return ["syntax-accept", topic]


def counts(rows, awaiting):
    """Unrun means no completed observation at this checkpoint."""
    by_axis = {axis: Counter() for axis in AXES}
    for record in rows:
        assert set(record["verdicts"]) == set(planned_axes(record["origin"]))
        for axis, verdict in record["verdicts"].items():
            by_axis[axis][verdict] += 1
    for case in awaiting.values():
        for axis in planned_axes(case["origin"]):
            by_axis[axis]["unrun"] += 1
    return {
        axis: {
            "total": sum(c.values()),
            **{k: c[k] for k in ("passed", "failed", "unsupported", "unrun")},
        }
        for axis, c in by_axis.items()
    }


def plan():
    """Index the reviewed inputs before shaping, including any late scheduled cases."""
    cases = {}

    def add(name, origin, data, count, topic):
        assert name not in cases, ("duplicate official case name", name)
        cases[name] = {
            "origin": origin,
            "axes": planned_axes(origin),
            "topic": topic,
            "bytes": len(data),
            "source_sha256": sha(data),
            "assertions": count,
        }

    for name, run in cases_by_name().items():
        origin = run.keywords.get("origin")
        if origin is not None:
            _, data, count, *_ = run.args
            add(name, origin, data, count, origin["file"])
    for case in additional_cases():
        add(*case)
    return {
        "version": "Lua 5.5.1",
        "font_sha256": sha(FONT),
        "suite_complete": False,
        "planned": len(cases),
        "totals": counts([], cases),
        "awaiting": cases,
    }


def observe(workers=1):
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
        syntax_only = origin["category"] == "syntax"
        if not negative and not syntax_only:
            complete = (
                status == RETURNED
                and d.get("assertions_passed") == count
                and not d.get("assertions_failed")
                and all(d.get(k) == v for k, v in origin.get("observables", {}).items())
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
                    "status": None if syntax_only else REJECTED if negative else RETURNED,
                    "assertions": count,
                    **origin.get("observables", {}),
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
                        "single_result",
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

    pending = additional_cases()
    # Each worker gets its own font and HarfBuzz buffer. Names must be
    # unique before any files are written. Schedule large assertion groups
    # early but emit records in the same order as the sequential run.
    names = [row["name"] for row in rows] + [case[0] for case in pending]
    collisions = [name for name, count in Counter(names).items() if count > 1]
    assert not collisions, ("duplicate official case names", collisions)
    # Keep a partial ledger during a long scan. A single high-budget
    # input must not hide completed independent cases if CI is interrupted.
    # An outstanding item has no verdict, including while it is running.
    order = {name: i for i, name in enumerate(names)}
    awaiting = {
        name: {"origin": origin, "topic": topic, "source_sha256": sha(src), "assertions": count}
        for name, origin, src, count, topic in pending
    }
    digest = sha(FONT)

    def checkpoint():
        partial = {
            "font_sha256": digest,
            "harfbuzz": hb.version_string(),
            "suite_complete": False,
            "planned": len(names),
            "totals": counts(rows, awaiting),
            "awaiting": awaiting,
            "records": sorted(rows, key=lambda row: order[row["name"]]),
        }
        tmp = ROOT / "coverage-progress.tmp"
        tmp.write_text(json.dumps(partial, ensure_ascii=False))
        tmp.replace(ROOT / "coverage-progress.json")
        print(
            f"Official cases recorded {len(rows)}/{len(names)}, awaiting {len(awaiting)}",
            flush=True,
        )

    def collect(result):
        record(*result)
        del awaiting[result[0]]
        if not awaiting or len(awaiting) % 64 == 0:
            checkpoint()

    checkpoint()
    if workers == 1:
        for case in pending:
            collect(run_probe(case))
    else:
        with ProcessPoolExecutor(workers) as pool:
            jobs = [
                pool.submit(run_probe, case)
                for case in sorted(pending, key=lambda case: -(case[3] or 0))
            ]
            for job in as_completed(jobs):
                collect(job.result())
    rows.sort(key=lambda row: order[row["name"]])
    assert [row["name"] for row in rows] == names and not awaiting
    totals = counts(rows, awaiting)
    open_cases = {f"{file}-{first}-probe" for _, file, first, *_ in OPEN_RANGES}
    ledger = {
        "open_cases": sorted(open_cases),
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
    # Every supported case must stay green. Require review of an improved
    # open case rather than silently leaving it out of the regression gate.
    for row in rows:
        if row["name"] in open_cases:
            print("GAP", row["name"], row["observed"]["status"], row["observed"]["next"])
            assert "passed" != row["verdicts"][row["origin"]["category"]], row["name"]
            continue
        for axis, verdict in row["verdicts"].items():
            assert verdict == "passed", (row["name"], axis, verdict)
    print(
        "GAP: remaining file-level coverage and context are tracked in inventory.json, not counted here."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument(
        "--plan",
        action="store_true",
        help="write the reviewed input index without running any cases",
    )
    args = parser.parse_args()
    if args.plan:
        from standard_inventory import source_scope

        ROOT.mkdir(parents=True, exist_ok=True)
        index = plan()
        dump("coverage-plan.json", index)
        dump("coverage-scope.json", source_scope(index))
        print(index["planned"], "official ranges or payloads", index["totals"])
    else:
        observe(args.workers)
