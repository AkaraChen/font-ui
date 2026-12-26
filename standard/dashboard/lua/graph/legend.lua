local function Legend(index, name, color)
  return Row { gap=6, Column {wide=8, high=8, fill=color}, Text(name,"small"),
    Row {source="samples", column=index, summary="sum", Text("","badge")} }
end
return function()
  return Row { port="legend", gap=14, Legend(2,"Desktop","graphite"), Legend(3,"Mobile","silver") }
end
