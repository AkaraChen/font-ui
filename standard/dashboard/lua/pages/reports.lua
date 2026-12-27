local function Reports(width)
  return Column { port="pages", visible="page6", gap=16,
    Row {visible="pickEmpty", Text("All documents","brand")},
    Row {hidden="pickEmpty", Text("Selected documents","brand")},
    Column {grid=Columns(width, 3, 184, 12), gap=12,
      Column {padding=18, radius=12, outline="border", gap=6, Text("Completed","muted"),
        Row { Row {source="finished",summary="number", column=0,Text("","large")}, Text(" / ","large"),
          Row {source="report",summary="number", column=0,Text("","large")} } },
      Column {slot="totals"} },
    Row {slot="edit"},
    Column {source="report", gap=14, Column {slot="digest"}} }
end
return View(Row {port="pages", visible="page6", active="call", Available()}, Reports)
