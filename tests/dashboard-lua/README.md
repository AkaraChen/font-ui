# Dashboard data port probes

Shape these raw chunks in the same standard font. The current event port
is U+0100 followed by zero or more alphanumeric Action keys, then padding.
There is no second source, host interpreter or injected Lua assignment.

Against 48b04cb, replay.lua uses closures over a local stack. The event
sequences empty, 24, 24r, 24rr display 0, 420, 20, 0. input.lua receives
nil with no events and stops at call/argc0/?/replay with 420 as events.
The event keys name handlers. They cannot carry unregistered string data.

Requested companion operation for reusable components and reducers:
call the returned closure with independent raw string arguments instead
of dispatching actions. Keep the existing event port unchanged. input.lua
given the string "420" must display 420. router.lua given "420", "r"
must display 20, and "20", "2" must retain 20. Quoted punctuation, empty
strings, and numbers with leading zeros must round trip unchanged. The
transport must never splice arguments into the Lua source.
