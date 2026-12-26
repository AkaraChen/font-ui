return function()
  return Column { port="header",
    Row { high=56, px=5, gap=4,
      Row { slot="toggleRail" },
      Column { above="275", wide=1, high=16, fill="border" },
      Row { grow=1, Row { slot="titles" } },
      Row { visible="pageBack", onClick="r", label="Back", px=9, high=36, radius=8,
        outline="border", Text("Back","medium") },
      Row { slot="actions" }
    },
    Column { high=1, fill="border" }
  }
end
