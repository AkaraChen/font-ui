"""Insert C-only coverage probes and optional scheduler ticks in pinned Lua units.

No Lua API calls, changes to Lua stacks, changes to hook masks, wrappers
around assert or extra Lua frames. Never rewrite tests or extracted sources.
"""

import hashlib
import sys
from pathlib import Path

src, out = map(Path, sys.argv[1:3])
jobs = "--jobs" in sys.argv


def insert(name, digest, anchors):
    data = (src / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{name} is not the Lua 5.5.1 release")
    text = data.decode()
    if jobs and name == "lvm.c":
        anchors.append(
            (
                "    Instruction i;  /* instruction being executed */",
                """    scheduler_tick();
    if (!child && slice && !--slice) pause_child(&main_fiber);
    if (!child && !(++root_steps & 65535))
      observe_sample(cl->p->source ? getstr(cl->p->source) : NULL,
                     luaG_getfuncline(cl->p, cast_int(pc - cl->p->code)));""",
            )
        )
    for before, after in anchors:
        if text.count(before) != 1:
            raise ValueError(before)
        text = text.replace(before, before + "\n" + after)
    (out / name).write_text(text)


insert(
    "lbaselib.c",
    "c86efd0ab819c08a4d253d2071ba6ef58bd63d0d1a8b8b383c3bc6b661167028",
    [
        ("static int luaB_assert (lua_State *L) {", "  observe_assert(0);"),
        (
            "if (l_likely(lua_toboolean(L, 1)))  /* condition is true? */",
            "    { observe_assert(1);",
        ),
        ("return lua_gettop(L);  /* return all arguments */", "    }"),
    ],
)

# A direct return is credited only after the VM has produced its results
# and closed variables. A Lua tail dispatch is not a normal return here.
insert(
    "lvm.c",
    "632ca1fc6400301e3b11195d4830e948e6b4a50b6262187307eb8afe1f769c22",
    [
        (
            "  k = cl->p->k;\n  pc = ci->u.l.savedpc;",
            (
                "  if (cl->p->linedefined == 0 && pc == cl->p->code)\n"
                "    observe_chunk(0, cl->p->source ? getstr(cl->p->source) : NULL);"
            ),
        ),
        (
            "ret:  /* return from a Lua function */",
            (
                "        if (cl->p->linedefined == 0)\n"
                "          observe_chunk(1, cl->p->source ? getstr(cl->p->source) : NULL);"
            ),
        ),
    ],
)

if jobs:
    insert(
        "lstrlib.c",
        "a8de67c6e3dfb773fdc0a599f887f559864a7061c1e633ec48a4e093fbd5dd72",
        [("                        const char *ep) {", "  scheduler_tick();")],
    )
