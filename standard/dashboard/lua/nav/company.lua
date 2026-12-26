local paint, caption = "panel", "Acme Inc."
Action("Y", function()
  paint = "tint"
  caption = "Acme Inc., current"
end)
return function()
  return Column { bind="page8",
    Row {port="titles", visible="page8", Text("Acme Inc.","title")},
    Row {port="brandWide", onClick="8", label=caption, px=20, high=56, gap=10,
      fill=paint, Row {icon=1}, Text("Acme Inc.","brand")},
    Row {port="brandMini", onClick="8", label=caption, px=20, high=56, fill=paint, Row {icon=1} }
  }
end
