"""Conservative pushdown grammar. Check every arm before executing any.

The syntax cursor never reads a value or performs a call. Unsupported
productions leave an unchecked mark instead of a syntax verdict.
"""

import itertools

from lex import (
    BODY,
    BUILTINS,
    COLORS,
    CONSTANTS,
    ELSE,
    END,
    ENV_ACCESS,
    FI,
    FIELDS,
    FOR,
    FUN,
    IF,
    INTEGERS,
    LIT,
    METHODS,
    NAMES,
    NEXT,
    PC,
    REPEAT,
    ROOT_ACCESS,
    SINGLE,
    SPELL,
    STYLES,
    TOKENS,
    UNTIL,
    WHILE,
)


def syntax(m, look, take, remove, ops, copy, drop):
    r = m.rule
    names = [
        *NAMES,
        *SPELL.values(),
        "global",
        "_VERSION",
        "_G",
        "_ENV",
        "__metatable",
        "__tostring",
        "__index",
        "__newindex",
        "self",
        "n",
        *BUILTINS,
        *FIELDS,
    ]
    strings = ["chunkString", *LIT, *SINGLE, "emptyString", *COLORS, *STYLES]
    literal = ["floatOverflow", "chunkValue", *CONSTANTS, *strings, *INTEGERS]
    then = ["then", "thenElse"]
    alt = ["else", *ELSE]
    end = ["end", *FI]
    closing = [*UNTIL, *alt, *end, *END, *NEXT, "eof", "endDo"]
    blocks = ["inThen", "inElse"]
    pending = [
        *blocks,
        "condition",
        "initializer",
        "paren",
        "argument",
        "inLoop",
        "inRepeat",
        "untilCond",
        "inDo",
        "inFunc",
        "restFunc",
        "loopCondition",
        "fromExpr",
        "toExpr",
        "stepExpr",
        "iterExpr",
        "subscript",
        "stmtIndex",
        "stmtParen",
        "methodTable",
        "tableField",
        "tableKey",
        "returns",
        "callStatement",
    ]
    # Rewind by replacing a hidden origin mark only after removing the
    # validation cursor. No second buffer or shaper call.
    m.start[m.start.index("stmt")] = "validate"
    m.start.append("origin")
    m.hide("origin", "scriptStart", "syntax.valid", "syntax.unchecked")
    reset = m.projection([(["H", "origin"], [(1, m.a.change({"origin": ["scriptStart", PC]}))])])
    # Give a chunk that can observe or replace its environment an ordinary
    # outer upvalue. This includes closures created before a reassignment.
    start = m.projection(
        [
            (
                ["H", "stmt", ["src." + key for key in ENV_ACCESS]],
                [(1, m.a.change({"stmt": "startEnvironment"}))],
            )
        ]
    )
    # require and package.loaded also expose the initial table through
    # computed keys, even if the spelling _G never appears as a token.
    expose = m.projection(
        [
            (
                ["H", "stmt", ["src." + key for key in ROOT_ACCESS]],
                [(1, m.a.change({"stmt": "startGlobals"}))],
            )
        ]
    )
    # Declaration markers live on the grammar stack until this block
    # closes. A projection sees just the nearest binding for a given name,
    # even across a nested function body or an unselected conditional.
    mutable = {n: "mutable." + n for n in names}
    fixed = {n: "fixed." + n for n in names}
    policies = ["noGlobals", "readOnlyGlobals", "anyGlobals"]
    bindings = [*mutable.values(), *fixed.values(), *policies, "globalBinding", "globalEnvironment"]
    # A loaded chunk uses a fresh lexical stack. A label remains
    # visible in nested blocks but never crosses a function boundary.
    from labels import loaded_names

    label_names = loaded_names()
    markers = {name: "scopeLabel." + name for name in label_names}
    seen = {name: "outerLabel." + name for name in label_names}
    bindings.extend(markers.values())
    pending.extend(bindings)
    # A rejected subchunk must remove all of its open productions and
    # lexical markers before returning to the caller. Never cross the
    # main/checkLoaded delimiter. Keep the error class as the result.
    from runtime import KEY_STRINGS

    attrs = {name: KEY_STRINGS[name] for name in names if name in KEY_STRINGS}
    r(["syntax.error.attribute", list(attrs.values()), pending], ["syntax.error.attribute", 2])
    # Preserve the specific attribute diagnostic while the parser
    # discards productions up to the enclosing loaded chunk.
    r(
        ["syntax.error.attribute", "globalCloseError", pending],
        ["syntax.error.attribute", "globalCloseError"],
    )
    for prefix in ("constPrefix", "envPrefix"):
        r(["syntax.error.global", prefix, pending], ["syntax.error.global", prefix])
    pending.extend(INTEGERS[1:255])
    for reason in ("duplicate", "invisible", "jumpScope"):
        err = "syntax.error." + reason
        r([err, [*KEY_STRINGS.values(), SINGLE[42]], pending], [err, 2])
    for reason in (
        "duplicate",
        "returnLimit",
        "registerLimit",
        "multipleClose",
        "globalClose",
        "paren",
        "operand",
        "statement",
        "return",
        "for",
        "vararg",
        "local",
        "attribute",
        "break",
        "params",
        "table",
        "delimiter",
        "arguments",
        "then",
        "block",
        "global",
    ):
        error = "syntax.error." + reason
        r([error, pending], [error])
    # Fuse token consumption and lookahead. Both use the same cursor
    # and this avoids an extra round trip to distant source tokens.
    look(["validate"], ["checkStmt"])
    # break in repeat-until enters here after jumping past the until.
    look(["checkExpr"], ["operand"])
    r(["checkStmt", closing, bindings], ["checkStmt", 2])
    r(
        ["checkStmt", "eof", "main"],
        ["syntax.valid", "stmt", "main"],
        after=[remove, reset, start, expose],
    )
    from labels import JUMPS, LABELS

    look(
        ["checkStmt", [*LABELS, *JUMPS, "jumpOut", "jumpLocal", "jumpClose"]], ["checkStmt"], [take]
    )
    # Probe the visible labels one at a time. Temporarily moving
    # each marker out of this projection keeps lexical ordering intact.
    a = m.a
    expose_label = a.change({markers[n]: [seen[n], "bus." + n] for n in markers})
    next_label = m.projection(
        [
            (
                ["H", "testLabel", list(markers.values())],
                [(2, expose_label), (1, a.change({"testLabel": ["existingLabel", "?"]}))],
            )
        ],
        visible=["inFunc", "restFunc", "checkLoaded"],
    )
    restore = m.projection(
        [
            (
                ["H", "restoreMarkers", list(seen.values())],
                [
                    (2, a.change({seen[n]: markers[n] for n in markers})),
                    (1, a.change({"restoreMarkers": "moreMarkers"})),
                ],
            )
        ]
    )
    look(["checkStmt", "labelFence"], ["declareName"], [take])
    look(["declareName", label_names], ["declarationEnd", 2], [take])
    r(["declareName", TOKENS], ["syntax.error.local"])
    r(["declarationEnd", "labelFence", label_names], ["seekLabel", 3], [take])
    r(["declarationEnd", TOKENS, label_names], ["syntax.error.delimiter"])
    r(["seekLabel", label_names], ["testLabel", 2], after=[next_label, copy, drop])
    # A previous label needs a backward unwind, never a forward search.
    r(["checkJump", label_names], ["seekLabel", 2, "checkForward"], [take])
    r(["checkJump", TOKENS], ["syntax.error.local"])
    r(["testLabel", label_names, "checkForward"], ["moreMarkers", "checkForward", 2])
    for name in markers:
        r(["existingLabel", name, name, "checkForward"], ["load.unsupported"])
        # Save the original spelling before clearing scope markers.
        spelled = [KEY_STRINGS[name]] if name in KEY_STRINGS else []
        r(["existingLabel", name, name], ["moreMarkers", "syntax.error.duplicate", *spelled])
    r(["existingLabel", label_names, label_names], ["seekLabel", 3])
    r(["testLabel", label_names], ["moreMarkers", "checkStmt", (2, markers)])
    r(["moreMarkers"], ["restoreMarkers"], after=[restore])
    look(["restoreMarkers", "checkStmt"], ["checkStmt"])
    r(["restoreMarkers", "syntax.error.duplicate"], ["syntax.error.duplicate"])
    look(["statement", "labelFence"], ["skipLabelName"], [take])
    look(["skipLabelName", label_names], ["skipFence"], [take])
    r(["skipFence", "labelFence"], ["stmt"], [take])
    look(["checkStmt", "semi"], ["checkStmt"], [take])
    look(["checkStmt", ["if", *IF]], ["operand", "condition"], [take])
    look(["checkStmt", alt, "inThen"], ["checkStmt", "inElse"], [take])
    look(["checkStmt", end, blocks], ["checkStmt"], [take])
    look(["checkStmt", "blockDo"], ["checkStmt", "inDo"], [take])
    look(["checkStmt", "endDo", "inDo"], ["checkStmt"], [take])
    look(["checkStmt", NEXT, "inLoop"], ["checkStmt"], [take])
    look(["checkStmt", END, ["inFunc", "restFunc"]], ["tailLiteral"], [take])
    look(["checkStmt", REPEAT], ["checkStmt", "inRepeat"], [take])
    look(["checkStmt", UNTIL, "inRepeat"], ["operand", "untilCond"], [take])
    r(["checkStmt", closing], ["syntax.error.block"])
    r(["checkStmt", literal], ["syntax.error.statement"])
    # At statement boundaries a binary operator, unmatched closer, or
    # unary operator cannot be the start of an assignment or call.
    invalid = [*ops, "not", "length", "comma", "eq", "ls", "rs", "rb", "rp", "dot", "colon"]
    r(["checkStmt", invalid], ["syntax.error.statement"])
    look(["checkStmt", WHILE], ["operand", "loopCondition"], [take])
    look(["checkStmt", FOR], ["forName"], [take])
    look(["forName", names], ["forSep", (2, fixed), "inLoop"], [take])
    r(["forName", ["gt", "lt", "shr", "shl", "eq", "eof"]], ["syntax.error.for"])
    look(["forSep", "comma"], ["iterName"], [take])
    look(["iterName", names], ["iterSep", (2, mutable)], [take])
    look(["iterSep", "comma"], ["iterName"], [take])
    for state in ("forSep", "iterSep"):
        look([state, "in"], ["operand", "iterExpr"], [take])
        r([state, ["eof", "do", "blockDo", *BODY]], ["syntax.error.for"])
    look(["forSep", "eq"], ["operand", "fromExpr"], [take])
    # Do, if and local declarations do not hide an enclosing loop.
    # A nested function, however, cannot break a loop in its caller.
    in_loop = m.projection(
        [
            (
                ["H", "syntax.error.break", ["inLoop", "inRepeat"]],
                [(1, m.a.change({"syntax.error.break": "validate"}))],
            )
        ],
        visible=["inFunc", "restFunc", "main", "checkLoaded"],
    )
    r(["checkStmt", "break"], ["syntax.error.break"], [take], [in_loop])
    look(["checkStmt", "global"], ["globalPolicy"], [take])
    look(["globalPolicy", "mul"], ["checkStmt", "anyGlobals"], [take])
    look(["globalPolicy", "lt"], ["globalPrefixAttr"], [take])
    look(["globalPrefixAttr", SPELL["const"]], ["globalPrefixClose"], [take])
    r(["globalPrefixAttr", SPELL["close"]], ["syntax.error.attribute", "globalCloseError"])
    r(["globalPrefixAttr", TOKENS], ["syntax.error.attribute"])
    look(["globalPrefixClose", "gt"], ["globalFixed"], [take])
    look(["globalFixed", "mul"], ["checkStmt", "readOnlyGlobals"], [take])
    look(["globalPolicy", SPELL["none"]], ["checkStmt", "noGlobals"], [take])
    # Each explicitly global name still participates in lexical shadowing.
    # Record the storage class next to its binding. The special _ENV marker
    # affects accesses to global names, not reads of ordinary locals.
    for mode, next_name, table in [
        ("globalPolicy", "globalMutable", mutable),
        ("globalFixed", "globalFixed", fixed),
    ]:
        annotation = next_name + "Annotation"
        after = next_name + "After"
        attr = next_name + "Attr"
        close = next_name + "Close"
        declare = {
            k: (["globalEnvironment"] if k == "_ENV" else []) + [v, "globalBinding"]
            for k, v in table.items()
        }
        force = {
            k: (["globalEnvironment"] if k == "_ENV" else []) + [v, "globalBinding"]
            for k, v in fixed.items()
        }
        for state in dict.fromkeys((mode, next_name)):
            look([state, names], [annotation, 2], [take])
        look([annotation, "lt", names], [attr, 3], [take])
        look([attr, SPELL["const"], names], [close, (3, force)], [take])
        r([attr, SPELL["close"], names], ["syntax.error.attribute", "globalCloseError"])
        r([attr, TOKENS, names], ["syntax.error.attribute"])
        look([close, "gt"], [after], [take])
        r([close, TOKENS], ["syntax.error.attribute"])
        r([annotation, TOKENS, names], [after, 2, (3, declare)])
        look([after, "comma"], [next_name], [take])
        look([after, "eq"], ["operand", "initializer"], [take])
        r([after, TOKENS], ["checkStmt", 2])
    r(["globalPolicy", TOKENS], ["checkTarget", 2, "global"])
    look(["checkStmt", "local"], ["checkLocal"], [take])
    # Global attributes accept const, but never close.
    look(["checkLocal", "lt"], ["prefixAttr"], [take])
    look(["prefixAttr", SPELL["close"]], ["prefixClosing"], [take])
    look(["prefixClosing", "gt"], ["singleClosing"], [take])
    look(["singleClosing", names], ["prefixSingle", (2, fixed)], [take])
    r(["prefixSingle", "comma"], ["syntax.error.multipleClose"])
    r(["prefixSingle", TOKENS], ["optionalInit", 2])
    look(["prefixAttr", SPELL["const"]], ["prefixClose"], [take])
    look(["prefixClose", "gt"], ["constName"], [take])
    look(["constName", names], ["fixedInit", (2, fixed)], [take])
    look(["fixedInit", "lt"], ["prefixRepeat"], [take])
    look(["prefixRepeat", SPELL["const"]], ["prefixEnd"], [take])
    look(["prefixEnd", "gt"], ["fixedInit"], [take])
    look(["fixedInit", "comma"], ["constName"], [take])
    r(["fixedInit", TOKENS], ["optionalInit", 2])
    look(["checkLocal", names], ["optionalInit", (2, mutable)], [take])
    freeze = {mutable[n]: fixed[n] for n in names}
    look(["optionalInit", "lt", list(freeze)], ["localAttr", (3, freeze)], [take])
    # The entire declaration shares one closing slot, including later
    # mutable or const names in the same list.
    look(["localAttr", SPELL["close"]], ["closingGT"], [take])
    look(["closingGT", "gt"], ["hasClosing"], [take])
    look(["hasClosing", "comma"], ["nextClosing"], [take])
    r(["hasClosing", TOKENS], ["optionalInit", 2])
    look(["nextClosing", names], ["nextClosingAttr", (2, mutable)], [take])
    look(["nextClosingAttr", "lt", list(freeze)], ["afterClosing", (3, freeze)], [take])
    r(["nextClosingAttr", TOKENS], ["hasClosing", 2])
    r(["afterClosing", SPELL["close"]], ["syntax.error.multipleClose"])
    look(["afterClosing", SPELL["const"]], ["closingGT"], [take])
    r(["afterClosing", TOKENS], ["syntax.error.attribute"])
    look(["localAttr", SPELL["const"]], ["constClose"], [take])
    r(["localAttr", list(attrs)], ["syntax.error.attribute", (2, attrs)])
    r(["localAttr", TOKENS], ["syntax.error.attribute"])
    look(["constClose", "gt"], ["optionalInit"], [take])
    r(["constClose", TOKENS], ["syntax.error.attribute"])
    r(["checkLocal", ["eq", *closing]], ["syntax.error.local"])
    look(["optionalInit", "comma"], ["checkLocal"], [take])
    look(["optionalInit", "eq"], ["operand", "initializer"], [take])
    r(["optionalInit", TOKENS], ["checkStmt", 2])
    look(["checkStmt", "return"], ["returnList"], [take])
    r(["returnList", closing], ["checkStmt", 2])
    look(["returnList", "semi"], ["returnEnd"], [take])
    r(["returnList", TOKENS], ["operand", 2, "returns", INTEGERS[1]])
    look(["returnEnd", "semi"], ["returnFinal"], [take])
    r(["returnFinal", closing], ["checkStmt", 2])
    r(["returnFinal", TOKENS], ["syntax.error.return"])
    r(["returnEnd", closing], ["checkStmt", 2])
    r(["returnEnd", names], ["syntax.error.return"])
    look(["checkStmt", "lp"], ["operand", "stmtParen"], [take])
    look(["tailLiteral", "rp", "stmtParen"], ["checkName"], [take])
    r(["tailLiteral", "eof", "stmtParen"], ["syntax.error.paren"])
    look(["checkStmt", names], ["checkTarget", 2], [take])

    capture_name = m.a.change(
        {
            mark: [mark, "bus." + KEY_STRINGS[key]]
            for key, mark in fixed.items()
            if key in KEY_STRINGS
        }
    )
    r(["syntax.error.const", list(KEY_STRINGS.values()), pending], ["syntax.error.const", 2])
    invalid = m.a.change({"checkName": "syntax.error.const"})
    denied = m.a.change({"checkName": "syntax.error.global"})
    readonly = m.a.change({"checkName": ["syntax.error.global", "constPrefix"]})
    # Policies are defaults. They must not hide a local declared before
    # global none, and global * can reopen a nested scope.
    denyRead = m.a.change({"tailExpr": "syntax.error.global"})
    policy = m.projection(
        [
            (["H", "checkName", "noGlobals"], [(1, denied)]),
            (["H", "checkName", "readOnlyGlobals"], [(1, readonly)]),
            (["H", "tailExpr", "noGlobals"], [(1, denyRead)]),
        ],
        visible=policies,
    )
    env_error = a.change(
        {k: ["syntax.error.global", "envPrefix"] for k in ("checkName", "tailExpr")}
    )
    check_env = m.projection(
        [(["H", ["checkName", "tailExpr"], "globalEnvironment"], [(1, env_error)])],
        visible=[mutable["_ENV"], fixed["_ENV"], "checkLoaded", "main"],
    )
    # The per-name lookup sees exactly the nearest binding. Its adjacent
    # marker distinguishes environment-backed entries from local cells.
    mark = a.change({v: [v, "envNeeded"] for v in [*mutable.values(), *fixed.values()]})
    storage = a.context(
        [([[*mutable.values(), *fixed.values()]], [(0, mark)], [], ["globalBinding"])]
    )
    require_env = m.projection(
        [(["H", "envNeeded"], [(1, a.change({"envNeeded": []})), (0, check_env)])]
    )
    for n in (
        NAMES + list(SPELL.values()) + ["global", "self", "n", "_VERSION", "_G", "_ENV", *BUILTINS]
    ):
        probe = m.a.context(
            [
                (["H", "checkName", list(fixed.values())], [(2, capture_name), (1, invalid)]),
                (
                    ["H", ["checkName", "tailExpr"], [*mutable.values(), *fixed.values()]],
                    [(2, storage), (0, require_env)],
                ),
                (
                    ["H", ["checkName", "tailExpr"]],
                    [(0, check_env)] if n == "_ENV" else [(0, policy), (0, check_env)],
                ),
            ],
            visible=["H", "checkName", "tailExpr", mutable[n], fixed[n]],
        )
        r(["checkTarget", ["eq", "comma"], n], ["checkName", 2], after=[probe])
        look(["operand", n], ["tailExpr"], [take], after=[probe])
    r(["checkTarget", TOKENS, names], ["checkName", 2])
    look(["checkName", "eq"], ["operand", "initializer"], [take])
    look(["checkName", "comma"], ["nextTarget"], [take])
    look(["nextTarget", names], ["checkTarget", 2], [take])
    look(["checkName", "dot"], ["memberName"], [take])
    look(["memberName", names], ["checkName"], [take])
    look(["checkName", "ls"], ["operand", "stmtIndex"], [take])
    look(["checkName", "colon"], ["methodName", "callStatement"], [take])
    look(["checkName", "lb"], ["fieldList", "callStatement"], [take])
    r(["tailLiteral", TOKENS, "callStatement"], ["callSuffix", 2])
    look(["checkName", "lp"], ["checkArgs", "callStatement"], [take])
    look(["checkName", strings], ["callSuffix"], [take])
    r(["checkName", [*closing, *names, "semi"]], ["syntax.error.statement"])
    look(["methodName", names], ["methodArgs"], [take])
    look(["methodArgs", "lp"], ["checkArgs"], [take])
    look(["methodArgs", strings], ["checkedCall"], [take])
    look(["methodArgs", "lb"], ["fieldList", "methodTable"], [take])
    r(["tailLiteral", TOKENS, "methodTable", "callStatement"], ["callSuffix", 2])
    r(["tailLiteral", TOKENS, "methodTable"], ["tailExpr", 2])
    r(["methodArgs", closing], ["syntax.error.arguments"])
    look(["operand", ["not", "length", "sub", "bitXor"]], ["operand"], [take])
    # A chunk is variadic. Inside a nested function only its own
    # parameter list controls whether an ellipsis can appear as a value.
    variadic = m.projection([(["H", "inFunc"], [(1, m.a.change({"inFunc": "restFunc"}))])])
    scope = m.projection(
        [(["H", "tailLiteral", "inFunc"], [(1, m.a.change({"tailLiteral": "rejectVarargs"}))])],
        visible=["restFunc", "main", "checkLoaded"],
    )
    look(["operand", "varargs"], ["tailLiteral"], [take], [scope])
    r(["rejectVarargs", TOKENS], ["syntax.error.vararg"])
    look(["operand", "hexLong"], ["checkHexLong1"], [take])
    for i in range(1, 6):
        look(
            ["checkHexLong" + str(i), INTEGERS[:64]],
            ["checkHexLong" + str(i + 1) if i < 5 else "checkHex1"],
            [take],
        )
    look(["operand", "hexNumber"], ["checkHex1"], [take])
    for i in range(1, 7):
        look(
            ["checkHex" + str(i), INTEGERS[:64]],
            ["checkHex" + str(i + 1) if i < 6 else "tailLiteral"],
            [take],
        )
    look(["operand", literal], ["tailLiteral"], [take])
    look(["operand", names], ["tailExpr"], [take])
    look(["operand", FUN], ["paramsOpen"], [take])
    look(["paramsOpen", "lp"], ["params", "inFunc"], [take])
    r(["params", "comma"], ["syntax.error.params"])
    for stage in ("params", "nextParam"):
        look([stage, "varargs"], ["varargParam"], [take], [variadic])
    look(["varargParam", names], ["varargEnd", (2, fixed)], [take])
    for stage in ("varargParam", "varargEnd"):
        look([stage, "rp"], ["checkStmt"], [take])
        r([stage, "comma"], ["syntax.error.vararg"])
    look(["params", names], ["paramSep", (2, mutable)], [take])
    look(["nextParam", names], ["paramSep", (2, mutable)], [take])
    r(["nextParam", "rp"], ["syntax.error.params"])
    look(["paramSep", "comma"], ["nextParam"], [take])
    for state in ("params", "paramSep"):
        look([state, "rp"], ["checkStmt"], [take])
    look(["operand", "lb"], ["fieldList"], [take])
    # A constructor supplied as the sole argument keeps the surrounding
    # call open to further suffixes, just like a method's bare argument.
    look(["tailExpr", "lb"], ["fieldList", "methodTable"], [take])
    look(["fieldList", "rb"], ["tailLiteral"], [take])
    look(["fieldList", "ls"], ["operand", "tableKey"], [take])
    look(["fieldList", names], ["fieldPrefix"], [take])
    look(["fieldPrefix", "eq"], ["operand", "tableField"], [take])
    r(["fieldPrefix", TOKENS], ["tailExpr", 2, "tableField"])
    r(["fieldList", TOKENS], ["operand", 2, "tableField"])
    look(["tailLiteral", "rs", "tableKey"], ["fieldAssign"], [take])
    look(["fieldAssign", "eq"], ["operand", "tableField"], [take])
    look(["tailLiteral", ["comma", "semi"], "tableField"], ["fieldList"], [take])
    r(["tailLiteral", "eof", "tableField"], ["syntax.error.table"])
    look(["tailLiteral", "rb", "tableField"], ["tailLiteral"], [take])
    r(["operand", "ls"], ["syntax.error.delimiter"])
    look(["operand", "lp"], ["operand", "paren"], [take])
    r(
        [
            "operand",
            [
                *then,
                *LABELS,
                *closing,
                "rp",
                "rb",
                "rs",
                "comma",
                "semi",
                "eq",
                "equal",
                "unequal",
                "lt",
                "gt",
                "shr",
                "shl",
                "bitAnd",
                "bitOr",
                "add",
                "mul",
            ],
        ],
        ["syntax.error.operand"],
    )
    look(["tailExpr", "lp"], ["checkArgs"], [take])
    look(["tailExpr", strings], ["tailExpr"], [take])
    look(["tailExpr", list(METHODS)], ["methodArgs"], [take])
    look(["tailExpr", "colon"], ["methodName"], [take])
    look(["tailExpr", "dot"], ["memberExpr"], [take])
    look(["memberExpr", names], ["tailExpr"], [take])
    look(["tailExpr", "ls"], ["operand", "subscript"], [take])
    look(["tailLiteral", "rs", "subscript"], ["tailExpr"], [take])
    look(["tailLiteral", "rs", "stmtIndex"], ["checkName"], [take])
    look(["checkArgs", "rp"], ["checkedCall"], [take])
    r(["checkArgs", TOKENS], ["operand", 2, "argument", INTEGERS[1]])
    # Another argument list following a call belongs to the same
    # statement. Only a terminator starts a new parenthesized expression.
    r(["checkedCall", TOKENS, "callStatement"], ["callSuffix", 2])
    r(["callSuffix", ["lp", "lb", "ls", "dot", "colon", *strings]], ["checkName", 2])
    r(["callSuffix", TOKENS], ["checkStmt", 2])
    r(["checkedCall", TOKENS], ["tailExpr", 2])
    r(["tailExpr", TOKENS], ["tailLiteral", 2])
    look(
        [
            "tailLiteral",
            [
                "decimalPart",
                "widePart",
                "scaleUp",
                "scaleDown",
                "binaryPlaces",
                "roundPlaces",
                "binaryUp",
                "binaryDown",
                "hexPrecision",
            ],
        ],
        ["fractionDigits"],
        [take],
    )
    look(["fractionDigits", INTEGERS], ["tailLiteral"], [take])
    look(["tailLiteral", list(dict.fromkeys([*ops, "floorDiv", "mod"]))], ["operand"], [take])
    # Commas in a nested expression belong to its own grammar frame.
    # Register 255 is reserved. The callee and its fixed arguments must
    # fit above all live local slots in this function. At most 200 locals
    # are legal, so a call with up to 54 arguments cannot overflow here.
    count_arg = dict(itertools.pairwise(INTEGERS[1:256]))
    look(
        ["tailLiteral", "comma", "argument", INTEGERS[1:254]],
        ["operand", "argument", (4, count_arg)],
        [take],
    )
    r(["tailLiteral", "comma", "argument", INTEGERS[254]], ["syntax.error.registerLimit"])
    look(["tailLiteral", "rp", "argument", INTEGERS[1:55]], ["checkedCall"], [take])
    cursor = "slotWalk"
    m.hide(cursor)
    slots = list(mutable.values())
    stop = a.change({cursor: []})

    def pass_slot(names, cost):
        return a.change({k: [k, cursor, "bus." + INTEGERS[cost]] for k in names})

    skip_global = pass_slot(["globalBinding"], 0)

    walk_slots = a.context(
        [
            ([cursor, slots, "globalBinding"], [(2, skip_global), (0, stop)]),
            ([cursor, "globalBinding"], [(1, skip_global), (0, stop)]),
            ([cursor, slots], [(1, pass_slot(slots, 1)), (0, stop)]),
            ([cursor], [(0, stop)]),
        ],
        visible=[cursor, *slots, "inFunc", "restFunc", "checkLoaded", "main", "globalBinding"],
    )
    advance_slot = m.projection([(["H", cursor], [(1, walk_slots)])])
    clear_slot = m.projection([(["H", cursor], [(1, stop)])])
    r(
        ["tailLiteral", "rp", "argument", INTEGERS[55:255]],
        ["registerUse", (4, count_arg), cursor],
        [take],
    )
    r(["registerUse", INTEGERS[56:256]], ["nextSlot", "?", 2], after=[advance_slot, copy, drop])
    r(["nextSlot", INTEGERS[0], INTEGERS[56:256]], ["registerUse", 3])
    r(["nextSlot", INTEGERS[1], INTEGERS[56:255]], ["registerUse", (3, count_arg)])
    r(["nextSlot", INTEGERS[1], INTEGERS[255]], ["syntax.error.registerLimit"], after=[clear_slot])
    look(["nextSlot", "?", INTEGERS[56:256]], ["checkedCall"])
    look(["tailLiteral", "rp", "paren"], ["tailExpr"], [take])
    r(["tailLiteral", "comma", "paren"], ["syntax.error.paren"])
    r(["tailLiteral", "eof", ["paren", "argument"]], ["syntax.error.paren"])
    look(["tailLiteral", then, "condition"], ["checkStmt", "inThen"], [take])
    r(["tailLiteral", [*closing, "semi", "eq"], "condition"], ["syntax.error.then"])
    look(["tailLiteral", "comma", "fromExpr"], ["operand", "toExpr"], [take])
    look(["tailLiteral", "comma", "toExpr"], ["operand", "stepExpr"], [take])
    look(["tailLiteral", "comma", "iterExpr"], ["operand", "iterExpr"], [take])
    look(
        ["tailLiteral", BODY, ["stepExpr", "toExpr", "iterExpr"]],
        ["checkStmt"],
        [take],
    )
    look(
        ["tailLiteral", BODY, "loopCondition"],
        ["checkStmt", "inLoop"],
        [take],
    )
    # Only commas belonging to this return production count. Calls,
    # constructors and nested functions retain their own grammar frames.
    look(["tailLiteral", "comma", "initializer"], ["operand", "initializer"], [take])
    step = dict(itertools.pairwise(INTEGERS[1:255]))
    look(
        ["tailLiteral", "comma", "returns", INTEGERS[1:254]],
        ["operand", "returns", (4, step)],
        [take],
    )
    r(["tailLiteral", "comma", "returns", INTEGERS[254]], ["syntax.error.returnLimit"])
    # A parenthesis following a prefix expression was already handled as
    # a call suffix by tailExpr. After a literal (including a constructor)
    # it opens the next statement. Preserve this distinction in the code
    # stream, so evaluating the literal cannot turn it into a callee.
    boundary = m.projection(
        [(["H", "peek.lp"], [(1, m.a.change({"peek.lp": "peek.statementParen"}))])]
    )
    r(
        ["tailLiteral", "lp", ["initializer", "untilCond"]],
        ["checkStmt", "lp"],
        after=[boundary],
    )
    r(["tailLiteral", TOKENS, "returns", INTEGERS[1:255]], ["returnEnd", 2])
    r(["tailLiteral", TOKENS, "untilCond"], ["checkStmt", 2])
    r(["tailLiteral", TOKENS, "skipUntil"], ["finishBreak"])
    r(["tailLiteral", TOKENS, "initializer"], ["checkStmt", 2])
    # At this point calls, indexing, field access, and assignment have
    # had first refusal. A number cannot name a field or a variable,
    # and an assignment cannot appear inside an ordinary expression.
    numeric = ["chunkValue", *INTEGERS]
    r(
        ["checkName", [*numeric, *ops, "length", "not", "rb", "rs", "rp"]],
        ["syntax.error.statement"],
    )
    for state in ("methodName", "memberName", "memberExpr", "nextTarget"):
        r([state, [*numeric, "eq", "comma", "rp", "rb", "rs"]], ["syntax.error.statement"])
    r(
        ["tailLiteral", "eq", ["paren", "argument", "stmtParen", "stmtIndex", "subscript"]],
        ["syntax.error.statement"],
    )
    for state in [
        "checkStmt",
        "checkLocal",
        "constName",
        "prefixAttr",
        "prefixClose",
        "prefixRepeat",
        "prefixEnd",
        "varargParam",
        "varargEnd",
        "nextTarget",
        "checkName",
        "operand",
        "tailLiteral",
        "forName",
        "forSep",
        "iterName",
        "iterSep",
        "methodName",
        "methodArgs",
        "paramsOpen",
        "params",
        "nextParam",
        "paramSep",
        "returnEnd",
        "fieldAssign",
        "memberExpr",
        "memberName",
    ]:
        r([state, TOKENS], ["abandon"])
    r(["abandon", pending], ["abandon"])
    r(["abandon", "checkLoaded"], ["load.unsupported"])
    r(
        ["abandon", "main"],
        ["syntax.unchecked", "stmt", "main"],
        after=[remove, reset, start, expose],
    )
