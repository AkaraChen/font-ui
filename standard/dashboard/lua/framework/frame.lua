-- Give an icon a larger target without inflating the painted symbol.
-- Coordinates are local to the hit box and independent of page scroll.
local function Place(x, y, width, height, child)
  return Column { inset=x, shift=y, wide=width, high=height, child }
end

local function Target(action, caption, size, symbol, draw)
  local offset = (size - symbol) // 2
  return Column { active="place", wide=size, high=size,
    onClick=action, label=caption,
    Place(offset, offset, symbol, symbol, draw) }
end
