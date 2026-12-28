-- Instantiate the child templates for each row in source order. The
-- continuation is a pair offset; the row itself stays in the relation.
return function(count, templates, start)
  local rows = tonumber(count)
  local width = tonumber(templates)
  local total = rows * width
  local first = tonumber(start)
  local stop = math.min(first + 12, total)
  local tasks = {}
  for i = first, stop - 1 do
    local record = i // width + 1
    local child = i % width + 1
    tasks[#tasks+1] = Row {active="instance", column=child, high=record}
  end
  if stop < total then
    tasks[#tasks+1] = Row {active="instances", initial=stop}
  end
  return Column(tasks)
end
