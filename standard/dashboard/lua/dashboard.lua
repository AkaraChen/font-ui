return function()
  return Column {
    Row { port="actions", visible="page0", slot="period" },
    Row { port="actions", visible="page8", slot="period" },
    Column { port="pages", visible="page0", gap=24,
      Column { slot="metrics" }, Column { slot="visitors" }, Column { slot="documents" } },
    Column { port="metrics", grid="262", gap=16, Column { slot="cards" } }
  }
end
