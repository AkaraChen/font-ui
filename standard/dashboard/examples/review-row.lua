-- Keep the source row intact. Stack the two limits and attach the
-- original selection callback to a trailing, vertically centred cell.
local function Details()
  return Column {grow=1, gap=5,
    Row {column=1}, Row {column=10},
    Row {gap=8, Row {column=2}, Row {slot="status"}},
    Column {gap=3, Row {column=8}, Row {column=9}} }
end

return function()
  return Column {port="lines", below="800", source="entries", gap=1,
    Row {px=6, py=12, rowFill=1, Details(), Row {column=7}} }
end
