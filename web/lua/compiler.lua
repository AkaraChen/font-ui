-- Lua evaluates factories and the render tree. Only PRINT and ADD reach GSUB.
local function Button(props)
  assert(type(props.onClick) == "function", "Button needs onClick")
  return {props}
end

local function Column(children)
  local rows = {}
  for _, child in ipairs(children) do
    for _, row in ipairs(child) do
      rows[#rows + 1] = row
      assert(#rows <= 4, "at most four buttons")
    end
  end
  return rows
end

local function bounded(n, max)
  assert(math.type(n) == "integer" and n >= 0 and n <= max, "expected integer in 0.." .. max)
  return n
end

local function text(s)
  assert(type(s) == "string" and not s:find("[^ -~]"), "expected printable ASCII")
  return s
end

-- Keep prefix and suffix distinct even for repeated digits in the literal.
local symbol = {}
function symbol.__concat(a, b)
  local left = getmetatable(a) == symbol
  local ref = left and a or b
  return setmetatable({
    cell = ref.cell,
    prefix = left and ref.prefix or text(a) .. ref.prefix,
    suffix = left and ref.suffix .. text(b) or ref.suffix
  }, symbol)
end

local function read(fn, index)
  local _, value = debug.getupvalue(fn, index)
  return value
end

local function inspect(fn, decode)
  local target, operand, literal = decode(fn)
  local value = literal or read(fn, operand)
  return {
    fn = fn, index = target, id = debug.upvalueid(fn, target),
    step = bounded(value, 9),
    operand = operand and debug.upvalueid(fn, operand)
  }
end

local function encode(id, label)
  assert(getmetatable(label) == symbol, "label must concatenate one captured state variable")
  assert(#label.prefix + #label.suffix <= 61, "label exceeds 64 characters")
  local cell = label.cell
  local function quote(s) return (s:gsub('[\\"]', '\\%0')) end
  return string.format(
    '{"id":"%s","label":["%s",{"initial":%d,"add":[%s]},"%s"]}',
    id, quote(label.prefix), cell.initial, table.concat(cell.add, ","), quote(label.suffix))
end

return function(source, vm)
  -- A component cannot replace the instruction hook or run unobserved
  -- render code in another thread. Only the compiler gets debug access.
  local env = {
    Button = Button, Column = Column, assert = assert, error = error,
    ipairs = ipairs, pairs = pairs, select = select, type = type,
    tonumber = tonumber, tostring = tostring, math = math, string = string,
    table = table, utf8 = utf8, _VERSION = _VERSION
  }
  local chunk = assert(load(source, "@components.lua", "t", env))
  local render = chunk()
  assert(type(render) == "function", "expected a root render function")

  -- First pass discovers shared upvalues by identity, not by name or initial value.
  local rows, cells, writes = render(), {}, {}
  assert(#rows >= 1 and #rows <= 4, "expected 1..4 buttons")
  for i, row in ipairs(rows) do
    local op = inspect(row.onClick, vm.decode)
    writes[i] = op
    local initial = bounded(read(op.fn, op.index), 99)
    local cell = cells[op.id] or {initial = initial, add = {0, 0, 0, 0}}
    cell.add[i] = op.step
    cells[op.id] = cell
  end

  -- A second pure render with symbolic reads locates the dynamic output slots.
  -- No click is run, and no sequence of possible UI states is enumerated.
  for _, op in ipairs(writes) do
    assert(not cells[op.operand], "a step must be immutable")
    debug.setupvalue(op.fn, op.index, setmetatable({
      cell = cells[op.id], prefix = "", suffix = ""
    }, symbol))
  end
  local output, program = vm.render(render, symbol, symbol.__concat), {}
  assert(#output == #rows, "render tree must be static")
  for i, row in ipairs(output) do
    local op = inspect(row.onClick, vm.decode)
    assert(op.id == writes[i].id and op.step == writes[i].step, "unstable callback binding")
    local label = row.label
    program[i] = encode(string.char(64 + i), label)
    assert(rows[i].label == label.prefix .. label.cell.initial .. label.suffix, "unstable label")
  end
  return "[" .. table.concat(program, ",\n ") .. "]"
end
