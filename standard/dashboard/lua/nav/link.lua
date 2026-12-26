local paint, caption = "panel", name
Action("Y", function()
  paint = "tint"
  caption = name .. ", current"
end)
return function()
  return Column { bind="page" .. key,
    Row {port="titles", visible="page" .. key, Text(name,"title")},
    Row {port=section .. "Wide", onClick=key, label=caption, px=11, high=38, radius=7,
      gap=10, fill=paint, Row {icon=symbol}, Text(name,"body")},
    Row {port=section .. "Mini", onClick=key, label=caption, px=14, high=44, radius=7,
      fill=paint, Row {icon=symbol} }
  }
end
