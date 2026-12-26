local function Legend(index, name, color)
  local caption = Text(name,"small")
  local count = Row {source="samples", column=index, summary="number", Text("","badge")}
  return Row { gap=6, Column {wide=8, high=8, fill=color},
    Row {above="240", gap=6, caption, count},
    Column {below="240", caption, count} }
end
