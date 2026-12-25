/* Static Wasm symbol registry behind the release's normal dlopen path.
 * Each entry names a linked function from the official test archive.
 * The two versions of lib2 export the same name in separate namespaces. */
#define _GNU_SOURCE
#include "lua.h"
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>

extern int lib1_export(lua_State *), onefunction(lua_State *),
    anotherfunc(lua_State *), luaopen_lib1_sub(lua_State *),
    luaopen_lib11(lua_State *), luaopen_lib2(lua_State *),
    luaopen_lib21(lua_State *), luaopen_version2(lua_State *);

static char *line(const char *prompt) {
  fputs(prompt, stdout);
  fflush(stdout);
  char *s = NULL;
  size_t size = 0;
  ssize_t n = getline(&s, &size, stdin);
  if (n < 0) {
    free(s);
    return NULL;
  }
  if (n && s[n - 1] == '\n')
    s[n - 1] = 0;
  return s;
}

typedef struct {
  const char *path;
  struct {
    const char *name;
    void *addr;
  } exports[5];
} Module;

#define EXPORT(fn) {#fn, (void *)fn}
static Module modules[] = {
    {"libs/lib1.so",
     {EXPORT(lib1_export), EXPORT(onefunction), EXPORT(anotherfunc),
      EXPORT(luaopen_lib1_sub)}},
    {"libs/lib11.so", {EXPORT(luaopen_lib11)}},
    {"libs/lib2.so", {EXPORT(luaopen_lib2)}},
    {"libs/lib21.so", {EXPORT(luaopen_lib21)}},
    {"libs/lib2-v2.so", {{"luaopen_lib2", (void *)luaopen_version2}}},
    {"stdio-readline", {{"readline", (void *)line}}},
    {NULL}};

static Module *lookup(const char *path) {
  if (!strncmp(path, "./", 2))
    path += 2;
  for (Module *m = modules; m->path; m++)
    if (!strcmp(path, m->path))
      return m;
  return NULL;
}

/* package.searchpath probes readability with fopen. The virtual file
 * contains the registry key. No native shared object is mapped. */
FILE *module_file(const char *path) {
  Module *m = lookup(path);
  return m ? fmemopen((void *)m->path, strlen(m->path), "r") : NULL;
}

void *__wrap_dlopen(const char *path, int flags) {
  Module *m = lookup(path);
  if (m)
    debugprint(m->path);
  return m;
}
int __wrap_dlclose(void *handle) { return 0; }
char *__wrap_dlerror(void) { return "module or symbol absent from font"; }
void *__wrap_dlsym(void *handle, const char *name) {
  Module *m = handle;
  for (size_t i = 0; m->exports[i].name; i++)
    if (!strcmp(m->exports[i].name, name)) {
      debugprint(name);
      return m->exports[i].addr;
    }
  return NULL;
}
