local id = ""
Action("x", function() id = "x" end)
return function()
  return Column { channel="filter", listen="x", toggle=id }
end
