-- Map each input row to zero or more output rows. A reference passes
-- the original immutable record to another component without copying it.
local function Keep(match)
  if match then return Column { Row {inset="self"} } end
  return Column {}
end
local function Where(port, source, field)
  return Column { port=port, source=source, active="each", Row {column=field} }
end
