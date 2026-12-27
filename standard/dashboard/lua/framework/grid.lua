-- Balance rows after accounting for the gap on every interior edge.
-- The placement primitive distributes any remainder across these columns.
local function Columns(width, count, minimum, gap)
  if count < 1 then return 1 end
  local fit = (tonumber(width) + gap) // (minimum + gap)
  if fit < 1 then fit = 1 end
  local rows = (count + fit - 1) // fit
  return (count + rows - 1) // rows
end

local function Available()
  return Row { viewport="available" }
end
