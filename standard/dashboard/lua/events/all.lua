local keys = ""
Action("p", function() keys = "ABCD" end)
return function()
  return Column { channel="month", listen="p", item="ABCD", all=keys }
end
