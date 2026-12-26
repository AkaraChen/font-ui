/* An in-module, single-byte locale for collation, ctype and numeric I/O.
 * Its only data source is a byte table in the optional system fixture. */
#include "virtual.h"
#include <ctype.h>
#include <locale.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

static struct {
  unsigned char point;
  struct {
    unsigned char upper, lower, classes, key[32];
  } byte[256];
} data;
static int loaded;
static int categories[LC_ALL];

void locale_reset(void) {
  loaded = 0;
  memset(categories, 0, sizeof categories);
}

char *__wrap_setlocale(int category, const char *name) {
  if (category < 0 || category > LC_ALL)
    return NULL;
  if (name) {
    int active = !strcmp(name, "pt_BR.iso88591") || !strcmp(name, "pt_BR");
    if (!active && *name && strcmp(name, "C") && strcmp(name, "POSIX"))
      return NULL;
    if (active && !loaded) {
      FILE *f = archive_open("locale/pt_BR.iso88591");
      if (!f)
        return NULL;
      loaded = fread(&data, 1, sizeof data, f) == sizeof data;
      fclose(f);
      if (!loaded)
        return NULL;
    }
    for (int i = 0; i < LC_ALL; i++)
      if (i == category || category == LC_ALL)
        categories[i] = active;
  }
  return categories[category == LC_ALL ? LC_CTYPE : category] ? "pt_BR.iso88591"
                                                              : "C";
}

int locale_byte(int c, int field) {
  if (categories[LC_CTYPE] && (unsigned)c < 256) {
    if (field == 0)
      return data.byte[c].upper;
    if (field == 1)
      return data.byte[c].lower;
    return data.byte[c].classes;
  }
  if (field == 0)
    return toupper(c);
  if (field == 1)
    return tolower(c);
  return (!!isalpha(c)) | (!!islower(c) << 1) | (!!isupper(c) << 2) |
         (!!iscntrl(c) << 3) | (!!isgraph(c) << 4) | (!!ispunct(c) << 5) |
         (!!isspace(c) << 6) | (!!isalnum(c) << 7);
}

/* Compare one level at a time, retaining the relative positions of
 * ignorable characters on the final level of glibc's sort key. */
typedef struct {
  const unsigned char *next, *pos, *limit;
} Weights;
static int weight(Weights *it, int level) {
  while (it->pos == it->limit) {
    if (!*it->next)
      return 0;
    const unsigned char *p = data.byte[*it->next++].key;
    const unsigned char *end = p + 32;
    for (int i = 0; i < level && p < end; i++) {
      while (p < end && *p > 1)
        p++;
      if (p < end && *p == 1)
        p++;
    }
    it->pos = p;
    while (p < end && *p && (level == 3 || *p != 1))
      p++;
    it->limit = p;
  }
  return *it->pos++;
}

int __wrap_strcoll(const char *a, const char *b) {
  if (!categories[LC_COLLATE])
    return strcmp(a, b);
  for (int level = 0; level < 4; level++) {
    Weights left = {(const unsigned char *)a},
            right = {(const unsigned char *)b};
    int x, y;
    do {
      x = weight(&left, level);
      y = weight(&right, level);
      if (x != y)
        return x - y;
    } while (x);
  }
  return 0;
}

int locale_point(void) { return categories[LC_NUMERIC] ? data.point : '.'; }
double locale_number(const char *s, char **end) {
  if (locale_point() == '.')
    return strtod(s, end);
  char *copy = strdup(s);
  if (!copy) {
    if (end)
      *end = (char *)s;
    return 0;
  }
  for (char *p = copy; *p; p++) {
    if (*p == '.')
      *p = '?';
    else if (*p == locale_point())
      *p = '.';
  }
  char *stop;
  double value = strtod(copy, &stop);
  if (end)
    *end = (char *)s + (stop - copy);
  free(copy);
  return value;
}

int __wrap_snprintf(char *buf, size_t n, const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  int size = vsnprintf(buf, n, fmt, ap);
  va_end(ap);
  /* Lua's numeric formatter emits one conversion per call. */
  if (n && categories[LC_NUMERIC] && fmt[0] == '%' && fmt[1] &&
      !strchr(fmt + 1, '%') && strchr("aAeEfFgG", fmt[strlen(fmt) - 1])) {
    char *point = strchr(buf, '.');
    if (point)
      *point = locale_point();
  }
  return size;
}
