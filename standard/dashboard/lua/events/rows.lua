local id = ""
local function Check(key)
  Action(key, function() id = key end)
end
Check("c")
Check("i")
Check("e")
Check("a")
Check("d")
Check("b")
Check("g")
Check("h")
Check("j")
Check("k")
return function()
  return Column { channel="pick", item="cieadbghjk", listen="cieadbghjk", toggle=id }
end
