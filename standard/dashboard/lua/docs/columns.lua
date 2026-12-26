return function()
  return Column {
    Row {port="caption", below="800", visible="pickFull", Text("Clear all","medium")},
    Row {port="caption", below="800", hidden="pickFull", Text("Select all","medium")},
    Row {port="columns", above="800", grow=1, gap=10,
      Row {grow=1, Text("Document","medium")},
      Row {wide=106, Text("Type","medium")}, Row {wide=116, Text("Status","medium")},
      Row {wide=54, Space(), Text("Target","medium")}, Row {wide=54, Space(), Text("Limit","medium")},
      Space(8), Row {wide="158", Text("Reviewer","medium")} }
  }
end
