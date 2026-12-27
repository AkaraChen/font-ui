-- Metrics refer to the unplaced suffix. Preserve words when possible,
-- but always consume a glyph, even in a column narrower than one letter.
local function Line(start, fits, space, length, top, leading, baseline)
  local first = tonumber(start)
  local stop = first + math.max(1, tonumber(fits))
  local after = stop
  if stop < tonumber(length) and tonumber(space) > 0 then
    stop = first + tonumber(space)
    after = stop + 1
  end
  local y = tonumber(top)
  return Row { column=first, inset=stop, initial=after,
    shift=y + tonumber(baseline), high=y + tonumber(leading) }
end
