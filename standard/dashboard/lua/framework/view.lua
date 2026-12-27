-- Loading a view returns its input bindings. Rendering receives their
-- actual values, as strings, without generating or evaluating source.
local function View(inputs, render)
  return function(...)
    if select("#", ...) == 0 then return inputs end
    return render(...)
  end
end

local function State(name)
  return Row { channel=name }
end

local function Measure(source, columns)
  return Row { source=source, column=columns }
end

local function Width()
  return Row { viewport="width" }
end
