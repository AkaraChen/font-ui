return function()
  return Column { port="expanded", viewport="sticky",
    Column { slot="brandWide" }, Column {high=1, fill="border"},
    Column { padding=9, gap=3,
      Row {high=30, px=11, Text("Home","small")}, Column {slot="homeWide"},
      Space(14), Row {high=30, px=11, Text("Documents","small")}, Column {slot="docsWide"} },
    Space(), Column {slot="accountWide"} }
end
