-- Only this file changes when a page or its data changes.
local metrics = {
  { "Total Revenue",
    { "$1,250.00", "+12.5%", "Trending up this month" },
    { "$1,111.11", "-3.8%", "Revenue dipped slightly" } },
  { "New Customers",
    { "1,234", "-20%", "Acquisition slowed" },
    { "1,543", "+8.1%", "More signups" } },
  { "Active Accounts",
    { "45,678", "+12.5%", "Strong user retention" },
    { "40,603", "+5.2%", "Steady account growth" } },
  { "Growth Rate",
    { "4.5%", "+4.5%", "Growth above target" },
    { "4.3%", "-2.3%", "Growth below target" } },
}

-- Consecutive days, oldest first. Each row is {date, desktop, mobile}.
local visits = {
  {"Oct 1", 218, 150}, {"Oct 2", 190, 160}, {"Oct 3", 286, 204},
  {"Oct 4", 345, 263}, {"Oct 5", 184, 142}, {"Oct 6", 123, 108},
  {"Oct 7", 273, 194}, {"Oct 8", 420, 294}, {"Oct 9", 312, 271},
  {"Oct 10", 191, 232}, {"Oct 11", 356, 264}, {"Oct 12", 287, 207},
  {"Oct 13", 144, 126}, {"Oct 14", 196, 179}, {"Oct 15", 350, 301},
  {"Oct 16", 446, 363}, {"Oct 17", 372, 273}, {"Oct 18", 238, 193},
  {"Oct 19", 170, 109}, {"Oct 20", 212, 160}, {"Oct 21", 375, 287},
  {"Oct 22", 289, 260}, {"Oct 23", 195, 175}, {"Oct 24", 329, 323},
  {"Oct 25", 423, 358}, {"Oct 26", 270, 245}, {"Oct 27", 175, 130},
  {"Oct 28", 243, 145}, {"Oct 29", 392, 290}, {"Oct 30", 349, 348},
  {"Oct 31", 227, 236}, {"Nov 1", 275, 230}, {"Nov 2", 146, 161},
  {"Nov 3", 123, 91}, {"Nov 4", 267, 213}, {"Nov 5", 371, 273},
  {"Nov 6", 338, 283}, {"Nov 7", 396, 304}, {"Nov 8", 278, 201},
  {"Nov 9", 187, 176}, {"Nov 10", 158, 95}, {"Nov 11", 326, 239},
  {"Nov 12", 497, 399}, {"Nov 13", 311, 275}, {"Nov 14", 215, 187},
  {"Nov 15", 280, 223}, {"Nov 16", 202, 180}, {"Nov 17", 195, 102},
  {"Nov 18", 350, 268}, {"Nov 19", 429, 289}, {"Nov 20", 219, 205},
  {"Nov 21", 350, 239}, {"Nov 22", 478, 358}, {"Nov 23", 249, 259},
  {"Nov 24", 142, 129}, {"Nov 25", 267, 215}, {"Nov 26", 356, 323},
  {"Nov 27", 209, 147}, {"Nov 28", 323, 236}, {"Nov 29", 408, 363},
  {"Nov 30", 295, 270}, {"Dec 1", 206, 164}, {"Dec 2", 314, 233},
  {"Dec 3", 410, 340}, {"Dec 4", 305, 306}, {"Dec 5", 193, 159},
  {"Dec 6", 238, 215}, {"Dec 7", 126, 117}, {"Dec 8", 172, 148},
  {"Dec 9", 318, 223}, {"Dec 10", 382, 340}, {"Dec 11", 249, 247},
  {"Dec 12", 181, 177}, {"Dec 13", 343, 268}, {"Dec 14", 283, 191},
  {"Dec 15", 152, 109}, {"Dec 16", 291, 208}, {"Dec 17", 441, 380},
  {"Dec 18", 340, 255}, {"Dec 19", 188, 206}, {"Dec 20", 258, 190},
  {"Dec 21", 186, 168}, {"Dec 22", 155, 110}, {"Dec 23", 295, 212},
  {"Dec 24", 347, 306}, {"Dec 25", 398, 353}, {"Dec 26", 193, 139},
  {"Dec 27", 137, 110}, {"Dec 28", 318, 259}, {"Dec 29", 392, 328},
  {"Dec 30", 232, 179}, {"Dec 31", 355, 261},
}

local function thousands(n)
  local s = tostring(n)
  while true do
    local formatted, count = s:gsub("^(%d+)(%d%d%d)", "%1,%2")
    if count == 0 then return s end
    s = formatted
  end
end

local function Visitors(rows, keys)
  local ranges, active, actions = {90, 30, 7}, 90, {}
  for i, days in ipairs(ranges) do
    actions[i] = Action(keys:sub(i,i), function() active = days end)
  end

  return function(width)
    local compact = width < 600
    local padding = compact and 14 or 22
    local inner = width-2*padding
    local first = math.max(1, #rows-active+1)
    local desktop = { fill = "graphite", stroke = "ink" }
    local mobile = { fill = "silver", stroke = "muted" }
    local desktopTotal, mobileTotal = 0, 0
    for i = first, #rows do
      local _, d, m = table.unpack(rows[i])
      desktop[#desktop+1], mobile[#mobile+1] = d, m
      desktopTotal, mobileTotal = desktopTotal+d, mobileTotal+m
    end

    local period = rows[first][1] .. " - " .. rows[#rows][1]
    local heading = Column { gap = 3, Text("Total Visitors", "brand"), Text(period, "muted") }
    local choices = Row { gap = 2, padding = 3, radius = 9, fill = "tint" }
    for i, days in ipairs(ranges) do
      local selected = active == days
      local label = "Last " .. days .. " days"
      local button = Row { grow = compact, onClick = actions[i], height = 32,
        label = label .. (selected and ", selected, " .. period or ""),
        radius = 7, fill = selected and "paper" or "tint",
        border = selected and "border" or nil,
        Space(), Text(compact and days .. " days" or label, selected and "medium" or "muted"), Space() }
      if not compact then button.width = 114 end
      table.insert(choices, button)
    end
    local function legend(series, name, total)
      local label, count = Text(name, "small"), Text(thousands(total), "badge")
      local dot = Column { width = 9, height = 9, radius = 3, fill = series.fill }
      if inner < 240 then return Row { gap = 6, dot, Column { label, count } } end
      return Row { gap = 6, dot, label, count }
    end
    local legendRow = Row { gap = 16, legend(desktop, "Desktop", desktopTotal),
      legend(mobile, "Mobile", mobileTotal) }
    local ticks = Row {}
    -- Reserve room for the first and last labels, which are inset at the
    -- edges. Check the shortest interval after snapping to whole days.
    local span = #desktop-1
    local intervals = math.max(1, math.min(span, inner//76))
    while intervals > 1 and (span//intervals)*inner < 74*span do
      intervals = intervals-1
    end
    for i = 0, intervals do
      local day = math.floor(span*i/intervals+0.5)
      local tick = Text(rows[first+day][1], "small")
      tick.anchor = day/span
      table.insert(ticks, tick)
    end
    return Column { padding = padding, radius = 14, shadow = true, fill = "paper", border = "border",
      compact and Column { gap = 13, heading, choices } or Row { heading, Space(), choices },
      Space(14), legendRow, Space(16),
      StackedArea(compact and 144 or 192, { desktop, mobile }), Space(10), ticks,
    }
  end
end

local visitors = Visitors(visits, "ntw")

local function Metric(props, key)
  local previous = false
  local toggle = Action(key, function() previous = not previous end)
  local function card()
    local value, change, summary = table.unpack(props[previous and 3 or 2])
    local trend = change:sub(1,1) == "-" and "down" or "up"
    local title = Text(props[1], "muted")
    title.grow = true
    local period = previous and "November vs. October" or "December vs. November"
    return Column {
      onClick = toggle, label = table.concat({props[1], value, change, period}, ", "),
      padding = 22, radius = 14, shadow = true, fill = "paper",
      border = previous and "accent" or "border",
      Row { gap = 6, title,
        Row { gap = 4, px = 9, py = 4, radius = 12, border = "border",
          Icon(trend), Text(change, "badge") } },
      Space(3),
      Text(value, "large"),
      Space(23),
      Row { gap = 7, Text(summary, "medium"), Icon(trend) },
      Space(5),
      Text(period, "muted"),
    }
  end
  return { render = card, previous = function() return previous end,
           select = function(value) previous = value end }
end

local cards = {}
local keys = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
for i, props in ipairs(metrics) do cards[i] = Metric(props, keys:sub(i,i)) end

local function allPrevious()
  for _, card in ipairs(cards) do
    if not card.previous() then return false end
  end
  return true
end
local changePeriod = Action("p", function()
  local previous = not allPrevious()
  for _, card in ipairs(cards) do card.select(previous) end
end)

local folded, mobileOpen = false, false
local fold = Action("s", function() folded = not folded end)
local mobile = Action("m", function() mobileOpen = not mobileOpen end)

local function Sidebar(compact)
  local function link(icon, name, current)
    return Row { gap = 10, px = 11, height = 34, radius = 7,
      fill = current and "tint" or nil,
      Icon(icon), not compact and Text(name, current and "medium" or "body") or nil }
  end
  local function section(name)
    if compact then return Column { height = 1, fill = "border" } end
    return Row { height = 30, px = 11, Text(name, "small") }
  end
  return Column { width = compact and 56 or 248, fill = "panel", stretch = true,
    Row { height = 56, px = 20, gap = 10, Icon("orbit"),
      not compact and Text("Acme Inc.", "brand") or nil },
    Column { height = 1, fill = "border" },
    Column { padding = 9, gap = 3,
      section("Home"), link("gauge", "Dashboard", true),
      link("list", "Lifecycle"), link("bars", "Analytics"),
      link("folder", "Projects"), link("users", "Team"),
      Space(14), section("Documents"), link("database", "Data Library"),
      link("file", "Reports"), link("more", "More") },
    Space(),
    Row { px = compact and 12 or 18, height = 72, gap = 11,
      Row { fill = "tint", radius = 16, px = 7, width = 32, height = 32, Text("CN", "badge") },
      not compact and Column { Text("shadcn", "medium"), Text("m@example.com", "small") } or nil },
  }
end

local function Header(narrow, small)
  local nextPeriod = allPrevious() and "This month" or "Last month"
  local expanded = (narrow and mobileOpen) or (not narrow and not folded)
  return Column {
    Row { height = 56, px = small and 8 or 16, gap = small and 5 or 10,
      Row { onClick = narrow and mobile or fold,
        label = expanded and "Collapse sidebar" or "Expand sidebar",
        px = 10, height = 36, fill = "paper", radius = 8, Icon("panel") },
      Column { width = 1, height = 16, fill = "border" },
      Text("Dashboard", "title"), Space(),
      Row { onClick = changePeriod, label = "Show all: " .. nextPeriod,
        fill = "ink", radius = 8, height = 32, gap = 7, px = 11,
        Icon("calendar"), not small and Text(nextPeriod, "inverse") or nil },
    },
    Column { height = 1, fill = "border" },
  }
end

return function(view)
  local narrow = view.width < 720
  local show = not narrow or mobileOpen
  local inset = view.width < 480 and 12 or 24
  local grid = Grid { min = 262, max = 4, balance = true, gap = 16 }
  for _, card in ipairs(cards) do table.insert(grid, card.render()) end
  local page = Row { height = view.height }
  if show then
    table.insert(page, Sidebar(narrow or folded))
    table.insert(page, Column { width = 1, fill = "border", stretch = true })
  end
  table.insert(page, Column { grow = true, stretch = true, Header(narrow, view.width < 380),
    Column { padding = inset, gap = inset, grid, Responsive(visitors) } })
  return page
end
