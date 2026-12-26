local function button(key, label)
  return Row { onClick = key, label = label, fill = "tint",
    padding = 12, radius = 8, Text(label, "medium") }
end

local open, back
local nav = Router("Home", {
  Home = function()
    return Column { padding = 16, gap = 12, Text("Home", "title"),
      button(open, "Open guide"), button(back, "Back") }
  end,
  Guide = function()
    return Column { padding = 16, gap = 12, Text("Guide", "title"),
      Text("Use Tab to move and Enter to choose."), button(back, "Back") }
  end,
})
open = Action("X", function() nav.push("Guide") end)
back = Action("Y", nav.back)
return nav.render
