local function Window(button, days)
  return Column { port="samples", source="traffic", visible="range" .. button, selectBy="tail", cap=days }
end
return function()
  return Column { Window("n",90), Window("t",30), Window("w",7) }
end
