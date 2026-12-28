"""Inspect closure bindings and call sites inside the GSUB interpreter.

The capture walk borrows the caller's source cursor. It never evaluates
the body. A returned identifier denotes the binding cell, not a copy of
its current value. The temporary name stack uses the loop prologue's
registers only between prologues, where no loop name is pending.
"""

from lex import END, ENTRIES, FUN, TOKENS
from lex import INTEGERS as U
from machine import rename, reorder
from runtime import BUILTINS, COUNT, DATA, ENV, KEY_STRINGS, NAMES, PTR, STRING, VAL


def visit(m, register, promote, take, push, pop, remove, enter, look, copy, drop, main_function):

    r = m.rule
    move = reorder(m, *register("target", DATA), promote)

    modes = ["setChunkEnv", "inspectEnv", "idEnv", "joinEnv"]
    r(["classOf", ENV, VAL, NAMES], ["got", "kind.userdata"])
    move(["call", COUNT[2], U, PTR, "debug.upvalueid"], ["read", 4, "inspectClosure", "idEnv", 3])
    r(["inspectClosure", "closure", PTR, ENTRIES, "idEnv", U[1]], ["got", 3])
    r(["inspectClosure", "closure", PTR, ENTRIES, "idEnv", U], ["got", "nil"])
    tags = ["iterFirst", "iterNext"]
    r(["inspectClosure", tags, PTR, U, "inspectEnv", U[1]], ["read", 3, "gmatchSubject"])
    r(["gmatchSubject", PTR, ENV, [*STRING, *PTR]], ["received", COUNT[2], 4, "emptyString"])
    r(["inspectClosure", tags, PTR, U, "idEnv", U[1]], ["got", 3])
    r(["classOf", PTR, ENV, [*STRING, *PTR]], ["got", "kind.userdata"])
    r(["inspectClosure", tags, PTR, U, modes, [U[2], U[3]]], ["unsupported.iteratorUpvalue"])
    r(["inspectClosure", tags, PTR, U, "idEnv", U], ["got", "nil"])
    r(["inspectClosure", tags, PTR, U, "inspectEnv", U], ["received", COUNT[0]])
    r(["call", COUNT[2], U, BUILTINS, "debug.upvalueid"], ["got", "nil"])
    r(["call", COUNT[2], U, BUILTINS, "debug.getupvalue"], ["received", COUNT[0]])
    r(["call", COUNT[3], VAL, U, BUILTINS, "debug.setupvalue"], ["received", COUNT[0]])
    # Resolve the source first. A join aliases the actual lexical cell,
    # including later writes, without replacing the recipient's siblings.
    join = "debug.upvaluejoin"
    move(["call", COUNT[4], U, PTR, U, PTR, join], ["read", 4, "joinSource", 3, 4, 5, 6])
    r(["call", COUNT[4], VAL, VAL, VAL, VAL, join], ["raise", "handlerExpected"])
    r(
        ["joinSource", "closure", ENV, [*FUN, *ENTRIES], U, PTR, U, PTR],
        ["call", COUNT[2], 5, 6, "debug.upvalueid", "joinTarget", 7, 8],
    )
    r(["joinSource", DATA, DATA, DATA, U, PTR, U, PTR], ["raise", "handlerExpected"])
    r(["got", "nil", "joinTarget", U, PTR], ["raise", "boundsExpected"])
    move(["got", PTR, "joinTarget", U, PTR], ["read", 5, "inspectClosure", "joinEnv", 4, 5, 2])
    r(
        ["inspectClosure", "closure", ENV, ENTRIES, "joinEnv", U, PTR, PTR],
        ["unsupported.joinChunk"],
    )
    # The indirect binding stores the destination name separately from
    # the source cell. Reassigning it preserves the source's own name.
    # Keep ordinary binding probes on the local stack dispatcher. Only an
    # actual alias needs the register bus to reorder the address fields.
    r(["found", ENV, "upAlias", PTR, PTR], ["indirectBinding", 2, 4])
    move(["indirectBinding", ENV, PTR], ["read", 3, "aliasQuery", 2])
    for n in NAMES:
        r(
            ["aliasQuery", "upAlias", n, PTR, ENV, "readBinding", n],
            ["read", 4, "aliasValue", "loadAlias"],
        )
        r(
            ["aliasQuery", "upAlias", n, PTR, ENV, "set", VAL, n],
            ["read", 4, "aliasValue", "storeAlias", 4, 7],
        )
    r(["aliasQuery", "upAlias", NAMES, PTR, ENV], ["find", 5])
    r(["aliasValue", ENV, VAL, NAMES, "loadAlias"], ["got", 3])
    move(["aliasValue", ENV, VAL, NAMES, "storeAlias", PTR, VAL], ["update", 2, 6, 7, 4])
    from lex import SIGNED, SINGLE, SPELL

    # Inspect the formal parameter list without invoking the function.
    # The body walk used by getupvalue counts distinct closed cells.
    inspect_builtin(m, register, promote)
    active_trace(m, copy, drop, register, promote)
    inspect_names(m, register, take, push, pop, remove, look, copy, drop, promote, main_function)
    move(
        ["call", COUNT[2], [*STRING, *PTR], VAL, "debug.getinfo"],
        ["compare", 3, SINGLE[ord("u")], "infoOption", 4],
    )
    r(["different", "infoOption", VAL], ["unsupported.debugOptions"])
    r(["sameValue", "infoOption", BUILTINS], ["functionInfo", U[0], U[0], "true"])
    r(["sameValue", "infoOption", PTR], ["read", 3, "infoShape"])
    r(["sameValue", "infoOption", [*SIGNED[: -len(U)], *U[16:]]], ["got", "nil"])
    r(["infoShape", tags, PTR, U], ["functionInfo", U[3], U[0], "true"])
    r(["infoShape", "closure", ENV, ENTRIES], ["functionInfo", U[1], U[0], "true"])
    r(["infoShape", "closure", ENV, FUN], ["inspectClosure", "closure", 3, 4, "infoEnv", U[0]])
    r(["infoShape", DATA, DATA, DATA], ["raise", "handlerExpected"])
    # The same entry labels are used for static and loaded definitions.
    for f, seek in zip(FUN, enter):
        r(["inspectClosure", "closure", ENV, f], ["upArgs", "upStop", 3], after=[push, seek])
    r(["inspectClosure", DATA, DATA, DATA, "joinEnv", U, PTR, PTR], ["raise", "handlerExpected"])
    r(["inspectClosure", DATA, DATA, DATA, "idEnv", U], ["raise", "handlerExpected"])
    loaded_cells(r, move)
    look(["upArgs"], ["upLP"])
    look(["upLP", "lp"], ["upForm"], [take])
    formal, read_param = register("paramCount", U[:2])
    look(["upForm", NAMES], ["upForm", 2, formal[U[0]]], [take])
    look(["upForm", "comma"], ["upForm"], [take])
    look(["upForm", "varargs"], ["upRest"], [take])
    look(["upRest", NAMES], ["upVararg", 2], [take])
    look(["upRest", "rp"], ["upBody", formal[U[1]]], [take])
    look(["upVararg", "rp", NAMES], ["upBody", 3, formal[U[1]]], [take])
    look(["upForm", "rp"], ["upBody"], [take])
    # Track arity under the visited names, marking parameters as a
    # separate set so they shadow references but never count as captures.
    r(["upBody", END], ["upExhausted"], after=[remove, pop])
    r(["upExhausted", NAMES], ["upExhausted"])
    r(["upExhausted", "upStop", ENV, "infoEnv", U], ["infoArgs", U[0], "false", 5])
    r(["infoArgs", U, ["true", "false"], U], ["infoTake", "?", 2, 3, 4], after=read_param)
    r(["infoTake", U[1], U, "false"], ["infoArgs", 3, "true"])
    r(["infoTake", U[0], U[:-1]], ["infoArgs", (3, rename(U[:-1], U[1:]))])
    move(["infoTake", "?", U, ["true", "false"], U], ["functionInfo", 5, 3, 4])
    r(
        ["functionInfo", U, U, ["true", "false"]],
        ["new", 2, SPELL["nups"], "nil", "infoCount", 3, 4],
    )
    move(["infoCount", PTR, U, ["true", "false"]], ["new", 3, SPELL["nparams"], 2, "infoVararg", 4])
    move(["infoVararg", PTR, ["true", "false"]], ["new", 3, SPELL["isvararg"], 2, "infoHead"])
    r(["infoHead", PTR], ["new", "table", 2, U[0], "got"])
    r(["upExhausted", "upStop", ENV, "inspectEnv", U], ["discardArity", "received", COUNT[0]])
    r(["upExhausted", "upStop", ENV, "setChunkEnv", U, VAL], ["discardArity", "received", COUNT[0]])
    r(["upExhausted", "upStop", ENV, "idEnv", U], ["discardArity", "got", "nil"])
    r(
        ["upExhausted", "upStop", ENV, "joinEnv", U, PTR, PTR],
        ["discardArity", "raise", "boundsExpected"],
    )
    # Do not mistake function-local declarations or nested closure
    # captures for references to the outer environment.
    r(["upBody", ["local", "global", "lb", *FUN]], ["unsupported.closureUpvalues"])
    look(["upBody", ["dot", "colon"]], ["upField"], [take])
    look(["upField", TOKENS], ["upBody"], [take])
    r(["upBody", NAMES], ["upCandidate", 2], [take])
    look(["upBody", TOKENS], ["upBody"], [take])
    saved, undo = register("loopName", NAMES)
    for n in NAMES:
        r(["upCandidate", n, n], ["upRestore", 3])
    r(["upCandidate", NAMES, NAMES], ["upCandidate", 2, (3, saved)])
    r(["upRestore"], ["upAgain", "?"], after=undo)
    r(["upAgain", NAMES], ["upRestore", 2])
    look(["upAgain", "?"], ["upBody"])
    r(["upCandidate", NAMES, "upStop", ENV], ["upSeek", 2, 4, 4])
    move(["upSeek", NAMES, PTR], ["read", 3, "captureBinding", 2, 3])
    for n in NAMES:
        # An explicit global refers to the current _ENV, not the
        # declaration record or an older local with the same spelling.
        r(["captureBinding", ENV, "globalRef", n, n, PTR], ["upGlobal", "upStop"])
        r(["captureBinding", ENV, VAL, n, n, PTR], ["upMatch", 2, 3, 4, 6])
    move(["captureBinding", ENV, "upAlias", PTR, NAMES, PTR], ["read", 4, "upMeta", 5, 2])
    for n in NAMES:
        r(["upMeta", "upAlias", n, PTR, n, ENV], ["read", 4, "upCell", 4, 5])
    r(["upMeta", "upAlias", NAMES, PTR, NAMES, ENV], ["upSeek", 5, 6])
    move(["upCell", ENV, VAL, NAMES, PTR, NAMES], ["upMatch", 2, 3, 6, 5])
    move(["captureBinding", ENV, [*VAL, "globalRef"], NAMES, NAMES, PTR], ["upSeek", 5, 2])
    r(["upSeek", "_ENV", "nil"], ["unsupported.closureUpvalues"])
    # All unresolved names refer to the same _ENV cell. Traverse the
    # already visited names again so a second global does not count twice.
    r(["upSeek", NAMES, "nil"], ["upGlobal", "upStop"])
    r(["upGlobal"], ["upResume", "?"], after=undo)
    r(["upResume", NAMES], ["upGlobal", 2])
    r(["upResume", "?"], ["upCandidate", "_ENV"])

    r(
        ["upMatch", ENV, VAL, NAMES, PTR, ENV, "infoEnv", U[:-1]],
        ["upRestore", 4, "upStop", 6, 7, (8, rename(U[:-1], U[1:]))],
    )
    r(["upMatch", ENV, VAL, NAMES, PTR, ENV, modes, U[0]], ["upRestore", 4, "upStop", 6, 7, 8])
    r(
        ["upMatch", ENV, VAL, NAMES, PTR, ENV, "inspectEnv", U[1]],
        ["upLeave", "received", COUNT[2], 3, (4, KEY_STRINGS)],
    )
    r(["upMatch", ENV, VAL, NAMES, PTR, ENV, "idEnv", U[1]], ["upLeave", "got", 5])
    move(
        ["upMatch", ENV, VAL, NAMES, PTR, ENV, "setChunkEnv", U[1], VAL],
        ["upLeave", "read", 5, "setCaptured", 5, 9, (4, KEY_STRINGS)],
    )
    move(["setCaptured", ENV, VAL, NAMES, PTR, VAL, STRING], ["replace", 5, 2, 6, 4, "got", 7])
    move(
        ["upMatch", ENV, VAL, NAMES, PTR, ENV, "joinEnv", U[1], PTR, PTR],
        ["upLeave", "new", "upAlias", 4, 10, "aliasMeta", 6, 9],
    )
    move(["aliasMeta", PTR, ENV, PTR], ["new", 3, "upAlias", 2, "aliasEnv", 4])
    move(["aliasEnv", PTR, PTR], ["read", 3, "relinkClosure", 3, 2])
    move(
        ["relinkClosure", "closure", ENV, FUN, PTR, PTR],
        ["replace", 5, "closure", 6, 4, "received", COUNT[0]],
    )
    r(
        ["upMatch", ENV, VAL, NAMES, PTR, ENV, modes, U[2:]],
        ["upRestore", 4, "upStop", 6, 7, (8, rename(U[2:], U[1:-1]))],
    )
    r(["upLeave"], ["upEmpty"], after=[remove, pop])
    r(["upEmpty"], ["upFlush", "?"], after=undo)
    r(["upFlush", NAMES], ["upEmpty"])
    r(["upFlush", "?"], ["discardArity"])
    r(["discardArity"], ["discardParam", "?"], after=read_param)
    r(["discardParam", U[:2]], ["discardArity"])
    r(["discardParam", "?"], [])


def inspect_names(m, register, take, push, pop, remove, look, copy, drop, promote, main_function):
    """Read the lexical call site at the saved return cursor, without re-evaluating arguments."""
    from lex import PC, SINGLE, SOURCE, SPELL
    from runtime import DEPTH, MEMBER_NAMES, RET

    a = m.a
    r = m.rule
    proj = m.projection
    boundary = "inspectionBoundary"
    fence = "src." + boundary

    # Select a saved return site by stack depth before pushing our
    # inspection cursor. A closing function keeps its caller active.
    def mark_at(level):
        return proj(
            [
                (["H", depth], [(0, proj([(["H", ret], [(1, a.change({ret: [fence, ret]}))])]))])
                for depth, ret in zip(DEPTH[level:], RET)
            ]
        )

    mark = mark_at(1)
    previous = mark_at(2)
    depth = proj(
        [
            (
                ["H", DEPTH],
                [
                    (
                        1,
                        a.change(
                            {
                                d: [d, "bus." + ("true" if i else "false")]
                                for i, d in enumerate(DEPTH)
                            }
                        ),
                    )
                ],
            )
        ]
    )
    # Insert at the first source token, not at H. An advance across the
    # stack would invalidate the slots of the rule doing the first read.
    start = proj([(["H", SOURCE], [(1, a.change({t: [PC, t] for t in SOURCE}))])])
    erase = proj([(["H", fence], [(1, a.change({fence: []}))])])
    caller, recall = register("caller", ENV)
    # A level lookup must distinguish the active script from a nested
    # Lua frame. Field values are inserted through the same list format
    # as table constructors. Line and source tracking are still partial.
    r(
        ["call", COUNT[1], U[1], "debug.getinfo"],
        ["activeScript", "?", "defaultScript"],
        after=[depth, copy, drop],
    )
    # Read the closest active return marker only. A plain nested
    # function hides the metadata of the outer __call, and the script
    # itself has neither a tail call nor additional receivers.
    from runtime import CALL_SITE

    select_site = a.change({k: [k, "bus." + U[i]] for i, k in enumerate(CALL_SITE)})
    first_frame = proj([(["H", "got", CALL_SITE], [(2, select_site)])])
    r(
        ["call", COUNT[2], SINGLE[ord("t")], U[1], "debug.getinfo"],
        ["frameType", "?"],
        after=[first_frame, copy, drop],
    )
    r(["frameType", "?"], ["frameType", U[0]])
    for offset, flag in ((0, "false"), (16, "true")):
        r(
            ["frameType", U[offset : offset + 16]],
            [
                "scriptFields",
                "nil",
                flag,
                SPELL["istailcall"],
                (2, rename(U[offset : offset + 16], U[:16])),
                SPELL["extraargs"],
                "scriptEnd",
            ],
        )
    for flag in "fu":
        r(
            ["call", COUNT[2], SINGLE[ord(flag)], U[1], "debug.getinfo"],
            ["activeScript", "?", SINGLE[ord(flag)]],
            after=[depth, copy, drop],
        )
    r(["activeScript", "true"], ["unsupported.debugLevel"])
    fields = {
        "f": [(main_function, SPELL["func"])],
        "u": [(U[1], SPELL["nups"]), (U[0], SPELL["nparams"]), ("true", SPELL["isvararg"])],
        "t": [("false", SPELL["istailcall"]), (U[0], SPELL["extraargs"])],
        "S": [
            ("mainKind", SPELL["what"]),
            (U[0], SPELL["linedefined"]),
            (U[0], SPELL["lastlinedefined"]),
        ],
        "n": [("emptyString", SPELL["namewhat"])],
        "r": [(U[0], SPELL["ftransfer"]), (U[0], SPELL["ntransfer"])],
    }
    for flags in ("f", "u", "futSnr"):
        mask = "defaultScript" if len(flags) > 1 else SINGLE[ord(flags)]
        entries = [item for flag in flags for item in fields[flag]]
        r(
            ["activeScript", "false", mask],
            ["scriptFields", "nil", *[g for pair in entries for g in pair], "scriptEnd"],
        )
    move = reorder(m, *register("target", DATA), promote)
    move(
        ["scriptFields", ENV, VAL, [k for values in fields.values() for _, k in values]],
        ["new", 3, 4, 2, "scriptField"],
    )
    r(["scriptField", PTR], ["scriptFields", 2])
    r(["scriptFields", PTR, "scriptEnd"], ["new", "table", 2, U[0], "got"])
    option = SINGLE[ord("n")]
    r(
        ["call", COUNT[2], option, U[1], "debug.getinfo"],
        ["infoLevel", "?"],
        after=[depth, copy, drop],
    )
    outer_depth = proj(
        [
            (
                ["H", DEPTH],
                [
                    (
                        1,
                        a.change(
                            {
                                v: [v, "bus." + ("true" if i >= 2 else "false" if i else "nil")]
                                for i, v in enumerate(DEPTH)
                            }
                        ),
                    )
                ],
            )
        ]
    )
    # On a protected error Lua unwinds the failed activation before
    # closing its locals. The callable visible immediately below __close
    # is the protected boundary. A normal return retains its Lua caller.
    native_frames = {"protected": "pcall", "xprotected": "xpcall", "handling": "xpcall"}
    frames = list(native_frames)
    lift = a.change({k: [k, "bus." + v] for k, v in native_frames.items()})
    # A closing callback unwinds one more Lua activation than a
    # directly protected call. Retain the identity and the cursor depth
    # separately so an alias is reported under its actual spelling.
    unwound = {"pcall": "true", "xpcall": "false"}
    close_lift = a.change({k: [k, "bus." + unwound[v]] for k, v in native_frames.items()})
    nearest = proj(
        [
            (["H", "got", frames], [(2, lift)]),
            (["H", "got", "afterClose", "raise", "got", frames], [(5, close_lift)]),
        ],
        visible=["coFinish", "main"],
    )
    for args, tail in [([COUNT[1]], []), ([COUNT[2], [*STRING, *PTR]], [3])]:
        r(
            ["call", *args, U[2], "debug.getinfo"],
            ["frameCaller", "?", args[0], *tail],
            after=[nearest, copy, drop],
        )
    protected = list(dict.fromkeys(native_frames.values()))
    for origins, root, entry in [
        ({k: k for k in protected}, "nameRoot", mark),
        ({v: k for k, v in unwound.items()}, "priorRoot", previous),
    ]:
        r(["frameCaller", list(origins), COUNT[1]], ["defaultInfo", (2, origins), U[0], root])
        move(
            ["frameCaller", list(origins), COUNT[2], [*STRING, *PTR]],
            ["explicitInfo", 4, (2, origins), U[0], root],
        )
        r(["lookupCaller", root], ["nameFirst", root, "withCaller"], after=[entry, push, start])
    for args in [[COUNT[1]], [COUNT[2], option]]:
        r(["frameCaller", "?", *args], ["priorLevel", "?"], after=[outer_depth, copy, drop])
    r(["frameCaller", "?", COUNT[2]], ["unsupported.debugLevel"])
    r(["priorLevel", "nil"], ["got", "nil"])
    r(["priorLevel", "false"], ["nameUnknown"])
    # On a failed Lua call the return boundary is still the live cursor.
    # Inspect the same balanced token stream as debug.getinfo, after all
    # arguments have run. Never re-evaluate them to discover the name.
    here = proj([(["H", PC], [(1, a.change({PC: [fence, PC]}))])])
    bad = ["callNumber", "callNil", "callTable"]
    r(["badCall", bad], ["nameFirst", "errorRoot", 2], after=[here, push, start])
    r(["priorLevel", "true"], ["nameFirst", "priorRoot"], after=[previous, push, start])
    r(["infoLevel", "false"], ["nameUnknown"])
    r(["infoLevel", "true"], ["nameFirst", "nameRoot"], after=[mark, push, start])
    look(["nameFirst"], ["walkName"])
    # The open parentheses constitute a stack of pending call sites. At
    # a closing parenthesis keep the candidate only until the next token.
    kinds = ["fieldKind", "methodKind", "directName", "emptyString"]
    labels = [*MEMBER_NAMES, "nil"]
    for token, kind in [("dot", "fieldKind"), ("colon", "methodKind")]:
        look(["walkName", token], ["walkField", kind], [take])
    look(["walkField", MEMBER_NAMES, kinds], ["walkId", 2, 3], [take])
    r(["walkField", TOKENS, kinds], ["walkName", 2])
    look(["walkName", NAMES], ["walkId", 2, "directName"], [take])
    look(["walkId", "lp", MEMBER_NAMES, kinds], ["walkName", 3, 4], [take])
    r(["walkId", TOKENS, MEMBER_NAMES, kinds], ["walkName", 2])
    look(["walkName", "lp"], ["walkName", "nil", "emptyString"], [take])
    look(["walkName", "rp", labels, kinds], ["closedName", 3, 4], [take])
    r(["closedName", boundary, labels, kinds], ["nameSaved", 3, 4], after=[remove, erase, pop])
    r(["closedName", TOKENS, labels, kinds], ["walkName", 2])
    r(["walkName", boundary], ["unsupported.callsite"])
    look(["walkName", TOKENS], ["walkName"], [take])
    r(["nameSaved", labels, kinds, labels, kinds], ["nameSaved", 2, 3])
    # Inspect the caller of the caller without retaining its environment
    # on the execution stack or changing either activation's bindings.
    saved, read_saved = register("target", ENV)
    r(["nameSaved", NAMES, "directName", "priorRoot"], ["priorScope", "?", 2], after=recall)
    r(["priorScope", ENV, NAMES], ["bothScopes", "?", 2, 3], after=recall)
    r(
        ["bothScopes", ENV, ENV, NAMES],
        [(2, caller), (2, saved), (3, caller), "nameScope", "?", 4],
        after=read_saved,
    )
    r(["nameSaved", labels, kinds, "priorRoot"], ["nameSaved", 2, 3, "nameRoot"])
    r(["nameSaved", NAMES, "directName", "nameRoot"], ["scopeCaller", "?", 2], after=recall)
    r(["scopeCaller", ENV, NAMES], [(2, caller), "nameScope", 2, 3])
    r(["nameScope", PTR, NAMES], ["read", 2, "infoScope", 3])
    for n in NAMES:
        r(["infoScope", ENV, "globalRef", n, n], ["nameResult", 4, "globalKind"])
        r(["infoScope", ENV, VAL, n, n], ["nameResult", 4, "localKind"])
    r(["infoScope", ENV, [*VAL, "globalRef"], NAMES, NAMES], ["nameScope", 2, 5])
    r(["nameScope", "nil", NAMES], ["nameResult", 3, "globalKind"])
    active, read_active = register("env", ENV)
    r(
        ["nameSaved", NAMES, "directName", "errorRoot"],
        ["callScope", "?", 2, "errorRoot"],
        after=read_active,
    )
    r(["callScope", ENV, NAMES], [(2, active), "nameScope", 2, 3])
    r(["nameSaved", MEMBER_NAMES, kinds, "errorRoot"], ["nameResult", 2, 3, 4])
    r(["nameSaved", "nil", kinds, "errorRoot", bad], ["raise", 5])
    prefixes = {k + "Kind": k + "Call" for k in ("global", "local", "field", "method")}
    r(
        ["nameResult", MEMBER_NAMES, list(prefixes), "errorRoot", bad],
        ["new", "pair", (2, KEY_STRINGS), (3, prefixes), "badCallMid", 5],
    )
    r(["badCallMid", PTR, bad], ["new", "pair", "badCallEnd", 2, "badCallSuffix", 3])
    r(["badCallSuffix", PTR, bad], ["new", "pair", 2, 3, "badCallEndMsg"])
    r(["badCallEndMsg", PTR], ["raise", 2])
    r(["nameSaved", MEMBER_NAMES, kinds, "nameRoot"], ["nameResult", 2, 3])
    r(["nameSaved", "nil", kinds, "nameRoot"], ["nameUnknown"])
    r(
        ["nameUnknown", "withCaller", ENV],
        ["new", "emptyString", SPELL["namewhat"], 3, "nativeOptions"],
    )
    move(
        ["nameResult", MEMBER_NAMES, list(prefixes), "withCaller", ENV],
        ["new", (2, KEY_STRINGS), SPELL["name"], 5, "callerKind", 3],
    )
    move(["callerKind", PTR, VAL], ["new", 3, SPELL["namewhat"], 2, "nativeOptions"])
    r(["nameUnknown"], ["new", "emptyString", SPELL["namewhat"], "nil", "infoHead"])
    r(
        ["nameResult", MEMBER_NAMES, ["globalKind", "localKind", "methodKind", "fieldKind"]],
        ["new", (2, KEY_STRINGS), SPELL["name"], "nil", "infoNameTag", 3],
    )
    move = reorder(m, *register("target", VAL), promote)
    move(["infoNameTag", PTR, VAL], ["new", 3, SPELL["namewhat"], 2, "infoHead"])


def loaded_cells(r, move):
    """Loaded main chunks always have one addressable environment cell."""
    move(
        ["call", COUNT[2], U, PTR, "debug.getupvalue"],
        ["read", 4, "inspectClosure", "inspectEnv", 3],
    )
    move(
        ["call", COUNT[3], VAL, U, PTR, "debug.setupvalue"],
        ["read", 5, "inspectClosure", "setChunkEnv", 4, 3],
    )
    r(["inspectClosure", "closure", PTR, ENTRIES, "inspectEnv", U[1]], ["read", 3, "loadUpvalue"])
    r(["loadUpvalue", "nil", VAL, "_ENV"], ["received", COUNT[2], 3, "key._ENV"])
    r(
        ["inspectClosure", "closure", PTR, ENTRIES, "setChunkEnv", U[1], VAL],
        ["replace", 3, "nil", 7, "_ENV", "got", "key._ENV"],
    )
    r(["inspectClosure", "closure", PTR, ENTRIES, "inspectEnv", U], ["received", COUNT[0]])
    r(["inspectClosure", "closure", PTR, ENTRIES, "setChunkEnv", U, VAL], ["received", COUNT[0]])
    r(["inspectClosure", "closure"], ["unsupported.closureUpvalues"])
    r(["inspectClosure", DATA, DATA, DATA, "inspectEnv", U], ["raise", "handlerExpected"])
    r(["inspectClosure", DATA, DATA, DATA, "setChunkEnv", U, VAL], ["raise", "handlerExpected"])


def inspect_builtin(m, register, promote):
    """Build the fields requested by the option string for primitive functions."""
    from lex import BYTES, SIGNED, SINGLE, SPELL

    r = m.rule
    text, read = register("text", [*BYTES, "close"])
    move = reorder(m, *register("target", DATA), promote)
    options = [*STRING, *PTR]
    flags = "flnSrtu"
    level = [*SIGNED[: -len(U)], *U[16:]]
    zero = U[0]
    minus = SIGNED[-len(U) - 1]
    scalar = ["false", "true", "nil"]
    r(["call", COUNT[1], level, "debug.getinfo"], ["got", "nil"])
    r(["call", COUNT[1], scalar, "debug.getinfo"], ["raise", "handlerExpected"])
    r(["call", COUNT[2], SINGLE[ord(">")], VAL, "debug.getinfo"], ["raise", "invalidOptionError"])
    r(["call", COUNT[2], options, level, "debug.getinfo"], ["got", "nil"])
    invalid = [g for i, g in enumerate(SINGLE) if chr(i) not in flags + "L\0"]
    r(["call", COUNT[2], invalid, VAL, "debug.getinfo"], ["raise", "invalidOptionError"])
    # Native functions have no source line table. An iterator is itself
    # a closure over the subject, pattern, and the mutable match state.
    for prefix, start in [
        ([], ["defaultInfo"]),
        (["nil"], ["defaultInfo"]),
        ([options], ["explicitInfo", 3]),
    ]:
        offset = len(prefix)
        r(
            ["call", COUNT[1 + offset], *prefix, BUILTINS, "debug.getinfo"],
            [*start, 3 + offset, zero],
        )
    r(["call", COUNT[1], PTR, "debug.getinfo"], ["read", 3, "nativeShape", 3])
    r(["nativeShape", ["iterFirst", "iterNext"], PTR, U, PTR], ["defaultInfo", 5, U[3]])
    r(["nativeShape", "closure"], ["unsupported.debugOptions"])
    r(["nativeShape", DATA, DATA, DATA, PTR], ["raise", "handlerExpected"])
    subjects = [*BUILTINS, *PTR]
    r(
        ["defaultInfo", subjects, U],
        [*[text[BYTES[ord(c)]] for c in flags], text["close"], "nativeOptions", "nil", 2, 3],
    )
    r(
        ["explicitInfo", options, subjects, U],
        ["print", 2, text["close"], "nativeOptions", "nil", 3, 4],
    )
    r(["nativeOptions", ENV, subjects, U], ["nativeNext", "?", 2, 3, 4], after=read)
    roots = ["nameRoot", "priorRoot"]
    protected = ["pcall", "xpcall"]
    for root in roots:
        r(
            ["nativeNext", BYTES[ord("n")], ENV, protected, zero, root],
            ["lookupCaller", root, 3, 4, 5, 6],
        )
    r(["nativeNext", "close", ENV, protected, zero, roots], ["new", "table", 3, zero, "got"])
    r(["nativeNext", "close", ENV, subjects, U], ["new", "table", 3, zero, "got"])
    r(["nativeNext", BYTES[ord("L")]], ["nativeOptions"])

    # Only requested fields are added, using the usual heap entry format.
    def key(s):
        return "source" if s == "source" else SPELL[s]

    groups = {
        "S": [
            ("source", "builtinSource"),
            ("short_src", "builtinShort"),
            ("linedefined", minus),
            ("lastlinedefined", minus),
            ("what", SINGLE[ord("C")]),
        ],
        "n": [("namewhat", "emptyString")],
        "l": [("currentline", minus)],
        "u": [("nups", 5), ("nparams", zero), ("isvararg", "true")],
        "t": [("istailcall", "false"), ("extraargs", zero)],
        "r": [("ftransfer", zero), ("ntransfer", zero)],
        "f": [("func", 4)],
    }
    for flag, fields in groups.items():
        move(
            ["nativeNext", BYTES[ord(flag)], ENV, subjects, U],
            [
                "nativeFill",
                3,
                *[x for field, value in fields for x in (value, key(field))],
                "nativeEnd",
                4,
                5,
            ],
        )
    move(
        [
            "nativeFill",
            ENV,
            VAL,
            list(map(key, [field for items in groups.values() for field, _ in items])),
        ],
        ["new", 3, 4, 2, "nativeField"],
    )
    r(["nativeField", PTR], ["nativeFill", 2])
    r(["nativeFill", PTR, "nativeEnd"], ["nativeOptions", 2])
    r(["nativeNext", BYTES, ENV, subjects, U], ["nativeInvalid"])
    r(["nativeInvalid"], ["nativeSkip", "?"], after=read)
    r(["nativeSkip", BYTES], ["nativeInvalid"])
    r(["nativeSkip", "close", roots], ["raise", "invalidOptionError"])
    r(["nativeSkip", "close"], ["raise", "invalidOptionError"])


def active_trace(m, copy, drop, register, promote):
    """Report the active thread's real pending continuations, innermost first."""
    r, a = m.rule, m.a
    frames = {
        "got": "traceLocal",
        "protected": "traceProtected",
        "xprotected": "traceXProtected",
        "handling": "traceXProtected",
        "main": "traceScript",
    }
    # Walk through the continuation stack while leaving the position of each
    # value and each saved caller intact. Do not follow a resume boundary.
    marked = {g: "traceMark." + g for g in frames}
    m.hide(list(marked.values()))
    take = m.projection(
        [
            (
                ["H", list(frames)],
                [(1, a.change({k: [marked[k], "bus." + v] for k, v in frames.items()}))],
            )
        ],
        visible=["coFinish"],
    )
    restore = m.projection(
        [
            (
                ["H", list(marked.values())],
                [(1, a.change({v: [k, "bus.true"] for k, v in marked.items()}))],
            )
        ]
    )
    line = list(dict.fromkeys(frames.values()))
    text = [*STRING, *PTR]
    dec = rename(U[1:], U[:-1])
    tb = "debug.traceback"
    r(["call", COUNT[0], tb], ["traceStart", "traceTitle", U[0]])
    r(["call", COUNT[1], VAL, tb], ["traceMessage", 3, U[1]])
    move = reorder(m, *register("target", DATA), promote)
    move(["call", COUNT[2], U, VAL, tb], ["traceMessage", 4, 3])
    from lex import SIGNED

    r(["call", COUNT[2], "nil", VAL, tb], ["traceMessage", 4, U[1]])
    r(["traceMessage", "nil", U], ["traceInit", "traceTitle", 3])
    r(["traceMessage", [*STRING, *SIGNED], U], ["new", "pair", "traceAfter", 2, "traceInit", 3])
    r(["traceMessage", PTR, U], ["call", COUNT[1], 2, "type", "traceKind", 2, 3])
    r(["traceMessage", VAL, U], ["got", 2])
    r(
        ["got", ["kind.string", "kind.number"], "traceKind", PTR, U],
        ["new", "pair", "traceAfter", 4, "traceInit", 5],
    )
    r(["got", "kind.thread", "traceKind", PTR, U], ["unsupported.threadTrace"])
    r(["got", VAL, "traceKind", PTR, U], ["got", 4])
    r(["traceInit", text, U[0]], ["new", "pair", "traceHere", 2, "traceStart", U[0]])
    r(["traceInit", text, U[1:]], ["traceStart", 2, (3, dec)])
    r(["traceStart", text, U], ["traceEntry", "?", 2, 3], after=[take, copy, drop])
    r(["traceEntry", line, text, U[0]], ["new", "pair", 2, 3, "traceStart", U[0]])
    r(["traceEntry", "?", text, U], ["traceRestore", 3])
    r(["traceEntry", line, text, U[1:]], ["traceStart", 3, (4, dec)])
    r(["traceRestore", text], ["traceUnmark", "?", 2], after=[restore, copy, drop])
    r(["traceUnmark", "true", text], ["traceRestore", 3])
    r(["traceUnmark", "?", text], ["got", 3])
