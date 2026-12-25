/* Out-of-band provenance for file chunks. Never set Proto.source or hold
 * a Lua reference. Follow the actual GC objects, not filenames observed
 * in fopen, the order of calls, equal byte strings, or debug names. */
#include "lstate.h"
#include <stdint.h>
#include <string.h>

typedef struct Record {
  const void *object;
  struct Record *next;
  char source[192];
} Record;
static Record records[256], *buckets[256];

void origins_reset(void) {
  memset(records, 0, sizeof records);
  memset(buckets, 0, sizeof buckets);
}

static Record **lookup(const void *object) {
  Record **r = &buckets[((uintptr_t)object >> 4) % 256];
  while (*r && (*r)->object != object)
    r = &(*r)->next;
  return r;
}

void origins_free(const void *object) {
  Record **slot = lookup(object);
  if (*slot) {
    Record *old = *slot;
    *slot = old->next;
    old->object = NULL;
  }
}

static void bind(const void *object, const char *source, const char *event) {
  if (child || !source)
    return;
  if (strlen(source) < sizeof records[0].source) {
    Record **slot = lookup(object);
    for (Record *r = records; r < records + 256; ++r) {
      if (!r->object) {
        r->object = object;
        strcpy(r->source, source);
        r->next = NULL;
        *slot = r;
        char line[240];
        snprintf(line, sizeof line, "origin %s %s", event, source);
        debugprint(line);
        return;
      }
    }
  }
  debugprint("origin capacity exceeded");
}

static const char *source_of(const void *object) {
  Record *r = *lookup(object);
  return r ? r->source : NULL;
}

void origins_file(lua_State *L, const char *file) {
  if (!file || child)
    return;
  char source[194];
  snprintf(source, sizeof source, "@%s", file);
  bind(getproto(s2v(L->top.p - 1)), source, "file");
}

/* str_dump checks its first argument. It replaces that slot with a
 * long string, which, unlike a short Lua string, is never interned. */
const void *origins_function(lua_State *L) {
  return getproto(s2v(L->ci->func.p + 1));
}

void origins_dump(lua_State *L, const void *proto) {
  TValue *value = s2v(L->ci->func.p + 1);
  if (ttislngstring(value))
    bind(tsvalue(value), source_of(proto), "dump");
}

void origins_load(lua_State *L) {
  TValue *value = s2v(L->ci->func.p + 1);
  if (!child && ttislngstring(value))
    bind(getproto(s2v(L->top.p - 1)), source_of(tsvalue(value)), "reload");
}

const char *origins_name(const void *proto, const char *fallback) {
  const char *source = source_of(proto);
  if (source)
    return source;
  /* A name supplied to load(..., "@file") isn't evidence of file IO. */
  return !child && fallback && fallback[0] == '@' ? NULL : fallback;
}
