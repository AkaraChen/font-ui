local load = package.loadlib
local path = "libs/lib1.so"
assert(load(path, "*"))
local a, b = assert(load(path, "onefunction"))(8, 3)
assert(a == 3 and b == 8)
assert(not load(path, "missing"))
assert(assert(load("libs/lib11.so", "luaopen_lib11"))() == "exported")
package.cpath = "./libs/?.so"
assert(require("lib2").id(27) == 27)
assert(require("lib21").id(15) == 15)
local v = require("lib2-v2")
assert(v.id(20) == true)
assert(v.newstr("glyph") == "glyph")
