-- Deliberately use identical file content and load in a different order.
local function write(name)
  local file = assert(io.open(name, "w"))
  file:write("return debug.getinfo(1, 'S').source, 42")
  file:close()
end
for _, name in ipairs{"opened.lua","unused.lua","first.lua","second.lua"} do
  write(name)
end
assert(io.open("opened.lua")):close()
local function strip(path)
  return string.dump(assert(loadfile(path)), true)
end
local first, second = strip("first.lua"), strip("second.lua")
local unused = assert(load(strip("unused.lua")))
local b, a = assert(load(second)), assert(load(first))
assert(load("return true", "@opened.lua"))()
collectgarbage()
for _, f in ipairs{a, b} do
  assert(debug.getinfo(f, "S").source == "=?")
  local source, value = f()
  assert(source == "=?" and value == 42)
end
print("identity preserved")
-- Keep this alive until lua_close, after the entry has returned.
_G.finalizer = setmetatable({}, {__gc=function() print(">>> closing fixture <<<") end})
