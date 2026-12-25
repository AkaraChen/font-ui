/* One compilation per Web Worker. The worker owns the state and the result
 * until it posts the JSON string and terminates. No event enters this VM. */
#include <emscripten.h>
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"

int luaopen_handler(lua_State *L);

static int ok;

EMSCRIPTEN_KEEPALIVE
int succeeded(void) {
    return ok;
}

EMSCRIPTEN_KEEPALIVE
const char *compile(const char *compiler, const char *source) {
    lua_State *L = luaL_newstate();
    if (!L) return "Lua initialization failed";
    luaL_openselectedlibs(L, LUA_GLIBK | LUA_COLIBK | LUA_DBLIBK | LUA_MATHLIBK |
                         LUA_STRLIBK | LUA_TABLIBK | LUA_UTF8LIBK, 0);
    if (luaL_loadstring(L, compiler) == LUA_OK && lua_pcall(L, 0, 1, 0) == LUA_OK) {
        lua_pushstring(L, source);
        luaopen_handler(L);
        ok = (lua_pcall(L, 2, 1, 0) == LUA_OK);
    }
    const char *result = lua_tostring(L, -1);
    return result ? result : "Invalid Lua component";
}
