-- A list of closed intervals in source order. Slots may be repeated,
-- omitted or rearranged without copying the rows or their callbacks.
local function Range(first, last)
  return Row {column=first, high=last}
end

local function Selected(source, keys, selected)
  local result = {active="refs", source=source}
  if #selected == 0 then return Column(result) end
  if selected == keys then
    result[1] = Range(1, #keys)
    return Column(result)
  end
  for i = 1, #keys do
    if string.find(selected, string.sub(keys, i, i), 1, true) then
      result[#result + 1] = Range(i, i)
    end
  end
  return Column(result)
end
