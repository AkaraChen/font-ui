-- Resolve a grant against the measurements taken earlier. A fixed
-- rectangle and a track vector already have their horizontal bounds.
return function(kind, text, axis, changed, row, grid, overflow)
  if changed == "1" then
    return Column {Row {active="fresh"}, Row {active="measure"}, Row {active="grant"}}
  end
  if text == "1" then
    if overflow == "1" then return Column {Row {active="typeset", item="wrap"}} end
    return Column {Row {active="typeset"}}
  end
  if kind == "place" then
    return Column {Row {active="rectangles", Row {active="grant"}}}
  end
  local mode = "column"
  if row == "1" then mode = "row" end
  if grid == "1" then mode = "grid" end
  if kind == "tracks" then mode = "tracks" end
  local distribute = Row {active="distribute", item=mode, Row {active="constraint"}}
  if axis == "1" then
    return Column {distribute, Row {active="ticks", Row {active="grant"}}, Row {active="height"}}
  end
  return Column {distribute, Row {active="height"}}
end
