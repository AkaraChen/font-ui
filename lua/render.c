/* Compile-time sink checks for the pinned 5.5.1 VM. The count hook sees
 * each instruction before execution (ldebug.c:luaG_traceexec). In particular
 * EQI and EQK can observe a symbolic value without calling any metamethod. */
#include "lua.h"
#include "lauxlib.h"
#include "lstate.h"
#include "lopcodes.h"
#include <string.h>

typedef struct {
    const void *symbol, *concat;
    int rejected;
} Guard;

static const char key;
static const char message[] =
    "不支持状态依赖的条件或计算。计数值只能拼接到标签，步长必须固定";

static int marked(const TValue *v, const Guard *g) {
    return ttistable(v) && hvalue(v)->metatable == g->symbol;
}

static void check(lua_State *L, lua_Debug *ar) {
    lua_rawgetp(L, LUA_REGISTRYINDEX, &key);
    Guard *g = lua_touserdata(L, -1);
    lua_pop(L, 1);
    const CallInfo *ci = ar->i_ci;
    const LClosure *fn = clLvalue(s2v(ci->func.p));
    if (fn == g->concat) return;  /* compiler's trusted string builder */
    const Instruction *pc = ci->u.l.savedpc - 1;
    const Instruction i = *pc;
    const int a = GETARG_A(i);
    const StkId base = ci->func.p + 1;
#define REG(n) s2v(base + (n))
#define DYN(n) marked(REG(n), g)
#define UP(n) marked(fn->upvals[n]->v.p, g)
#define B GETARG_B(i)
#define C GETARG_C(i)
    switch (GET_OPCODE(i)) {
        /* Copies preserve the tag, including captures in nested functions. */
        case OP_MOVE: case OP_GETUPVAL: case OP_CLOSURE:
        case OP_LOADI: case OP_LOADF: case OP_LOADK: case OP_LOADKX:
        case OP_LOADFALSE: case OP_LFALSESKIP: case OP_LOADTRUE: case OP_LOADNIL:
        case OP_NEWTABLE: case OP_CLOSE: case OP_JMP: case OP_RETURN0:
        case OP_VARARGPREP: case OP_VARARG: case OP_EXTRAARG:
            return;
        case OP_CONCAT:
            /* Only primitive strings may touch the compiler's symbol.
             * A user metamethod could otherwise inspect it. */
            for (int j = a; j < a + B; ++j) {
                if (!DYN(j)) continue;
                for (int k = a; k < a + B; ++k)
                    if (!ttisstring(REG(k)) && !DYN(k)) goto reject;
                break;
            }
            return;
        case OP_SETFIELD: case OP_SETTABLE:
            if (DYN(a) || (GET_OPCODE(i) == OP_SETTABLE && DYN(B))) goto reject;
            if (!GETARG_k(i) && DYN(C)) {
                /* ltests reduces MAXINDEXRK and can put "label" in a register. */
                const TValue *keyname = GET_OPCODE(i) == OP_SETTABLE ? REG(B) : &fn->p->k[B];
                if (!ttistable(REG(a)) || hvalue(REG(a))->metatable ||
                    !ttisstring(keyname) || tsslen(tsvalue(keyname)) != 5 ||
                    memcmp(getstr(tsvalue(keyname)), "label", 5))
                    goto reject;
            }
            return;
        case OP_EQ: case OP_LT: case OP_LE:
            if (DYN(a) || DYN(B)) goto reject;
            return;
        case OP_EQK: case OP_EQI: case OP_LTI: case OP_LEI: case OP_GTI:
        case OP_GEI: case OP_TEST: case OP_TBC: case OP_ERRNNIL:
        case OP_RETURN1:
            if (DYN(a)) goto reject;
            return;
        case OP_GETTABUP:
            if (UP(B)) goto reject;
            return;
        case OP_SETUPVAL:
            if (UP(B) || DYN(a)) goto reject;
            return;
        case OP_SETTABUP:
            if (UP(a) || (!GETARG_k(i) && DYN(C))) goto reject;
            return;
        case OP_SETI:
            if (DYN(a) ||
                (!GETARG_k(i) && DYN(C))) goto reject;
            return;
        case OP_GETTABLE: case OP_GETVARG:
            if (DYN(B) || DYN(C)) goto reject;
            return;
        case OP_TESTSET: case OP_GETI: case OP_GETFIELD: case OP_SELF:
        case OP_UNM: case OP_BNOT: case OP_NOT: case OP_LEN:
            if (DYN(B)) goto reject;
            return;
        case OP_FORPREP: case OP_TFORPREP: case OP_TFORCALL:
            if (DYN(a) || DYN(a+1) || DYN(a+2)) goto reject;
            return;
        case OP_FORLOOP: case OP_TFORLOOP:
            return;
        case OP_CALL: case OP_TAILCALL: case OP_RETURN: case OP_SETLIST: {
            /* Open lists end in a call or vararg. Its operands have already
             * been checked. Never scan unused registers above the live top. */
            int list = GET_OPCODE(i) == OP_SETLIST;
            int n = list ? GETARG_vB(i) : B;
            int end = n ? a + n + list - (GET_OPCODE(i) == OP_RETURN)
                        : GETARG_A(pc[-1]);
            for (int j = a; j < end; ++j)
                if (DYN(j)) goto reject;
            return;
        }
        default:
            if (GET_OPCODE(i) >= OP_ADDI && GET_OPCODE(i) <= OP_SHRI) {
                if (DYN(B)) goto reject;
            } else if (GET_OPCODE(i) >= OP_ADD && GET_OPCODE(i) <= OP_SHR) {
                if (DYN(B) || DYN(C)) goto reject;
            } else if (GET_OPCODE(i) < OP_MMBIN || GET_OPCODE(i) > OP_MMBINK)
                goto reject;
            return;
    }
#undef B
#undef C
#undef REG
#undef DYN
#undef UP
reject:
    g->rejected = 1;
    luaL_error(L, "%s", message);
}

int guarded_render(lua_State *L) {
    Guard guard = {lua_topointer(L, 2), lua_topointer(L, 3), 0};
    lua_Hook previous = lua_gethook(L);
    int mask = lua_gethookmask(L), count = lua_gethookcount(L);
    lua_pushlightuserdata(L, &guard);
    lua_rawsetp(L, LUA_REGISTRYINDEX, &key);
    lua_pushvalue(L, 1);
    lua_sethook(L, check, LUA_MASKCOUNT, 1);
    int rc = lua_pcall(L, 0, 1, 0);
    lua_sethook(L, previous, mask, count);
    lua_pushnil(L);
    lua_rawsetp(L, LUA_REGISTRYINDEX, &key);
    if (guard.rejected) return luaL_error(L, "%s", message);
    if (rc != LUA_OK) return lua_error(L);
    return 1;
}
