-- Demand -1 is an assigned width, 0 an unconstrained group, 1 a row
-- measuring its fixed children, 2 an intrinsic measurement of all items.
return function(demand, row, fixed, flexible, tracks)
  local intrinsic = demand == "2" or (demand == "1" and flexible == "0")
  if fixed == "1" then intrinsic = false end
  if flexible == "1" and demand ~= "-1" and not intrinsic then
    return Column {Row {active="defer"}}
  end
  local nextDemand = 0
  if row == "1" then nextDemand = 1 end
  if intrinsic then nextDemand = 2 end
  local collect = Row {active="children", Row {active="attach"}}
  if tracks == "1" then collect = Row {active="tracks"} end
  return Column {collect, Row {active="descend", item="forward", initial=nextDemand, Row {active="measure"}},
    Row {active="natural", initial=nextDemand}}
end
