-- A list of closed intervals in source order. Slots may be repeated,
-- omitted or rearranged without copying the rows or their callbacks.
local function Range(first, last)
  return Row {column=first, high=last}
end

local function Selected(source, keys, selected)
  local result = {active="refs", source=source}
  if #selected == 0 then return Column(result) end
  -- Emit one reference per consecutive run, including for a set
  -- selected out of order. Flush before skips or reverse steps.
  local first, last
  for i = 1, #keys do
    if string.find(selected, string.sub(keys, i, i), 1, true) then
      if last and last + 1 ~= i then
        result[#result + 1] = Range(first, last)
        first = nil
      end
      if not first then first = i end
      last = i
    end
  end
  if first then result[#result + 1] = Range(first, last) end
  return Column(result)
end
