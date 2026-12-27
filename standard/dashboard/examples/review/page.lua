-- Requires framework/view. Both totals are measured over the same live
-- selection as Reports. The result changes when a row is toggled.
local function Review(goal, limit, width)
  local left = tonumber(limit) - tonumber(goal)
  local gap = 12
  if tonumber(width) >= 600 then gap = 24 end
  return Column { port="pages", gap=gap,
    Text("Selection review","brand"),
    Column { padding=18, radius=12, outline="border", gap=8,
      Text("Unused allowance","medium"), Text(left,"large"),
      Text(goal .. " of " .. limit,"muted") },
    Column { source="selection", gap=10,
      Row { gap=12, Row {column=1}, Row {column=6} } } }
end

return View(Row {port="pages", visible="pageV", active="call",
  Measure("selection",4), Measure("selection",5), Width()}, Review)
