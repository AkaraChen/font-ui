local id = ""
Action("s", function() id = "s" end)
Action("m", function() id = "m" end)
return function()
  return Column { channel="rail", listen="sm", toggle=id }
end
