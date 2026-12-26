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
    + """
// Share the actual instruction limit HarfBuzz set for this invocation.
int font_instruction_limit(const WASMExecEnv *env) {
    return env->instructions_to_execute;
}
"""
)

# Emscripten's munmap needs the original allocation, so Linux's optional
# huge-page alignment by unmapping two partial ranges would leak every run.
mapping = Path(sys.argv[1]) / "core/shared/platform/common/posix/posix_memmap.c"
header = '#include "platform_api_vmcore.h"'
mapping.write_text(
    mapping.read_text().replace(header, header + "\n#undef MADV_HUGEPAGE")
)

# Use the interpreter's decoder, before it rewrites local accesses etc.
# The browser backend only needs instruction boundaries, never immediates.
loader = Path(sys.argv[1]) / "core/iwasm/interpreter/wasm_loader.c"
src = loader.read_text()
needle = """    PUSH_CSP(LABEL_TYPE_FUNCTION, func_block_type, p);

    while (p < p_end) {
        opcode = *p++;"""
assert src.count(needle) == 1
loader.write_text(src.replace(needle, needle + """
        extern void meter_opcode(const uint8 *, bool);
        meter_opcode(p - 1, p - 1 == func->code);"""))
