local function Dot(state)
  if state == "Done" then return Column {wide=8, high=8, radius=4, fill="ink"} end
  if state == "In review" then return Column {wide=8, high=8, radius=4, fill="accent"} end
  return Column {wide=8, high=8, radius=4, fill="paper", outline="accent"}
end
local function Badge(state)
  return Row { port="status", gap=6, px=8, py=3, radius=11, outline="border",
    Dot(state), Text(state,"badge") }
end
return View(Row {port="status", active="call", Row {column=3}}, Badge)
