-- Trusted build input. Use the same CLI binary that runs the official suite.
local file <close> = assert(io.open(arg[1], "rb"))
local decode = assert(package.loadlib(arg[2], "luaopen_handler"))()
local compile = dofile("web/lua/compiler.lua")
print(compile(file:read("a"), decode))
