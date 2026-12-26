return function()
  return Column {
    Row {port="all", visible="pickEmpty", wide=18, high=18, radius=5, outline="accent", fill="paper"},
    Row {port="all", visible="pickMixed", wide=18, high=18, radius=5, fill="ink",
      Space(), Column {wide=10, high=2, fill="paper", radius=1}, Space()},
    Row {port="all", visible="pickFull", wide=18, high=18, radius=5, fill="ink",
      Space(), Text("X","inverse"), Space()},
    Row {port="head", high=46, px=6,
      Row {onClick="u", label="All documents", high=44, px=13, gap=9,
        Row {slot="all"}, Row {slot="caption"} }, Row {slot="columns"} }
  }
end
