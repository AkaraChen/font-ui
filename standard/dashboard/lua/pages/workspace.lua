return function()
  return Column {
    Column {port="pages", visible="page8", gap=16, Text("Monthly performance","brand"),
      Column {slot="metrics"}, Row {slot="meet"}, Row {slot="progressLink"} },
    Column {port="pages", visible="page9", gap=16, Text("m@example.com","muted"),
      Row { Text("My selection (","brand"), Row {source="selection",summary="number", column=0,Text("","brand")},
        Text(")","brand") },
      Row {slot="pickLink"}, Column {source="selection",gap=14, Column {slot="digest"}},
      Row {visible="pickEmpty", Text("No documents","muted")} }
  }
end
