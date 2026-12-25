/* musl defines some of the character classes as macros. Redirect the
 * byte APIs used by Lua's string library to the supplied locale. */
#include <ctype.h>
#include <locale.h>
void locale_reset(void);
int locale_byte(int c, int field);
int locale_point(void);
double locale_number(const char *s, char **end);
#undef lua_getlocaledecpoint
#define lua_getlocaledecpoint() locale_point()
#undef lua_str2number
#define lua_str2number(s, p) locale_number(s, p)
#undef isalpha
#undef islower
#undef isupper
#undef iscntrl
#undef isgraph
#undef ispunct
#undef isspace
#undef isalnum
#undef toupper
#undef tolower
#define toupper(c) locale_byte(c, 0)
#define tolower(c) locale_byte(c, 1)
#define isalpha(c) (locale_byte(c, 2) & 1)
#define islower(c) (locale_byte(c, 2) & 2)
#define isupper(c) (locale_byte(c, 2) & 4)
#define iscntrl(c) (locale_byte(c, 2) & 8)
#define isgraph(c) (locale_byte(c, 2) & 16)
#define ispunct(c) (locale_byte(c, 2) & 32)
#define isspace(c) (locale_byte(c, 2) & 64)
#define isalnum(c) (locale_byte(c, 2) & 128)
