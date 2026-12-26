-- Run each source with real closures, rebuilding the view after every click.
-- Optionally export the same inputs for CLI and browser integration tests.
local template = assert(io.open("web/lua/components.lua")):read("a")
local function example(locals, label, step)
  return (template:gsub("return Button", locals .. "return Button")
      :gsub('"Count " %.%. count', label)
      :gsub("count %+ step", "count + " .. step))
end
local cases = {
  {"label", 1, "One 1", example("",
    '(count == 1 and "One " or "Count ") .. count', "step")},
  {"step", 2, "Count 6", example("local by = count == 1 and 5 or step\n    ",
    '"Count " .. count', "by")},
  {"alias", 8, "Count 12", example([[
    local current = count
    local n = current
    local by = n == 7 and 5 or step
    ]], '"Count " .. count', "by")},
  {"late", 37, "Later 37", example([[
    local n = count
    local function caption() return n == 37 and "Later " or "Count " end
    ]], "caption() .. count", "step")},
  {"formatted", 9, "Nine 9", example([[
    local name = "Count " .. count
    ]], '(name == "Count 9" and "Nine " or "Count ") .. count', "step")},
  {"helper", 12, "Match 12", example([[
    local function check(x) return x == 12 end
    ]], '(check(count) and "Match " or "Count ") .. count', "step")},
}
for _, case in ipairs(cases) do
  local name, clicks, expected, source = table.unpack(case)
  local render = assert(load(source, name, "t", {
    Column = function(x) return x end, Button = function(x) return x end
  }))()
  local view = render()
  for i = 1, clicks do
    view[1].onClick()
    view = render()
  end
  assert(view[1].label == expected)
  local vm = assert(package.loadlib(arg[1], "luaopen_handler"))()
  local ok, err = pcall(dofile("web/lua/compiler.lua"), source, vm)
  assert(not ok and err:find("不支持状态依赖", 1, true), err)
  print(name, clicks, expected, "rejected")
  if arg[2] then
    local file <close> = assert(io.open(arg[2] .. "/" .. name .. ".lua", "w"))
    file:write(source)
  end
end
