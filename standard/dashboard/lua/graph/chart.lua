return function()
  return Column { port="visitors", outline="border", shadow="shade", radius=14, fill="paper",
    Column { below="600", padding=14,
      Column { slot="heading" }, Space(13), Column { slot="choices" },
      Space(14), Column {slot="legend"}, Space(16), Column {slot="areaSmall"} },
    Column { above="600", padding=22,
      Row { Column {slot="heading"}, Space(), Column {slot="choices"} },
      Space(14), Column {slot="legend"}, Space(16), Column {slot="areaLarge"} } }
end
