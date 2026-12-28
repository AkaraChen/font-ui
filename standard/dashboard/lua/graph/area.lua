-- Show desktop traffic and combined traffic against the same peak.
local function Plot(id, size)
  return Chart(id, size, {
    samples="samples", peak="busiest", maximum="23", label=1, spacing=76,
    curve=1, guides=5, grid="tint",
    first=Level("2", "graphite", "ink"),
    second=Level("23", "silver", "mutedPaint")
  })
end
