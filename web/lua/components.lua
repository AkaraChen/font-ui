local function Counter(step)
  local count = 0
  return function()
    return Button {
      label = "Count " .. count,
      onClick = function() count = count + step end
    }
  end
end

local a, b = Counter(1), Counter(5)
return function()
  return Column { a(), b() }
end
