local span = "n"
Action("n", function() span = "n" end)
Action("t", function() span = "t" end)
Action("w", function() span = "w" end)
return function()
  return Column { channel="range", listen="ntw", initial="", dataKey=span }
end
