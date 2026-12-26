local page = ""
local function Link(key, id)
  Action(key, function() page = id end)
end
