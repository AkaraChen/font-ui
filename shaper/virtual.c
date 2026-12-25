/* Private, per-shape scratch files. A cookie belongs to one open stream.
 * Removing a name doesn't invalidate existing streams. No host paths. */
#define _GNU_SOURCE
#include "virtual.h"
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

FILE *streams[3];

typedef struct Node {
  char *name, *bytes;
  size_t len, capacity;
  int refs;
  struct Node *next;
} Node;

typedef struct {
  Node *file;
  size_t pos;
  int append;
} Cursor;

static Node *root;
static unsigned serial;

int list_files(FILE *out) {
  for (Node *n = root; n; n = n->next)
    if (!strchr(n->name, '/') && n->name[0] != '.' &&
        fprintf(out, "%s\n", n->name) < 0)
      return 1;
  return ferror(out) != 0;
}

static void release(Node *n) {
  if (--n->refs == 0) {
    free(n->bytes);
    free(n->name);
    free(n);
  }
}

static Node **find(const char *name) {
  Node **p = &root;
  while (*p && strcmp((*p)->name, name))
    p = &(*p)->next;
  return p;
}

static ssize_t read_bytes(void *ptr, char *s, size_t count) {
  Cursor *c = ptr;
  Node *n = c->file;
  if (c->pos >= n->len)
    return 0;
  if (n->len - c->pos < count)
    count = n->len - c->pos;
  memcpy(s, n->bytes + c->pos, count);
  c->pos += count;
  return count;
}

static ssize_t write_bytes(void *ptr, const char *s, size_t count) {
  Cursor *c = ptr;
  Node *n = c->file;
  size_t pos = c->append ? n->len : c->pos;
  if (count > INT32_MAX - pos) {
    errno = EFBIG;
    return -1;
  }
  size_t end = pos + count;
  if (end > n->capacity) {
    size_t cap = end + end / 2;
    char *bytes = realloc(n->bytes, cap);
    if (!bytes)
      return -1;
    n->bytes = bytes;
    n->capacity = cap;
  }
  if (pos > n->len)
    memset(n->bytes + n->len, 0, pos - n->len);
  memcpy(n->bytes + pos, s, count);
  c->pos = end;
  if (end > n->len)
    n->len = end;
  return count;
}

static int seek_bytes(void *ptr, off_t *at, int whence) {
  Cursor *c = ptr;
  off_t base = whence == SEEK_SET   ? 0
               : whence == SEEK_CUR ? c->pos
                                    : c->file->len;
  if (*at < -base || *at > INT32_MAX - base) {
    errno = EINVAL;
    return -1;
  }
  c->pos = (*at += base);
  return 0;
}

static int close_bytes(void *ptr) {
  Cursor *c = ptr;
  release(c->file);
  free(c);
  return 0;
}

/* Canonicalize only at the I/O boundary. Lua keeps the spelling that
 * matched in package.searchpath, including any explicit "./" components. */
static char *canonical(const char *path) {
  char *out = strdup(path);
  if (!out)
    return NULL;
  size_t used = 0, rootlen = (*path == '/');
  if (rootlen)
    out[used++] = '/';
  while (*path) {
    if (*path == '/') {
      ++path;
      continue;
    }
    size_t n = strcspn(path, "/");
    if (n == 2 && !strncmp(path, "..", 2)) {
      if (used == rootlen) {
        free(out);
        errno = ENOENT;
        return NULL;
      }
      while (used > rootlen && out[used - 1] != '/')
        --used;
      if (used > rootlen)
        --used;
    } else if (n != 1 || *path != '.') {
      if (used > rootlen)
        out[used++] = '/';
      memcpy(out + used, path, n);
      used += n;
    }
    path += n;
  }
  if (used == rootlen) {
    free(out);
    errno = ENOENT;
    return NULL;
  }
  out[used] = 0;
  return out;
}

static int unlink_node(const char *name) {
  Node **p = find(name);
  if (!*p) {
    errno = ENOENT;
    return -1;
  }
  Node *n = *p;
  *p = n->next;
  release(n);
  return 0;
}

int __wrap_remove(const char *path) {
  char *name = canonical(path);
  if (!name)
    return -1;
  int rc = unlink_node(name);
  free(name);
  return rc;
}

int __wrap_rename(const char *from, const char *to) {
  char *a = canonical(from);
  if (!a)
    return -1;
  Node *n = *find(a);
  free(a);
  if (!n) {
    errno = ENOENT;
    return -1;
  }
  char *b = canonical(to);
  if (!b)
    return -1;
  if (strcmp(n->name, b) && *find(b))
    unlink_node(b);
  free(n->name);
  n->name = b;
  return 0;
}

char *__wrap_tmpnam(char *name) {
  static char fallback[L_tmpnam];
  if (!name)
    name = fallback;
  do {
    snprintf(name, L_tmpnam, "/tmp/v%u", ++serial);
  } while (*find(name));
  return name;
}

static ssize_t full(void *ptr, const char *s, size_t count) {
  if (!count)
    return 0;
  errno = ENOSPC;
  return -1;
}

static ssize_t zeroes(void *ptr, char *s, size_t count) {
  memset(s, 0, count);
  return count;
}

static ssize_t discard(void *ptr, const char *s, size_t n) { return n; }
static ssize_t capture(void *ptr, const char *s, size_t n) {
  output(s, n);
  return n;
}
static ssize_t empty(void *ptr, char *s, size_t n) { return 0; }

static FILE *open_node(const char *name, const char *mode) {
  if (!strcmp(name, "/dev/null"))
    return fopencookie(
        NULL, mode, (cookie_io_functions_t){.read = empty, .write = discard});
  if (!strcmp(name, "/dev/full"))
    return fopencookie(NULL, mode,
                       (cookie_io_functions_t){.read = zeroes, .write = full});
  /* Absolute paths have only /dev/null, /dev/full and flat /tmp.
   * In particular, opening a file never creates parent directories. */
  if (name[0] == '/' && (strncmp(name, "/tmp/", 5) || strchr(name + 5, '/'))) {
    errno = ENOENT;
    return NULL;
  }
  Node *n = *find(name);
  if (!n) {
    if (*mode == 'r') {
      FILE *m = module_file(name);
      return m ? m : archive_open(name);
    }
    n = calloc(1, sizeof *n);
    if (!n || !(n->name = strdup(name))) {
      free(n);
      return NULL;
    }
    n->refs = 1;
    n->next = root;
    root = n;
  }
  Cursor *c = calloc(1, sizeof *c);
  if (!c)
    return NULL;
  c->file = n;
  c->append = *mode == 'a';
  ++n->refs;
  FILE *f = fopencookie(c, mode,
                        (cookie_io_functions_t){read_bytes, write_bytes,
                                                seek_bytes, close_bytes});
  if (!f)
    close_bytes(c);
  else if (*mode == 'w')
    n->len = 0;
  return f;
}

FILE *__wrap_fopen(const char *path, const char *mode) {
  char *name = canonical(path);
  if (!name)
    return NULL;
  FILE *f = open_node(name, mode);
  free(name);
  return f;
}

FILE *__wrap_freopen(const char *name, const char *mode, FILE *f) {
  fclose(f);
  return __wrap_fopen(name, mode);
}

FILE *__wrap_tmpfile(void) {
  char name[L_tmpnam];
  FILE *f = __wrap_fopen(__wrap_tmpnam(name), "w+b");
  if (f)
    __wrap_remove(name);
  return f;
}

int start_io(void) {
  serial = 0;
  streams[0] = __wrap_fopen("/dev/null", "r");
  for (int i = 1; i < 3; i++)
    streams[i] =
        fopencookie(NULL, "w", (cookie_io_functions_t){.write = capture});
  return streams[0] && streams[1] && streams[2];
}

void stop_io(void) {
  for (int i = 0; i < 3; i++)
    fclose(streams[i]);
  while (root)
    unlink_node(root->name);
}
