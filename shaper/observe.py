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
    if jobs and name == "lbaselib.c":
        anchors.append(
            (
                "    status = luaL_loadbufferx(L, s, l, chunkname, mode);",
                "    if (status == LUA_OK) origins_load(L);",
            )
        )
    if jobs and name == "lvm.c":
        anchors.append(
            (
                "    Instruction i;  /* instruction being executed */",
                """    scheduler_tick();
    if (!child && slice && !--slice) pause_child(&main_fiber);
    if (!child && !(++root_steps & 65535)) {
      const Proto *p = cl->p;
      int index = cast_int(pc - p->code);
      /* A fixed binary can expose a non-null, zero-length lineinfo span.
         Sampling must never read a line outside the actual debug table. */
      int line = (index >= 0 && index < p->sizelineinfo)
                 ? luaG_getfuncline(p, index) : -1;
      observe_sample(p->source ? getstr(p->source) : NULL, line);
    }""",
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
                "    observe_chunk(0, origins_name(cl->p, cl->p->source ? getstr(cl->p->source) : NULL));"
            ),
        ),
        (
            "ret:  /* return from a Lua function */",
            (
                "        if (cl->p->linedefined == 0)\n"
                "          observe_chunk(1, origins_name(cl->p, cl->p->source ? getstr(cl->p->source) : NULL));"
            ),
        ),
    ],
)

if jobs:
    insert(
        "lstrlib.c",
        "a8de67c6e3dfb773fdc0a599f887f559864a7061c1e633ec48a4e093fbd5dd72",
        [
            ("                        const char *ep) {", "  scheduler_tick();"),
            ("  state.init = 0;", "  const void *origin = origins_function(L);"),
            ("  lua_dump(L, writer, &state, strip);", "  origins_dump(L, origin);"),
        ],
    )
    insert(
        "lauxlib.c",
        "12479bc0ada905452185278dc681d72eb865e1fc247a0143227c210bc3f9dd78",
        [
            (
                "  }\n  lua_remove(L, fnameindex);",
                "  if (status == LUA_OK) origins_file(L, filename);",
            )
        ],
    )
    insert(
        "lgc.c",
        "fdbeb7246deebb353fc0d462a9712a7e34983b37340be4877c621535e3b1baa3",
        [
            (
                "static void freeobj (lua_State *L, GCObject *o) {",
                "  if (o->tt == LUA_VPROTO || o->tt == LUA_VLNGSTR) origins_free(o);",
            )
        ],
    )
    insert(
        "llex.c",
        "f24fe0ca1cd3c1050c8b229c26a4d31b4abd21bf3b352234efb6b0d7059e1c56",
        [("void luaX_next (LexState *ls) {", "  work_tick();")],
    )
    insert(
        "ltablib.c",
        "4bde576ca5012b03161d4bf38b4d8fc2aab1bbed1993eb6e629620f1f5eb0f4c",
        [
            (
                "static void addfield (lua_State *L, luaL_Buffer *b, lua_Integer i) {",
                "  work_tick();",
            ),
            (
                "  for (; i < e; i++) {  /* push arg[i..e - 1] (to avoid overflows) */",
                "    if (!(i & 7)) work_tick();",
            ),
            ("static int sort_comp (lua_State *L, int a, int b) {", "  work_tick();"),
        ],
    )
