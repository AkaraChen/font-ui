-- A relation may contain rows, subqueries and per-row Lua predicates.
return function(kind)
  if kind == "each" then
    return Column {Row {active="query", item="source"},
      Row {active="each", Row {active="resolve"}, Row {active="keep"}}}
  end
  if kind == "call" then
    return Column {Row {active="resolve"}, Row {active="relation"}}
  end
  return Column {Row {active="relation"}}
end
