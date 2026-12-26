local function Plot(id, size)
  return Column { port=id, gap=10,
    Column { series="samples", high=size, source="busiest", column="23", curve=1, guides=5, swatch="tint",
      Column { column=2, swatch="graphite", stroke="ink" },
      Column { column=3, swatch="silver", stroke="mutedPaint" } },
    Row { source="samples", column=1, axis=76, Text("","small") } }
end
