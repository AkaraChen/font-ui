-- Runs in Lua 5.5.1 inside the font. ui.py supplies the metrics and PUA bases.
local program, input, advance, place = ...
local width, height, tape = input:match("^(%d+)x(%d+):(%w*)%s*$")
width, height = tonumber(width), tonumber(height)
assert(width and width > 0 and width <= 32768 and height and height <= 32768, "invalid viewport")

-- Bind once per component instance. Replaying a long interaction never needs
-- to rebuild intermediate layout trees. Keys are independent of visual order.
local handlers = {}
function Action(key, fn)
  assert(key:match("^%w$") and not handlers[key] and type(fn) == "function", "invalid action")
  handlers[key] = fn
  return key
end

function Row(t) t.row = true; return t end
function Column(t) return t end
function Grid(t) assert(t.min > 0); t.grid = true; return t end
function Text(s, style) return { text = s, style = assert(styles[style or "body"]) } end
function Icon(name) return { icon = assert(icons[name]), width = 16, height = 16 } end
function Space(size) return { width = size, height = size, grow = not size } end

local render = program()
for key in tape:gmatch(".") do
  local handler = assert(handlers[key], "unbound event")
  handler()
end
local root = render({ width = width, height = height })

local widths = {}
local function measure(cp)
  local w = widths[cp]
  if not w then w = advance(cp); widths[cp] = w end
  return w
end

local function prepare(node)
  for _, field in ipairs({"px", "py", "width", "height", "gap", "padding", "radius"}) do
    local value = node[field]
    if value then
      assert(math.type(value) == "integer" and value >= 0 and value <= 32768, "invalid dimension")
    end
  end
  node.px = node.px or node.padding or 0
  node.py = node.py or node.padding or 0
  node.gap = node.gap or 0
  local natural = 0
  if node.text then
    assert(not node.text:find("[^ -~]"), "unsupported character")
    for i = 1, #node.text do
      natural = natural + measure(node.style[1] + node.text:byte(i))
    end
    natural = math.ceil(natural / unit)
  else
    for i, child in ipairs(node) do
      prepare(child)
      if node.row then
        natural = natural + child.natural + (i > 1 and node.gap or 0)
      else
        natural = math.max(natural, child.natural)
      end
    end
  end
  node.natural = node.width or natural + 2 * node.px
end

-- Break at a space where possible, or between glyphs in a long token.
local function wrap(node, available)
  local s, lines = node.text, {}
  local start, last, total = 1, nil, 0
  for i = 1, #s do
    local c = s:byte(i)
    if c == 32 then last = i end
    total = total + measure(node.style[1] + c)
    if total > available * unit and i > start then
      local stop = last or i
      lines[#lines+1] = s:sub(start, stop-1)
      start, last, total = last and stop+1 or i, nil, 0
      for j = start, i do total = total + measure(node.style[1]+s:byte(j)) end
    end
  end
  if start <= #s then lines[#lines+1] = s:sub(start) end
  node.lines = lines
  return #lines * node.style[2]
end

local function arrange(node, x, y, w)
  node.x, node.y, node.w = x, y, w
  local px, py, gap = node.px, node.py, node.gap
  local inner, h = w-2*px, 0
  if node.text then
    h = wrap(node, inner)
  elseif node.row then
    local free, flex = inner - math.max(0, #node-1)*gap, 0
    for _, child in ipairs(node) do
      if child.grow then flex = flex+1 else free = free-child.natural end
    end
    local left = px
    for _, child in ipairs(node) do
      local cw = child.natural
      if free < 0 and child.text and not child.grow then
        local shrink = math.min(-free, cw)
        cw, free = cw-shrink, free+shrink
      end
      if child.grow then
        cw = math.max(0, free//flex)
        free, flex = free-cw, flex-1
      end
      arrange(child, left, py, cw)
      left, h = left+cw+gap, math.max(h,child.h)
    end
  elseif node.grid then
    local cols = math.max(1, math.min(node.max or #node, #node, (inner+gap)//(node.min+gap)))
    if node.balance and #node > cols then
      cols = math.ceil(#node / math.ceil(#node/cols))
    end
    for i = 1, #node, cols do
      local tallest = 0
      for j = i, math.min(#node,i+cols-1) do
        local left = (inner+gap)*(j-i)//cols
        local right = (inner+gap)*(j-i+1)//cols - gap
        arrange(node[j], px+left, py+h, right-left)
        tallest = math.max(tallest, node[j].h)
      end
      for j = i, math.min(#node,i+cols-1) do node[j].h = tallest end
      h = h + tallest + (i+cols <= #node and gap or 0)
    end
  else
    for i, child in ipairs(node) do
      if i > 1 then h = h+gap end
      arrange(child, px, py+h, child.width or inner)
      h = h + child.h
    end
  end
  node.h = math.max(node.height or 0, h + 2*py)
  node.content = h
end

-- Rectangular glyphs for each pair of powers of two up to 1024 px, then
-- four quarter discs per radius. The compositor only translates outlines.
-- Opaque fills allow two overlapping tiles for any span below 2048px.
local spans = {}
local function split(n)
  if spans[n] then return spans[n] end
  local pieces, start = {}, 0
  while start < n do
    local i = 10
    while i > 0 and (1 << i) > n-start do i = i-1 end
    local size = 1 << i
    pieces[#pieces+1] = { start, i }
    start = start+size
    if start < n and n-start < size then
      pieces[#pieces+1] = { n-size, i }
      break
    end
  end
  spans[n] = pieces
  return pieces
end

local function rectangle(base, x, y, w, h, key)
  local vertical = split(h)
  for _, a in ipairs(split(w)) do
    for _, b in ipairs(vertical) do
      place(base + 11*a[2]+b[2], (x+a[1])*unit, -(y+b[1])*unit, key)
    end
  end
end

local function surface(color, x, y, w, h, r, key)
  local base = assert(paints[color], "unknown paint")
  r = math.max(0, math.min(16, r, w//2, h//2))
  if r == 0 then return rectangle(base, x, y, w, h, key) end
  rectangle(base, x+r, y, w-2*r, h, key)
  rectangle(base, x, y+r, r, h-2*r, key)
  rectangle(base, x+w-r, y+r, r, h-2*r, key)
  local cp = base + 121 + 4*(r-1)
  place(cp,   (x+w-r)*unit, -(y+h-r)*unit, key)
  place(cp+1, (x+r)*unit,   -(y+h-r)*unit, key)
  place(cp+2, (x+r)*unit,   -(y+r)*unit, key)
  place(cp+3, (x+w-r)*unit, -(y+r)*unit, key)
end

local visible = {}
local function paint(node, left, top, key)
  local x,y,w,h = left+node.x, top+node.y, node.w, node.h
  local r = node.radius or 0
  if node.shadow then surface("shade",x,y+2,w,h,r,key) end
  if node.onClick then
    local action = node.onClick
    assert(key == 0 and handlers[action] and not visible[action], "nested or duplicate target")
    visible[action] = true
    key = action:byte()
    local name = assert(node.label, "action needs a label")
    -- Zero-ink marker records carry the accessible name of the next group.
    for i = 1, #name do place(marker, name:byte(i), 0, key) end
  end
  if node.border then
    surface(node.border,x,y,w,h,r,key)
    surface(node.fill or "paper",x+1,y+1,w-2,h-2,r-1,key)
  elseif node.fill then
    surface(node.fill,x,y,w,h,r,key)
  end
  if node.icon then
    place(node.icon,x*unit,-y*unit,key)
  elseif node.text then
    local offset, lineHeight, baseline = table.unpack(node.style)
    for i,line in ipairs(node.lines) do
      local dx, dy = x*unit, -(y+baseline+(i-1)*lineHeight)*unit
      for j = 1, #line do
        local cp = offset + line:byte(j)
        place(cp, dx, dy, key)
        dx = dx + measure(cp)
      end
    end
  else
    local extra, shift = h - 2*node.py - node.content, 0
    for _, child in ipairs(node) do
      if node.row then
        if child.stretch then child.h = h-2*node.py
        else child.y = (h-child.h)//2 end
      end
      local grow = not node.grid and not node.row and child.grow and extra or 0
      child.h = child.h + grow
      paint(child, x, y+shift, key)
      shift, extra = shift+grow, extra-grow
    end
  end
end

prepare(root)
arrange(root,0,0,width)
root.h = math.max(root.h,height)
place(marker,width*unit,-root.h*unit,0)
paint(root,0,0,0)
