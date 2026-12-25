-- Same native VM as the compiler and all.lua. Also run the original callback
-- as ordinary Lua here, to provide an oracle independent of GSUB.
local decode = assert(package.loadlib(arg[1], "luaopen_handler"))()
local compile = dofile("web/lua/compiler.lua")
local file <close> = assert(io.open("web/lua/components.lua"))
local source = file:read("a")
local render = assert(load(source, "sample", "t", {
  Button = function(x) return x end,
  Column = function(x) return x end
}))()
for _, i in ipairs{1, 2, 1} do render()[i].onClick() end
local result = render()
assert(result[1].label == "Count 2" and result[2].label == "Count 5")
print("native Lua A B A", result[1].label, result[2].label)

local shared = [[
  local function create(start)
    local n = start
    return function(k)
      return function()
        local prefix = ("L%d "):format(k)
        return Button {label = prefix .. n .. "!",
                       onClick = function() n = n + k end}
      end
    end
  end
  local make = create(98)
  local a, b = make(2), make(3)
  local n = 0
  local function c()
    return Button {label = "C" .. n, onClick = function() n = n + 4 end}
  end
  return function() return Column {a(), Column {b(), c()}, a()} end
]]
local program = compile(shared, decode)
assert(program:find('{"initial":98,"add":[2,3,0,2]}', 1, true))
assert(program:find('{"initial":0,"add":[0,0,4,0]}', 1, true))
print("shared upvalue, shadowing, immediate and nested columns", program)
for _, invalid in ipairs({
  "return 42", source:gsub("count %+ step", "count * step"),
  source:gsub("Counter%(1%)", "Counter(10)"), source:gsub("= 0", "= 100"),
  source:gsub("count %+ step", "count + count"),
  source:gsub("a%(%), b%(%)", "a(), b(), a(), b(), a()"),
  (source:gsub("count %+ step", "count + step + 1"))
}) do
  assert(not pcall(compile, invalid, decode), "invalid program accepted")
end
print("PASS compiler diagnostics")
