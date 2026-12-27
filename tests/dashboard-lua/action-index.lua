local routes = { ["M"]="3", ["z"]="1", ["q"]="2" }
local log = "0"
local buttons = {}
for k,v in pairs(routes) do
  local key = Action(k, function() log = log .. v end)
  buttons[key] = Row { onClick=key, wide=80, high=48, outline="border", Text(key) }
end
return function()
  return Column { padding=20, gap=12, Text(log), Row { buttons.M, buttons.q, buttons.z } }
end
