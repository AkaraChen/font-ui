local windows = {}
local function Window(button, days)
  windows[button] = days
end
Window("n",90)
Window("t",30)
Window("w",7)

local function Samples(selected, count)
  local days = math.min(windows[selected], tonumber(count))
  local stop = tonumber(count)
  if days == 0 then return Column{} end
  return Column {active="refs", source="traffic", Range(stop - days + 1, stop)}
end
return View(Row {port="samples", active="call", State("range"), Measure("traffic",0)}, Samples)
