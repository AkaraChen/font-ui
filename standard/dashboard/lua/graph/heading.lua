local function Date(which)
  return Row { source="samples", column=1, summary=which, Text("","muted") }
end
return function()
  return Column {
    Row {port="legend", gap=14, Row {slot="keys"}},
    Column { port="heading", gap=3, Text("Total Visitors","brand"),
      Row { Date("first"), Text(" - ","muted"), Date("last") } },
    Row { port="choices", padding=3, gap=2, radius=9, fill="tint", Row {slot="ranges"} }
  }
end
