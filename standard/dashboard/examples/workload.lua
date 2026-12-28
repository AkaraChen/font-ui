-- The same chart of target and limit for the visible project documents.
-- The "x" callback changes projects, including the peak and axis labels.
local function Workload(id, size)
  return Chart(id, size, {
    samples="projects", peak="capacity", maximum="5", label=4, spacing=96,
    curve=2, guides=3, grid="tint",
    first=Level("4", "graphite", "ink"),
    second=Level("5", "silver", "mutedPaint")
  })
end
return Workload("workload", "160")
