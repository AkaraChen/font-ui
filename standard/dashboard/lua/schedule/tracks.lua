-- Remove hidden candidates, then call the original component again at
-- the same column count. The child's own plan supplies the new lanes.
return function(hidden, bound)
  if hidden == "1" and bound == "1" then
    return Column {Row {active="survivors", Row {active="resolve"}, Row {active="replan"}}}
  end
  if hidden == "start" then
    return Column {Row {active="lanes", Row {active="lane"}, Row {active="attach"},
      Row {active="accept"}}, Row {active="fitted"}}
  end
  return Column {Row {active="retain"}}
end
