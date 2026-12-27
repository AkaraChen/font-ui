local function Bar(w, content)
  return Column { wide=w, fill="panel", stretch=1, Column { slot=content } }
end

local function Sidebar(width, mode)
  local compact = tonumber(width) < 720
  local icon = string.find(mode, "s", 1, true)
  if compact and not string.find(mode, "m", 1, true) then return Column{} end
  local bar = Bar("248", "expanded")
  if compact or icon then bar = Bar(56, "compact") end
  return Row { port="rail", stretch=1, bar, Column {wide=1, stretch=1, fill="border"} }
end

return View(Row { port="rail", active="call", Width(), State("rail") }, Sidebar)
