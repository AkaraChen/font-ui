return function(source, kind, selectBy)
  if source == "0" then return Column {Row {active="literal"}} end
  local take = "copy"
  if kind == "refs" then take = "slice"
  elseif selectBy == "1" then take = "select" end
  return Column {Row {active="query", item="source"}, Row {active=take}}
end
