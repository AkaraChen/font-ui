return function()
  return Column { port="compact", viewport="sticky",
    Column {slot="brandMini"}, Column {high=1, fill="border"},
    Column { padding=6, gap=3, Column {slot="homeMini"}, Space(14),
      Column {high=1, fill="border"}, Column {slot="docsMini"} },
    Space(), Column {slot="accountMini"} }
end
