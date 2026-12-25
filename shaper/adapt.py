"""Supply a closed virtual environment for the standalone C library."""

import re
import sys
from pathlib import Path

src = Path(sys.argv[1]).read_text()
defs = []
keep = {
    "buffer_contents_free",
    "buffer_copy_contents",
    "buffer_set_contents",
    "font_get_glyph",
    "debugprint",
    "debugprint1",
    "font_get_glyph_h_advance",
    "buffer_contents_realloc",
    "face_copy_table",
    "font_get_face",
    "blob_free",
    "pause_child",
    "drive_child",
    "drive_root",
}


def fixture(match):
    module, name, sig = match.groups()
    if module == "env" and name in keep:
        return match[0]
    if name == "clock_time_get":
        body = "(i64.store (local.get 2) (i64.const 1798214400000000000)) (i32.const 0)"
    elif name == "environ_sizes_get":
        body = "(i32.store (local.get 0) (i32.const 0)) (i32.store (local.get 1) (i32.const 0)) (i32.const 0)"
    elif name == "environ_get":
        body = "(i32.const 0)"
    elif name == "proc_exit":
        body = "(unreachable)"
    elif name in {"fd_close", "fd_write", "fd_read", "fd_seek"}:
        body = "(i32.const 52)"
    elif name in {
        "__syscall_dup3",
        "__syscall_readlinkat",
        "__syscall_renameat",
        "__syscall_unlinkat",
        "__syscall_rmdir",
        "_emscripten_system",
    }:
        body = "(i32.const -52)"
    else:
        raise ValueError(match[0])
    defs.append(sig + " " + body + ")")
    print(module, name, body)
    return ""


src = re.sub(r'^ \(import "(.*?)" "(.*?)" (\(func [^\n]*)\)\)$', fixture, src, flags=re.MULTILINE)
src = re.sub(r'^ \(export "_initialize".*$', "", src, flags=re.MULTILINE)
Path(sys.argv[2]).write_text(src[: src.rindex(")")] + "\n".join(defs) + "\n)\n")
