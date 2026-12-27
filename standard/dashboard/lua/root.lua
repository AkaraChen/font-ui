return function(start, ...)
  if start then return Line(start, ...) end
  return Row { active="wrap", viewport=1, fill="paper", swatch="accent",
    Column { slot="rail" },
    Column { grow=1, stretch=1,
      Column { slot="header" },
      Column { above="480", padding=24, Column { slot="pages" } },
      Column { below="480", padding=12, Column { slot="pages" } }
    }
  }
end
