Link("0","0")
Link("1","1")
Link("2","2")
Link("3","3")
Link("4","4")
return function()
  return Column { channel="page", initial="0", listen="01234", push=page }
end
