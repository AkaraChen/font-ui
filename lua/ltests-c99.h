/* Supplemental run. Keep testC but use the production C99 formatter, which
 * the stock internal header undefines to exercise the portable fallback. */
#pragma push_macro("lua_number2strx")
#include "ltests.h"
#pragma pop_macro("lua_number2strx")
