"""Connect in-module calls after Binaryen has transformed the worker.

The worker and its callers can suspend at pause_child. drive_child is an
ordinary, synchronous caller, outside the transformation. Neither operation
is supplied by the shaping host. The state record is shared with jobs.c.
"""

import re
import sys
from pathlib import Path

source = Path(sys.argv[1]).read_text()
functions = dict(re.findall(r'^ \(export "(\w+)" \(func (\$[^)]+)\)\)', source, re.MULTILINE))
(sp,) = re.findall(
    r"^ \(global (\$\S+) \(mut i32\) \(i32.const [1-9]\d{5,}\)\)", source, re.MULTILINE
)
defs = []


def replace(match):
    name, sig = match.groups()
    if name == "pause_child":
        body = f"""
 (if (i32.eq (call {functions["asyncify_get_state"]}) (i32.const 2))
   (then (call {functions["asyncify_stop_rewind"]}))
   (else
     (i32.store offset=8 (local.get 0) (global.get {sp}))
     (call {functions["asyncify_start_unwind"]} (local.get 0))))"""
    else:
        entry = "worker_main" if name == "drive_child" else "root_main"
        body = f"""
 (local $parent i32) (local $rc i32)
 (local.set $parent (global.get {sp}))
 (global.set {sp} (i32.load offset=8 (local.get 0)))
 (if (i32.load offset=12 (local.get 0))
   (then (call {functions["asyncify_start_rewind"]} (local.get 0))))
 (local.set $rc (call {functions[entry]}))
 (if (i32.eq (call {functions["asyncify_get_state"]}) (i32.const 1))
   (then
     (call {functions["asyncify_stop_unwind"]})
     (i32.store offset=12 (local.get 0) (i32.const 1))
     (local.set $rc (i32.const -1))))
 (global.set {sp} (local.get $parent))
 (local.get $rc)"""
    defs.append(sig + body + ")")
    return ""


source = re.sub(
    r'^ \(import "env" "(pause_child|drive_child|drive_root)" (\(func [^\n]*)\)\)$',
    replace,
    source,
    flags=re.MULTILINE,
)
if len(defs) != 3:
    raise ValueError("missing worker link")
source = re.sub(
    r'^ \(export "(asyncify_\w+|worker_main|root_main)" .*$', "", source, flags=re.MULTILINE
)
Path(sys.argv[2]).write_text(source[: source.rindex(")")] + "\n".join(defs) + "\n)\n")
