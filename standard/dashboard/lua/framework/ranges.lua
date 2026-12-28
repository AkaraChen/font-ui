-- A list of closed intervals in source order. Slots may be repeated,
-- omitted or rearranged without copying the rows or their callbacks.
local function Range(first, last)
  return Row {column=first, high=last}
end
