-- Each level measures exactly the requested columns of a sample.
-- Use "3" instead of "23" to compare Mobile rather than the total.
local function Level(columns, fill, stroke)
  return Column {column=columns, swatch=fill, stroke=stroke}
end

local function Plot(id, size)
  local style = {curve=1, guides=5}
  local paint = id .. "Layers"
  return function(stage)
    if stage then return Layers(stage, tonumber(size), style.guides, style.curve) end
    return Column {
      Column {port=id, gap=10,
        Column { active="levels", series="samples", high=size, source="busiest", column="23",
          cap=6, swatch="tint", inset=paint,
          Level("2", "graphite", "ink"),
          Level("23", "silver", "mutedPaint") },
        Row {source="samples", column=1, axis=76, Text("","small")} },
      Row {port=paint, active="call", Text("0")} }
  end
end
