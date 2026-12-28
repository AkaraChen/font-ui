return function()
  return Column {
    Row {port="capacity", source="projects", selectBy="highest", column=5},
    Column {port="pages", visible="page0", gap=16,
      Row {Text("Document workload","brand"), Space(),
        Row {onClick="x", label="Toggle completed", padding=12, outline="border",
          Text("Toggle completed","medium")} },
      Column {padding=16, slot="workload"},
      Column {source="projects", Row {gap=8, Row {column=7}, Row {column=1},
        Row {column=8}, Row {column=9}}} }
  }
end
