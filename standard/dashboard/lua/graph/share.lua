local function Share(mobile, total)
  local percent = 0
  if tonumber(total) > 0 then percent = tonumber(mobile) * 100 // tonumber(total) end
  return Column {port="share", padding=18, radius=12, outline="border", gap=6,
    Text("Mobile share","muted"), Text(percent .. "%","large") }
end
return View(Row {port="share", active="call",
  Measure("samples",3), Measure("samples","23")}, Share)
