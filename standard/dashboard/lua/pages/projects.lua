return function()
  return Column { port="pages", visible="page3", gap=16,
    Row { Text("Proposal / ","brand"),
      Row {source="complete", summary="number", column=0, Text("","brand")}, Text(" of ","brand"),
      Row {source="entries", summary="number", column=0, Text("","brand")}, Text(" complete","brand") },
    Row {
      Row {onClick="x", px=14, high=44, radius=8, fill="ink",
        Row {visible="filterx", Text("Show all","inverse")},
        Row {hidden="filterx", Text("Hide completed","inverse")} }
    },
    Column {source="projects", gap=14, Column {slot="digest"}}
  }
end
