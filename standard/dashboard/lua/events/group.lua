local id = ""
local function Toggle(key)
  Action(key, function() id = key end)
end
Toggle("E")
Toggle("F")
Toggle("G")
Toggle("H")
Toggle("I")
Toggle("J")
return function()
  return Column { channel="open", initial="EH", listen="EFGHIJ", toggle=id }
end
