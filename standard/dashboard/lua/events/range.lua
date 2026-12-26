local span = ""
Action("n", function() span = "n" end)
Action("t", function() span = "t" end)
Action("w", function() span = "w" end)
return function()
  return Column { channel="range", initial="n", listen="ntw", choose=span }
end
