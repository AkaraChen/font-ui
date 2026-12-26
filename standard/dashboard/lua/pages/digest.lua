return function()
  return Column {port="digest", gap=5,
    Row {gap=8, Column { grow=1, Row {column=1} }, Row {above="400", slot="status"} },
    Row {gap=6, Row {column=6}, Text("/","muted"), Row {column=4}, Text("of","muted"), Row {column=5}},
    Row {below="400", Row {slot="status"}} }
end
