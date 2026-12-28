-- The plot is a service. Header, legend, buttons and spacing belong
-- to the surrounding component, including the compact button order.
local function Heading()
  return Column {gap=8, Column {slot="heading"}, Row {slot="legend"}}
end

return function()
  return Column {port="visitors", outline="border", radius=14, fill="paper",
    Column {above="600", padding=22, gap=16,
      Heading(), Row {Column {slot="choices"}, Space()}, Column {slot="areaLarge"}},
    Column {below="600", padding=14, gap=12,
      Column {slot="choices"}, Heading(), Column {slot="areaSmall"}} }
end
