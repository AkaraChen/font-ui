// Lua's standard print uses these configurable stream operations.
#include <stddef.h>
void output(const char *, size_t);
#define lua_writestring(s, n) output((s), (n))
#define lua_writeline() output("\n", 1)
#ifdef FONTUI_INTERNAL
#include "ltests.h"
#endif
