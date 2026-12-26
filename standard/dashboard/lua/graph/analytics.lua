return function()
  return Column { port="pages", visible="page2", gap=16,
    Column {slot="visitors"},
    Column {grid="184", gap=12,
      Column {padding=18, radius=12, outline="border", gap=6, Text("Daily average","muted"),
        Row {source="samples", summary="mean", Text("","large")} },
      Column {padding=18, radius=12, outline="border", gap=6,
        Row {source="samples", column=1, summary="peakLabel", Text("Busiest day / ","muted")},
        Row {source="samples", summary="peak", Text("","large")} },
      Column {padding=18, radius=12, outline="border", gap=6, Text("Mobile share","muted"),
        Row {source="samples", column=3, summary="share", Text("","large")} }
    } }
end
