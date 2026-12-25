/* WAMR appends its own allocator's pages to the fixed module memory.
 * Emscripten's sbrk must only use the original, link-time extent. */
#include <stddef.h>

size_t emscripten_get_heap_size(void) { return FONTUI_MEMORY; }
