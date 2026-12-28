local function Metric(value, change, note, direction)
  local summary = Row {gap=6, Text(name,"muted"), Space(),
    Row {gap=4, px=9, py=4, radius=12, outline="border",
      Row {icon=direction}, Text(change,"badge")}}
  return Column {port="cards", bind="month" .. key, onClick=key, label=name,
    padding=24, radius=14, outline=edge, fill="paper", gap=14,
    summary, Column {gap=4, Text(dates,"muted"), Text(value,"large")},
    Row {gap=7, Text(note,"medium"), Row {icon=direction}}}
end
