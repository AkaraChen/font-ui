"""Pattern programs constructed from Lua strings during shaping.

Atoms and the subject are immutable linked lists. A choice point saves
the two cursors and the current byte offset, never the source string.
"""

from string import (
    ascii_letters,
    ascii_lowercase,
    ascii_uppercase,
    digits,
    hexdigits,
    punctuation,
    whitespace,
)

from backrefs import DIAGNOSTICS, OPERATIONS, references
from lex import BYTES, SIGNED, SINGLE
from lex import INTEGERS as U
from machine import rename

CLASSES = {
    "a": ascii_letters,
    "c": "".join(map(chr, [*range(32), 127])),
    "d": digits,
    "g": "".join(map(chr, range(33, 127))),
    "l": ascii_lowercase,
    "p": punctuation,
    "s": whitespace,
    "u": ascii_uppercase,
    "w": ascii_letters + digits,
    "x": hexdigits,
    "z": "\0",
}
TESTS = {"rx." + k: [SINGLE[ord(c)] for c in v] for k, v in CLASSES.items()}
TESTS.update({"rx." + k.upper(): [g for g in SINGLE if g not in TESTS["rx." + k]] for k in CLASSES})
QUANT = ["rxOnce", "rxMaybe", "rxMany", "rxFew", "rxFence"]
SPECIAL = ["rxAny", "rxEnd", *TESTS]
CAPTURES = ["rxOpen", "rxClose", "rxPosition"]
ERRORS = {
    "traceTitle": "stack traceback:",
    "traceAfter": "\nstack traceback:",
    "traceLocal": "\n\t?: in function <?>",
    "traceScript": "\n\t?: in main chunk",
    "traceHere": "\n\t[C]: in function 'traceback'",
    "traceProtected": "\n\t[C]: in function 'pcall'",
    "traceXProtected": "\n\t[C]: in function 'xpcall'",
    "callChainError": "'__call' chain too long",
    "callTable": "attempt to call a table value",
    "tableBitwise": "attempt to perform bitwise operation on a table value",
    "metamethodCall": " (metamethod '",
    "concatTable": "attempt to concatenate a table value",
    "concatFunction": "attempt to concatenate a function value",
    "concatNil": "attempt to concatenate a nil value",
    "concatBoolean": "attempt to concatenate a boolean value",
    "concatThread": "attempt to concatenate a thread value",
    "tableArithmetic": "attempt to perform arithmetic on a table value",
    "lengthNumber": "attempt to get length of a number value",
    "lengthFunction": "attempt to get length of a function value",
    "callNil": "attempt to call a nil value",
    "badCallEnd": "')",
    **{kind + "Call": " (" + kind + " '" for kind in ("method", "field", "local", "global")},
    "callNumber": "attempt to call a number value",
    "registerLimit": "too many registers",
    "returnLimit": "too many returns",
    "duplicateLabel": "label already defined",
    "scopePrefix": "jump into the scope of '",
    "invisiblePrefix": "no visible label '",
    "labelPrefix": "label '",
    "labelSuffix": "' already defined",
    "manyClose": "multiple to-be-closed variables in local list",
    "globalCloseError": "global variables cannot be to-be-closed",
    "missingClose": "missing metamethod 'close'",
    "closePrefix": "variable '",
    "notClosable": "' got a non-closable value",
    "badIdentifier": "<name> expected",
    "badAttribute": "unknown attribute",
    "attrPrefix": "unknown attribute '",
    "lineGap": ": ",
    "badBreak": "break outside loop",
    "badTable": "expected closing brace",
    "badArguments": "function arguments expected",
    "badThen": "'then' expected",
    "badBlock": "unmatched block delimiter",
    "envPrefix": "_ENV is global when accessing variable '",
    "undeclaredPrefix": "variable '",
    "undeclaredEnd": "' not declared",
    "badGlobal": "global variable not declared",
    "constPrefix": "attempt to assign to const variable '",
    "globalPrefix": "global '",
    "globalSuffix": "' already defined",
    **{
        "indexError." + kind: "attempt to index a " + kind + " value"
        for kind in ("nil", "number", "boolean", "string", "function", "thread")
    },
    "invalidOptionError": "invalid option",
    "invalidCompare": "attempt to compare incompatible values",
    "varargError": "vararg table has no proper 'n'",
    "longFormat": "invalid format (too long)",
    "noLiteral": "value has no literal form",
    "qInf": "1e9999",
    "qNegativeInf": "-1e9999",
    "qNaN": "(0/0)",
    "quotedMinInteger": "0x8000000000000000",
    "nameField": "__name",
    "invalidText": "'__tostring' must return a string",
    "emptyInterval": "interval is empty",
    "randomArity": "wrong number of arguments",
    "nullAddress": "(null)",
    "formatZero": "string contains zeros",
    "hexInf": "inf",
    "hexINF": "INF",
    "hexNan": "nan",
    "hexNAN": "NAN",
    "smallHex": "0x",
    "largeHex": "0X",
    "quotedModifier": "specifier '%q' cannot have modifiers",
    "missingValue": "no value",
    "badFormat": "invalid conversion specification",
    "integerFormat": "number has no integer representation",
    "tooManyMove": "too many elements to move",
    "moveWrapError": "destination wrap around",
    "excessResults": "too many results to unpack",
    "wrongInsert": "wrong number of arguments to 'insert'",
    "badNumeral": "malformed number",
    "readerError": "reader function must return a string",
    "textDenied": "attempt to load a text chunk",
    "badOperand": "unexpected symbol near <eof>",
    "badString": "unfinished string near <eof>",
    "badEscape": "invalid escape sequence near '",
    "badHexDigit": "hexadecimal digit expected near '",
    "badDecimalByte": "decimal escape too large near '",
    "badOpenBrace": "missing '{' near '",
    "badCloseBrace": "missing '}' near '",
    "badCodePoint": "UTF-8 value too large near '",
    "badGroup": "expected closing parenthesis",
    "utfStart": "initial position out of bounds",
    "utfFinish": "final position out of bounds",
    "utfInvalid": "invalid UTF-8 code",
    "utfContinuation": "initial position is a continuation byte",
    "boundsExpected": "position out of bounds",
    "badConcatPart": "invalid value (",
    "badConcatIndex": ") at index ",
    "badConcatEnd": " in table for 'concat'",
    "missingIteratorArg": "bad argument #1 (value expected)",
    "invalidNextKey": "invalid key to 'next'",
    "roundNumberExpected": "bad argument #1 (number expected)",
    "indexExpected": "bad argument #2 (number expected)",
    "tableExpected": "table expected",
    "invalidLength": "object length is not an integer",
    "invalidOrder": "invalid order function for sorting",
    "tooManyItems": "array too big",
    "yieldBoundary": "attempt to yield across a C-call boundary",
    "handlerExpected": "function expected",
    "handlingFailed": "error in error handling",
    "stackOverflow": "C stack overflow",
    "stringExpected": "string expected",
    "closeMain": "cannot close main thread",
    "closeNormal": "cannot close a normal coroutine",
    "busyThreadError": "cannot resume non-suspended coroutine",
    "deadThreadError": "cannot resume dead coroutine",
    "nilIndexError": "table index is nil",
    "nanIndexError": "table index is NaN",
    "assertValueExpected": "bad argument #1 to 'assert' (value expected)",
    "assertDefault": "assertion failed!",
    "noErrorObject": "<no error object>",
    "badForLimit": "bad 'for' limit (number expected, got ",
    "badForStep": "bad 'for' step (number expected, got ",
    "badForInitial": "bad 'for' initial value (number expected, got ",
    "zeroStepError": "'for' step is zero",
    "zeroModError": "attempt to perform 'n%0'",
    "missingValueError": "value expected",
    "zeroDivideError": "attempt to divide by zero",
    "getLoopError": "'__index' chain too long; possible loop",
    "setLoopError": "'__newindex' chain too long; possible loop",
    **DIAGNOSTICS,
    "subInvalid": "invalid use of '%' in replacement string",
    "subTableError": "invalid replacement value (a table)",
    "tableOverflow": "table overflow",
    "charRangeError": "value out of range",
    "repSizeError": "resulting string too large",
    "rxBracketError": "malformed pattern (missing ']')",
    "rxPercentError": "malformed pattern (ends with '%')",
    "rxBalanceError": "malformed pattern (missing arguments to '%b')",
    "rxFrontierError": "missing '[' after '%f' in pattern",
    "rxInvalidCapture": "invalid pattern capture",
    "rxUnfinished": "unfinished capture",
}
GROUPS = ["rxSet", "rxComplement"]
PATTERN_DATA = [*OPERATIONS, "rxAnchor", "rxFree", *QUANT, *SPECIAL, *GROUPS, *CAPTURES]


def patterns(m, register, promote, text, read_text):
    from runtime import COUNT, DATA, ENV, PTR
    from strings import STRINGLIKE as S

    def c(ch):
        return BYTES[ord(ch)]

    r = m.rule
    bus, get = register("subject", [*DATA, *BYTES])
    two = [*get, promote("?2"), *get]
    three = [*two, promote("?3"), *get]
    inc = rename(U[:-1], U[1:])
    incbus = {k: bus[v] for k, v in inc.items()}
    dec = rename(U[1:], U[:-1])
    zero, one = U[:2]
    neg = SIGNED[: -len(U)]
    byte = rename(BYTES, SINGLE)
    funcs = ["string.find", "string.match", "string.gsub", "string.gmatch"]
    flags = ["rxAnchor", "rxFree"]
    from substitute import iterator, substitute

    iterator(m, bus, get, promote, flags)

    substitute(m, bus, get, promote, text, read_text, flags)
    atoms = [*SINGLE, *SPECIAL, *PTR]
    operations = [*atoms, *CAPTURES, *OPERATIONS]
    references(m, bus, get, promote)
    r(["call", COUNT[2], S, S, "string.match"], ["rxStart", "string.match", one, 3, 4])
    r(["call", COUNT[3], SIGNED, S, S, "string.match"], ["rxStart", "string.match", 3, 4, 5])
    r(
        ["rxStart", funcs, neg, S, S],
        ["print", "?", text["close"], "rxOffset", 2, 3, 4, 5, (5, bus)],
        after=get,
    )
    r(["rxOffset"], ["rxOffsetByte", "?"], after=read_text)
    shift = rename(SIGNED[:-1], SIGNED[1:])
    r(["rxOffsetByte", BYTES, funcs, SIGNED[:-1]], ["rxOffset", 3, (4, shift)])
    r(["rxOffsetByte", "close", funcs, SIGNED[:-1]], ["rxAbsolute", 3, (4, shift)])
    r(["rxStart", funcs, U], ["rxAbsolute", 2, 3])
    r(["rxAbsolute", funcs, [zero, *neg]], ["rxAbsolute", 2, one])
    r(
        ["rxAbsolute", funcs, U[1:], S],
        ["print", "?", text["close"], "rxReadFirst", 2, 3, (4, bus)],
        after=get,
    )

    # Consume the pattern left to right, then link it right to left.
    # An escaped suffix is a literal and a dollar anchors only at the end.
    r(["rxReadFirst"], ["rxFirst", "?"], after=read_text)
    r(["rxFirst", c("^")], ["rxScan", "rxAnchor"])
    r(["rxFirst", [*BYTES, "close"]], ["rxIn", 2, "rxFree"])
    r(["rxScan"], ["rxIn", "?"], after=read_text)
    r(["rxIn", "close"], ["rxBuild", "nil"])
    for suffix, mode in [("?", "rxMaybe"), ("*", "rxMany"), ("-", "rxFew")]:
        r(["rxIn", c(suffix), "rxOnce"], ["rxScan", mode])
    r(["rxIn", c("+"), "rxOnce", atoms], ["rxScan", "rxMany", 4, "rxOnce", 4])
    r(["rxIn", c(".")], ["rxScan", "rxOnce", "rxAny"])
    r(["rxIn", c("$")], ["rxDollar", "?"], after=read_text)
    r(["rxDollar", "close"], ["rxBuild", "nil", "rxOnce", "rxEnd"])
    r(["rxDollar", BYTES], ["rxIn", 2, "rxOnce", byte[c("$")]])
    r(["rxIn", c("%")], ["rxEscape", "?"], after=read_text)
    for name in TESTS:
        r(["rxEscape", c(name[-1])], ["rxScan", "rxOnce", name])
    r(["rxEscape", c("b")], ["rxBalanced", "?"], after=read_text)
    r(["rxBalanced", BYTES], ["rxBalancedEnd", "?", (2, byte)], after=read_text)
    r(["rxBalanced", "close"], ["rxInvalid", "rxBalanceError"])
    r(["rxBalancedEnd", "close", SINGLE], ["rxInvalid", "rxBalanceError"])
    r(["rxBalancedEnd", BYTES, SINGLE], ["new", (2, byte), 3, "nil", "rxSetDone"])
    r(["rxEscape", c("f")], ["rxFrontier", "?"], after=read_text)
    r(["rxFrontier", "close"], ["rxInvalid", "rxFrontierError"])
    r(["rxFrontier", c("[")], ["rxOpenSet", "?", "rxGuard"], after=read_text)
    r(["rxFrontier", BYTES], ["drainHaystack", "rxInvalid", "rxFrontierError"])
    r(["rxEscape", "close"], ["rxInvalid", "rxPercentError"])
    r(["rxEscape", BYTES], ["rxScan", "rxOnce", (2, byte)])
    r(["rxIn", c("[")], ["rxOpenSet", "?"], after=read_text)
    r(["rxOpenSet", c("^")], ["rxElement", "?", "nil", "rxComplement"], after=read_text)
    r(["rxOpenSet", [*BYTES, "close"]], ["rxElement", 2, "nil", "rxSet"])
    # The first closing bracket after [ or [^ is an ordinary member.
    r(["rxGroup", PTR], ["rxNextItem", "?", 2], after=read_text)
    r(["rxNextItem", c("]")], ["rxCloseSet"])
    r(["rxNextItem", [*BYTES, "close"]], ["rxElement", 2])
    r(["rxElement", "close", ENV, GROUPS], ["rxInvalid", "rxBracketError"])
    r(["rxElement", c("%")], ["rxClassByte", "?"], after=read_text)
    for name in TESTS:
        r(["rxClassByte", c(name[-1]), ENV], ["new", name, "nil", 3, "rxGroup"])
    r(["rxClassByte", "close", ENV, GROUPS], ["rxInvalid", "rxBracketError"])
    r(["rxClassByte", BYTES, ENV], ["new", (2, byte), "nil", 3, "rxGroup"])
    r(["rxElement", BYTES], ["rxLook", "?", (2, byte)], after=read_text)
    r(["rxLook", c("-")], ["rxRange", "?"], after=read_text)
    r(["rxLook", "close", SINGLE, ENV, GROUPS], ["rxInvalid", "rxBracketError"])
    r(["rxLook", BYTES, SINGLE, ENV], ["new", (2, bus), 3, "nil", 4, "rxAfter", "?"], after=get)
    r(["rxAfter", PTR, BYTES], ["rxNextItem", "?", 2, (3, bus)], after=get)
    r(["rxRange", "close", SINGLE, ENV, GROUPS], ["rxInvalid", "rxBracketError"])
    r(["rxRange", c("]"), SINGLE, ENV], ["new", 3, "nil", 4, "rxTrailingDash"])
    r(["rxTrailingDash", PTR], ["new", byte[c("-")], "nil", 2, "rxCloseSet"])
    r(["rxRange", BYTES, SINGLE, ENV], ["new", (2, byte), 3, 4, "rxGroup"])
    r(["rxCloseSet", PTR, GROUPS], ["new", "?", 2, (3, bus), "nil", "rxSetDone"], after=get)
    r(["rxSetDone", PTR, "rxGuard"], ["rxScan", "rxFence", 2])
    r(["rxInvalid", list(ERRORS), "rxGuard"], ["rxInvalid", 2])
    r(["rxSetDone", PTR], ["rxScan", "rxOnce", 2])
    r(["rxIn", BYTES], ["rxScan", "rxOnce", (2, byte)])
    r(["rxInvalid", list(ERRORS), QUANT, operations], ["rxInvalid", 2])
    r(["rxInvalid", list(ERRORS), flags, "string.gsub", U, S, U, DATA], ["raise", 2])
    r(["rxInvalid", list(ERRORS), flags, funcs, U, S], ["raise", 2])
    r(
        ["rxBuild", ENV, QUANT, operations],
        ["new", "?", "?2", 2, (3, bus), (4, bus), "rxBuild"],
        after=two,
    )
    r(
        ["rxBuild", ENV, flags, funcs, U, S],
        ["print", "?", text["close"], "rxFeed", "rxCut", 2, 3, 4, 5, 6, (6, bus)],
        after=get,
    )
    r(["rxFeed"], ["rxSubject", "?"], after=read_text)
    r(["rxSubject", BYTES], ["rxFeed", (2, byte)])
    # Every byte remembers its immediate predecessor. The end sentinel
    # distinguishes out-of-input from a real NUL, including for %f.
    r(["rxSubject", "close", SINGLE], ["new", "nil", 3, "nil", "rxList", 3])
    r(["rxSubject", "close"], ["new", "nil", SINGLE[0], "nil", "rxList"])
    r(
        ["rxList", PTR, SINGLE, SINGLE],
        ["new", "?", "?2", 2, "rxList", (3, bus), 4, (4, bus)],
        after=two,
    )
    r(["rxList", PTR, SINGLE], ["new", "?", SINGLE[0], 2, (3, bus), "rxList"], after=get)
    r(
        ["rxList", ENV, "rxCut", ENV, flags, funcs, U, S],
        ["rxSkip", 2, 4, "?", zero, 5, 6, (7, bus), 8],
        after=get,
    )
    r(["rxSkip", PTR, ENV, one, U], ["rxBegin", 2, 3, 5])
    r(["rxSkip", "nil", ENV, U[1:], U, flags, funcs, S], ["got", "nil"])
    r(["rxSkip", PTR, ENV, U[2:], U[:-1]], ["read", 2, "rxSkipAt", 3, (4, dec), (5, inc)])
    r(["rxSkipAt", [*SINGLE, "nil"], SINGLE, ENV], ["rxSkip", 4])

    # The start position lives below all choices for a single attempt.
    r(
        ["rxBegin", ENV, ENV, U],
        ["rxTry", "?", "?2", "?3", "rxRoot", 2, (2, bus), 3, (3, bus), 4, (4, bus)],
        after=three,
    )
    r(["rxTry", ENV, "nil", U], ["rxDone", 4, "nil", "nil"])
    r(["rxTry", ENV, PTR], ["read", "?", "rxOp", 2, 3, (3, bus)], after=get)

    # Keep capture boundaries on the same stack as choice points. A
    # failed branch unwinds exactly its own boundaries before retrying.
    for marker in CAPTURES:
        r(
            ["rxOp", "rxOnce", marker, ENV, ENV, PTR, U],
            ["rxTry", "?", 4, (5, bus), 7, marker, 7],
            after=get,
        )
    r(["rxFail", CAPTURES, U], ["rxFail"])
    r(["rxOp", QUANT, atoms, ENV, "nil", PTR, U], ["rxMiss", 2, 4, "nil", 6, 7])
    r(["rxOp", QUANT, atoms, ENV, PTR], ["read", "?", "rxLetter", 2, 3, 4, 5, (5, bus)], after=get)
    r(
        ["rxLetter", "nil", SINGLE, "nil", "rxOnce", "rxEnd", ENV, PTR, PTR, U],
        ["rxDone", 10, "nil", "nil"],
    )
    r(["rxLetter", SINGLE, SINGLE, ENV, "rxOnce", "rxEnd", ENV, PTR, PTR, U], ["rxFail"])
    r(["rxLetter", "nil", SINGLE, "nil", "rxFence"], ["rxLetter", SINGLE[0], 3, "nil", "rxFence"])
    r(
        ["rxLetter", SINGLE, SINGLE, ENV, "rxFence", PTR, ENV, PTR, PTR, U],
        ["rxTest", "?2", "?3", "rxBefore", "?", (2, bus), (3, bus), 6, (6, bus), 7, 8, 10],
        after=three,
    )
    r(["rxHit", "rxBefore", SINGLE, PTR, ENV, PTR, U], ["rxFail"])
    r(["rxMiss", "rxBefore", SINGLE, PTR], ["rxTest", 3, 4, "rxAfterFence"])
    r(["rxHit", "rxAfterFence", ENV, PTR, U], ["rxTry", "?", 3, (4, bus), 5], after=get)
    r(["rxMiss", "rxAfterFence", ENV, PTR, U], ["rxFail"])
    r(["rxLetter", "nil", SINGLE, "nil", QUANT, atoms], ["rxMiss", 5])
    r(
        ["rxLetter", SINGLE, SINGLE, ENV, QUANT, atoms],
        ["rxTest", 2, "?", 4, 5, (6, bus)],
        after=get,
    )
    r(["rxTest", SINGLE, "rxAny"], ["rxHit"])
    for name, accepted in TESTS.items():
        r(["rxTest", accepted, name], ["rxHit"])
    for ch in SINGLE:
        r(["rxTest", ch, ch], ["rxHit"])
    r(["rxTest", SINGLE, PTR], ["read", "?", "rxMembers", 2, (3, bus)], after=get)
    r(["rxTest", SINGLE, atoms, ENV], ["rxMiss"])
    # %b consumes a balanced pair, preserving the depth until the
    # closing delimiter matches the outermost opening byte.
    r(
        ["rxMembers", SINGLE, SINGLE, "nil", SINGLE, ENV, "rxOnce", ENV, PTR, PTR, U[:-1]],
        ["rxTest", "?", "?2", "rxOpener", 2, 3, (3, bus), (5, bus), 6, one, 8, (11, inc)],
        after=two,
    )
    r(["rxTest", SINGLE, SINGLE], ["rxMiss"])
    r(["rxHit", "rxOpener"], ["rxBalance"])
    r(["rxMiss", "rxOpener", SINGLE, SINGLE, ENV, U, ENV, U], ["rxFail"])
    r(["rxBalance", SINGLE, SINGLE, PTR], ["read", "?", "rxNested", 2, 3, (4, bus)], after=get)
    r(["rxNested", "nil", SINGLE, "nil", SINGLE, SINGLE, U, ENV, U], ["rxFail"])
    r(
        ["rxNested", SINGLE, SINGLE, PTR, SINGLE, SINGLE],
        ["rxTest", 2, "?", "rxClosing", 2, 4, 5, (5, bus), 6],
        after=get,
    )
    r(
        ["rxHit", "rxClosing", SINGLE, PTR, SINGLE, SINGLE, one, ENV, U[:-1]],
        ["rxTry", 4, 8, (9, inc)],
    )
    r(
        ["rxHit", "rxClosing", SINGLE, PTR, SINGLE, SINGLE, U[2:], ENV, U[:-1]],
        ["rxDepth", 4, 5, 6, (7, dec), 8, (9, inc)],
    )
    r(
        ["rxMiss", "rxClosing", SINGLE, PTR, SINGLE, SINGLE],
        ["rxTest", 3, "?", "rxOpening", 4, 5, 6, (6, bus)],
        after=get,
    )
    for result, step in [("rxHit", inc), ("rxMiss", dict(zip(U, U)))]:
        r(
            [result, "rxOpening", PTR, SINGLE, SINGLE, U[:-1], ENV, U[:-1]],
            ["rxDepth", 3, 4, 5, (6, step), 7, (8, inc)],
        )
    r(["rxDepth", ENV, SINGLE, SINGLE], ["rxBalance", (2, bus), 3, 4, "?"], after=get)
    # Test the union. Apply complement once, after all members fail.
    r(
        ["rxMembers", GROUPS, PTR, "nil", SINGLE],
        ["read", "?", "rxMember", 2, (3, bus), 5],
        after=get,
    )
    r(["rxMore", PTR], ["read", 2, "rxMember"])
    r(["rxMore", "nil", "rxSet", SINGLE], ["rxMiss"])
    r(["rxMore", "nil", "rxComplement", SINGLE], ["rxHit"])
    r(["rxAccept", "rxSet"], ["rxHit"])
    r(["rxAccept", "rxComplement"], ["rxMiss"])
    for name, accepted in [*TESTS.items(), *((g, g) for g in SINGLE)]:
        r(["rxMember", name, "nil", ENV, GROUPS, accepted], ["rxAccept", 5])
    r(["rxMember", [*TESTS, *SINGLE], "nil", ENV], ["rxMore", 4])
    code = dict(zip(SINGLE, U))
    byte_code = {g: bus[v] for g, v in code.items()}
    r(
        ["rxMember", SINGLE, SINGLE, ENV, GROUPS, SINGLE],
        ["le", "?3", "?2", "rxBelow", "?", (2, byte_code), (3, byte_code), 4, 5, 6, (6, byte_code)],
        after=three,
    )
    r(["got", "false", "rxBelow", U], ["rxMore"])
    r(
        ["got", "true", "rxBelow", U, ENV, GROUPS, SINGLE],
        ["le", 4, "?", "rxAbove", 5, 6, 7, (7, byte_code)],
        after=get,
    )
    r(["got", "true", "rxAbove", ENV, GROUPS, SINGLE], ["rxAccept", 5])
    r(["got", "false", "rxAbove"], ["rxMore"])
    r(["rxMiss", ENV, QUANT], ["rxMiss", 3])
    r(["rxMiss", "rxOnce", ENV, ENV, PTR, U], ["rxFail"])
    r(["rxMiss", QUANT[1:], ENV, ENV, PTR, U], ["rxTry", "?", 3, (4, bus), 6], after=get)
    r(["rxHit", ENV, "rxOnce", ENV, PTR, PTR, U[:-1]], ["rxTry", 2, 4, (7, inc)])
    # Save the alternate branch in execution order. The shortest-match
    # suffix uses exactly the opposite branch priority to the greedy star.
    r(
        ["rxHit", ENV, "rxMaybe", ENV, PTR, PTR, U[:-1]],
        ["rxTake", 2, 4, "?2", "?", 4, (5, bus), 7, (7, incbus)],
        after=two,
    )
    for mode, state in [("rxMany", "rxTake"), ("rxFew", "rxSkipFirst")]:
        r(
            ["rxHit", ENV, mode, ENV, PTR, PTR, U[:-1]],
            [state, 2, "?2", "?3", "?", 4, (5, bus), (6, bus), 7, (7, incbus)],
            after=three,
        )
    r(["rxTake", ENV, ENV, U, ENV, ENV, U], ["rxTry", 2, 3, 4, "rxChoice", 5, 6, 7])
    r(
        ["rxSkipFirst", ENV, ENV, U, ENV, ENV, U],
        ["rxTry", "?", "?2", "?3", "rxChoice", 2, 3, 4, (5, bus), (6, bus), (7, bus)],
        after=three,
    )
    r(["rxFail", "rxChoice"], ["rxTry"])
    r(
        ["rxFail", "rxRoot", PTR, ENV, U[:-1], "rxFree"],
        ["read", 3, "rxRetry", 4, (5, inc), "rxFree"],
    )
    r(["rxRetry", "nil", SINGLE, "nil", ENV, U, flags, funcs, S], ["got", "nil"])
    r(["rxRetry", SINGLE, SINGLE, ENV], ["rxBegin", 4])
    r(["rxFail", "rxRoot", ENV, ENV, U, flags, funcs, S], ["got", "nil"])
    # Unwind in reverse order. Pending end positions form a LIFO stack.
    # Completed ranges are prepended in opening-parenthesis order.
    r(["rxDone", U, ENV, ENV, "rxChoice", ENV, ENV, U], ["rxDone", 2, 3, 4])
    r(
        ["rxDone", U, ENV, ENV, "rxClose", U],
        ["new", "?3", "nil", "?2", "rxPushed", "?", (2, bus), 3, (4, bus), (6, bus)],
        after=three,
    )
    r(["rxPushed", PTR, U, ENV], ["rxDone", (2, bus), 3, 4, "?"], after=get)
    r(
        ["rxDone", U, ENV, PTR, "rxOpen", U[:-1]],
        ["read", "?", "rxPop", 2, 3, (4, bus), (6, inc)],
        after=get,
    )
    r(
        ["rxPop", U, "nil", ENV, U, ENV, U],
        ["new", "?3", 2, "?2", "rxOrdered", "?", (4, bus), 5, (6, bus), (7, bus)],
        after=three,
    )
    r(["rxOrdered", PTR, ENV, U], ["rxDone", "?", 2, 3, (4, bus)], after=get)
    r(["rxSpan", PTR, U, ENV], ["rxDone", "?", 2, (3, bus), 4], after=get)
    r(
        ["rxDone", U, ENV, ENV, "rxPosition", U[:-1]],
        ["new", "?2", "nil", "?", "rxSpan", 2, (3, bus), 4, (6, incbus)],
        after=two,
    )
    r(["rxDone", U, ENV, "nil", "rxOpen", U], ["rxBad", "rxUnfinished"])
    r(
        ["rxDone", U, ENV, PTR, "rxRoot", ENV, ENV, U, flags, funcs, S],
        ["raise", "rxInvalidCapture"],
    )
    r(["rxBad", list(ERRORS), CAPTURES, U], ["rxBad", 2])
    r(["rxBad", list(ERRORS), "rxChoice", ENV, ENV, U], ["rxBad", 2])
    r(["rxBad", list(ERRORS), "rxRoot", ENV, ENV, U, flags, funcs, S], ["raise", 2])
    r(
        ["rxDone", U, ENV, "nil", "rxRoot", ENV, ENV, U[:-1], flags, "string.find", S],
        ["rxDeliver", "?", "?2", COUNT[2], 2, (3, bus), (8, inc), (11, bus)],
        after=two,
    )
    r(
        ["rxDone", U, "nil", "nil", "rxRoot", ENV, ENV, U[:-1], flags, "string.match", S],
        ["call", COUNT[3], 2, (8, inc), 11, "string.sub"],
    )
    r(
        ["rxDone", U, PTR, "nil", "rxRoot", ENV, ENV, U, flags, "string.match", S],
        ["rxDeliver", 3, 11, COUNT[0]],
    )
    r(["rxDeliver", "nil", S], ["received"])
    r(["rxDeliver", PTR], ["read", 2, "rxNextCapture"])
    r(["rxNextCapture", U, "nil", ENV, S], ["got", 2, "rxValue", 4, 5])
    r(
        ["rxNextCapture", U, U, ENV, S],
        [
            "call",
            COUNT[3],
            "?2",
            "?",
            "?3",
            "string.sub",
            "rxValue",
            (2, bus),
            (3, bus),
            4,
            5,
            (5, bus),
        ],
        after=three,
    )
    r(
        ["got", [*S, *U], "rxValue", ENV, S, COUNT[:-1]],
        ["rxDeliver", (2, bus), 4, 5, (6, rename(COUNT[:-1], COUNT[1:])), "?"],
        after=get,
    )
