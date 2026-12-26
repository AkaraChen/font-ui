assert(not debug.gethook())
local seen = 0
local function user(event, line)
  if event == "line" and line then seen = seen + 1 end
end
debug.sethook(user, "l")
local hook, mask, interval = debug.gethook()
assert(hook == user and mask == "l" and interval == 0)
assert(seen > 0)
debug.sethook()
local stopped = seen
assert(not debug.gethook() and seen == stopped)
print("lines", seen)
