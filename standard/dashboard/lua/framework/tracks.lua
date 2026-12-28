-- Each column owns one unit. Give the last column the remaining
-- units, if any. Row references keep their original reading order.
local function Tracks(port, source, count, cols, gap, extra)
  local units = cols + extra
  local tracks = {port=port, active="tracks", item=source, grid=cols, gap=gap, cap=units}
  local slot = 1
  for i = 1, count do
    local ref = {column=i, inset=slot}
    if extra > 0 and ref.inset == cols then ref.high = units end
    tracks[i] = Row(ref)
    slot = slot + 1
    if slot > cols then slot = 1 end
  end
  return Column(tracks)
end
