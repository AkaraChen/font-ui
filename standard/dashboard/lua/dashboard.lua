local function Metrics(width, count, tracks)
  local style = {grid="262", gap=16}
  if tracks then
    return Tracks("metrics", "cards", tonumber(count), tonumber(tracks), style.gap)
  end
  local cols = Columns(width, tonumber(count), tonumber(style.grid), style.gap)
  -- Keep the chosen columns. Re-measure only the candidates that fit.
  return Row { active="call", Text("assign"), Measure("cards",0), Text(tostring(cols)) }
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
