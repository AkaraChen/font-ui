local paint, style = "tint", "muted"
local line, caption = "tint", "Last " .. days .. " days"
Action("Y", function()
  paint = "paper"
  style = "medium"
  line = "border"
  caption = caption .. ", selected"
end)
return function()
  return Column { bind="range" .. key,
    Row { port="ranges", above="500", onClick=key, label=caption, high=32, wide=114, radius=7,
      fill=paint, outline=line, Space(), Text("Last " .. days .. " days",style), Space() },
    Row { port="ranges", below="500", onClick=key, label=caption, high=38, grow=1, radius=7,
      fill=paint, outline=line, Space(), Text(days .. " days",style), Space() }
  }
end
