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

static char source[131072], printed[8192], label[3][16];
static size_t length, used;
static int rows;
static unsigned assertions[2][2]; /* [parent or child][call or return] */
static unsigned chunks[2][2];
int child;
static blob_t files;

/* A UI frame borrows the current HarfBuzz buffer only during this call.
 * The layout library in the font can measure and place individual glyphs.
 * Neither the browser nor this bridge has a component vocabulary. */
static font_t *face_font;
static buffer_contents_t *frame;
static unsigned placed;

static unsigned lookup(lua_State *L) {
  unsigned cp = luaL_checkinteger(L, 1);
  unsigned gid = font_get_glyph(face_font, cp, 0);
  if (!gid)
    luaL_error(L, "missing glyph for %d", (int)cp);
  return gid;
}

static int advance(lua_State *L) {
  lua_pushinteger(L, font_get_glyph_h_advance(face_font, lookup(L)));
  return 1;
}

static int place(lua_State *L) {
  if (placed >= 32768 ||
      (placed == frame->length && !buffer_contents_realloc(frame, 2 * placed)))
    return luaL_error(L, "frame too large");
  frame->info[placed] = (glyph_info_t){.codepoint = lookup(L),
                                       .cluster = luaL_checkinteger(L, 4)};
  frame->pos[placed] = (glyph_position_t){.x_offset = luaL_checkinteger(L, 2),
                                          .y_offset = luaL_checkinteger(L, 3)};
  ++placed;
  return 0;
}

static int layout(lua_State *L, size_t start) {
#ifdef FONTUI_JOBS
  if (slice)
    return luaL_error(L, "UI frames require a single shaping call");
#endif
  blob_t lib = BLOB_INIT;
  if (!face_copy_table(font_get_face(face_font), TAG('L', 'U', 'I', ' '),
                       &lib) ||
      !lib.length)
    return luaL_error(L, "missing layout library");
  int rc = luaL_loadbufferx(L, lib.data, lib.length, "@layout.lua", "t");
  blob_free(&lib);
  if (rc)
    return lua_error(L);
  lua_insert(L, -2); /* pass the unexecuted stdin chunk to the library */
  lua_pushlstring(L, source + start, length - start);
  lua_pushcfunction(L, advance);
  lua_pushcfunction(L, place);
  lua_call(L, 4, 0);
  return 0;
}

#ifdef FONTUI_JOBS
/* Preserve complete lines even when the VM is killed before final status.
 * Bound each record, not the length of the transcript. */
static void flush_line(void) {
  if (used) {
    char line[512];
    snprintf(line, sizeof line, "print %.*s", (int)used, printed);
    debugprint(line);
    used = 0;
  }
}

void output(const char *s, size_t n) {
  for (size_t i = 0; i < n; ++i) {
    unsigned char c = s[i];
    if (c != '\n')
      printed[used++] = (c >= 32 && c <= 126) || c == '\t' ? c : '?';
    if (c == '\n' || used == 500)
      flush_line();
  }
}
#else
void output(const char *s, size_t n) {
  if (n > sizeof(printed) - 1 - used)
    n = sizeof(printed) - 1 - used;
  memcpy(printed + used, s, n);
  used += n;
  printed[used] = 0;
}
#endif

/* Read-only input files come from the buffer and the optional FSys table. */
FILE *archive_open(const char *name) {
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

void observe_assert(int returned) { ++assertions[child][returned]; }

#ifdef FONTUI_JOBS
unsigned root_steps;

/* An engine trap prevents the usual final report. Emit dated snapshots
 * independently so partial counts cannot be mistaken for final totals. */
void observe_sample(const char *name, int line) {
  char msg[256];
  snprintf(msg, sizeof msg,
           "snapshot steps=%u at %.120s:%d root=%u/%u child=%u/%u", root_steps,
           name ? name : "?", line, assertions[0][0], assertions[0][1],
           assertions[1][0], assertions[1][1]);
  debugprint(msg);
}
#endif

void observe_chunk(int returned, const char *name) {
  ++chunks[child][returned];
  if (!name || name[0] != '@')
    return;
  char msg[256];
  snprintf(msg, sizeof msg, "%s %s %.200s", child ? "child" : "root",
           returned ? "return" : "enter", name);
  debugprint(msg);
#ifdef FONTUI_JOBS
  if (!child)
    observe_sample(name, 0);
#endif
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
  if (luaL_loadfilex(L, "stdin", "t"))
    return lua_error(L);
  size_t line = length;
  while (line && strchr(" \r\n\t", source[line - 1]))
    --line;
  while (line && source[line - 1] != '\n')
    --line;
  if (length - line >= 3 && !memcmp(source + line, "--@", 3))
    return layout(L, line + 3);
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

#ifdef FONTUI_JOBS
/* A metered continuation owns only module memory. No font or buffer handle
 * survives shape(). The caller must reuse the face and repeat identical input.
 */
static _Alignas(16) char frames[524288], stack[524288];
static lua_State *paused;
static unsigned sequence;
unsigned slice, c_budget;
Fiber main_fiber;
__attribute__((export_name("root_main"))) int root_main(void) {
  return lua_pcall(paused, 0, 0, 0);
}
#endif

__attribute__((export_name("shape"))) bool_t shape(void *plan, font_t *font,
                                                   buffer_t *buffer,
                                                   const feature_t *features,
                                                   uint32_t count) {
  buffer_contents_t b = BUFFER_CONTENTS_INIT;
  if (!buffer_copy_contents(buffer, &b))
    return 0;
  lua_State *L;
  int rc;
  face_font = font;
  frame = &b;
  placed = 0;
#ifdef FONTUI_JOBS
  unsigned request = 0;
  c_budget = 65536;
  slice = 0;
  for (unsigned i = 0; i < count; i++) {
    if (features[i].tag == TAG('s', 'l', 'i', 'c'))
      request = features[i].value;
    if (features[i].tag == TAG('t', 'i', 'c', 'k'))
      slice = features[i].value;
  }
  if (!request)
    slice = 0;
  if (request && !slice)
    return 0;
  if (paused) {
    if (request != sequence + 1 || b.length != length)
      return 0;
    for (size_t i = 0; i < length; i++)
      if (b.info[i].codepoint != (unsigned)source[i])
        return 0;
    L = paused;
  } else {
    if (request > 1)
      return 0;
#endif
    rows = child = used = 0;
#ifdef FONTUI_JOBS
    root_steps = 0;
    origins_reset();
    locale_reset();
#endif
    memset(assertions, 0, sizeof assertions);
    memset(chunks, 0, sizeof chunks);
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
    L = luaL_newstate();
    if (!L || !start_io())
      return 0;
    lua_pushcfunction(L, run);

#ifdef FONTUI_JOBS
    if (request) {
      main_fiber =
          (Fiber){frames, frames + sizeof frames, stack + sizeof stack, 0};
      paused = L;
    }
  }
  if (request) {
    sequence = request;
    debugprint1("slice", request);
    rc = drive_root(&main_fiber);
    if (rc == -1) {
      observe_sample("suspended", 0);
      glyph(&b, font, 0, 0xe002, 0, 0);
      unsigned capacity = b.length;
      b.length = 1;
      bool_t result = buffer_set_contents(buffer, &b);
      b.length = capacity;
      buffer_contents_free(&b);
      return result;
    }
    paused = NULL;
    slice = 0;
  } else
#endif
    rc = lua_pcall(L, 0, 0, 0);
  debugprint1("assert calls", assertions[0][0]);
  debugprint1("assert returns", assertions[0][1]);
  debugprint1("child assert calls", assertions[1][0]);
  debugprint1("child assert returns", assertions[1][1]);
  debugprint1("main chunks", chunks[0][0]);
  debugprint1("main returns", chunks[0][1]);
  debugprint1("child chunks", chunks[1][0]);
  debugprint1("child returns", chunks[1][1]);
  debugprint1("lua status", rc);
  fflush(NULL);
#ifdef FONTUI_JOBS
  flush_line();
#else
  if (used)
    debugprint(printed);
#endif
  const char *msg = rc ? lua_tostring(L, -1) : "LUA OK";
  if (!msg)
    msg = "Lua error";
  if (rc)
    debugprint(msg);
  if (rc)
    placed = 0;
  unsigned size = placed ? placed : rows ? rows * 17 : strlen(msg);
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
  } else if (!placed) {
    for (unsigned i = 0; i < size; ++i)
      glyph(&b, font, i, msg[i], 0, 0);
  }
  lua_close(L);
  stop_io();
  blob_free(&files);
  unsigned capacity = b.length;
  b.length = size;
  bool_t result = buffer_set_contents(buffer, &b);
  b.length = capacity;
  buffer_contents_free(&b);
  return result;
}
