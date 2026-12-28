-- The font supplies present surfaces. This view chooses the traversal.
return function(surface, hit, chart, line, group)
  local tasks = {}
  if surface == "1" then tasks[#tasks+1] = Row {active="surface"} end
  if hit == "1" then tasks[#tasks+1] = Row {active="hit"} end
  if chart == "1" then tasks[#tasks+1] = Row {active="plot"} end
  if line == "1" then tasks[#tasks+1] = Row {active="line"} end
  if group == "1" then
    tasks[#tasks+1] = Row {active="align", Row {active="begin"},
      Row {active="draw"}, Row {active="end"}}
  end
  tasks[#tasks+1] = Row {active="save"}
  return Column(tasks)
end
