local function Metrics(width, count)
  local style = {grid="262", gap=16}
  local cols = Columns(width, tonumber(count), tonumber(style.grid), style.gap)
  return Column { port="metrics", grid=cols, gap=style.gap, Column { slot="cards" } }
end

local function Page()
  return Column { port="pages", visible="page0", gap=24,
    Column { slot="metrics" }, Column { slot="visitors" }, Column { slot="documents" } }
end

return View(Column {
  Row { port="actions", visible="page0", slot="period" },
  Row { port="actions", visible="page8", slot="period" },
  Page(),
  Row {port="metrics", active="call", Available(), Measure("cards",0)}
}, Metrics)
