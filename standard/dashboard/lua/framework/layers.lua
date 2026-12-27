-- Commands refer to a reusable path or to a plane. Strokes and fills
-- can reference the same path at different points in the paint order.
local function Path(index, height, ink, interior)
  return Row {column=index, py=height, px=ink, high=interior}
end

local function Trace(id, source, curve)
  return Row {active="trace", item=id, column=source, curve=curve}
end

local function Layers(stage, height, guides, curve)
  if stage == "paths" then
    return Column {initial="fill", Trace(1,1,curve), Trace(0,0,curve)}
  end
  if stage == "fill" then
    return Column { initial="stroke",
      Path(1,height,0,2), Path(0,height,0,2), Path(-2,0,0,height) }
  end
  if stage == "stroke" then
    return Column { Path(1,height,1,-1), Path(0,height,1,-1) }
  end
  local index = tonumber(stage)
  local nextStage = "paths"
  if index + 1 < guides then nextStage = index + 1 end
  local y = 0
  if guides > 1 then y = height * index // (guides - 1) end
  return Column { initial=nextStage, Path(-1,y,0,1) }
end
