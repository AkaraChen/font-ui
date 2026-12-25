"""Replace WAMR's register-based call bridge in a private build copy only."""

import sys
from pathlib import Path

target = Path(sys.argv[1]) / "core/iwasm/common/wasm_runtime_common.c"
src = target.read_text()
# The pinned 32-bit branch has already checked and marshalled all parameters.
lo = src.index("void\ninvokeNative(GenericFunctionPointer f, uint32 *args, uint32 sz);")
hi = src.index("static inline void\nword_copy", lo)
start = src.index(
    "    if (func_type->result_count == 0)",
    src.index("    argc1 = j + ext_ret_count;", hi),
)
end = src.index("    exec_env->attachment = NULL;", start)
target.write_text(
    src[:lo]
    + '#include "dispatch.h"\n\n'
    + src[hi:start]
    + """    if (!invoke_hb(func_ptr, func_type, argv1, argc1, argv_ret))
        wasm_runtime_set_exception(module, "unsupported native signature");
"""
    + src[end:]
)

# Emscripten's munmap needs the original allocation, so Linux's optional
# huge-page alignment by unmapping two partial ranges would leak every run.
mapping = Path(sys.argv[1]) / "core/shared/platform/common/posix/posix_memmap.c"
header = '#include "platform_api_vmcore.h"'
mapping.write_text(
    mapping.read_text().replace(header, header + "\n#undef MADV_HUGEPAGE")
)
