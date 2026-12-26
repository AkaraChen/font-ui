return function()
  return Column { port="lines", below="800", source="entries", gap=1,
    Row { px=6, py=12, rowFill=1, Row {column=7},
      Column {grow=1, gap=5,
        Row {column=1},
        Row {above="200", gap=8, Row {column=2}, Row {slot="status"} },
        Column {below="200", gap=5, Row {column=2}, Row { Row {slot="status"} } },
        Row {gap=14, Row {column=8}, Row {column=9}}, Row {column=10} } } }
end
