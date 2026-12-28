-- Chart consumes references to immutable relations. Each metric is a
-- list of additive columns within one sample. The peak relation sets
-- the scale. The horizontal labels are ordinary layout children.
local function Level(columns, fill, stroke)
  return Column {column=columns, swatch=fill, stroke=stroke}
end

local function Chart(id, size, spec)
  local paint = id .. "Layers"
  return function(stage)
    if stage then return Layers(stage, tonumber(size), spec.guides, spec.curve) end
    return Column {
      Column {port=id, gap=10,
        Column { active="levels", series=spec.samples, high=size,
          source=spec.peak, column=spec.maximum, swatch=spec.grid, inset=paint,
          spec.first, spec.second },
        Row {source=spec.samples, column=spec.label, axis=spec.spacing, Text("","small")} },
      Row {port=paint, active="call", Text("0")} }
  end
end
