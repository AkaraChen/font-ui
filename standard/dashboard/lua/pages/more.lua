return function()
  return Column {port="pages", visible="page7", gap=12, Text("Quick links","brand"),
    Row {slot="trends"}, Row {slot="progressLink"}, Row {slot="find"},
    Row {slot="pickLink"}, Row {slot="reportLink"} }
end
