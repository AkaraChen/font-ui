local shortcuts = { q="2" }
local page = "0"
for key, target in pairs(shortcuts) do
  Action(key, function() page = target end)
end
return function() return Text(page) end
