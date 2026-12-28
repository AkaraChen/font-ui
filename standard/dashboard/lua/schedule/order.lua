-- A parent can request a different measurement order without changing
-- the destination index or tab order of a child.
return function(count, direction)
  local tasks = {}
  local n = tonumber(count)
  for i = 1, n do
    local index = i
    if direction == "reverse" then index = n + 1 - i end
    tasks[i] = Row {column=index}
  end
  return Column(tasks)
end
