-- Only for native differential checks. Observe returns from the original
-- C assertion function without overriding it or changing its identity.
local fn = assert(loadfile(arg[1]))
local passed = 0
local function observe(event)
  if event == "return" and debug.getinfo(2, "f").func == assert then
    passed = passed + 1
  end
end
debug.sethook(observe, "r")
local ok, err = pcall(fn)
debug.sethook()
io.stderr:write("passed ", passed, "\n")
if not ok then
  io.stderr:write(err, "\n")
  os.exit(1)
end
