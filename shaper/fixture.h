// Redirect Lua's standard C streams, including its REPL and diagnostics.
#include "virtual.h"
#undef stdin
#undef stdout
#undef stderr
#define stdin streams[0]
#define stdout streams[1]
#define stderr streams[2]
#ifdef FONTUI_INTERNAL
#include "ltests.h"
#endif
