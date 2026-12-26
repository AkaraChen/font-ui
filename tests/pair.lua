local a, b = 1, 3
local x = Action('X', function() a = a * 2 end)
local y = Action('Y', function() b = b + 1 end)
return function()
  local function button(id, n)
    return Row { onClick = id, label = "Count " .. n, grow = true, fill = "tint",
      height = 40, px = 12, Text("Count " .. n, "medium") }
  end
  return Row { gap = 20, button(x, a), button(y, b) }
end
