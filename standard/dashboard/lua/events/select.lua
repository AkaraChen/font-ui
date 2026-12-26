local keys = ""
Action("u", function() keys = "cieadbghjk" end)
return function()
  return Column { channel="pick", item="cieadbghjk", listen="u", all=keys }
end
