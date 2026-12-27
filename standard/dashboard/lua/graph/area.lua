local function Plot(id, size)
  local style = {curve=1, guides=5}
  local paint = id .. "Layers"
  return function(stage)
    if stage then return Layers(stage, tonumber(size), style.guides, style.curve) end
    return Column {
      Column {port=id, gap=10,
        Column { series="samples", high=size, source="busiest", column="23",
          cap=6, swatch="tint", inset=paint,
          Column {column=2, swatch="graphite", stroke="ink"},
          Column {column=3, swatch="silver", stroke="mutedPaint"} },
        Row {source="samples", column=1, axis=76, Text("","small")} },
      Row {port=paint, active="call", Text("0")} }
  end
end
