local windows = {}
local function Window(button, days)
  windows[button] = days
end
Window("n",90)
Window("t",30)
Window("w",7)

local function Samples(selected, count)
  local days = math.min(windows[selected], tonumber(count))
  return Column {source="traffic", selectBy="tail", cap=days}
end
return View(Row {port="samples", active="call", State("range"), Measure("traffic",0)}, Samples)
