"""Conservative pushdown grammar. Check every arm before executing any.

The syntax cursor never reads a value or performs a call. Unsupported
productions leave an unchecked mark instead of a syntax verdict.
"""

from lex import (
    BODY,
    BUILTINS,
    COLORS,
    CONSTANTS,
    ELSE,
    END,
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
    SINGLE,
    STYLES,
    TOKENS,
    UNTIL,
    WHILE,
)


def syntax(m, look, take, remove, ops):
    r = m.rule
    names = [
        *NAMES,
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
    strings = [*LIT, *SINGLE, "emptyString", *COLORS, *STYLES]
    literal = [*CONSTANTS, *strings, *INTEGERS]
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
        "loopCondition",
        "fromExpr",
        "toExpr",
        "stepExpr",
        "iterExpr",
        "subscript",
        "stmtIndex",
        "tableField",
        "tableKey",
        "returns",
        "callStatement",
    ]
    # Rewind by replacing a hidden origin mark only after removing the
    # validation cursor. No second buffer or shaper call.
    m.start[m.start.index("stmt")] = "validate"
    m.start.append("origin")
    m.hide("origin", "syntax.valid", "syntax.unchecked")
    reset = m.projection([(["H", "origin"], [(1, m.a.change({"origin": PC}))])])
    # Declaration markers live on the grammar stack until this block
    # closes. A projection sees just the nearest binding for a given name,
    # even across a nested function body or an unselected conditional.
    mutable = {n: "mutable." + n for n in names}
    fixed = {n: "fixed." + n for n in names}
    bindings = [*mutable.values(), *fixed.values()]
    pending.extend(bindings)
    look(["validate"], ["checkStmt"])
    r(["checkStmt", closing, bindings], ["checkStmt", 2])
    r(["checkStmt", "eof", "main"], ["syntax.valid", "stmt", "main"], after=[remove, reset])
    from labels import JUMPS, LABELS

    r(["checkStmt", [*LABELS, *JUMPS, "jumpOut"]], ["validate"], [take])
    r(["checkStmt", "semi"], ["validate"], [take])
    r(["checkStmt", ["if", *IF]], ["checkExpr", "condition"], [take])
    r(["checkStmt", alt, "inThen"], ["validate", "inElse"], [take])
    r(["checkStmt", end, blocks], ["validate"], [take])
    r(["checkStmt", "blockDo"], ["validate", "inDo"], [take])
    r(["checkStmt", "endDo", "inDo"], ["validate"], [take])
    r(["checkStmt", NEXT, "inLoop"], ["validate"], [take])
    look(["checkStmt", END, "inFunc"], ["tailLiteral"], [take])
    r(["checkStmt", REPEAT], ["validate", "inRepeat"], [take])
    r(["checkStmt", UNTIL, "inRepeat"], ["checkExpr", "untilCond"], [take])
    r(["checkStmt", closing], ["syntax.error.block"])
    r(["checkStmt", literal], ["syntax.error.statement"])
    r(["checkStmt", "ls"], ["syntax.error.statement"])
    r(["checkStmt", WHILE], ["checkExpr", "loopCondition"], [take])
    look(["checkStmt", FOR], ["forName"], [take])
    look(["forName", names], ["forSep", (2, fixed)], [take])
    r(["forName", ["gt", "lt", "shr", "shl", "eq", "eof"]], ["syntax.error.for"])
    look(["forSep", "comma"], ["iterName"], [take])
    look(["iterName", names], ["iterSep"], [take])
    look(["iterSep", "comma"], ["iterName"], [take])
    for state in ("forSep", "iterSep"):
        r([state, "in"], ["checkExpr", "iterExpr"], [take])
        r([state, ["eof", "do", "blockDo", *BODY]], ["syntax.error.for"])
    r(["forSep", "eq"], ["checkExpr", "fromExpr"], [take])
    r(["checkStmt", "break", bindings, "inLoop"], ["validate", 3, 4], [take])
    r(["checkStmt", "break", "inLoop"], ["validate", "inLoop"], [take])
    r(["checkStmt", "break", "main"], ["syntax.error.break"])
    look(["checkStmt", "global"], ["checkLocal"], [take])
    look(["checkStmt", "local"], ["checkLocal"], [take])
    look(["checkLocal", "lt"], ["prefixAttr"], [take])
    look(["prefixAttr", "const"], ["prefixClose"], [take])
    look(["prefixClose", "gt"], ["constName"], [take])
    look(["constName", names], ["fixedInit", (2, fixed)], [take])
    look(["fixedInit", "lt"], ["prefixRepeat"], [take])
    look(["prefixRepeat", "const"], ["prefixEnd"], [take])
    look(["prefixEnd", "gt"], ["fixedInit"], [take])
    look(["fixedInit", "comma"], ["constName"], [take])
    r(["fixedInit", TOKENS], ["optionalInit", 2])
    look(["checkLocal", names], ["optionalInit", (2, mutable)], [take])
    freeze = {mutable[n]: fixed[n] for n in names}
    look(["optionalInit", "lt", list(freeze)], ["localAttr", (3, freeze)], [take])
    look(["optionalInit", "attrClose", list(freeze)], ["optionalInit", (3, freeze)], [take])
    look(["localAttr", "const"], ["constClose"], [take])
    r(["localAttr", TOKENS], ["syntax.error.attribute"])
    look(["constClose", "gt"], ["optionalInit"], [take])
    r(["constClose", TOKENS], ["syntax.error.attribute"])
    r(["checkLocal", ["eq", *closing]], ["syntax.error.local"])
    look(["optionalInit", "comma"], ["checkLocal"], [take])
    r(["optionalInit", "eq"], ["checkExpr", "initializer"], [take])
    r(["optionalInit", TOKENS], ["checkStmt", 2])
    look(["checkStmt", "return"], ["returnList"], [take])
    r(["returnList", closing], ["checkStmt", 2])
    look(["returnList", "semi"], ["returnEnd"], [take])
    r(["returnList", TOKENS], ["operand", 2, "returns"])
    look(["returnEnd", "semi"], ["returnFinal"], [take])
    r(["returnFinal", closing], ["checkStmt", 2])
    r(["returnFinal", TOKENS], ["syntax.error.return"])
    r(["returnEnd", closing], ["checkStmt", 2])
    r(["returnEnd", names], ["syntax.error.return"])
    look(["checkStmt", names], ["checkTarget", 2], [take])
    invalid = m.a.change({"checkName": "syntax.error.const"})
    for n in NAMES + ["self", "n", "_VERSION", "_G", "_ENV"]:
        probe = m.projection([(["H", "checkName", fixed[n]], [(1, invalid)])], visible=[mutable[n]])
        r(["checkTarget", ["eq", "comma"], n], ["checkName", 2], after=[probe])
    r(["checkTarget", TOKENS, names], ["checkName", 2])
    r(["checkName", "eq"], ["checkExpr", "initializer"], [take])
    look(["checkName", "comma"], ["nextTarget"], [take])
    look(["nextTarget", names], ["checkTarget", 2], [take])
    look(["checkName", "dot"], ["memberName"], [take])
    look(["memberName", names], ["checkName"], [take])
    r(["checkName", "ls"], ["checkExpr", "stmtIndex"], [take])
    look(["checkName", "colon"], ["methodName", "callStatement"], [take])
    look(["checkName", "lb"], ["fieldList", "callStatement"], [take])
    r(["tailLiteral", TOKENS, "callStatement"], ["checkStmt", 2])
    look(["checkName", "lp"], ["checkArgs", "callStatement"], [take])
    r(["checkName", strings], ["validate"], [take])
    r(["checkName", [*closing, *names, "semi"]], ["syntax.error.statement"])
    look(["methodName", names], ["methodArgs"], [take])
    look(["methodArgs", "lp"], ["checkArgs"], [take])
    r(["methodArgs", closing], ["syntax.error.arguments"])
    look(["checkExpr"], ["operand"])
    r(["operand", ["not", "length", "sub", "bitXor"]], ["checkExpr"], [take])
    look(["operand", "varargs"], ["tailLiteral"], [take])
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
        look([stage, "varargs"], ["varargParam"], [take])
    look(["varargParam", names], ["varargEnd", (2, mutable)], [take])
    for stage in ("varargParam", "varargEnd"):
        r([stage, "rp"], ["validate"], [take])
        r([stage, "comma"], ["syntax.error.vararg"])
    look(["params", names], ["paramSep", (2, mutable)], [take])
    look(["nextParam", names], ["paramSep", (2, mutable)], [take])
    r(["nextParam", "rp"], ["syntax.error.params"])
    look(["paramSep", "comma"], ["nextParam"], [take])
    for state in ("params", "paramSep"):
        r([state, "rp"], ["validate"], [take])
    for state in ("operand", "tailExpr"):
        look([state, "lb"], ["fieldList"], [take])
    look(["fieldList", "rb"], ["tailLiteral"], [take])
    r(["fieldList", "ls"], ["checkExpr", "tableKey"], [take])
    look(["fieldList", names], ["fieldPrefix"], [take])
    r(["fieldPrefix", "eq"], ["checkExpr", "tableField"], [take])
    r(["fieldPrefix", TOKENS], ["tailExpr", 2, "tableField"])
    r(["fieldList", TOKENS], ["operand", 2, "tableField"])
    look(["tailLiteral", "rs", "tableKey"], ["fieldAssign"], [take])
    r(["fieldAssign", "eq"], ["checkExpr", "tableField"], [take])
    look(["tailLiteral", ["comma", "semi"], "tableField"], ["fieldList"], [take])
    r(["tailLiteral", "eof", "tableField"], ["syntax.error.table"])
    look(["tailLiteral", "rb", "tableField"], ["tailLiteral"], [take])
    r(["operand", "ls"], ["syntax.error.delimiter"])
    r(["operand", "lp"], ["checkExpr", "paren"], [take])
    r(
        [
            "operand",
            [
                *then,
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
    r(["tailExpr", "ls"], ["checkExpr", "subscript"], [take])
    look(["tailLiteral", "rs", "subscript"], ["tailExpr"], [take])
    look(["tailLiteral", "rs", "stmtIndex"], ["checkName"], [take])
    r(["checkArgs", "rp"], ["checkedCall"], [take])
    r(["checkArgs", TOKENS], ["operand", 2, "argument"])
    r(["checkedCall", "callStatement"], ["validate"])
    look(["checkedCall"], ["tailExpr"])
    r(["tailExpr", TOKENS], ["tailLiteral", 2])
    look(
        ["tailLiteral", ["decimalPart", "widePart", "scaleUp", "scaleDown"]],
        ["fractionDigits"],
        [take],
    )
    look(["fractionDigits", INTEGERS], ["tailLiteral"], [take])
    r(["tailLiteral", list(dict.fromkeys([*ops, "floorDiv", "mod"]))], ["checkExpr"], [take])
    r(["tailLiteral", "comma", "argument"], ["checkExpr", "argument"], [take])
    r(["tailLiteral", "rp", "argument"], ["checkedCall"], [take])
    look(["tailLiteral", "rp", "paren"], ["tailExpr"], [take])
    r(["tailLiteral", "comma", "paren"], ["syntax.error.paren"])
    r(["tailLiteral", "eof", ["paren", "argument"]], ["syntax.error.paren"])
    r(["tailLiteral", then, "condition"], ["validate", "inThen"], [take])
    r(["tailLiteral", [*closing, "semi", "eq"], "condition"], ["syntax.error.then"])
    r(["tailLiteral", "comma", "fromExpr"], ["checkExpr", "toExpr"], [take])
    r(["tailLiteral", "comma", "toExpr"], ["checkExpr", "stepExpr"], [take])
    r(["tailLiteral", "comma", "iterExpr"], ["checkExpr", "iterExpr"], [take])
    r(
        ["tailLiteral", BODY, ["stepExpr", "toExpr", "iterExpr"], list(fixed.values())],
        ["validate", 4, "inLoop"],
        [take],
    )
    r(
        ["tailLiteral", BODY, "loopCondition"],
        ["validate", "inLoop"],
        [take],
    )
    for state in ("returns", "initializer"):
        r(["tailLiteral", "comma", state], ["checkExpr", state], [take])
    r(["tailLiteral", TOKENS, "returns"], ["returnEnd", 2])
    r(["tailLiteral", TOKENS, "untilCond"], ["checkStmt", 2])
    r(["tailLiteral", TOKENS, "initializer"], ["checkStmt", 2])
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
    r(["abandon", "main"], ["syntax.unchecked", "stmt", "main"], after=[remove, reset])
