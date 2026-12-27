"""Compile the small integer kernels in layout.py to GSUB macros.

The notation is deliberately restricted. No source language, callbacks or
application records enter this compiler. Only a fixed register window,
conditional rewrites, signed halves and next-word/emit are available.
"""

import ast
from collections import Counter
import inspect
from compositor import compile_layout, REGISTERS


def typeset(a, out):
    import layout

    programs = {"empty": ""}
    blocks = {}

    def macro(body, name=None):
        if not body and not name:
            return "empty"
        # Keep the remaining instruction prefix short: the shaper has
        # to cross it for every register access. Never split a branch.
        if len(body) > 16:
            cut = 14
            while any(k in {"ge", "pos", "nz"} for k in body[cut - 2 : cut]):
                cut += 1
            body = body[:cut] + [macro(body[cut:])]
        if not name and tuple(body) in blocks:
            return blocks[tuple(body)]
        key = name or f"block{len(programs)}"
        if not name:
            blocks[tuple(body)] = key
        programs[key] = " ".join(body)
        return key

    def kernel(fn):
        source = inspect.getsource(fn)
        if fn is layout.trace:
            from textwrap import indent

            steps = indent("\n".join(layout.chord_schedule()), " " * 12)
            source = source.replace("            chords()", steps)
        tree = ast.parse(source).body[0]
        names = {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
        }
        if any(
            isinstance(n, ast.Call) and n.func.id == "divmod" for n in ast.walk(tree)
        ):
            names.update(["unit", "mask"])
        assert len(names) <= REGISTERS, (fn, names)
        # Shorter filtered matches for hot fields. A store leaves its
        # operand in the accumulator, including across an immediate emit.
        uses = Counter(n.id for n in ast.walk(tree) if isinstance(n, ast.Name))
        order = sorted(names, key=lambda n: (-uses[n], n))
        registers = {name: i for i, name in enumerate(order)}

        def reg(node):
            return str(registers[node.id])

        def expr(x, depth=len(names)):
            if isinstance(x, ast.Name):
                return ["ld" + reg(x)]
            if isinstance(x, ast.Constant):
                return ["#" + str(x.value)]
            if isinstance(x, ast.UnaryOp) and isinstance(x.op, ast.USub):
                return expr(x.operand, depth) + ["neg"]
            if isinstance(x, ast.Call):
                if x.func.id == "half":
                    return expr(x.args[0], depth) + ["half"]
                if x.func.id == "read":
                    return ["in"]
            if isinstance(x, ast.BinOp):
                op = {ast.Add: "add", ast.Sub: "sub"}[type(x.op)]
                if isinstance(x.right, ast.Name):
                    return expr(x.left, depth) + [op + reg(x.right)]
                if (
                    op == "add"
                    and isinstance(x.right, ast.Constant)
                    and x.right.value == 1
                ):
                    return expr(x.left, depth) + ["inc"]
                assert depth < REGISTERS
                return [
                    *expr(x.right, depth),
                    f"st{depth}",
                    *expr(x.left, depth + 1),
                    f"{op}{depth}",
                ]
            raise ValueError(ast.dump(x))

        def body(lines):
            code = []
            for stmt in lines:
                if isinstance(stmt, ast.Assign):
                    (target,) = stmt.targets
                    if isinstance(target, ast.Tuple) and stmt.value.func.id == "divmod":
                        q, r = [v.id for v in target.elts]
                        n, d = [ast.unparse(v) for v in stmt.value.args]
                        code.extend(
                            body(
                                ast.parse(f"""
{r} = {n}
unit = {d}
mask = 1
{q} = 0
while unit <= half({r}):
    unit = unit + unit
    mask = mask + mask
while mask:
    if {r} >= unit:
        {r} = {r} - unit
        {q} = {q} + mask
    mask = half(mask)
    unit = half(unit)
""").body
                            )
                        )
                    elif isinstance(target, ast.Tuple):
                        assert stmt.value.func.id == "inputs"
                        for v in target.elts:
                            code.extend(["in", "st" + reg(v)])
                    else:
                        code.extend([*expr(stmt.value), "st" + reg(target)])
                elif isinstance(stmt, ast.Expr):
                    if stmt.value.func.id in ("letter", "advance"):
                        code.append(stmt.value.func.id)
                    elif stmt.value.func.id == "push":
                        for v in reversed(stmt.value.args):
                            code.extend([*expr(v), "push"])
                    else:
                        assert stmt.value.func.id == "emit"
                        for v in stmt.value.args:
                            code.extend([*expr(v), "low", "high"])
                elif isinstance(stmt, (ast.If, ast.While)):
                    test = stmt.test
                    if isinstance(test, ast.Compare):
                        (kind,) = test.ops
                        (right,) = test.comparators
                        delta = ast.BinOp(test.left, ast.Sub(), right)
                        prefix = expr(
                            test.left
                            if isinstance(right, ast.Constant) and right.value == 0
                            else delta
                        )
                        flag, reverse = {
                            ast.GtE: ("ge", False),
                            ast.Lt: ("ge", True),
                            ast.Gt: ("pos", False),
                            ast.LtE: ("pos", True),
                            ast.Eq: ("nz", True),
                            ast.NotEq: ("nz", False),
                        }[type(kind)]
                    else:
                        flag, reverse, prefix = "nz", False, expr(test)
                    yes = body(stmt.body)
                    loop = isinstance(stmt, ast.While)
                    if loop:
                        label = macro([], f"loop{len(programs)}")
                        yes.append(label)
                    pair = [macro(yes), macro(body(stmt.orelse))]
                    branch = [*prefix, flag, *(reversed(pair) if reverse else pair)]
                    if loop:
                        macro(branch, label)
                        code.append(label)
                    else:
                        code.extend(branch)
                else:
                    raise ValueError(ast.dump(stmt))
            return [
                tok for i, tok in enumerate(code)
                if not (i and tok.startswith("ld") and code[i - 1] == "st" + tok[2:])
            ]

        macro(body(tree.body), fn.__name__)

    for fn in layout.PORTS.values():
        kernel(fn)
    compile_layout(a, out, programs, {k: fn.__name__ for k, fn in layout.PORTS.items()})
