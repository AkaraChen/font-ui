local fillColor, mark = "paper", ", unchecked"
local function off()
  return Row {wide=18, high=18, radius=5, outline="accent", fill="paper"}
end
local function on()
  return Row {wide=18, high=18, radius=5, px=5, fill="ink", Text("X","inverse")}
end
local box = off
Action("Y", function()
  fillColor = "shade"
  mark = ", checked"
  box = on
end)
return function()
  return Row {port="entries", dataKey=key, bind="pick" .. key, fill=fillColor, tag=status,
    Text(name,"medium"), Text(kind,"muted"), Text(status,"badge"), Text(target), Text(limit), Text(owner),
    Row {onClick=key, label=name .. mark, high=44, px=13, box()},
    Text("Target " .. target,"small"), Text("Limit " .. limit,"small"), Text("Reviewer: " .. owner,"small") }
end
