-- Pick the source and measured track for every child. Each row
-- can use a different assignment without changing document order.
local function Tracks(port, source, count, cols, gap)
  local tracks = {port=port, active="tracks", item=source, grid=cols, gap=gap}
  local slot = 1
  for i = 1, count do
    tracks[i] = Row {column=i, inset=slot}
    slot = slot + 1
    if slot > cols then slot = 1 end
  end
  return Column(tracks)
end
