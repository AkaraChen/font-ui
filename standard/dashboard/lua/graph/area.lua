local function Plot(id, size)
  return Column { port=id, gap=10,
    Column { series="samples", high=size, swatch="tint",
      Column { column=2, swatch="graphite", stroke="ink" },
      Column { column=3, swatch="silver", stroke="mutedPaint" } },
    Row { source="samples", column=1, axis=76, Text("","small") } }
end
return function()
  return Column { Plot("areaSmall","144"), Plot("areaLarge","192") }
end
