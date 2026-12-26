return function()
  return Column {
    Column {port="pages", visible="page5", Column {slot="documents"}},
    Column {port="documents", gap=12,
      Row { Text("Documents","brand"), Space(), Row {slot="counter"} },
      Column { outline="border", fill="tint", radius=10, padding=1,
        Column {slot="head"}, Column {slot="lines"} },
      Row {below="800", Row {slot="counter"} } },
    Row {port="counter",
      Row {source="selection", summary="count", Text("","medium")},
      Text(" of ","medium"), Row {source="entries", summary="count", Text("","medium")},
      Text(" selected","medium") }
  }
end
