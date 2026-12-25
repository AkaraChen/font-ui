-- Cross a scheduling boundary with a finite calculation and no signal.
local function background(source)
  local pipe = assert(io.popen('lua -e "' .. source .. '" & echo $!'))
  local pid = assert(tonumber(pipe:read()))
  return pipe, function() return os.execute("kill -INT " .. pid) end
end

local f, interrupt = background([[
  local sum = 0
  for i = 1, 20000 do sum = sum + i end
  print(sum)
]])
assert(f:read() == "200010000")
assert(not interrupt())
assert(f:close())

f, interrupt = background([[
  local ok, err = pcall(function()
    print(8 * 9)
    while true do end
  end)
  assert(not ok and err:find('interrupted!', 1, true))
  print(55)
]])
local first = f:read()
assert(first == "72")
assert(interrupt())
local after = f:read()
assert(after == "55")
assert(f:close())
print(first, after)

-- A long C operation won't reach the VM debug hook on its first signal.
f, interrupt = background([[
  print(9 + 3)
  string.find(string.rep('c', 35000), '.*d')
  print('unreachable')
]])
assert(f:read() == "12")
assert(os.execute("sleep 1"))
assert(interrupt())
assert(interrupt())
assert(not interrupt())
assert(f:read() == nil)
assert(f:close())
