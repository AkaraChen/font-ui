"""Small closed terms for local unary functions.

Resolve formals at the definition, keeping a reference to the outer argument
distinct from a reference to the inner one. A call returning a function
carries the selected scalar in its result, never in the caller's name.
"""

from string import digits

import branch
import fraction
from machine import group, key


def functions(m, names):
    first = m.mark("firstFn")
    head = m.mark("fnHead")
    subhead = m.mark("childHead")
    outer = m.array("fnName", len(names))
    inner = m.array("childName", len(names))
    param = m.array("fnParam", len(names))
    formal = m.array("childParam", len(names))
    candidate = m.mark("localFunction")
    m.lookup("LocalFunction", [f"sub kwlocal openFunction by {candidate};"], feature=None)
    m.lookup("LocalDeclaration", ["sub kwlocal' lookup LocalFunction openFunction;"])
    m.lookup(
        "FirstDeclaration",
        [f"sub beginRun {candidate}' by {first};"],
        ["beginRun", candidate, first],
    )
    nested = m.mark("nestedFn")
    m.lookup(
        "Header",
        [
            f"sub {first} {group(names)}' k40 by {group(outer)};",
            f"sub {group(outer)} k40 {group(names)}' k41 by {group(param)};",
            f"sub {group(param)} k41' by {head};",
            f"sub {head} {candidate}' by {nested};",
            f"sub {nested} {group(names)}' k40 by {group(inner)};",
            f"sub {group(inner)} k40 {group(names)}' k41 by {group(formal)};",
            f"sub {group(formal)} k41' by {subhead};",
        ],
    )
    # The child binding is in scope in its own body. If that name hides
    # the outer formal, references can denote the recursive function itself.
    # Do not silently interpret them as a captured scalar.
    m.lookup(
        "ShadowedOuter",
        [f"sub {p} fnHead nestedFn {childname}' by bad;" for p, childname in zip(param, inner)],
    )
    # The two kinds of formal are resolved in innermost-first order.
    atoms = ["kwnil", "kwfalse", "kwtrue", *map(key, digits)]
    arg = m.mark("readOuter")
    same = m.mark("readInner")
    ref = m.mark("readFunction")
    capture = m.mark("capture")
    terms = atoms + [arg]
    unary = m.array("unary", len(terms))
    child = m.array("childCode", len(terms) + 1)
    direct = m.array("returnCode", len(terms))
    curry = m.array("curryCode", len(child))
    m.lookup("ChildBody", [f"sub {subhead} kwreturn' by {m.mark('childReturn')};"])
    m.lookup(
        "InnerReference",
        [f"sub {f} childHead childReturn {n}' by {same};" for n, f in zip(names, formal)],
    )
    m.lookup(
        "CaptureReference",
        [
            f"sub {p} fnHead nestedFn {group(inner)} k40 {group(formal)} childHead childReturn {n}' by {capture};"
            for n, p in zip(names, param)
        ],
    )
    m.lookup(
        "ChildCode",
        [
            f"sub childReturn {v} closeFunction by {g};"
            for v, g in zip(atoms + [same, capture], child)
        ],
    )
    coefficients = fraction.offset(m, names, formal)
    fixed = ["fixedChild"]
    bodies = child + fixed
    conditional = branch.define(m, names, param, [head, *bodies], atoms, inner)
    m.lookup("OuterBody", [f"sub {group([head, *bodies])} kwreturn' by {m.mark('fnReturn')};"])
    m.lookup(
        "ChildReference",
        [f"sub {f} {group(bodies)} fnReturn {n}' by {ref};" for n, f in zip(names, inner)],
        [*inner, *bodies, "fnReturn", *names, ref],
    )
    m.lookup(
        "OuterReference",
        [f"sub {p} fnReturn {n}' by {arg};" for n, p in zip(names, param)]
        + [f"sub {p} fnReturn readFunction {n}' by {arg};" for n, p in zip(names, param)],
        [*param, "fnReturn", *names, ref],
    )
    m.lookup(
        "SimpleReturn", [f"sub fnReturn {v} closeFunction by {g};" for v, g in zip(terms, direct)]
    )
    m.lookup(
        "ChildReturn",
        [
            f"sub {code} fnReturn {ref} closeFunction by {curried};"
            for code, curried in zip(child, curry)
        ]
        + [
            f"sub {code} fnReturn {ref} k40 {v} k41 closeFunction by {g};"
            for code, body in zip(child, atoms + [same, capture])
            for v in terms
            for g in [direct[terms.index(v if body == same else arg if body == capture else body)]]
        ],
    )
    addition = [m.mark("fixedCode")]
    m.lookup(
        "ForwardCall",
        [
            f"sub {c} fnReturn {ref} k40 {arg} k41 closeFunction by {v};"
            for c, v in zip(fixed, addition)
        ],
    )
    target = m.mark("functionUse")
    m.lookup("LinkLocalName", [f"sub {group(names)} by {target};"], feature=None)
    for i, (ident, d) in enumerate(zip(names, outer)):
        m.lookup(f"LocalFn{i}", [f"sub {d} {ident}' lookup LinkLocalName;"], [ident, d, "closeDo"])
    scaled = branch.invoke(m, target, conditional, atoms)
    allcode = direct + curry + addition
    instruction = m.array("unaryCall", len(allcode))
    m.lookup(
        "FunctionSite",
        [f"sub {c} {target}' by {g};" for c, g in zip(allcode, instruction)],
        [*allcode, target],
    )
    invoke = []
    for i, g in enumerate(instruction[: -len(addition)]):
        for j, v in enumerate(atoms):
            if i < len(terms):
                result = v if terms[i] == arg else terms[i]
            else:
                index = i - len(terms)
                result = unary[j] if index == len(child) - 1 else unary[index]
            invoke.append(f"sub {g} k40 {v} k41 by {result};")
    m.lookup("CallOuter", invoke)
    fraction.apply_offset(m, instruction[-1], coefficients, scaled)
    m.lookup(
        "CallInner",
        [
            f"sub {g} k40 {v} k41 by {v if value == arg else value};"
            for g, value in zip(unary, terms)
            for v in atoms
        ],
        feature=None,
    )
    m.lookup("ImmediateCall", [f"sub {group(unary)}' lookup CallInner;"])
    # Preserve the distinct declaration markers for the statement trace.
    return unary, (outer, param, inner, formal, child, direct + curry, conditional, coefficients)


def enter(advance, ready, code):
    outer, param, inner, formal, child, allcode, conditional, coefficients = code
    fraction.enter(advance, coefficients)
    branch.enter(advance, conditional)
    advance(ready, ["firstFn"], "execLocalFn")
    advance(["execLocalFn"], outer, "execFnName")
    advance(["execFnName"], ["k40"], "execFnArgs")
    advance(["execFnArgs"], param, "execFnParam")
    advance(["execFnParam"], ["fnHead"], "execFnBody")
    advance(["execFnBody"], ["nestedFn"], "execChildFn")
    advance(["execChildFn"], inner, "execChildName")
    advance(["execChildName"], ["k40"], "execChildArgs")
    advance(["execChildArgs"], formal, "execChildParam")
    advance(["execChildParam"], ["childHead"], "execChildBody")
    advance(["execChildBody"], child, "execChildCode")
    advance(["execChildBody", "execChildCode", "execFnBody"], allcode, "execFunction")
