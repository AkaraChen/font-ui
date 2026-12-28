local function Counter(key, name, step)
  local n = 0
  local tap = Action(key, function()
    if n == step then
      n = 0
    else
      n = n + step
    end
  end)
  return function()
    return Row {
      onClick = tap, label = name .. " " .. n,
      padding = 16, radius = 10, fill = "tint",
      Text(name, "medium"), Space(), Text(tostring(n), "large")
    }
  end
end

local a = Counter("A", "Stars", 1)
local b = Counter("B", "Votes", 5)
return function()
  return Column { padding = 20, gap = 12, a(), b() }
end
