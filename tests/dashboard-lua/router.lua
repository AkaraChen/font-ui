-- A channel reducer takes the previous value and a key, both plain data.
-- Newest page first. Back removes one page, revisiting the top is a no-op.
local function navigate(stack, key)
  if key == "r" then
    if #stack > 1 then return string.sub(stack, 2) end
    return stack
  end
  if string.sub(stack, 1, 1) == key then return stack end
  return key .. stack
end

return function(stack, key)
  return Column { Text(navigate(stack, key)) }
end
