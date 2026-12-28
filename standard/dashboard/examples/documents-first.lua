local function Section(title, links)
  return Column {gap=3, Row {high=30, px=11, Text(title,"small")}, Column {slot=links}}
end

return function()
  return Column {port="expanded", viewport="sticky",
    Column {slot="brandWide"}, Column {high=1, fill="border"},
    Column {padding=9, gap=14, Section("Documents", "docsWide"), Section("Home", "homeWide")},
    Space(), Column {slot="accountWide"} }
end
