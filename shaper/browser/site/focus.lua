-- A keyboard cursor anchored to the bottom centre of the focused target.
return function()
  return Column { width = 24,
    Column { fill = "paper", height = 1 },
    Column { fill = "graphite", height = 3 },
  }
end
