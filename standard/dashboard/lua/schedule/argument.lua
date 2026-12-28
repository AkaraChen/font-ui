return function(relation)
  if relation == "1" then
    return Column {Row {active="query", item="source"}, Row {active="value"}}
  end
  return Column {Row {active="value"}}
end
