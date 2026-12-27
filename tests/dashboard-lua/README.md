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

The eaa51f9 data port uses U+01B4, one U+01B5 per argument followed
by U+1E00 plus each UTF-8 byte, then U+01B6 and padding. Run
`node tests/standard-dashboard-direct.mjs` and
`python tests/standard-dashboard-direct.py` after the shared build.
All eleven native probes also check the completion sentinel.

A separate issue in eaa51f9 affects action-key.lua with event q. With
16,384 pad characters the ot shaper stops at call/argc2/p6/key.id1/Action.
Changing only the table initializer to `{ ["q"]="2" }` produces the
expected display bytes 3 0 20 15 50 12 0. Both forms use the same key.
The dashboard router uses ordinary string indexing into the shortcut
table instead of passing the result of pairs to Action.
