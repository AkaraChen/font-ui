return function()
  return Column { port="pages", visible="page2", gap=16,
    Column {slot="visitors"},
    Column {grid="184", gap=12,
      Column {padding=18, radius=12, outline="border", gap=6, Text("Daily average","muted"),
        Row {source="samples", summary="number", column="23", divisor=0, Text("","large")} },
      Column {padding=18, radius=12, outline="border", gap=6,
        Row {source="busiest", Row {labelFrom=1, Text("Busiest day / ","muted")}},
        Row {source="busiest", summary="number", column="23", Text("","large")} },
      Column {slot="share"}
    } }
end
