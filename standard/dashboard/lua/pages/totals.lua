local function Stat(name, index)
  return Column {port="totals", padding=18, radius=12, outline="border", gap=6,
    Text(name,"muted"), Row {source="report",column=index,summary="number",Text("","large")} }
end
return function()
  return Column { Stat("Total target",4), Stat("Total limit",5) }
end
