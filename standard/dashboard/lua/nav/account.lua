local paint, caption = "panel", "shadcn"
Action("Y", function()
  paint = "tint"
  caption = "shadcn, current"
end)
local function Avatar()
  return Row {fill="tint", radius=16, wide=32, high=32, px=7, Text("CN","badge")}
end
return function()
  return Column { bind="page9",
    Row {port="titles", visible="page9", Text("shadcn","title")},
    Row {port="accountWide", onClick="9", label=caption, px=18, high=72, gap=11, fill=paint,
      Avatar(), Column { Text("shadcn","medium"), Text("m@example.com","small") } },
    Row {port="accountMini", onClick="9", label=caption, px=12, high=72, fill=paint, Avatar() }
  }
end
