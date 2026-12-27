local function Analytics(total, count, width)
  local mean = 0
  if tonumber(count) > 0 then mean = tonumber(total) // tonumber(count) end
  return Column { port="pages", gap=16,
    Column {slot="visitors"},
    Column {grid=math.min(3, math.max(1, (tonumber(width) + 12) // 196)), gap=12,
      Column {padding=18, radius=12, outline="border", gap=6,
        Text("Daily average","muted"), Text(mean,"large") },
      Column {padding=18, radius=12, outline="border", gap=6,
        Row {source="busiest", Row {labelFrom=1, Text("Busiest day / ","muted")}},
        Row {source="busiest", summary="number", column="23", Text("","large")} },
      Column {slot="share"}
    } }
end
return View(Row {port="pages", visible="page2", active="call",
  Measure("samples","23"), Measure("samples",0), Row {viewport="available"}}, Analytics)
