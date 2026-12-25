/* Private to the pinned Lua build. Decode the actual callback prototype, not
 * source names, sample executions, or a guessed difference between two values. */
#include "lua.h"
#include "lauxlib.h"
#include "lobject.h"
#include "lopcodes.h"

#if LUA_VERSION_RELEASE_NUM != 50501
#error Recheck LClosure layout and the accepted instruction sequences
#endif

/* Return the 1-based captured variable index and either a step index or literal.
 * In this version lua_topointer (lapi.c) returns gcvalue for Lua functions. */
static int decode(lua_State *L) {
    luaL_checktype(L, 1, LUA_TFUNCTION);
    if (lua_iscfunction(L, 1)) return luaL_error(L, "expected Lua closure");
    const Proto *p = ((const LClosure *)lua_topointer(L, 1))->p;
    const Instruction *c = p->code;
    int n = p->sizecode;
    if (p->numparams || isvararg(p) || (n != 5 && n != 6) ||
        GET_OPCODE(c[0]) != OP_GETUPVAL || GETARG_A(c[0]) != 0 ||
        GET_OPCODE(c[n-2]) != OP_SETUPVAL || GETARG_A(c[n-2]) != 0 ||
        GETARG_B(c[n-2]) != GETARG_B(c[0]) || GET_OPCODE(c[n-1]) != OP_RETURN0)
        goto unsupported;

    lua_pushinteger(L, GETARG_B(c[0]) + 1);
    if (n == 6 && GET_OPCODE(c[1]) == OP_GETUPVAL && GETARG_A(c[1]) == 1 &&
        GET_OPCODE(c[2]) == OP_ADD && GETARG_A(c[2]) == 0 &&
        GETARG_B(c[2]) == 0 && GETARG_C(c[2]) == 1 && GET_OPCODE(c[3]) == OP_MMBIN) {
        lua_pushinteger(L, GETARG_B(c[1]) + 1);
        return 2;
    }
    if (n == 5 && GET_OPCODE(c[1]) == OP_ADDI && GETARG_A(c[1]) == 0 &&
        GETARG_B(c[1]) == 0 && GET_OPCODE(c[2]) == OP_MMBINI) {
        lua_pushnil(L);
        lua_pushinteger(L, GETARG_sC(c[1]));
        return 3;
    }
unsupported:
    return luaL_error(L, "onClick: expected function() x = x + step end");
}

int guarded_render(lua_State *L);

int luaopen_handler(lua_State *L) {
    lua_createtable(L, 0, 2);
    lua_pushcfunction(L, decode);
    lua_setfield(L, -2, "decode");
    lua_pushcfunction(L, guarded_render);
    lua_setfield(L, -2, "render");
    return 1;
}
