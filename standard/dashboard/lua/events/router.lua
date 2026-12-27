-- A shortcut can target any page. Only Lua sees the stack convention.
local function Router(listen, shortcuts)
  local tapped
  for i = 1, #listen do
    local k = string.sub(listen, i, i)
    Action(k, function() tapped = k end)
  end
  -- Use the actual registered key even when pairs produces an interned
  -- field name. The declaration order has no routing significance.
  for key in pairs(shortcuts) do
    local action = Action(key, function() tapped = key end)
    listen = listen .. action
  end
  local function navigate(stack, key)
    if key == "r" then
      if #stack > 1 then return string.sub(stack, 2) end
      return stack
    end
    local page = shortcuts[key] or key
    if string.sub(stack, 1, 1) == page then return stack end
    return page .. stack
  end

  return function(prior, key)
    local stack = "0"
    if key then stack = navigate(prior, key)
    elseif tapped then stack = navigate(stack, tapped) end
    local signal = ""
    if #stack > 1 then signal = "Back" end
    return Column { channel="page", listen=listen, initial=stack,
      dataKey=string.sub(stack, 1, 1), tag=signal, label=stack }
  end
end
