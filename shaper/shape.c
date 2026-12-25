/* This file and Lua itself run inside the Wasm table. The program and its
 * terminal --ABC comment reach it as codepoints of the original buffer. */
#define _GNU_SOURCE
#include "lauxlib.h"
#include "lua.h"
#include "lualib.h"
#include <errno.h>
#include <hb-wasm-api.h>
#include <stdio.h>
#include <string.h>

extern void debugprint(const char *);
extern void debugprint1(const char *, int32_t);
static char source[131072], printed[8192], label[3][16];
static size_t length, used;
static int rows, assertions, passed, chunks;
static lua_CFunction original_assert;
static blob_t files;

void output(const char *s, size_t n) {
  if (n > sizeof(printed) - 1 - used)
    n = sizeof(printed) - 1 - used;
  memcpy(printed + used, s, n);
  used += n;
  printed[used] = 0;
}

/* This virtual filesystem contains only stdin and the supplied archive.
 * The Lua library handles BOM, #, binary detection, reading and diagnostics. */
FILE *__wrap_fopen(const char *name, const char *mode) {
  if (strcmp(mode, "r") && strcmp(mode, "rb")) {
    errno = EROFS;
    return NULL;
  }
  if (!strcmp(name, "stdin"))
    return fmemopen(source, length, "r");
  if (!strncmp(name, "./", 2))
    name += 2;
  size_t pathlen = strlen(name);
  for (size_t i = 0; files.length - i >= 8;) {
    uint32_t path, size;
    memcpy(&path, files.data + i, 4);
    memcpy(&size, files.data + i + 4, 4);
    i += 8;
    if (path > files.length - i || size > files.length - i - path)
      break;
    if (path == pathlen && !memcmp(files.data + i, name, path)) {
      debugprint(name);
      return fmemopen(files.data + i + path, size, "r");
    }
    i += path + size;
  }
  errno = ENOENT;
  return NULL;
}

int __wrap_system(const char *command) {
  if (!command)
    return 0;
  errno = ENOSYS;
  return -1;
}

static void audit(lua_State *L, lua_Debug *ar) {
  if (!lua_getinfo(L, "Sf", ar))
    return;
  if (lua_tocfunction(L, -1) == original_assert) {
    if (ar->event == LUA_HOOKRET)
      ++passed;
    else
      ++assertions;
  }
  if (ar->event != LUA_HOOKRET && strcmp(ar->what, "main") == 0) {
    ++chunks;
    debugprint(ar->source);
  }
  lua_pop(L, 1);
}

static int element(lua_State *L) {
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_settop(L, 1);
  return 1;
}

static int run(lua_State *L) {
#ifdef FONTUI_INTERNAL
  luai_openlibs(L);
#else
  luaL_openlibs(L);
#endif
  lua_newtable(L);
  lua_pushliteral(L, "lua");
  lua_seti(L, -2, -1);
  lua_pushliteral(L, "stdin");
  lua_seti(L, -2, 0);
  lua_setglobal(L, "arg");
  lua_getglobal(L, "assert");
  original_assert = lua_tocfunction(L, -1);
  lua_pop(L, 1);
  lua_sethook(L, audit, LUA_MASKCALL | LUA_MASKRET, 0);
  if (luaL_loadfilex(L, "stdin", "t"))
    return lua_error(L);
  lua_call(L, 0, 1);
  if (!lua_isfunction(L, -1))
    return 0;
  lua_pushcfunction(L, element);
  lua_setglobal(L, "Button");
  lua_pushcfunction(L, element);
  lua_setglobal(L, "Column");
  // An optional final Lua line comment holds raw 1-based row addresses.
  size_t end = length, first;
  while (end && strchr(" \r\n\t", source[end - 1]))
    --end;
  first = end;
  while (first && source[first - 1] >= 'A' && source[first - 1] <= 'C')
    --first;
  if (first < 2 || memcmp(source + first - 2, "--", 2))
    first = end;
  int root = lua_gettop(L);
  for (;;) {
    lua_pushvalue(L, root);
    lua_call(L, 0, 1);
    luaL_checktype(L, -1, LUA_TTABLE);
    size_t n = lua_rawlen(L, -1);
    if (!n || n > 3)
      return luaL_error(L, "Column needs 1..3 rows");
    if (first == end) {
      for (size_t i = 0; i < n; ++i) {
        lua_geti(L, -1, i + 1);
        lua_getfield(L, -1, "label");
        size_t size;
        const char *text = luaL_checklstring(L, -1, &size);
        if (!size || size > 15)
          return luaL_error(L, "label needs 1..15 cells");
        for (size_t j = 0; j < size; ++j)
          if (text[j] < 32 || text[j] > 126 || text[j] == '"' ||
              text[j] == '\\')
            return luaL_error(L, "unsupported label character");
        memcpy(label[i], text, size);
        label[i][size] = 0;
        lua_pop(L, 2);
      }
      rows = n;
      return 0;
    }
    int index = source[first++] - 'A' + 1;
    if ((size_t)index > n)
      return luaL_error(L, "event outside column");
    lua_geti(L, -1, index);
    lua_getfield(L, -1, "onClick");
    lua_call(L, 0, 0);
    lua_settop(L, root);
  }
}

static int glyph(buffer_contents_t *b, font_t *font, int i, unsigned cp, int x,
                 int y) {
  unsigned gid = font_get_glyph(font, cp, 0);
  int width = font_get_glyph_h_advance(font, gid);
  b->info[i] = (glyph_info_t){.codepoint = gid};
  b->pos[i] =
      (glyph_position_t){.x_advance = width, .x_offset = x, .y_offset = y};
  return width;
}

__attribute__((export_name("shape"))) bool_t shape(void *plan, font_t *font,
                                                   buffer_t *buffer,
                                                   const feature_t *features,
                                                   uint32_t count) {
  buffer_contents_t b = BUFFER_CONTENTS_INIT;
  if (!buffer_copy_contents(buffer, &b))
    return 0;
  rows = assertions = passed = chunks = used = 0;
  printed[0] = 0;
  length = b.length;
  if (length >= sizeof source)
    return 0;
  for (size_t i = 0; i < length; ++i) {
    if (b.info[i].codepoint > 127)
      return 0;
    source[i] = b.info[i].codepoint;
  }
  files = (blob_t)BLOB_INIT;
  if (!face_copy_table(font_get_face(font), TAG('F', 'S', 'y', 's'), &files))
    return 0;
  debugprint(LUA_RELEASE);
  debugprint1("source bytes", length);
  lua_State *L = luaL_newstate();
  if (!L)
    return 0;
  lua_pushcfunction(L, run);
  int rc = lua_pcall(L, 0, 0, 0);
  lua_sethook(L, NULL, 0, 0);
  debugprint1("assert calls", assertions);
  debugprint1("assert returns", passed);
  debugprint1("main chunks", chunks);
  debugprint1("lua status", rc);
  if (used)
    debugprint(printed);
  const char *msg = rc ? lua_tostring(L, -1) : "LUA OK";
  if (!msg)
    msg = "Lua error";
  if (rc)
    debugprint(msg);
  unsigned size = rows ? rows * 17 : strlen(msg);
  if (!buffer_contents_realloc(&b, size))
    return 0;
  if (rows) {
    int pitch = font_get_glyph_h_advance(font, font_get_glyph(font, 0xe002, 0));
    int offset = 0;
    for (int r = 0; r < rows; ++r) {
      int n = strlen(label[r]), left = (15 - n) / 2;
      int width = 0;
      for (int j = -1; j <= 15; ++j) {
        int c = j < 0                       ? 0
                : j == 15                   ? 1
                : j < left || j >= left + n ? 2
                                            : label[r][j - left];
        width += glyph(&b, font, r * 17 + j + 1, 0xe100 + r * 128 + c, -offset,
                       -r * pitch);
      }
      offset += width;
    }
  } else {
    for (unsigned i = 0; i < size; ++i)
      glyph(&b, font, i, msg[i], 0, 0);
  }
  lua_close(L);
  blob_free(&files);
  unsigned capacity = b.length;
  b.length = size;
  bool_t result = buffer_set_contents(buffer, &b);
  b.length = capacity;
  buffer_contents_free(&b);
  return result;
}
