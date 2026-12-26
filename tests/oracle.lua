-- Only for differential tests. Re-evaluate the returned tree after each input.
local env = { Button = function(x) return x end, Column = function(x) return x end }
local render = assert(load(io.read('a'), "@source", "t", env))()
local rows = render()
for event in arg[1]:gmatch('.') do
  rows[event:byte() - 64].onClick()
  rows = render()
end
for _, row in ipairs(rows) do print(row.label) end
