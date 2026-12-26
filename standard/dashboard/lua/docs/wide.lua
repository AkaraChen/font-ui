return function()
  return Column { port="lines", above="800", source="entries", gap=1,
    Row { px=6, py=4, rowFill=1, Row {column=7},
      Row {grow=1, gap=10,
        Column {grow=1, Row {column=1}},
        Row {wide=106, Row {column=2}}, Row {wide=116, Row {slot="status"}},
        Row {wide=54, Space(), Row {column=4}}, Row {wide=54, Space(), Row {column=5}},
        Space(8), Row {wide="158", Row {column=6}} } } }
end
