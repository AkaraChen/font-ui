-- Each callback receives just the previous value and the new action.
-- Empty state can also be updated through the original Action port.
local function Selection(name, keys, listen, all, initial)
  local tapped
  for i = 1, #listen do
    local key = string.sub(listen, i, i)
    Action(key, function() tapped = key end)
  end

  local function toggle(set, key)
    if key == all then
      if #set == #keys then return "" else return keys end
    end
    local i = string.find(set, key, 1, true)
    if i then return string.sub(set, 1, i-1) .. string.sub(set, i+1) end
    return key .. set
  end

  return function(prior, key)
    local selected = initial
    if key then selected = toggle(prior, key)
    elseif tapped then selected = toggle("", tapped) end
    local state = "Mixed"
    if #selected == 0 then state = "Empty"
    elseif #selected == #keys then state = "Full" end
    return Column { channel=name, listen=listen, initial=selected,
      dataKey=selected, tag=state }
  end
end
