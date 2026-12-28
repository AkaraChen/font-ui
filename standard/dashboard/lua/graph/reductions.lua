-- Bind the caption to row positions in the active sample window.
-- Either end can move independently of the trace or the peak.
return function(side, length)
  if side then
    local count = tonumber(length)
    if count == 0 then return Column{} end
    local index = 1
    if side == "end" then index = count end
    return Column {active="refs", source="samples", Range(index, index)}
  end
  return Column {
    Row {port="first", active="call", Text("start"), Measure("samples",0)},
    Row {port="last", active="call", Text("end"), Measure("samples",0)},
    Column {port="busiest", source="samples", selectBy="highest", column="23"}
  }
end
