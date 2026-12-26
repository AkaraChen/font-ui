local function Metric(value, change, note, direction)
  return Column { port="cards", bind="month" .. key, onClick=key, label=name,
    padding=22, radius=14, outline=edge, shadow="shade", fill="paper",
    Row { gap=6, Text(name,"muted"), Space(),
      Row { gap=4, px=9, py=4, radius=12, outline="border",
        Row {icon=direction}, Text(change,"badge") } },
    Space(3), Text(value,"large"), Space(23),
    Row { gap=7, Text(note,"medium"), Row {icon=direction} },
    Space(5), Text(dates,"muted") }
end
