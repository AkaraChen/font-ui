"""Small, conservative statement grammar run before evaluation.

The validation cursor never reads a value or performs a call. It visits
both arms, even after a constant condition. Outside this grammar, restart
the evaluator with an explicit unchecked mark, never a syntax verdict.
"""

from lex import (
    BUILTINS,
    COLORS,
    CONSTANTS,
    ELSE,
    FI,
    IF,
    INTEGERS,
    KEY,
    LIT,
    NAMES,
    PC,
    STYLES,
    TOKENS,
)


def syntax(m, look, take, remove, ops):
    r = m.rule
    names = [*NAMES, "_VERSION", *BUILTINS]
    literal = [*CONSTANTS, *LIT, *KEY, *INTEGERS, *COLORS, *STYLES]
    then = ["then", "thenElse"]
    alt = ["else", *ELSE]
    end = ["end", *FI]
    blocks = ["inThen", "inElse"]
    pending = [*blocks, "condition", "initializer", "paren", "argument", "callStatement"]
    # Rewind by replacing a hidden origin mark only after removing the
    # validation cursor. No second buffer or shaper call.
    m.start[1] = "validate"
    m.start.append("origin")
    m.hide("origin", "syntax.valid", "syntax.unchecked")
    reset = m.projection([(["H", "origin"], [(1, m.a.change({"origin": PC}))])])
    look(["validate"], ["checkStmt"])
    r(["checkStmt", "eof", "main"], ["syntax.valid", "stmt", "main"], after=[remove, reset])
    r(["checkStmt", "semi"], ["validate"], [take])
    r(["checkStmt", ["if", *IF]], ["checkExpr", "condition"], [take])
    r(["checkStmt", alt, "inThen"], ["validate", "inElse"], [take])
    r(["checkStmt", end, blocks], ["validate"], [take])
    r(["checkStmt", [*alt, *end, "eof"]], ["syntax.error.block"])
    look(["checkStmt", "local"], ["checkLocal"], [take])
    look(["checkLocal", names], ["optionalInit"], [take])
    r(["optionalInit", "eq"], ["checkExpr", "initializer"], [take])
    r(["optionalInit", TOKENS], ["checkStmt", 2])
    look(["checkStmt", names], ["checkName"], [take])
    r(["checkName", "eq"], ["checkExpr", "initializer"], [take])
    look(["checkName", "lp"], ["checkArgs", "callStatement"], [take])
    look(["checkExpr"], ["operand"])
    r(["operand", ["not", "length", "sub"]], ["checkExpr"], [take])
    look(["operand", literal], ["tailLiteral"], [take])
    look(["operand", names], ["tailExpr"], [take])
    look(["operand", "lb"], ["emptyTable"], [take])
    look(["emptyTable", "rb"], ["tailLiteral"], [take])
    r(["operand", "lp"], ["checkExpr", "paren"], [take])
    r(
        ["operand", [*then, *alt, *end, "eof", "rp", "semi", "eq", "equal", "unequal"]],
        ["syntax.error.operand"],
    )
    look(["tailExpr", "lp"], ["checkArgs"], [take])
    r(["checkArgs", "rp"], ["checkedCall"], [take])
    r(["checkArgs", TOKENS], ["operand", 2, "argument"])
    r(["checkedCall", "callStatement"], ["validate"])
    look(["checkedCall"], ["tailExpr"])
    r(["tailExpr", TOKENS], ["tailLiteral", 2])
    # Validate the shape of // and % even in a skipped arm. The
    # evaluator has no rules for executing those two operators.
    r(["tailLiteral", [*ops, "floorDiv", "mod"]], ["checkExpr"], [take])
    r(["tailLiteral", "comma", "argument"], ["checkExpr", "argument"], [take])
    r(["tailLiteral", "rp", "argument"], ["checkedCall"], [take])
    look(["tailLiteral", "rp", "paren"], ["tailExpr"], [take])
    r(["tailLiteral", then, "condition"], ["validate", "inThen"], [take])
    r(["tailLiteral", [*end, *alt, "semi", "eq", "eof"], "condition"], ["syntax.error.then"])
    r(["tailLiteral", TOKENS, "initializer"], ["checkStmt", 2])
    for state in ["checkStmt", "checkLocal", "checkName", "operand", "tailLiteral", "emptyTable"]:
        r([state, TOKENS], ["abandon"])
    r(["abandon", pending], ["abandon"])
    r(["abandon", "main"], ["syntax.unchecked", "stmt", "main"], after=[remove, reset])
