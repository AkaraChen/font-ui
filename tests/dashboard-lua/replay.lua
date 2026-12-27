local stack = "0"
local function navigate(key)
  if key == "r" then
    if #stack > 1 then stack = string.sub(stack, 2) end
  elseif string.sub(stack, 1, 1) ~= key then
    stack = key .. stack
  end
end
local keys = "0123456789r"
for i=1,#keys do
  local k = string.sub(keys, i, i)
  Action(k, function() navigate(k) end)
end
return function()
  return Column { Text(stack) }
end
