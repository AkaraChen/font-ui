local undo = 0
Action("r", function() undo = 1 end)
return function()
  return Column { channel="page", initial="0", listen="r", pop=undo }
end
