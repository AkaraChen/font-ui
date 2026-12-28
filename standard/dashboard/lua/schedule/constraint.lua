-- A flexible item can only be expanded after its parent has divided
-- the remaining width. Always finish that measurement before placement.
return function(flexible, same)
  if flexible == "1" and same == "0" then
    return Column {Row {active="measure"}, Row {active="grant"}}
  end
  return Column {Row {active="grant"}}
end
