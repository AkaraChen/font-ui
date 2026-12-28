-- The projection primitive returns a slot, an individual field reference,
-- or a descriptor of the input and output vectors for a join.
return function(target, input, field)
  if target == "0" then return Column{} end
  if target == "1" then
    return Column {Row {active="slot", Row {active="attach"}}}
  end
  if target == "2" then return Column {Row {active="cell", column=tonumber(field)+1}} end
  if input == "0" then return Column {Row {active="append"}} end
  local read = Row {active="query", item="source"}
  if input == "2" then read = Row {active="parent"} end
  if field == "-1" then
    return Column {read, Row {active="instances"}, Row {active="append"}}
  end
  if field == "-3" then
    return Column {read, Row {active="query", item="series"},
      Row {active="layers", Row {active="resolve"}, Row {active="layer"}},
      Row {active="join", item="layers"}, Row {active="append"}}
  end
  return Column {read, Row {active="join", item="children"}, Row {active="append"}}
end
