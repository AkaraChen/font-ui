local function Counter(seed)
  local count = seed
  return function()
    return Button {
      label = "Value " .. count,
      onClick = function() count = count * 2 end,
    }
  end
end
local a, b = Counter(1), Counter(3)
return function()
  return Column { a(), b() }
end
