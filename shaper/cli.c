/* Use the release's CLI, including option parsing, startup files, the REPL
 * and its own luaL_newstate. All stdin streams here are pipes or files. */
#define main cli_entry
#define lua_stdin_is_tty() 0
#include "lua.c"
#undef main

int lua_cli(int argc, char **argv) {
  progname = LUA_PROGNAME;
  globalL = NULL;
  l_readline = NULL;
  l_addhist = NULL;
  return cli_entry(argc, argv);
}
