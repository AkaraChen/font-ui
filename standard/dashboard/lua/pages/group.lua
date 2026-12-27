local symbol, caption = "+", "Expand "
Action("Y", function()
  symbol = "-"
  caption = "Collapse "
end)
return function(value)
  if value then return Keep(value == name) end
  return Column {bind="open" .. key,
    Where(key, "entries", index),
    Column {port=listName, padding=1, radius=10, outline="border",
      Row {onClick=key, high=48, px=14, gap=10, radius=9, fill="panel", label=caption .. name,
        Column {grow=1, Text(name,"medium")},
        Row {source=key, summary="number", column=0, Text("","muted")}, Text("docs","muted"), Text(symbol,"title")},
      Column {visible="open" .. key, padding=14, gap=14, source=key, Column {slot="digest"}} }
  }
end
