local key = ""
local function Tap(k)
  Action(k, function() key = k end)
end
Tap("A")
Tap("B")
Tap("C")
Tap("D")
return function()
  return Column { channel="month", listen="ABCD", item="ABCD", toggle=key }
end
